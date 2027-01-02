"""G15: atomic, integrity-checked persistence for cognitive records.

This is a small persistence boundary, not a complete memory/consolidation system.
Writes are staged in a fresh store and become visible only after an atomic file
replacement succeeds. Snapshots are content-digested and can be restored.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
from threading import RLock
from functools import wraps
from contextlib import contextmanager
from typing import Any

try:
    import fcntl as _fcntl
except ImportError:  # Windows
    _fcntl = None
try:
    import msvcrt as _msvcrt
except ImportError:  # POSIX
    _msvcrt = None

from .core import (
    CognitiveRecord, CognitiveStore, GaifiaError, Provenance, RecordStatus,
    stable_digest,
)


_SCHEMA_VERSION = 1


def _synchronized(method):
    @wraps(method)
    def guarded(self, *args, **kwargs):
        with self._lock:
            with self._file_lock():
                self._refresh_from_disk()
                return method(self, *args, **kwargs)
    return guarded


def _record_data(record: CognitiveRecord) -> dict[str, Any]:
    return {
        "record_id": record.record_id,
        "kind": record.kind,
        "payload": record.payload,
        "provenance": {
            "source_id": record.provenance.source_id,
            "source_kind": record.provenance.source_kind,
            "revision": record.provenance.revision,
            "locator": record.provenance.locator,
            "acquired_at": record.provenance.acquired_at,
        },
        "dependencies": list(record.dependencies),
        "status": record.status.value,
        "version": record.version,
    }


def _decode_snapshot(raw: str) -> CognitiveStore:
    try:
        envelope = json.loads(raw)
        if not isinstance(envelope, dict) or envelope.get("schema_version") != _SCHEMA_VERSION:
            raise GaifiaError("unsupported or invalid cognitive snapshot schema")
        records = envelope.get("records")
        digest = envelope.get("digest")
        if not isinstance(records, list) or not isinstance(digest, str):
            raise GaifiaError("snapshot is missing records or digest")
        if stable_digest(records) != digest:
            raise GaifiaError("snapshot integrity check failed")

        pending = []
        for item in records:
            if not isinstance(item, dict) or not isinstance(item.get("payload"), dict):
                raise GaifiaError("invalid cognitive record in snapshot")
            source = item["provenance"]
            record = CognitiveRecord(
                record_id=item["record_id"],
                kind=item["kind"],
                payload=item["payload"],
                provenance=Provenance(
                    source_id=source["source_id"],
                    source_kind=source["source_kind"],
                    revision=source.get("revision"),
                    locator=source.get("locator"),
                    acquired_at=source.get("acquired_at"),
                ),
                dependencies=tuple(item.get("dependencies", ())),
                status=RecordStatus(item.get("status", RecordStatus.ACTIVE.value)),
                version=item.get("version", 1),
            )
            pending.append(record)

        store = CognitiveStore()
        remaining = list(pending)
        while remaining:
            progressed = False
            for record in tuple(remaining):
                if all(store.get(dep) is not None for dep in record.dependencies):
                    store.add(record)
                    remaining.remove(record)
                    progressed = True
            if not progressed:
                raise GaifiaError("snapshot contains missing or cyclic dependencies")
        return store
    except GaifiaError:
        raise
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise GaifiaError(f"invalid cognitive snapshot: {exc}") from exc


class PersistentCognitiveStore:
    """Transactional file-backed wrapper around the G0 cognitive store."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self._lock = RLock()
        self.path = Path(path)
        with self._file_lock():
            self._cleanup_orphaned_temporary_files()
            if self.path.exists():
                self._store = _decode_snapshot(self.path.read_text(encoding="utf-8"))
            else:
                self._store = CognitiveStore()

    def _cleanup_orphaned_temporary_files(self) -> None:
        """Remove only this store's abandoned atomic-write files after a crash.

        The OS-backed store lock is held by the caller, so no live writer for
        this store can own one of these temporary files while cleanup runs.
        The canonical snapshot is never touched by this recovery path.
        """
        prefix = f".{self.path.name}."
        try:
            candidates = tuple(self.path.parent.iterdir())
        except OSError:
            return
        for candidate in candidates:
            if (candidate.name.startswith(prefix) and candidate.name.endswith(".tmp")
                    and candidate.is_file()):
                try:
                    candidate.unlink()
                except FileNotFoundError:
                    pass

    @contextmanager
    def _file_lock(self):
        """Serialize readers/writers across processes using an OS advisory lock."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock_path = self.path.with_name(self.path.name + ".lock")
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        locked = False
        try:
            if _fcntl is not None:
                _fcntl.flock(fd, _fcntl.LOCK_EX)
                locked = True
            elif _msvcrt is not None:
                if os.fstat(fd).st_size == 0:
                    os.write(fd, b"\\0")
                os.lseek(fd, 0, os.SEEK_SET)
                _msvcrt.locking(fd, _msvcrt.LK_LOCK, 1)
                locked = True
            else:
                raise GaifiaError("OS-backed cognitive-memory locking is unavailable")
            yield
        finally:
            if locked:
                if _fcntl is not None:
                    _fcntl.flock(fd, _fcntl.LOCK_UN)
                elif _msvcrt is not None:
                    os.lseek(fd, 0, os.SEEK_SET)
                    _msvcrt.locking(fd, _msvcrt.LK_UNLCK, 1)
            os.close(fd)

    def _refresh_from_disk(self) -> None:
        """Refresh the in-memory index while holding the inter-process lock."""
        if self.path.exists():
            self._store = _decode_snapshot(self.path.read_text(encoding="utf-8"))

    @_synchronized
    def get(self, record_id: str) -> CognitiveRecord | None:
        return self._store.get(record_id)

    @_synchronized
    def records(self, *, status: RecordStatus | None = None) -> tuple[CognitiveRecord, ...]:
        return self._store.records(status=status)

    @_synchronized
    def snapshot(self) -> str:
        records = [_record_data(record) for record in self._store.records()]
        return json.dumps(
            {
                "schema_version": _SCHEMA_VERSION,
                "records": records,
                "digest": stable_digest(records),
            },
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        )

    @_synchronized
    def apply_revision(
        self,
        *,
        retract_ids: tuple[str, ...],
        dispute_ids: tuple[str, ...],
        new_records: tuple[CognitiveRecord, ...],
    ) -> dict[str, CognitiveRecord]:
        """Atomically retract obsolete knowledge, dispute dependents and add revisions."""
        retract_ids = tuple(sorted(set(retract_ids)))
        dispute_ids = tuple(sorted(set(dispute_ids) - set(retract_ids)))
        new_records = tuple(new_records)
        if not retract_ids or not new_records:
            raise GaifiaError("a revision requires old records and at least one replacement")
        if len({record.record_id for record in new_records}) != len(new_records):
            raise GaifiaError("replacement record IDs must be unique")
        for record_id in retract_ids + dispute_ids:
            if self._store.get(record_id) is None:
                raise GaifiaError("unknown record in revision: " + record_id)
        if any(self._store.get(record.record_id) is not None for record in new_records):
            raise GaifiaError("replacement record already exists")
        staged = self._clone(self._store)
        for record_id in retract_ids:
            staged.replace_status(record_id, RecordStatus.RETRACTED)
        for record_id in dispute_ids:
            current = staged.get(record_id)
            if current is not None and current.status is RecordStatus.ACTIVE:
                staged.replace_status(record_id, RecordStatus.DISPUTED)
        added = {}
        for record in new_records:
            added[record.record_id] = staged.add(record)
        self._commit(staged)
        return added

    @_synchronized
    def restore_snapshot(self, snapshot: str, *, allow_replace: bool = False) -> int:
        """Atomically restore a fully validated snapshot into this store."""
        if not isinstance(snapshot, str) or not snapshot:
            raise GaifiaError("snapshot must be non-empty JSON text")
        staged = _decode_snapshot(snapshot)
        if self._store.records() and not allow_replace:
            raise GaifiaError("refusing to replace a non-empty cognitive store")
        count = len(staged.records())
        self._commit(staged)
        return count

    @staticmethod
    def _clone(store: CognitiveStore) -> CognitiveStore:
        return _decode_snapshot(_snapshot_for_store(store))

    def _commit(self, staged: CognitiveStore) -> None:
        raw = _snapshot_for_store(staged)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(
            prefix=f".{self.path.name}.", suffix=".tmp", dir=self.path.parent
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            try:
                directory_fd = os.open(self.path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
            except OSError:
                # Some platforms do not support fsync on directory handles.
                pass
        except Exception:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
            raise
        self._store = staged

    @_synchronized
    def compare_and_swap_snapshot(
        self, snapshot: str, *, expected_current_digest: str,
    ) -> int:
        """Atomically replace the store only if its current snapshot is unchanged.

        This is the promotion boundary for isolated training candidates: the
        caller pins the parent-state digest, and a concurrent memory update
        makes the promotion fail without overwriting the newer state.
        """
        if not isinstance(snapshot, str) or not snapshot:
            raise GaifiaError("candidate snapshot must be non-empty JSON text")
        if (not isinstance(expected_current_digest, str)
                or len(expected_current_digest) != 64
                or any(ch not in "0123456789abcdef" for ch in expected_current_digest)):
            raise GaifiaError("expected current snapshot digest must be lowercase SHA-256")
        current_snapshot = _snapshot_for_store(self._store)
        if stable_digest(current_snapshot) != expected_current_digest:
            raise GaifiaError("stale cognitive-memory revision; candidate parent state changed")
        staged = _decode_snapshot(snapshot)
        count = len(staged.records())
        self._commit(staged)
        return count

    @_synchronized
    def add(self, record: CognitiveRecord) -> None:
        staged = self._clone(self._store)
        staged.add(record)
        self._commit(staged)

    def replace_status(self, record_id: str, status: RecordStatus) -> CognitiveRecord:
        return self.replace_status_many({record_id: status})[record_id]

    @_synchronized
    def replace_status_many(
        self, changes: dict[str, RecordStatus], *,
        expected_versions: dict[str, int] | None = None,
        expected_store_digest: str | None = None,
    ) -> dict[str, CognitiveRecord]:
        """Atomically apply a set of status transitions to the shared store."""
        if expected_store_digest is not None:
            if (not isinstance(expected_store_digest, str) or len(expected_store_digest) != 64
                    or any(ch not in "0123456789abcdef" for ch in expected_store_digest)):
                raise GaifiaError("expected store digest must be lowercase SHA-256")
            if stable_digest(_snapshot_for_store(self._store)) != expected_store_digest:
                raise GaifiaError("stale cognitive-memory snapshot; dependency graph changed")
        if not isinstance(changes, dict) or not changes:
            raise GaifiaError("status changes must be a non-empty mapping")
        if any(not isinstance(key, str) or not key for key in changes):
            raise GaifiaError("status change record IDs must be non-empty strings")
        if any(not isinstance(value, RecordStatus) for value in changes.values()):
            raise GaifiaError("status changes must use RecordStatus values")
        missing = sorted(key for key in changes if self._store.get(key) is None)
        if missing:
            raise GaifiaError("unknown records in status change: " + ", ".join(missing))
        if expected_versions is not None:
            if set(expected_versions) != set(changes):
                raise GaifiaError("expected versions must cover every status-change record")
            stale = sorted(
                key for key, version in expected_versions.items()
                if isinstance(version, bool) or not isinstance(version, int)
                or self._store.get(key).version != version
            )
            if stale:
                raise GaifiaError("stale cognitive-memory revision; records changed: " + ", ".join(stale))
        staged = self._clone(self._store)
        updated = {key: staged.replace_status(key, value)
                   for key, value in sorted(changes.items())}
        self._commit(staged)
        return updated

    @_synchronized
    def add_and_replace_status(
        self, record: CognitiveRecord, changes: dict[str, RecordStatus], *,
        expected_versions: dict[str, int] | None = None,
        expected_store_digest: str | None = None,
    ) -> dict[str, CognitiveRecord]:
        """Atomically add a revision and transition prior records in one snapshot."""
        if expected_store_digest is not None:
            if (not isinstance(expected_store_digest, str) or len(expected_store_digest) != 64
                    or any(ch not in "0123456789abcdef" for ch in expected_store_digest)):
                raise GaifiaError("expected store digest must be lowercase SHA-256")
            if stable_digest(_snapshot_for_store(self._store)) != expected_store_digest:
                raise GaifiaError("stale cognitive-memory snapshot; dependency graph changed")
        if not isinstance(record, CognitiveRecord):
            raise GaifiaError("revision must be a CognitiveRecord")
        if self._store.get(record.record_id) is not None:
            raise GaifiaError(f"record already exists: {record.record_id}")
        if not isinstance(changes, dict) or not changes:
            raise GaifiaError("status changes must be a non-empty mapping")
        if record.record_id in changes:
            raise GaifiaError("new revision cannot also be a status-change target")
        if any(not isinstance(key, str) or not key for key in changes):
            raise GaifiaError("status change record IDs must be non-empty strings")
        if any(not isinstance(value, RecordStatus) for value in changes.values()):
            raise GaifiaError("status changes must use RecordStatus values")
        missing = sorted(key for key in changes if self._store.get(key) is None)
        if missing:
            raise GaifiaError("unknown records in status change: " + ", ".join(missing))
        if expected_versions is not None:
            if set(expected_versions) != set(changes):
                raise GaifiaError("expected versions must cover every status-change record")
            stale = sorted(
                key for key, version in expected_versions.items()
                if isinstance(version, bool) or not isinstance(version, int)
                or self._store.get(key).version != version
            )
            if stale:
                raise GaifiaError("stale cognitive-memory revision; records changed: " + ", ".join(stale))
        staged = self._clone(self._store)
        staged.add(record)
        updated = {key: staged.replace_status(key, value)
                   for key, value in sorted(changes.items())}
        self._commit(staged)
        return updated

    @_synchronized
    def restore(self, snapshot: str) -> None:
        """Validate a prior snapshot fully before atomically replacing current state."""
        staged = _decode_snapshot(snapshot)
        self._commit(staged)


def _snapshot_for_store(store: CognitiveStore) -> str:
    records = [_record_data(record) for record in store.records()]
    return json.dumps(
        {
            "schema_version": _SCHEMA_VERSION,
            "records": records,
            "digest": stable_digest(records),
        },
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )


__all__ = ["PersistentCognitiveStore"]
