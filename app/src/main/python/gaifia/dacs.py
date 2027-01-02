"""Demand-Activated Cognitive Subsystems (DACS).

Metadata-first resource discovery plus bounded cold/warm/hot residency.
Durable payloads remain authoritative on disk; selection never loads data,
activation loads only a bounded dependency closure, and eviction never deletes
knowledge. This is symbolic resource scheduling, not neural MoE routing.
"""
from __future__ import annotations

from collections import OrderedDict
from contextlib import contextmanager
from functools import wraps
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
from threading import RLock
from typing import Any, Mapping

from .core import GaifiaError


def _synchronized(method):
    """Serialize catalogue, residency and task-lifecycle mutations per DACS instance."""
    @wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapper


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
    domain_tags: tuple[str, ...] = ()
    task_families: tuple[str, ...] = ()
    priority: int = 0
    source_id: str | None = None
    source_locator: str | None = None

    def __post_init__(self):
        required = (self.resource_id, self.relative_path, self.version,
                    self.sha256, self.resource_type, self.scope, self.status)
        if not all(isinstance(x, str) and x.strip() for x in required):
            raise GaifiaError("DACS descriptor identity fields are required")
        if self.byte_size < 0 or len(self.sha256) != 64:
            raise GaifiaError("invalid DACS byte size or digest")
        try:
            int(self.sha256, 16)
        except ValueError as exc:
            raise GaifiaError("DACS SHA-256 must be hexadecimal") from exc
        if len(set(self.dependencies)) != len(self.dependencies):
            raise GaifiaError("duplicate DACS dependencies")
        if self.priority < 0:
            raise GaifiaError("DACS priority cannot be negative")
        if (self.source_id is None) != (self.source_locator is None):
            raise GaifiaError("DACS provenance requires both source_id and source_locator")
        if self.source_id is not None and (
            not isinstance(self.source_id, str) or not self.source_id.strip()
            or not isinstance(self.source_locator, str) or not self.source_locator.strip()
        ):
            raise GaifiaError("DACS provenance fields must be non-empty strings")
        object.__setattr__(self, "dependencies", tuple(self.dependencies))
        object.__setattr__(self, "domain_tags",
                           tuple(sorted({str(x).strip().casefold() for x in self.domain_tags if str(x).strip()})))
        object.__setattr__(self, "task_families",
                           tuple(sorted({str(x).strip().casefold() for x in self.task_families if str(x).strip()})))


@dataclass(frozen=True, slots=True)
class ActivationRequirements:
    domain_tags: tuple[str, ...] = ()
    task_families: tuple[str, ...] = ()
    resource_types: tuple[str, ...] = ()
    required_ids: tuple[str, ...] = ()
    scope: str = "global"


@dataclass(frozen=True, slots=True)
class ActivationReport:
    task_id: str
    status: str
    selected_ids: tuple[str, ...]
    loaded_ids: tuple[str, ...]
    missing_ids: tuple[str, ...]
    bytes_loaded: int
    cache_hits: int
    reason: str


