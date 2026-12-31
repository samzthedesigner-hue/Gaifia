"""G15: bounded, integrity-checked snapshot plus append-only cognitive journal.

The journal makes record commits incremental and fsynced; periodic snapshots are
atomic, content-digested and recoverable after interrupted writes. This is a
bounded persistence substrate, not a claim of complete memory mastery.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
from typing import Any

from .core import (
    CognitiveRecord, CognitiveStore, GaifiaError, Provenance, RecordStatus,
    stable_digest,
)


_SCHEMA_VERSION = 1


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


def _record_from_data(item: dict[str, Any]) -> CognitiveRecord:
    if not isinstance(item,dict) or not isinstance(item.get("payload"),dict):
        raise GaifiaError("invalid cognitive record data")
    source=item["provenance"]
    return CognitiveRecord(
        record_id=item["record_id"],kind=item["kind"],payload=item["payload"],
        provenance=Provenance(source_id=source["source_id"],source_kind=source["source_kind"],
            revision=source.get("revision"),locator=source.get("locator"),
            acquired_at=source.get("acquired_at")),
        dependencies=tuple(item.get("dependencies",())),
        status=RecordStatus(item.get("status",RecordStatus.ACTIVE.value)),
        version=item.get("version",1),
    )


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
        if "journal_digest" in envelope and envelope["journal_digest"] != stable_digest({
                "records":records,"journal_sequence":int(envelope.get("journal_sequence",0))}):
            raise GaifiaError("snapshot journal sequence integrity check failed")

        pending = []
        for item in records:
            if not isinstance(item, dict) or not isinstance(item.get("payload"), dict):
                raise GaifiaError("invalid cognitive record in snapshot")
            pending.append(_record_from_data(item))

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


def _snapshot_for_store(store: CognitiveStore, sequence: int) -> str:
    """Create the canonical integrity envelope used by snapshot and recovery.

    The journal sequence is bound into a second digest so a valid record set
    cannot be paired with a stale or altered journal checkpoint.
    """
    if isinstance(sequence,bool) or not isinstance(sequence,int) or sequence<0:
        raise GaifiaError("snapshot journal sequence must be a non-negative integer")
    records=[_record_data(record) for record in store.records()]
    envelope={
        "schema_version":_SCHEMA_VERSION,
        "journal_sequence":sequence,
        "records":records,
        "digest":stable_digest(records),
        "journal_digest":stable_digest({
            "records":records,"journal_sequence":sequence,
        }),
    }
    return json.dumps(envelope,ensure_ascii=False,sort_keys=True,
                      separators=(",",":"),allow_nan=False)


class PersistentCognitiveStore:
    """Bounded snapshot + append-only journal store.

    Reads reconstruct the validated cognitive state once. Mutations append one
    fsynced event instead of cloning and rewriting the entire store. Periodic
    atomic compaction bounds journal size while preserving crash recovery.
    """

    MAX_RECORDS = 100_000
    MAX_RECORD_BYTES = 256_000
    MAX_STATE_BYTES = 64 * 1024 * 1024
    MAX_SNAPSHOT_BYTES = 128 * 1024 * 1024
    MAX_JOURNAL_BYTES = 32 * 1024 * 1024
    COMPACT_JOURNAL_BYTES = 8 * 1024 * 1024
    COMPACT_EVERY = 500

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        self.journal_path = self.path.with_suffix(self.path.suffix + ".journal")
        self._sequence = 0
        if self.path.exists():
            if self.path.stat().st_size > self.MAX_SNAPSHOT_BYTES:
                raise GaifiaError("cognitive snapshot exceeds the configured storage budget")
            raw = self.path.read_text(encoding="utf-8")
            envelope = json.loads(raw)
            self._sequence = int(envelope.get("journal_sequence", 0))
            self._store = _decode_snapshot(raw)
        else:
            self._store = CognitiveStore()
        self._replay_journal()
        existing_records=self._store.records()
        self._record_count=len(existing_records)
        self._record_bytes=sum(len(json.dumps(_record_data(r),ensure_ascii=False,
            separators=(",",":")).encode("utf-8")) for r in existing_records)
        if self._record_count>self.MAX_RECORDS or self._record_bytes>self.MAX_STATE_BYTES:
            raise GaifiaError("persisted cognitive state exceeds the configured phone memory budget")

    def get(self, record_id: str) -> CognitiveRecord | None:
        return self._store.get(record_id)

    def records(self, *, status: RecordStatus | None = None) -> tuple[CognitiveRecord, ...]:
        return self._store.records(status=status)

    def snapshot(self) -> str:
        raw = _snapshot_for_store(self._store, self._sequence)
        if len(raw.encode("utf-8")) > self.MAX_SNAPSHOT_BYTES:
            raise GaifiaError("cognitive snapshot exceeds the configured storage budget")
        return raw

    def _decode_record(self, item: dict[str, Any]) -> CognitiveRecord:
        return _record_from_data(item)

    def _replay_journal(self) -> None:
        if not self.journal_path.exists():
            return
        size = self.journal_path.stat().st_size
        if size > self.MAX_JOURNAL_BYTES:
            raise GaifiaError("cognitive journal exceeds the configured recovery budget")
        valid_end = 0
        with self.journal_path.open("rb") as stream:
            while True:
                start = stream.tell()
                line = stream.readline()
                if not line:
                    break
                if not line.endswith(b"\n"):
                    # A power loss may leave only the final event partially written.
                    valid_end = start
                    break
                try:
                    event = json.loads(line.decode("utf-8"))
                    digest = event.pop("digest")
                    if stable_digest(event) != digest:
                        raise GaifiaError("cognitive journal event integrity check failed")
                    sequence = int(event["sequence"])
                    if sequence <= self._sequence:
                        valid_end = stream.tell()
                        continue
                    if sequence != self._sequence + 1:
                        raise GaifiaError("cognitive journal sequence gap")
                    operation = event["operation"]
                    if operation == "add":
                        self._store.add(self._decode_record(event["record"]))
                    elif operation == "replace_status":
                        self._store.replace_status(event["record_id"],RecordStatus(event["status"]))
                    else:
                        raise GaifiaError("unknown cognitive journal operation")
                    self._sequence = sequence
                    valid_end = stream.tell()
                except GaifiaError:
                    raise
                except Exception as exc:
                    raise GaifiaError(f"invalid cognitive journal event: {exc}") from exc
        if valid_end < size:
            with self.journal_path.open("r+b") as stream:
                stream.truncate(valid_end)
                stream.flush()
                os.fsync(stream.fileno())

    def _append_event(self, event: dict[str, Any], apply) -> None:
        sequence = self._sequence + 1
        event = {"sequence":sequence,**event}
        event["digest"] = stable_digest({k:v for k,v in event.items() if k!="digest"})
        raw = (json.dumps(event,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8")
        self.journal_path.parent.mkdir(parents=True,exist_ok=True)
        previous_size = self.journal_path.stat().st_size if self.journal_path.exists() else 0
        if previous_size + len(raw) > self.MAX_JOURNAL_BYTES:
            self._compact()
            previous_size = self.journal_path.stat().st_size if self.journal_path.exists() else 0
        with self.journal_path.open("ab") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            apply()
        except Exception:
            with self.journal_path.open("r+b") as stream:
                stream.truncate(previous_size)
                stream.flush()
                os.fsync(stream.fileno())
            raise
        self._sequence = sequence
        if (self._sequence == 1 or self._sequence % self.COMPACT_EVERY == 0
                or self.journal_path.stat().st_size >= self.COMPACT_JOURNAL_BYTES):
            try:
                self._compact()
            except OSError:
                # The fsynced journal remains authoritative if compaction storage is temporarily unavailable.
                pass

    def _write_snapshot(self, store: CognitiveStore, sequence: int) -> None:
        raw = _snapshot_for_store(store,sequence)
        encoded = raw.encode("utf-8")
        if len(encoded) > self.MAX_SNAPSHOT_BYTES:
            raise GaifiaError("cognitive snapshot exceeds the configured storage budget")
        self.path.parent.mkdir(parents=True,exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=f".{self.path.name}.",suffix=".tmp",dir=self.path.parent)
        try:
            with os.fdopen(fd,"wb") as stream:
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary,self.path)
        except Exception:
            try: os.unlink(temporary)
            except FileNotFoundError: pass
            raise

    def _compact(self) -> None:
        self._write_snapshot(self._store,self._sequence)
        self.journal_path.parent.mkdir(parents=True,exist_ok=True)
        with self.journal_path.open("wb") as stream:
            stream.flush()
            os.fsync(stream.fileno())

    def add(self, record: CognitiveRecord) -> None:
        if self._record_count >= self.MAX_RECORDS:
            raise GaifiaError("cognitive record capacity reached; consolidate or archive before adding more")
        record_data = _record_data(record)
        record_size=len(json.dumps(record_data,ensure_ascii=False,separators=(",",":")).encode("utf-8"))
        if record_size > self.MAX_RECORD_BYTES:
            raise GaifiaError("cognitive record exceeds the configured per-record memory budget")
        if self._record_bytes+record_size > self.MAX_STATE_BYTES:
            raise GaifiaError("cognitive state storage budget reached; consolidate or archive before adding more")
        self._append_event({"operation":"add","record":record_data},
                           lambda:self._store.add(record))
        self._record_count+=1
        self._record_bytes+=record_size

    def replace_status(self, record_id: str, status: RecordStatus) -> CognitiveRecord:
        status = RecordStatus(status)
        updated = None
        def apply():
            nonlocal updated
            updated = self._store.replace_status(record_id,status)
        self._append_event({"operation":"replace_status","record_id":record_id,
                            "status":status.value},apply)
        return updated

    def restore(self, snapshot: str) -> None:
        """Validate and atomically replace state, then reset the append-only journal."""
        staged = _decode_snapshot(snapshot)
        try:
            envelope = json.loads(snapshot)
            sequence = max(self._sequence + 1,int(envelope.get("journal_sequence",0)))
        except Exception:
            sequence = self._sequence + 1
        self._write_snapshot(staged,sequence)
        self.journal_path.parent.mkdir(parents=True,exist_ok=True)
        with self.journal_path.open("wb") as stream:
            stream.flush()
            os.fsync(stream.fileno())
        self._store = staged
        restored_records=staged.records()
        self._record_count=len(restored_records)
        self._record_bytes=sum(len(json.dumps(_record_data(r),ensure_ascii=False,
            separators=(",",":")).encode("utf-8")) for r in restored_records)
        self._sequence = sequence


__all__ = ["PersistentCognitiveStore"]
