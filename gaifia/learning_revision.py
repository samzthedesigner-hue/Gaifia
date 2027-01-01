"""Qualified unlearning/relearning promotion with cross-domain safeguards."""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Mapping

from .core import CognitiveRecord, GaifiaError, RecordStatus, stable_digest
from .memory_views import SharedCognitiveMemory
from .persistent_store import PersistentCognitiveStore


@dataclass(frozen=True, slots=True)
class LearningRevisionResult:
    previous_record_id: str
    replacement_record_id: str
    invalidated_record_ids: tuple[str, ...]
    report_digest: str
    status: str = "promoted"


def seal_transfer_report(report: Mapping[str, Any]) -> dict[str, Any]:
    """Add an integrity digest to a deterministic transfer report; this is not an authenticity signature."""
    if not isinstance(report, Mapping):
        raise GaifiaError("transfer report must be a mapping")
    body = {key: value for key, value in report.items() if key != "report_digest"}
    return {**body, "report_digest": stable_digest(body)}


class LearningRevisionManager:
    """Promote a relearned procedure only after its sealed transfer contract passes validation."""

    def __init__(
        self,
        store: PersistentCognitiveStore,
        memory: SharedCognitiveMemory | None = None,
        *,
        min_heldout_examples: int = 4,
        min_transfer_score: float = 0.70,
    ):
        if min_heldout_examples < 1:
            raise GaifiaError("min_heldout_examples must be positive")
        if not 0.0 <= min_transfer_score <= 1.0:
            raise GaifiaError("min_transfer_score must be within [0, 1]")
        self.store = store
        self.memory = memory or SharedCognitiveMemory(store)
        if self.memory.store is not store:
            raise GaifiaError("revision manager and memory views must share one store")
        self.min_heldout_examples = min_heldout_examples
        self.min_transfer_score = min_transfer_score

    def promote(
        self,
        previous_record_id: str,
        replacement: CognitiveRecord,
        report: Mapping[str, Any],
    ) -> LearningRevisionResult:
        previous = self.store.get(previous_record_id)
        if previous is None or previous.status is not RecordStatus.ACTIVE:
            raise GaifiaError("previous procedure must exist and be active")
        if previous.kind != "procedure" or replacement.kind != "procedure":
            raise GaifiaError("learning revisions can replace procedure records only")
        if self.store.get(replacement.record_id) is not None:
            raise GaifiaError("replacement procedure record already exists")
        if not isinstance(replacement.payload, dict):
            raise GaifiaError("replacement procedure payload must be an object")

        required = {
            "status", "candidate_record_id", "source_procedure_id",
            "source_domain", "target_domain", "heldout_examples",
            "transfer_score", "anti_forgetting_status", "leakage_free",
            "evidence_record_ids", "report_digest",
        }
        if not isinstance(report, Mapping) or not required.issubset(report):
            raise GaifiaError("transfer report is missing required qualification fields")
        body = {key: value for key, value in report.items() if key != "report_digest"}
        digest = stable_digest(body)
        if report.get("report_digest") != digest:
            raise GaifiaError("transfer report integrity check failed")
        if report.get("status") != "passed":
            raise GaifiaError("held-out transfer evaluation did not pass")
        if report.get("candidate_record_id") != replacement.record_id:
            raise GaifiaError("transfer report does not identify the replacement procedure")
        if report.get("source_procedure_id") != previous.payload.get("procedure_id"):
            raise GaifiaError("transfer report source procedure does not match current memory")
        source_domain = report.get("source_domain")
        target_domain = report.get("target_domain")
        if (not isinstance(source_domain, str) or not source_domain.strip()
                or not isinstance(target_domain, str) or not target_domain.strip()
                or source_domain == target_domain):
            raise GaifiaError("cross-domain transfer requires distinct source and target domains")
        if previous.payload.get("domain") != source_domain:
            raise GaifiaError("source domain does not match the previous procedure")
        if replacement.payload.get("domain") != target_domain:
            raise GaifiaError("target domain does not match the replacement procedure")
        heldout = report.get("heldout_examples")
        if isinstance(heldout, bool) or not isinstance(heldout, int) or heldout < self.min_heldout_examples:
            raise GaifiaError("insufficient independent held-out transfer examples")
        score = report.get("transfer_score")
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
            raise GaifiaError("transfer score must be finite")
        if score < self.min_transfer_score:
            raise GaifiaError("cross-domain transfer score is below threshold")
        if report.get("anti_forgetting_status") != "passed":
            raise GaifiaError("anti-forgetting regression did not pass")
        if report.get("leakage_free") is not True:
            raise GaifiaError("held-out transfer evidence is not leakage-free")
        if replacement.payload.get("validated") is not True:
            raise GaifiaError("replacement procedure is not marked independently validated")
        old_revision = previous.payload.get("revision", 0)
        new_revision = replacement.payload.get("revision")
        if (isinstance(old_revision, bool) or not isinstance(old_revision, int)
                or isinstance(new_revision, bool) or not isinstance(new_revision, int)
                or new_revision <= old_revision):
            raise GaifiaError("replacement procedure revision must increase monotonically")
        if not replacement.dependencies:
            raise GaifiaError("replacement procedure must depend on explicit evidence records")
        evidence_ids = report.get("evidence_record_ids")
        if not isinstance(evidence_ids, (list, tuple)) or set(evidence_ids) != set(replacement.dependencies):
            raise GaifiaError("transfer report evidence does not match replacement dependencies")
        for evidence_id in replacement.dependencies:
            evidence = self.store.get(evidence_id)
            if evidence is None or evidence.status is not RecordStatus.ACTIVE:
                raise GaifiaError("replacement evidence must be active and provenance-bound")

        invalidated = self.memory.dependent_records(previous_record_id, recursive=True)
        invalidated = tuple(
            record_id for record_id in invalidated
            if (self.store.get(record_id) is not None
                and self.store.get(record_id).status is RecordStatus.ACTIVE)
        )
        self.store.apply_revision(
            retract_ids=(previous_record_id,),
            dispute_ids=invalidated,
            new_records=(replacement,),
        )
        return LearningRevisionResult(
            previous_record_id, replacement.record_id, invalidated, digest,
        )


__all__ = [
    "LearningRevisionManager", "LearningRevisionResult", "seal_transfer_report",
]