class DemandActivatedSubsystems:
    VERSION = "2"

    def __init__(self, root: str | Path, *, warm_limit_bytes: int = 16 * 1024 * 1024,
                 hot_limit_bytes: int = 4 * 1024 * 1024, max_depth: int = 16,
                 max_catalogue_scan: int = 10000):
        if min(warm_limit_bytes, hot_limit_bytes, max_depth, max_catalogue_scan) < 1:
            raise GaifiaError("DACS limits must be positive")
        self._lock = RLock()
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.warm_limit_bytes = warm_limit_bytes
        self.hot_limit_bytes = hot_limit_bytes
        self.max_depth = max_depth
        self.max_catalogue_scan = max_catalogue_scan
        self.catalogue: dict[str, ResourceDescriptor] = {}
        self.catalogue_path = self.root / "catalogue.json"
        self.access_log_path = self.root / "access-log.jsonl"
        if self.catalogue_path.exists():
            try:
                rows = json.loads(self.catalogue_path.read_text(encoding="utf-8"))
                if not isinstance(rows, list) or len(rows) > max_catalogue_scan:
                    raise GaifiaError("DACS catalogue exceeds its entry limit")
                for row in rows:
                    row["dependencies"] = tuple(row.get("dependencies", ()))
                    row["domain_tags"] = tuple(row.get("domain_tags", ()))
                    row["task_families"] = tuple(row.get("task_families", ()))
                    descriptor = ResourceDescriptor(**row)
                    cold = (self.root / descriptor.relative_path).resolve()
                    if self.root not in cold.parents:
                        raise GaifiaError("resource path escapes DACS root")
                    self.catalogue[descriptor.resource_id] = descriptor
            except (OSError, ValueError, TypeError, KeyError) as exc:
                raise GaifiaError("DACS metadata catalogue is corrupt") from exc
        self.warm: OrderedDict[str, tuple[Any, int, str]] = OrderedDict()
        self.hot: OrderedDict[str, tuple[Any, int, str]] = OrderedDict()
        self.hot_bytes = 0
        self.warm_bytes = 0
        self.task_id: str | None = None
        self.task_loaded_ids: set[str] = set()
        self.task_bytes = 0

    def _safe_path(self, descriptor: ResourceDescriptor) -> Path:
        path = (self.root / descriptor.relative_path).resolve()
        if self.root not in path.parents:
            raise GaifiaError("resource path escapes DACS root")
        return path

    def _validate_cold_descriptor(self, descriptor: ResourceDescriptor):
        path = self._safe_path(descriptor)
        if not path.is_file():
            raise GaifiaError("cold resource payload is missing")
        if path.stat().st_size != descriptor.byte_size:
            raise GaifiaError("cold resource size mismatch")

    def _persist_catalogue(self):
        rows = []
        for item in sorted(self.catalogue.values(), key=lambda x: x.resource_id):
            rows.append({
                "resource_id": item.resource_id, "relative_path": item.relative_path,
                "version": item.version, "sha256": item.sha256, "byte_size": item.byte_size,
                "resource_type": item.resource_type, "scope": item.scope,
                "dependencies": list(item.dependencies), "status": item.status,
                "domain_tags": list(item.domain_tags), "task_families": list(item.task_families),
                "priority": item.priority,
                "source_id": item.source_id, "source_locator": item.source_locator,
            })
        raw = json.dumps(rows, sort_keys=True, separators=(",", ":"), allow_nan=False)
        fd, tmp = tempfile.mkstemp(prefix=".dacs-catalogue-", dir=str(self.root))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, self.catalogue_path)
        except Exception:
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass
            raise

    @_synchronized
    def register(self, descriptor: ResourceDescriptor):
        if len(self.catalogue) >= self.max_catalogue_scan and descriptor.resource_id not in self.catalogue:
            raise GaifiaError("DACS catalogue entry limit exceeded")
        old = self.catalogue.get(descriptor.resource_id)
        if old is not None:
            if old != descriptor:
                raise GaifiaError("resource ID already has a different descriptor; register a new version ID")
            return
        self._validate_cold_descriptor(descriptor)
        self.catalogue[descriptor.resource_id] = descriptor
        try:
            self._persist_catalogue()
        except Exception:
            del self.catalogue[descriptor.resource_id]
            raise

    @_synchronized
    def register_streamed_resource(
        self,
        *,
        resource_id: str,
        version: str,
        resource_type: str,
        source_id: str,
        source_locator: str,
        chunks,
        max_bytes: int,
        max_chunks: int = 4096,
        expected_sha256: str | None = None,
        scope: str = "global",
        dependencies: tuple[str, ...] = (),
        domain_tags: tuple[str, ...] = (),
        task_families: tuple[str, ...] = (),
        priority: int = 0,
    ) -> ResourceDescriptor:
        """Persist one bounded provider/resource stream as a content-addressed DACS item.

        The caller owns provider authentication, revision and rights review.
        This method accepts only an already-approved byte stream, enforces a
        hard page/resource byte budget, hashes while writing, and atomically
        installs the payload. It never fetches a full dataset or follows URLs.
        """
        if not isinstance(resource_id, str) or not resource_id.strip():
            raise GaifiaError("streamed DACS resource requires an identity")
        if not isinstance(version, str) or not version.strip():
            raise GaifiaError("streamed DACS resource requires a pinned version")
        if (not isinstance(source_id, str) or not source_id.strip()
                or not isinstance(source_locator, str) or not source_locator.strip()):
            raise GaifiaError("streamed DACS resource requires pinned source provenance")
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 1:
            raise GaifiaError("streamed DACS resource requires a positive byte limit")
        if isinstance(max_chunks, bool) or not isinstance(max_chunks, int) or max_chunks < 1:
            raise GaifiaError("streamed DACS resource requires a positive chunk limit")
        if expected_sha256 is not None and (
            not isinstance(expected_sha256, str) or len(expected_sha256) != 64
            or any(char not in "0123456789abcdef" for char in expected_sha256)
        ):
            raise GaifiaError("expected streamed resource digest must be lowercase SHA-256")
        if resource_id in self.catalogue:
            existing = self.catalogue[resource_id]
            raise GaifiaError("streamed resource ID is already registered: " + existing.resource_id)
        if not hasattr(chunks, "__iter__"):
            raise GaifiaError("streamed resource chunks must be iterable")

        resource_dir = self.root / "resources"
        resource_dir.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(
            prefix=".dacs-resource-", suffix=".tmp", dir=str(resource_dir),
        )
        total = 0
        chunk_count = 0
        digest = hashlib.sha256()
        final_path: Path | None = None
        created_payload = False
        try:
            with os.fdopen(fd, "wb") as stream:
                for chunk in chunks:
                    chunk_count += 1
                    if chunk_count > max_chunks:
                        raise GaifiaError("streamed DACS resource exceeded its chunk budget")
                    if not isinstance(chunk, (bytes, bytearray, memoryview)):
                        raise GaifiaError("streamed resource chunks must be byte sequences")
                    data = bytes(chunk)
                    if not data:
                        continue
                    total += len(data)
                    if total > max_bytes:
                        raise GaifiaError("streamed DACS resource exceeded its byte budget")
                    digest.update(data)
                    stream.write(data)
                if total < 1:
                    raise GaifiaError("streamed DACS resource is empty")
                stream.flush()
                os.fsync(stream.fileno())
            actual_digest = digest.hexdigest()
            if expected_sha256 is not None and actual_digest != expected_sha256:
                raise GaifiaError("streamed DACS resource digest differs from its pinned digest")
            relative_path = f"resources/{actual_digest}.blob"
            final_path = self.root / relative_path
            if final_path.exists():
                if (not final_path.is_file() or final_path.stat().st_size != total
                        or hashlib.sha256(final_path.read_bytes()).hexdigest() != actual_digest):
                    raise GaifiaError("existing content-addressed DACS payload failed integrity check")
                os.unlink(temporary)
            else:
                os.replace(temporary, final_path)
                created_payload = True
            descriptor = ResourceDescriptor(
                resource_id=resource_id, relative_path=relative_path, version=version,
                sha256=actual_digest, byte_size=total, resource_type=resource_type,
                scope=scope, dependencies=tuple(dependencies), status="active",
                domain_tags=tuple(domain_tags), task_families=tuple(task_families),
                priority=priority, source_id=source_id, source_locator=source_locator,
            )
            self.register(descriptor)
            return descriptor
        except Exception:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
            if created_payload and final_path is not None:
                if not any(item.relative_path == str(final_path.relative_to(self.root))
                           for item in self.catalogue.values()):
                    try:
                        final_path.unlink()
                    except FileNotFoundError:
                        pass
            raise

    @_synchronized
    def sync_cognitive_store(self, store, *, max_records: int = 5_000) -> tuple[str, ...]:
        """Index active structured cognitive resources as regenerable DACS payloads.

        The authoritative records remain in PersistentCognitiveStore. DACS files
        are integrity-checked, content-addressed residency copies; eviction or
        deletion of a cache file never retracts or replaces learned state.
        """
        from .core import RecordStatus

        if isinstance(max_records, bool) or not isinstance(max_records, int) or max_records < 1:
            raise GaifiaError("cognitive resource synchronization requires a positive record limit")
        records = store.records(status=RecordStatus.ACTIVE)
        if len(records) > max_records:
            raise GaifiaError("cognitive resource synchronization exceeds its record budget")

        family_map = {
            "knowledge_resource": ("explain", "investigate", "retrieve"),
            "causal_model": ("explain", "investigate"),
            "language_construction": ("explain", "create", "transform"),
            "lexical_entry": ("explain", "retrieve", "transform"),
            "procedure": ("compute", "create", "transform"),
            "algorithmic_procedure": ("compute", "create"),
            "programming_procedure": ("compute", "create", "transform"),
            "curriculum_resource": ("learn", "investigate"),
            "meta_procedure": ("learn", "investigate"),
        }
        eligible = []
        for record in records:
            if record.kind in {"native_memory", "discourse_turn", "inquiry_evidence",
                               "cognitive_episode", "user_correction"}:
                continue
            value = record.payload.get("cognitive_value")
            if not isinstance(value, Mapping):
                continue
            kind, data = value.get("kind"), value.get("data")
            if not isinstance(kind, str) or not kind.strip() or "data" not in value:
                continue
            explicit_families = record.payload.get("task_families", ())
            if isinstance(explicit_families, str):
                explicit_families = (explicit_families,)
            if not isinstance(explicit_families, (tuple, list, set, frozenset)):
                raise GaifiaError("cognitive resource task_families must be a string collection")
            families = tuple(sorted({
                item.strip().casefold() for item in explicit_families
                if isinstance(item, str) and item.strip()
            })) or family_map.get(kind.casefold(), ())
            if not families:
                continue
            domains = record.payload.get("domain_tags", ())
            if isinstance(domains, str):
                domains = (domains,)
            if not isinstance(domains, (tuple, list, set, frozenset)):
                raise GaifiaError("cognitive resource domain_tags must be a string collection")
            domain_tags = tuple(sorted({
                item.strip().casefold() for item in domains
                if isinstance(item, str) and item.strip()
            }))
            resource_payload = {
                "record_id": record.record_id,
                "record_version": record.version,
                "record_kind": record.kind,
                "dependencies": list(record.dependencies),
                "cognitive_value": {"kind": kind, "data": data},
                "provenance": {
                    "source_id": record.provenance.source_id,
                    "source_kind": record.provenance.source_kind,
                    "revision": record.provenance.revision,
                    "locator": record.provenance.locator,
                },
            }
            raw = json.dumps(
                resource_payload, sort_keys=True, separators=(",", ":"),
                ensure_ascii=False, allow_nan=False,
            ).encode("utf-8")
            digest = hashlib.sha256(raw).hexdigest()
            resource_id = f"cognitive:{record.record_id}:v{record.version}:{digest[:12]}"
            relative_path = "cognitive-resources/" + digest + ".json"
            eligible.append((record, resource_id, relative_path, raw, digest,
                             domain_tags, families))

        blocked_records = set()
        for record, *_ in eligible:
            for dependency in record.dependencies:
                dependency_record = store.get(dependency)
                if (dependency_record is not None
                        and isinstance(dependency_record.payload.get("cognitive_value"), Mapping)
                        and dependency_record.status is not RecordStatus.ACTIVE):
                    blocked_records.add(record.record_id)
                    break
        if blocked_records:
            eligible = [row for row in eligible if row[0].record_id not in blocked_records]

        if len(self.catalogue) + len(eligible) > self.max_catalogue_scan:
            additional = sum(1 for row in eligible if row[1] not in self.catalogue)
            if len(self.catalogue) + additional > self.max_catalogue_scan:
                raise GaifiaError("DACS cognitive resource catalogue would exceed its entry limit")

        active_ids = {row[1] for row in eligible}
        resource_id_by_record_id = {row[0].record_id: row[1] for row in eligible}
        old_catalogue = dict(self.catalogue)
        changed = False
        try:
            for record, resource_id, relative_path, raw, digest, domain_tags, families in eligible:
                path = self.root / relative_path
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.exists():
                    if path.read_bytes() != raw:
                        raise GaifiaError("content-addressed DACS cognitive resource was altered")
                else:
                    fd, temporary_name = tempfile.mkstemp(
                        prefix=".cognitive-resource-", dir=str(path.parent),
                    )
                    try:
                        with os.fdopen(fd, "wb") as stream:
                            stream.write(raw)
                            stream.flush()
                            os.fsync(stream.fileno())
                        os.replace(temporary_name, path)
                    except Exception:
                        try:
                            os.unlink(temporary_name)
                        except FileNotFoundError:
                            pass
                        raise
                dependencies = tuple(
                    resource_id_by_record_id[dependency]
                    for dependency in record.dependencies
                    if dependency in resource_id_by_record_id
                )
                descriptor = ResourceDescriptor(
                    resource_id, relative_path, str(record.version), digest, len(raw),
                    record.kind.casefold() + "_json", "global", dependencies,
                    "active", domain_tags, families,
                )
                existing = self.catalogue.get(resource_id)
                if existing is None:
                    self.catalogue[resource_id] = descriptor
                    changed = True
                elif existing != descriptor:
                    if replace(existing, status="active") != descriptor:
                        raise GaifiaError("DACS cognitive resource identity changed unexpectedly")
                    self.catalogue[resource_id] = descriptor
                    changed = True
            for resource_id, descriptor in tuple(self.catalogue.items()):
                if resource_id.startswith("cognitive:") and resource_id not in active_ids and descriptor.status == "active":
                    self.catalogue[resource_id] = replace(descriptor, status="inactive")
                    changed = True
            if changed:
                self._persist_catalogue()
        except Exception:
            self.catalogue = old_catalogue
            raise
        return tuple(sorted(active_ids))

    @_synchronized
    def find(self, requirements: ActivationRequirements, *, limit: int = 32):
        """Metadata-only lookup; this method never reads a resource payload."""
        if limit < 1:
            raise GaifiaError("DACS candidate limit must be positive")
        if len(self.catalogue) > self.max_catalogue_scan:
            raise GaifiaError("DACS catalogue scan bound exceeded")
        domains = {x.casefold() for x in requirements.domain_tags}
        families = {x.casefold() for x in requirements.task_families}
        types = {x.casefold() for x in requirements.resource_types}
        required = set(requirements.required_ids)
        rows = []
        for descriptor in self.catalogue.values():
            if descriptor.status != "active":
                continue
            if requirements.scope and descriptor.scope not in {"global", requirements.scope}:
                continue
            if required:
                if descriptor.resource_id not in required:
                    continue
            else:
                domain_hits = domains.intersection(descriptor.domain_tags)
                family_hits = families.intersection(descriptor.task_families)
                type_hits = types.intersection({descriptor.resource_type.casefold()})
                if domains and not domain_hits:
                    continue
                if families and not family_hits:
                    continue
                if types and not type_hits:
                    continue
                if not (domains or families or types):
                    continue
            domain_hits = domains.intersection(descriptor.domain_tags)
            family_hits = families.intersection(descriptor.task_families)
            type_hits = types.intersection({descriptor.resource_type.casefold()})
            score = 8 * len(domain_hits) + 5 * len(family_hits) + 2 * len(type_hits) + descriptor.priority
            rows.append((score, descriptor.byte_size, descriptor.resource_id, descriptor))
        rows.sort(key=lambda x: (-x[0], x[1], x[2]))
        return tuple(row[3] for row in rows[:limit])

    @_synchronized
    def begin_task(self, task_id: str):
        if not isinstance(task_id, str) or not task_id.strip():
            raise GaifiaError("DACS task ID is required")
        if self.task_id is not None:
            raise GaifiaError("another DACS task is already active")
        self.task_id = task_id
        self.hot.clear()
        self.hot_bytes = 0
        self.task_loaded_ids.clear()
        self.task_bytes = 0

    @_synchronized
    def end_task(self):
        ended = self.task_id
        self.hot.clear()
        self.hot_bytes = 0
        self.task_loaded_ids.clear()
        self.task_bytes = 0
        self.task_id = None
        return ended

    @contextmanager
    def task_scope(self, task_id: str):
        """Own one task's hot residency and always release it on exit.

        The scope is exception-safe and cancellation-safe: a caller may stop
        iterating or raise at any point without leaving task-local resources
        resident. Warm cache entries remain bounded and reusable.
        """
        self.begin_task(task_id)
        try:
            yield self
        finally:
            with self._lock:
                if self.task_id == task_id:
                    self.end_task()

    def _event(self, resource_id: str, action: str, **extra):
        event = {
            "task_id": self.task_id, "resource_id": resource_id, "action": action,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            **extra,
        }
        with self.access_log_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n")
            stream.flush()

    def _cold_read(self, descriptor: ResourceDescriptor):
        path = self._safe_path(descriptor)
        raw = path.read_bytes()
        if len(raw) != descriptor.byte_size:
            raise GaifiaError("cold resource changed size")
        if hashlib.sha256(raw).hexdigest() != descriptor.sha256:
            raise GaifiaError("cold resource digest mismatch")
        if descriptor.resource_type.casefold().endswith("json"):
            try:
                return json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise GaifiaError("invalid JSON resource") from exc
        return raw

    def _warm_put(self, key, value, size, digest):
        if size > self.warm_limit_bytes:
            return
        prior = self.warm.pop(key, None)
        if prior:
            self.warm_bytes -= prior[1]
        while self.warm and self.warm_bytes + size > self.warm_limit_bytes:
            _, (_, evicted, _) = self.warm.popitem(last=False)
            self.warm_bytes -= evicted
        self.warm[key] = (value, size, digest)
        self.warm_bytes += size

    def _dependency_closure(self, resource_id: str, stack=()):
        if len(stack) >= self.max_depth:
            raise GaifiaError("DACS dependency depth limit exceeded")
        if resource_id in stack:
            raise GaifiaError("DACS dependency cycle detected")
        descriptor = self.catalogue.get(resource_id)
        if descriptor is None:
            raise GaifiaError(f"DACS dependency is not catalogued: {resource_id}")
        if descriptor.status != "active":
            raise GaifiaError(f"DACS resource is not active: {resource_id}")
        ordered = []
        for dependency in descriptor.dependencies:
            ordered.extend(self._dependency_closure(dependency, stack + (resource_id,)))
        if resource_id not in ordered:
            ordered.append(resource_id)
        return ordered

    @_synchronized
    def load(self, resource_id: str, *, expected_version: str | None = None,
             scope: str | None = None, _stack: tuple[str, ...] = ()):
        if len(_stack) >= self.max_depth:
            raise GaifiaError("DACS dependency depth limit exceeded")
        if resource_id in _stack:
            raise GaifiaError("DACS dependency cycle detected")
        descriptor = self.catalogue.get(resource_id)
        if descriptor is None:
            raise GaifiaError("resource is not in metadata catalogue")
        if descriptor.status != "active":
            raise GaifiaError("resource is not active")
        if expected_version is not None and descriptor.version != expected_version:
            raise GaifiaError("resource version mismatch")
        if scope is not None and descriptor.scope not in {"global", scope}:
            raise GaifiaError("resource scope mismatch")
        for dependency in descriptor.dependencies:
            self.load(dependency, scope=scope, _stack=_stack + (resource_id,))
        if descriptor.byte_size > self.warm_limit_bytes:
            raise GaifiaError("resource exceeds in-memory residency limit; use stream_lines")
        cache_hit = resource_id in self.hot or resource_id in self.warm
        if resource_id in self.hot:
            value, size, digest = self.hot.pop(resource_id)
            self.hot[resource_id] = (value, size, digest)
        elif resource_id in self.warm:
            value, size, digest = self.warm.pop(resource_id)
            self.warm[resource_id] = (value, size, digest)
        else:
            value = self._cold_read(descriptor)
            size, digest = descriptor.byte_size, descriptor.sha256
            self._warm_put(resource_id, value, size, digest)
        if digest != descriptor.sha256:
            raise GaifiaError("cached resource version digest mismatch")
        if self.task_id is not None:
            if resource_id not in self.task_loaded_ids:
                self.task_loaded_ids.add(resource_id)
                self.task_bytes += size
            if size <= self.hot_limit_bytes:
                if resource_id not in self.hot:
                    while self.hot and self.hot_bytes + size > self.hot_limit_bytes:
                        _, (_, removed, _) = self.hot.popitem(last=False)
                        self.hot_bytes -= removed
                    self.hot[resource_id] = (value, size, digest)
                    self.hot_bytes += size
            self._event(resource_id, "loaded" if not cache_hit else "cache_hit",
                        version=descriptor.version, bytes=size)
        return value

    @_synchronized
    def activate(self, task_id: str, requirements: ActivationRequirements, *,
                 max_resources: int = 4, max_bytes: int = 8 * 1024 * 1024,
                 max_candidates: int = 32) -> ActivationReport:
        if min(max_resources, max_bytes, max_candidates) < 1:
            raise GaifiaError("DACS activation budgets must be positive")
        if self.task_id is None:
            self.begin_task(task_id)
        elif self.task_id != task_id:
            raise GaifiaError("DACS activation task does not match active task")
        candidates = self.find(requirements, limit=max_candidates)
        if not candidates:
            self._event("-", "activation_miss", reason="no matching metadata")
            return ActivationReport(task_id, "incomplete", (), (), (), 0, 0,
                                    "no matching resource metadata; absence is not proof that knowledge does not exist")
        selected = []
        closure = []
        for candidate in candidates:
            if len(selected) >= max_resources:
                break
            if candidate.resource_id in closure:
                continue
            try:
                candidate_closure = self._dependency_closure(candidate.resource_id)
            except GaifiaError:
                continue
            proposed = list(dict.fromkeys(closure + candidate_closure))
            if len(proposed) > max_resources:
                continue
            byte_total = sum(self.catalogue[x].byte_size for x in proposed)
            if byte_total > max_bytes:
                continue
            selected.append(candidate.resource_id)
            closure = proposed
            if requirements.required_ids and set(requirements.required_ids).issubset(selected):
                break
        if not selected:
            return ActivationReport(task_id, "deferred", (), (), tuple(x.resource_id for x in candidates),
                                    0, 0, "candidate dependency closures exceed resource or byte budgets")
        loaded, missing, cache_hits = [], [], 0
        before = self.task_bytes
        for resource_id in closure:
            descriptor = self.catalogue[resource_id]
            hit = resource_id in self.hot or resource_id in self.warm
            try:
                self.load(resource_id, expected_version=descriptor.version, scope=requirements.scope)
                loaded.append(resource_id)
                cache_hits += int(hit)
            except (GaifiaError, OSError) as exc:
                missing.append(resource_id)
                self._event(resource_id, "load_failed", reason=str(exc))
                break
        bytes_loaded = sum(self.catalogue[x].byte_size for x in loaded)
        status = "complete" if not missing and loaded else "incomplete"
        if requirements.required_ids and not set(requirements.required_ids).issubset(loaded):
            status = "incomplete"
        reason = ("selected resources loaded into bounded task workspace" if status == "complete"
                  else "one or more selected resources could not be loaded; task must not assume completeness")
        return ActivationReport(task_id, status, tuple(selected), tuple(loaded),
                                tuple(missing), bytes_loaded, cache_hits, reason)

    @_synchronized
    def record_use(self, resource_id: str, *, outcome: str, reason: str = ""):
        if self.task_id is None:
            raise GaifiaError("resource use must belong to an active DACS task")
        if resource_id not in self.task_loaded_ids:
            raise GaifiaError("cannot record use of a resource that was not loaded for this task")
        self._event(resource_id, "used", outcome=outcome, reason=reason)

    @_synchronized
    def stream_lines(self, resource_id: str, *, max_bytes: int,
                     max_records: int, max_line_bytes: int = 1_000_000,
                     scope: str | None = None):
        """Verify a cold JSONL payload, then yield bounded lines without caching it."""
        descriptor = self.catalogue.get(resource_id)
        if descriptor is None:
            raise GaifiaError("resource is not in metadata catalogue")
        if descriptor.status != "active":
            raise GaifiaError("resource is not active")
        if not descriptor.resource_type.casefold().endswith("jsonl"):
            raise GaifiaError("stream_lines requires a JSONL resource")
        if min(max_bytes, max_records, max_line_bytes) <= 0:
            raise GaifiaError("stream limits must be positive")
        if descriptor.byte_size > max_bytes:
            raise GaifiaError("resource exceeds the declared streaming byte budget")
        for dependency in descriptor.dependencies:
            self.load(dependency, scope=scope)
        if scope is not None and descriptor.scope not in {"global", scope}:
            raise GaifiaError("resource scope mismatch")
        path = self._safe_path(descriptor)
        digest = hashlib.sha256()
        total = 0
        with path.open("rb") as source:
            while True:
                chunk = source.read(64 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise GaifiaError("stream byte budget exhausted")
                digest.update(chunk)
        if total != descriptor.byte_size or digest.hexdigest() != descriptor.sha256:
            raise GaifiaError("cold JSONL integrity check failed")

        def generate():
            count = 0
            used = 0
            with path.open("rb") as source:
                while True:
                    # readline(size) caps allocation before checking line length.
                    line = source.readline(max_line_bytes + 1)
                    if not line:
                        break
                    if len(line) > max_line_bytes:
                        raise GaifiaError("JSONL line budget exhausted")
                    count += 1
                    used += len(line)
                    if used > max_bytes or count > max_records:
                        raise GaifiaError("JSONL stream budget exhausted")
                    yield line
        return generate()

    @_synchronized
    def stats(self):
        return {
            "version": self.VERSION, "catalogue_entries": len(self.catalogue),
            "warm_entries": len(self.warm), "warm_bytes": self.warm_bytes,
            "warm_limit_bytes": self.warm_limit_bytes, "hot_entries": len(self.hot),
            "hot_bytes": self.hot_bytes, "hot_limit_bytes": self.hot_limit_bytes,
            "active_task": self.task_id, "task_loaded_resources": len(self.task_loaded_ids),
            "task_bytes": self.task_bytes, "cold_payloads_preserved": True,
            "metadata_only_catalogue": True,
        }


__all__ = [
    "ActivationReport", "ActivationRequirements", "DemandActivatedSubsystems",
    "ResourceDescriptor",
]
