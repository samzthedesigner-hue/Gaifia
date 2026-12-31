"""Demand-Activated Cognitive Subsystems (DACS).

A deterministic cold/warm/hot residency manager. Durable resources remain on
disk; only metadata is loaded globally, and payloads enter bounded caches on
demand. Eviction never deletes the cold copy.
"""
from __future__ import annotations
from collections import OrderedDict
from dataclasses import dataclass
import copy, hashlib, json, os, tempfile
from pathlib import Path
from typing import Any
from .core import GaifiaError

MAX_CATALOGUE_BYTES=16*1024*1024
MAX_CATALOGUE_ENTRIES=10000
MAX_VERIFIED_PAGE_RESOURCES=4096

@dataclass(frozen=True, slots=True)
class ResourceDescriptor:
    resource_id: str
    relative_path: str
    version: str
    sha256: str
    byte_size: int
    resource_type: str
    scope: str = "global"
    dependencies: tuple[str, ...] = ()
    status: str = "active"

    def __post_init__(self):
        identity=(self.resource_id,self.relative_path,self.version,self.sha256,
                  self.resource_type,self.scope,self.status)
        if not all(isinstance(value,str) and value.strip() for value in identity):
            raise GaifiaError("DACS descriptor identity fields are required")
        if isinstance(self.byte_size,bool) or not isinstance(self.byte_size,int) or self.byte_size<0:
            raise GaifiaError("invalid DACS byte size")
        if len(self.sha256)!=64:
            raise GaifiaError("invalid DACS SHA-256 digest")
        try:
            int(self.sha256,16)
        except ValueError as exc:
            raise GaifiaError("DACS SHA-256 digest must be hexadecimal") from exc
        if len(set(self.dependencies))!=len(self.dependencies):
            raise GaifiaError("duplicate DACS dependencies")
        if any(not isinstance(value,str) or not value.strip() for value in self.dependencies):
            raise GaifiaError("DACS dependencies must be non-empty resource IDs")

