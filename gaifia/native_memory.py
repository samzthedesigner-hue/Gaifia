"""G87: native, local-first cognitive memory and lifelong revision.

The authoritative memory is Gaifia's own durable cognitive state. This module
uses the embedded persistent cognitive store directly; it does not require a
remote database, vector service, retrieval API, or RAG pipeline.
"""
from __future__ import annotations

import re
from typing import Iterable
from uuid import uuid4

from .core import CognitiveRecord, GaifiaError, Provenance, RecordStatus
from .memory_views import SharedCognitiveMemory
from .persistent_store import PersistentCognitiveStore


_TOKEN = re.compile(r"[a-z0-9][a-z0-9_'-]*", re.IGNORECASE)


def _tokens(value: str) -> frozenset[str]:
    return frozenset(token.casefold() for token in _TOKEN.findall(value) if len(token) > 1)


class NativeCognitiveMemory:
    """Gaifia-owned persistent memory with direct local recall and revision.

    The backing file is part of Gaifia's own cognitive state, not an external
    database dependency. Recall is a bounded local index scan over active
    native-memory records. Optional external stores can supplement this service,
    but are never consulted by these core operations.
    """

    VERSION = "1"

    def __init__(self, store: PersistentCognitiveStore, *, max_scan: int = 100_000):
        if not isinstance(store, PersistentCognitiveStore):
            raise GaifiaError("native memory requires Gaifia's persistent cognitive store")
        if isinstance(max_scan, bool) or not isinstance(max_scan, int) or max_scan < 1:
            raise GaifiaError("max_scan must be a positive integer")
        self.store = store
        self.shared = SharedCognitiveMemory(store, max_scan=max_scan)
        self.max_scan = max_scan

    @staticmethod
    def _validate_text(text: str) -> str:
        if not isinstance(text, str) or not text.strip():
            raise GaifiaError("memory text must be non-empty")
        if len(text.encode("utf-8")) > 64 * 1024:
            raise GaifiaError("memory text exceeds the 64 KiB record limit")
        return text.strip()

    @staticmethod
    def _validate_tags(tags: Iterable[str]) -> tuple[str, ...]:
        values = tuple(tags)
        if len(values) > 64 or any(
            not isinstance(tag, str) or not tag.strip() or len(tag) > 64
            for tag in values
        ):
            raise GaifiaError("memory tags must be up to 64 non-empty strings of at most 64 characters")
        return tuple(sorted({tag.strip().casefold() for tag in values}))

    def learn(
        self, text: str, *, source_id: str, source_kind: str,
        record_id: str | None = None, tags: Iterable[str] = (),
        dependencies: Iterable[str] = (),
    ) -> CognitiveRecord:
        """Store knowledge immediately in Gaifia's own persistent memory."""
        text = self._validate_text(text)
        tags = self._validate_tags(tags)
        if not isinstance(source_id, str) or not source_id.strip():
            raise GaifiaError("memory provenance source_id is required")
        if not isinstance(source_kind, str) or not source_kind.strip():
            raise GaifiaError("memory provenance source_kind is required")
        record_id = record_id or f"memory:{uuid4().hex}"
        if not isinstance(record_id, str) or not record_id.strip():
            raise GaifiaError("record_id must be non-empty")
        deps = tuple(sorted(set(dependencies)))
        if any(not isinstance(dep, str) or not dep for dep in deps):
            raise GaifiaError("memory dependencies must be non-empty record IDs")
        record = CognitiveRecord(
            record_id=record_id,
            kind="native_memory",
            payload={
                "text": text,
                "tokens": sorted(_tokens(text + " " + " ".join(tags))),
                "tags": list(tags),
                "memory_version": 1,
            },
            provenance=Provenance(source_id.strip(), source_kind.strip()),
            dependencies=deps,
        )
        self.store.add(record)
        return record

    def recall(self, query: str, *, limit: int = 10) -> tuple[CognitiveRecord, ...]:
        """Recall directly from local core memory; no external retrieval required."""
        query = self._validate_text(query)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise GaifiaError("recall limit must be in 1..100")
        rows = self.store.records(status=RecordStatus.ACTIVE)
        if len(rows) > self.max_scan:
            raise GaifiaError("native memory recall exceeds its configured scan budget")
        query_tokens = _tokens(query)
        if not query_tokens:
            return ()
        ranked = []
        for row in rows:
            if row.kind != "native_memory":
                continue
            text = row.payload.get("text")
            tokens = row.payload.get("tokens")
            if not isinstance(text, str) or not isinstance(tokens, list):
                continue
            overlap = len(query_tokens.intersection(
                token for token in tokens if isinstance(token, str)
            ))
            if overlap:
                exact_phrase = int(query.casefold() in text.casefold())
                ranked.append((exact_phrase, overlap, row.record_id, row))
        ranked.sort(key=lambda item: (-item[0], -item[1], item[2]))
        return tuple(item[3] for item in ranked[:limit])

    def unlearn(self, record_id: str):
        """Retract a memory and invalidate dependent knowledge without erasing history."""
        record = self.store.get(record_id)
        if record is None or record.kind != "native_memory":
            raise GaifiaError("unknown native memory record")
        return self.shared.retract(record_id)

    def relearn(
        self, record_id: str, corrected_text: str, *,
        source_id: str, source_kind: str, tags: Iterable[str] = (),
    ):
        """Replace contradicted memory with a new validated, versioned record."""
        prior = self.store.get(record_id)
        if prior is None or prior.kind != "native_memory":
            raise GaifiaError("unknown native memory record")
        corrected_text = self._validate_text(corrected_text)
        tags = self._validate_tags(tags)
        if not isinstance(source_id, str) or not source_id.strip():
            raise GaifiaError("relearning provenance source_id is required")
        if not isinstance(source_kind, str) or not source_kind.strip():
            raise GaifiaError("relearning provenance source_kind is required")
        replacement = CognitiveRecord(
            record_id=f"{record_id}:v{prior.version + 1}:{uuid4().hex[:8]}",
            kind="native_memory",
            payload={
                "text": corrected_text,
                "tokens": sorted(_tokens(corrected_text + " " + " ".join(tags))),
                "tags": list(tags),
                "memory_version": prior.version + 1,
            },
            provenance=Provenance(source_id.strip(), source_kind.strip()),
            dependencies=prior.dependencies,
            version=prior.version + 1,
        )
        return self.shared.revise(record_id, replacement)

    def status(self) -> dict:
        """Small diagnostic proving the core memory is locally available."""
        rows = self.store.records()
        native = [row for row in rows if row.kind == "native_memory"]
        return {
            "backend": "gaifia_embedded_persistent_cognitive_store",
            "external_database_required": False,
            "rag_required": False,
            "native_memory_records": len(native),
            "active_memories": sum(row.status is RecordStatus.ACTIVE for row in native),
            "retracted_memories": sum(row.status is RecordStatus.RETRACTED for row in native),
            "disputed_memories": sum(row.status is RecordStatus.DISPUTED for row in native),
        }


__all__ = ["NativeCognitiveMemory"]
