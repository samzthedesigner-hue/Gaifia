"""G84: crash-recoverable, cross-process training run control.

The lock is local-filesystem scoped. Checkpoints are atomic, digest-verified and
bound to an immutable run manifest. This coordinates desktop and Android
processes that share a state directory; it is not a distributed lock.
"""
from __future__ import annotations
import hashlib, json, os, tempfile, time, uuid
from pathlib import Path
from typing import Any, Mapping

class RunControlError(RuntimeError):
    pass

def canonical_digest(value: Any) -> str:
    raw=json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()

def _atomic_write(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix="."+path.name+".",suffix=".tmp",dir=str(path.parent))
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as stream:
            json.dump(payload,stream,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)
            stream.write("\n"); stream.flush(); os.fsync(stream.fileno())
        os.replace(tmp,path)
        try:
            dfd=os.open(str(path.parent),os.O_RDONLY)
            try: os.fsync(dfd)
            finally: os.close(dfd)
        except OSError: pass
    except Exception:
        try: os.unlink(tmp)
        except FileNotFoundError: pass
        raise

def _pid_alive(pid: int) -> bool:
    if pid <= 0: return False
    try: os.kill(pid,0)
    except ProcessLookupError: return False
    except PermissionError: return True
    except OSError: return False
    return True

class TrainingProcessLock:
    """Exclusive lock with dead-owner recovery and owner-token-safe release."""
    def __init__(self,path: str|os.PathLike[str]):
        self.path=Path(path); self.token=uuid.uuid4().hex; self.acquired=False
    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True,exist_ok=True)
        payload={"schema":1,"pid":os.getpid(),"token":self.token,"created_unix":time.time()}
        encoded=json.dumps(payload,sort_keys=True).encode("utf-8")
        for attempt in range(2):
            try:
                fd=os.open(str(self.path),os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
                with os.fdopen(fd,"wb") as stream:
                    stream.write(encoded); stream.flush(); os.fsync(stream.fileno())
                self.acquired=True
                return
            except FileExistsError:
                try:
                    current=json.loads(self.path.read_text(encoding="utf-8"))
                    pid=current.get("pid")
                except (OSError,ValueError,AttributeError):
                    raise RunControlError("training lock is unreadable; manual inspection required")
                if isinstance(pid,bool) or not isinstance(pid,int):
                    raise RunControlError("training lock has no valid owner PID")
                if _pid_alive(pid):
                    raise RunControlError("another training process owns this state directory")
                try: self.path.unlink()
                except FileNotFoundError: pass
        raise RunControlError("could not acquire training process lock")
    def release(self) -> None:
        if not self.acquired: return
        try:
            current=json.loads(self.path.read_text(encoding="utf-8"))
            if current.get("token")==self.token:
                self.path.unlink(missing_ok=True)
        finally:
            self.acquired=False
    def __enter__(self):
        self.acquire(); return self
    def __exit__(self,exc_type,exc,tb):
        self.release(); return False

class RunCheckpoint:
    """Atomic checkpoint journal bound to one frozen manifest digest."""
    def __init__(self,path: str|os.PathLike[str],manifest: Mapping[str,Any]):
        if not isinstance(manifest,Mapping) or not manifest:
            raise RunControlError("a non-empty immutable run manifest is required")
        self.path=Path(path); self.manifest_digest=canonical_digest(dict(manifest))
    def load(self) -> dict[str,Any]|None:
        if not self.path.exists(): return None
        try: envelope=json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError,ValueError) as exc: raise RunControlError("checkpoint is unreadable") from exc
        digest=envelope.pop("checkpoint_sha256",None)
        if not isinstance(digest,str) or canonical_digest(envelope)!=digest:
            raise RunControlError("checkpoint digest mismatch")
        if envelope.get("schema")!=1 or envelope.get("manifest_sha256")!=self.manifest_digest:
            raise RunControlError("checkpoint belongs to a different run manifest")
        return envelope
    def save(self,*,cursor:int,phase:str,status:str,metrics:Mapping[str,Any]|None=None) -> dict[str,Any]:
        if isinstance(cursor,bool) or not isinstance(cursor,int) or cursor<0:
            raise RunControlError("checkpoint cursor must be a non-negative integer")
        if phase not in {"intake","acquisition","guided","preference","alignment","continual","evaluation","complete"}:
            raise RunControlError("unknown training phase")
        if status not in {"running","paused","complete","blocked","failed"}:
            raise RunControlError("unknown training status")
        previous=self.load()
        sequence=0 if previous is None else int(previous["sequence"])+1
        old_cursor=0 if previous is None else int(previous["cursor"])
        if cursor<old_cursor:
            raise RunControlError("checkpoint cursor cannot move backwards")
        body={"schema":1,"manifest_sha256":self.manifest_digest,"sequence":sequence,
              "cursor":cursor,"phase":phase,"status":status,"metrics":dict(metrics or {}),
              "updated_unix":time.time()}
        envelope=dict(body); envelope["checkpoint_sha256"]=canonical_digest(body)
        _atomic_write(self.path,envelope)
        return envelope

__all__=["RunControlError","TrainingProcessLock","RunCheckpoint","canonical_digest"]