class DemandActivatedSubsystems:
    VERSION = "2"
    def __init__(self, root: str | Path, *, warm_limit_bytes: int = 16*1024*1024,
                 hot_limit_bytes: int = 4*1024*1024, max_depth: int = 16):
        if min(warm_limit_bytes,hot_limit_bytes,max_depth) < 1:
            raise GaifiaError("DACS limits must be positive")
        self.root=Path(root).resolve()
        self.root.mkdir(parents=True,exist_ok=True)
        self.warm_limit_bytes=warm_limit_bytes
        self.hot_limit_bytes=hot_limit_bytes
        self.max_depth=max_depth
        self.catalogue: dict[str,ResourceDescriptor]={}
        self.catalogue_path=self.root/"catalogue.json"
        if self.catalogue_path.exists():
            try:
                if self.catalogue_path.stat().st_size>MAX_CATALOGUE_BYTES:
                    raise GaifiaError("DACS metadata catalogue exceeds its byte limit")
                rows=json.loads(self.catalogue_path.read_text(encoding="utf-8"))
                if not isinstance(rows,list) or len(rows)>MAX_CATALOGUE_ENTRIES:
                    raise GaifiaError("DACS metadata catalogue exceeds its entry limit")
                for row in rows:
                    row["dependencies"]=tuple(row.get("dependencies",()))
                    descriptor=ResourceDescriptor(**row)
                    cold=(self.root/descriptor.relative_path).resolve()
                    if self.root not in cold.parents:
                        raise GaifiaError("resource path escapes DACS root")
                    self.catalogue[descriptor.resource_id]=descriptor
            except (OSError,ValueError,TypeError,KeyError) as exc:
                raise GaifiaError("DACS metadata catalogue is corrupt") from exc
        self.warm: OrderedDict[str,tuple[Any,int,str]]=OrderedDict()
        self.hot: OrderedDict[str,tuple[Any,int,str]]=OrderedDict()
        self.hot_bytes=0
        self.warm_bytes=0
        self.task_id: str | None=None

    def _validate_cold_descriptor(self, descriptor: ResourceDescriptor):
        path=(self.root/descriptor.relative_path).resolve()
        if self.root not in path.parents: raise GaifiaError("resource path escapes DACS root")
        if not path.is_file(): raise GaifiaError("cold resource payload is missing")
        if path.stat().st_size != descriptor.byte_size: raise GaifiaError("cold resource size mismatch")

    def _persist_catalogue(self):
        rows=[]
        for item in sorted(self.catalogue.values(),key=lambda x:x.resource_id):
            rows.append({"resource_id":item.resource_id,"relative_path":item.relative_path,
                "version":item.version,"sha256":item.sha256,"byte_size":item.byte_size,
                "resource_type":item.resource_type,"scope":item.scope,
                "dependencies":list(item.dependencies),"status":item.status})
        raw=json.dumps(rows,sort_keys=True,separators=(",",":"))
        if len(raw.encode("utf-8"))>MAX_CATALOGUE_BYTES:
            raise GaifiaError("DACS metadata catalogue exceeds its byte limit")
        fd,tmp=tempfile.mkstemp(prefix=".dacs-catalogue-",dir=str(self.root))
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as stream:
                stream.write(raw); stream.flush(); os.fsync(stream.fileno())
            os.replace(tmp,self.catalogue_path)
        except Exception:
            try: os.unlink(tmp)
            except FileNotFoundError: pass
            raise

    def register(self, descriptor: ResourceDescriptor):
        if descriptor.resource_id in self.catalogue:
            old=self.catalogue[descriptor.resource_id]
            if old != descriptor: raise GaifiaError("resource ID already has a different descriptor")
            return
        if len(self.catalogue)>=MAX_CATALOGUE_ENTRIES:
            raise GaifiaError("DACS metadata catalogue entry limit exceeded")
        self._validate_cold_descriptor(descriptor)
        self.catalogue[descriptor.resource_id]=descriptor
        try:
            self._persist_catalogue()
        except Exception:
            del self.catalogue[descriptor.resource_id]
            raise

    def select_for_task(self, dataset_id: str, scope: str, *, limit: int = 2):
        """Metadata-only routing to the task's own dataset partition.

        Selection never reads payload bytes. Actual cold-to-warm/hot loading
        occurs only when a worker explicitly requests a selected resource.
        """
        if not isinstance(dataset_id,str) or not dataset_id.strip():
            raise GaifiaError("DACS task dataset ID is required")
        if not isinstance(scope,str) or not scope.strip():
            raise GaifiaError("DACS task scope is required")
        if isinstance(limit,bool) or not isinstance(limit,int) or limit<1:
            raise GaifiaError("DACS selection limit must be positive")
        prefix="staged:"+dataset_id+":"
        rows=[item for item in self.catalogue.values()
              if item.status=="active" and item.scope in {"global",scope}
              and item.resource_id.startswith(prefix)]
        rows.sort(key=lambda item:(item.byte_size,item.resource_id))
        return tuple(rows[:limit])

    def begin_task(self, task_id: str):
        if not task_id.strip(): raise GaifiaError("DACS task ID is required")
        if self.task_id is not None: raise GaifiaError("another DACS task is already active")
        self.task_id=task_id
        self.hot.clear(); self.hot_bytes=0

    def end_task(self):
        self.hot.clear(); self.hot_bytes=0; self.task_id=None

    def _cold_read(self, descriptor: ResourceDescriptor):
        path=(self.root/descriptor.relative_path).resolve()
        if self.root not in path.parents: raise GaifiaError("resource path escapes DACS root")
        raw=path.read_bytes()
        if len(raw)!=descriptor.byte_size: raise GaifiaError("cold resource changed size")
        if hashlib.sha256(raw).hexdigest()!=descriptor.sha256: raise GaifiaError("cold resource digest mismatch")
        if descriptor.resource_type.endswith("json"):
            try: return json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError,json.JSONDecodeError) as exc: raise GaifiaError("invalid JSON resource") from exc
        return raw

    def _warm_put(self, key, value, size, digest):
        if size > self.warm_limit_bytes: return
        prior=self.warm.pop(key,None)
        if prior: self.warm_bytes-=prior[1]
        while self.warm and self.warm_bytes+size>self.warm_limit_bytes:
            _,(_,evicted,_) = self.warm.popitem(last=False)
            self.warm_bytes-=evicted
        self.warm[key]=(value,size,digest); self.warm_bytes+=size

    def load(self, resource_id: str, *, expected_version: str | None = None,
             scope: str | None = None, _stack: tuple[str,...]=()):
        if len(_stack)>=self.max_depth: raise GaifiaError("DACS dependency depth limit exceeded")
        if resource_id in _stack: raise GaifiaError("DACS dependency cycle detected")
        descriptor=self.catalogue.get(resource_id)
        if descriptor is None: raise GaifiaError("resource is not in metadata catalogue")
        if descriptor.status!="active": raise GaifiaError("resource is not active")
        if expected_version is not None and descriptor.version!=expected_version:
            raise GaifiaError("resource version mismatch")
        if scope is not None and descriptor.scope not in {"global",scope}:
            raise GaifiaError("resource scope mismatch")
        for dependency in descriptor.dependencies:
            self.load(dependency,scope=scope,_stack=_stack+(resource_id,))
        resident_cost=descriptor.byte_size*(4 if descriptor.resource_type.endswith("json") else 1)
        if resident_cost > self.warm_limit_bytes:
            raise GaifiaError("resource exceeds estimated in-memory residency limit; use JSONL paging")
        if resource_id in self.hot:
            value,size,digest=self.hot.pop(resource_id)
            self.hot[resource_id]=(value,size,digest)
            return copy.deepcopy(value)
        if resource_id in self.warm:
            value,size,digest=self.warm.pop(resource_id)
            self.warm[resource_id]=(value,size,digest)
        else:
            value=self._cold_read(descriptor)
            size=resident_cost; digest=descriptor.sha256
            self._warm_put(resource_id,value,size,digest)
        if self.task_id is not None and size<=self.hot_limit_bytes:
            while self.hot and self.hot_bytes+size>self.hot_limit_bytes:
                key=next(iter(self.hot))
                _,removed,_=self.hot.pop(key); self.hot_bytes-=removed
            self.hot[resource_id]=(value,size,digest); self.hot_bytes+=size
        return copy.deepcopy(value)


    def stream_lines(self, resource_id: str, *, max_bytes: int,
                     max_records: int, max_line_bytes: int = 1_000_000,
                     scope: str | None = None):
        """Verify a cold JSONL payload, then yield bounded lines without caching it."""
        descriptor=self.catalogue.get(resource_id)
        if descriptor is None: raise GaifiaError("resource is not in metadata catalogue")
        if descriptor.status!="active": raise GaifiaError("resource is not active")
        if not descriptor.resource_type.endswith("jsonl"):
            raise GaifiaError("stream_lines requires a JSONL resource")
        if min(max_bytes,max_records,max_line_bytes)<=0:
            raise GaifiaError("stream limits must be positive")
        if descriptor.byte_size>max_bytes:
            raise GaifiaError("resource exceeds the declared streaming byte budget")
        for dependency in descriptor.dependencies:
            self.load(dependency,scope=scope)
        if scope is not None and descriptor.scope not in {"global",scope}:
            raise GaifiaError("resource scope mismatch")
        path=(self.root/descriptor.relative_path).resolve()
        if self.root not in path.parents: raise GaifiaError("resource path escapes DACS root")
        digest=hashlib.sha256(); total=0
        with path.open("rb") as source:
            while True:
                chunk=source.read(64*1024)
                if not chunk: break
                total+=len(chunk)
                if total>max_bytes: raise GaifiaError("stream byte budget exhausted")
                digest.update(chunk)
        if total!=descriptor.byte_size or digest.hexdigest()!=descriptor.sha256:
            raise GaifiaError("cold JSONL integrity check failed")
        def generate():
            count=0; used=0
            with path.open("rb") as source:
                for line in source:
                    count+=1; used+=len(line)
                    if len(line)>max_line_bytes: raise GaifiaError("JSONL line budget exhausted")
                    if used>max_bytes or count>max_records: raise GaifiaError("JSONL stream budget exhausted")
                    yield line
        return generate()


    def load_page(self, resource_id: str, *, cursor: int = 0,
                  page_records: int = 128, max_page_bytes: int = 1_000_000,
                  max_line_bytes: int = 256_000, scope: str | None = None,
                  expected_version: str | None = None):
        """Read one deterministic JSONL page without loading/caching the payload.

        The returned cursor is the byte offset immediately after the last
        complete record. A page is committed by the caller only after its
        records have been processed; replaying a cursor is therefore safe.
        """
        descriptor=self.catalogue.get(resource_id)
        if descriptor is None: raise GaifiaError("resource is not in metadata catalogue")
        if descriptor.status!="active": raise GaifiaError("resource is not active")
        if expected_version is not None and descriptor.version!=expected_version:
            raise GaifiaError("resource version mismatch")
        if not descriptor.resource_type.endswith("jsonl"):
            raise GaifiaError("load_page requires a JSONL resource")
        if (isinstance(cursor,bool) or not isinstance(cursor,int) or cursor<0
                or isinstance(page_records,bool) or not isinstance(page_records,int) or page_records<1
                or isinstance(max_page_bytes,bool) or not isinstance(max_page_bytes,int) or max_page_bytes<1
                or isinstance(max_line_bytes,bool) or not isinstance(max_line_bytes,int) or max_line_bytes<1):
            raise GaifiaError("invalid DACS page limits or cursor")
        max_page_bytes=min(max_page_bytes,4*1024*1024)
        if scope is not None and descriptor.scope not in {"global",scope}:
            raise GaifiaError("resource scope mismatch")
        for dependency in descriptor.dependencies:
            self.load(dependency,scope=scope)
        path=(self.root/descriptor.relative_path).resolve()
        if self.root not in path.parents: raise GaifiaError("resource path escapes DACS root")
        stat=path.stat()
        if stat.st_size != descriptor.byte_size: raise GaifiaError("cold resource size mismatch")
        cache_key=(resource_id,descriptor.version,descriptor.sha256,stat.st_mtime_ns,stat.st_size)
        verified=getattr(self,"_verified_pages",None)
        if verified is None:
            self._verified_pages=OrderedDict()
            verified=self._verified_pages
        if cache_key not in verified:
            digest=hashlib.sha256()
            with path.open("rb") as source:
                for chunk in iter(lambda: source.read(64*1024),b""): digest.update(chunk)
            if digest.hexdigest()!=descriptor.sha256:
                raise GaifiaError("cold JSONL integrity check failed")
            verified[cache_key]=None
            while len(verified)>MAX_VERIFIED_PAGE_RESOURCES:
                verified.popitem(last=False)
        else:
            verified.move_to_end(cache_key)
        if cursor > stat.st_size: raise GaifiaError("DACS page cursor is beyond end of resource")
        page_key=(f"{resource_id}#page:{descriptor.version}:{descriptor.sha256}:"
                  f"{stat.st_mtime_ns}:{stat.st_size}:{cursor}:{page_records}:"
                  f"{max_page_bytes}:{max_line_bytes}")
        cached=self.hot.pop(page_key,None)
        if cached is not None:
            self.hot[page_key]=cached
            return copy.deepcopy(cached[0])
        cached=self.warm.pop(page_key,None)
        if cached is not None:
            page_value,size,digest=cached
            self.warm[page_key]=cached
            if self.task_id is not None and size<=self.hot_limit_bytes:
                while self.hot and self.hot_bytes+size>self.hot_limit_bytes:
                    key=next(iter(self.hot))
                    _,removed,_=self.hot.pop(key); self.hot_bytes-=removed
                self.hot[page_key]=(page_value,size,digest); self.hot_bytes+=size
            return copy.deepcopy(page_value)
        with path.open("rb") as source:
            if cursor:
                source.seek(cursor-1)
                if source.read(1)!=b"\n":
                    raise GaifiaError("DACS page cursor is not at a record boundary")
            source.seek(cursor)
            rows=[]; used=0; next_cursor=cursor
            while len(rows)<page_records:
                line=source.readline(max_line_bytes+1)
                if not line: break
                if len(line)>max_line_bytes: raise GaifiaError("DACS JSONL line limit exceeded")
                if used+len(line)>max_page_bytes:
                    if not rows:
                        raise GaifiaError("one JSONL record exceeds the DACS page byte budget")
                    break
                used+=len(line); next_cursor+=len(line)
                if not line.endswith(b"\n") and next_cursor<stat.st_size:
                    raise GaifiaError("DACS encountered a truncated JSONL record")
                if line.strip():
                    try: rows.append(json.loads(line.decode("utf-8")))
                    except (UnicodeDecodeError,json.JSONDecodeError) as exc:
                        raise GaifiaError("DACS JSONL record is invalid") from exc
            resident_cost=used*4
            page_result={"resource_id":resource_id,"version":descriptor.version,
                "records":copy.deepcopy(rows),"cursor":cursor,"next_cursor":next_cursor,
                "complete":next_cursor>=stat.st_size,"records_read":len(rows),
                "bytes_read":used,"sha256":descriptor.sha256}
            # Cache the complete page envelope, not just its records list:
            # callers must receive the same contract on cold and warm/hot hits.
            self._warm_put(page_key,page_result,resident_cost,descriptor.sha256)
            if self.task_id is not None and resident_cost and resident_cost<=self.hot_limit_bytes:
                while self.hot and self.hot_bytes+resident_cost>self.hot_limit_bytes:
                    key=next(iter(self.hot))
                    _,removed,_=self.hot.pop(key); self.hot_bytes-=removed
                self.hot[page_key]=(page_result,resident_cost,descriptor.sha256)
                self.hot_bytes+=resident_cost
            return copy.deepcopy(page_result)

    def stats(self):
        return {"version":self.VERSION,"catalogue_entries":len(self.catalogue),
                "warm_entries":len(self.warm),"warm_bytes":self.warm_bytes,
                "warm_limit_bytes":self.warm_limit_bytes,"hot_entries":len(self.hot),
                "hot_bytes":self.hot_bytes,"hot_limit_bytes":self.hot_limit_bytes,
                "active_task":self.task_id,"cold_payloads_preserved":True,
                "metadata_only_catalogue":True,"catalogue_byte_limit":MAX_CATALOGUE_BYTES,
                "catalogue_entry_limit":MAX_CATALOGUE_ENTRIES}

__all__=["DemandActivatedSubsystems","ResourceDescriptor"]
