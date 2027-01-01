"""G70: provenance-bound learning from explicit user corrections.

Corrections are stored as candidate lexical/constructional knowledge. A rule
becomes suggestible only after independent repeated evidence; conflicting
corrections are surfaced, never silently averaged or promoted.
"""
from __future__ import annotations

from dataclasses import dataclass
from collections import defaultdict

from .core import CognitiveRecord, GaifiaError, Provenance, RecordStatus, stable_digest
from .persistent_store import PersistentCognitiveStore


@dataclass(frozen=True, slots=True)
class CorrectionCandidate:
    source_text: str
    corrected_text: str
    context_key: str
    supporting_record_ids: tuple[str, ...]
    independent_sources: tuple[str, ...]
    confidence: float
    digest: str


@dataclass(frozen=True, slots=True)
class CorrectionLearningReport:
    accepted_record_id: str
    duplicate: bool
    active_support_count: int
    conflicting_corrections: tuple[str, ...]


class UserCorrectionMemory:
    """Learns only explicit, attributable corrections; no generated teacher data."""

    KIND = "language_correction"
    MIN_INDEPENDENT_SOURCES = 3
    MAX_TEXT = 512

    def __init__(self, store: PersistentCognitiveStore):
        self.store = store

    @staticmethod
    def _clean(value: str, label: str) -> str:
        if not isinstance(value, str):
            raise GaifiaError(f"{label} must be text")
        value = value.strip()
        if not value or len(value) > UserCorrectionMemory.MAX_TEXT:
            raise GaifiaError(f"{label} must contain 1..512 characters")
        return value

    def learn(
        self, *, record_id: str, source_text: str, corrected_text: str,
        context_key: str, provenance: Provenance,
    ) -> CorrectionLearningReport:
        source = self._clean(source_text, "source text")
        corrected = self._clean(corrected_text, "corrected text")
        context = self._clean(context_key, "context key")
        if source.casefold() == corrected.casefold():
            raise GaifiaError("a correction must change the source construction")
        if not isinstance(provenance, Provenance):
            raise GaifiaError("correction requires explicit provenance")
        if provenance.source_kind not in {"user_correction", "expert_correction"}:
            raise GaifiaError("only explicit user or expert corrections can enter this learner")
        if any(row.record_id == record_id for row in self.store.records()):
            raise GaifiaError("correction record ID already exists")

        payload = {
            "source_text": source,
            "corrected_text": corrected,
            "context_key": context,
            "correction_digest": stable_digest({
                "source": source.casefold(), "corrected": corrected.casefold(),
                "context": context.casefold(),
            }),
        }
        self.store.add(CognitiveRecord(
            record_id=record_id, kind=self.KIND, payload=payload,
            provenance=provenance,
        ))
        conflicts = self.conflicts(source, context)
        active_support_count = sum(
            1 for row in self.store.records(status=RecordStatus.ACTIVE)
            if row.kind == self.KIND
            and row.payload.get("source_text", "").casefold() == source.casefold()
            and row.payload.get("corrected_text", "").casefold() == corrected.casefold()
            and row.payload.get("context_key", "").casefold() == context.casefold()
        )
        return CorrectionLearningReport(
            record_id, False, active_support_count, tuple(sorted(conflicts)),
        )

    def conflicts(self, source_text: str, context_key: str) -> tuple[str, ...]:
        source = self._clean(source_text, "source text").casefold()
        context = self._clean(context_key, "context key").casefold()
        outputs = set()
        for row in self.store.records(status=RecordStatus.ACTIVE):
            if row.kind != self.KIND:
                continue
            p = row.payload
            if p.get("source_text", "").casefold() == source and p.get("context_key", "").casefold() == context:
                outputs.add(p.get("corrected_text", ""))
        return tuple(sorted(outputs)) if len(outputs) > 1 else ()

    def suggest(self, source_text: str, context_key: str) -> CorrectionCandidate | None:
        source = self._clean(source_text, "source text").casefold()
        context = self._clean(context_key, "context key").casefold()
        groups = defaultdict(list)
        for row in self.store.records(status=RecordStatus.ACTIVE):
            if row.kind != self.KIND:
                continue
            p = row.payload
            if p.get("source_text", "").casefold() == source and p.get("context_key", "").casefold() == context:
                groups[p.get("corrected_text", "").casefold()].append(row)
        if len(groups) != 1:
            return None
        corrected_key, rows = next(iter(groups.items()))
        independent = tuple(sorted({row.provenance.source_id for row in rows}))
        if len(independent) < self.MIN_INDEPENDENT_SOURCES:
            return None
        ids = tuple(sorted(row.record_id for row in rows))
        digest = stable_digest({"source": source, "corrected": corrected_key,
                                "context": context, "records": ids})
        return CorrectionCandidate(
            rows[0].payload["source_text"], rows[0].payload["corrected_text"],
            rows[0].payload["context_key"], ids, independent,
            min(1.0, len(independent) / self.MIN_INDEPENDENT_SOURCES), digest,
        )


__all__ = ["CorrectionCandidate", "CorrectionLearningReport", "UserCorrectionMemory"]
