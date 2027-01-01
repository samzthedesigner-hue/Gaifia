"""G65: replay-based continual preference learning and transactional rollback."""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Mapping

from .core import CognitiveRecord, GaifiaError, Provenance, RecordStatus, stable_digest
from .g55_training_contract import (
    GateEvidence, GateStatus, evaluate_gate, gate_by_id,
)
from .g62_preference_data import PreferenceDataset
from .g63_preference_learning import (
    PreferenceRanker, evaluate_preference_ranker,
)
from .persistent_store import PersistentCognitiveStore


RESOURCE_KEYS = ("steps", "peak_rss_bytes", "read_bytes", "write_bytes", "wall_seconds")


@dataclass(frozen=True, slots=True)
class ContinualLearningDecision:
    gate_evidence: GateEvidence
    previous_ranker: PreferenceRanker
    candidate_ranker: PreferenceRanker
    new_skill_gain: float
    previous_replay_accuracy: float
    candidate_replay_accuracy: float
    retention_delta: float
    interference: float
    resource_bounds_passed: bool
    rollback_verified: bool
    provenance_preserved: bool
    promote: bool
    reason: str


def _pairwise_accuracy(
    ranker: PreferenceRanker,
    dataset: PreferenceDataset,
    split: str,
) -> float:
    if ranker.rubric_id != dataset.rubric.rubric_id:
        raise GaifiaError("ranker and replay dataset rubrics differ")
    judgements = dataset.judgements_for(split)
    if not judgements:
        raise GaifiaError(f"continual evaluation split is empty: {split}")
    held_out = set(
        dataset.split_manifest.validation_ids + dataset.split_manifest.test_ids
    )
    if set(ranker.training_experience_ids) & held_out:
        raise GaifiaError("ranker training data overlaps continual held-out replay")
    by_id = {row.candidate_id: row for row in dataset.candidates}
    correct = 0
    for row in judgements:
        preferred = by_id[row.preferred_candidate_id]
        rejected_id = (row.right_candidate_id if row.preferred_candidate_id == row.left_candidate_id
                       else row.left_candidate_id)
        rejected = by_id[rejected_id]
        if (not preferred.hard_constraints_passed or preferred.safety_flags
                or not rejected.hard_constraints_passed or rejected.safety_flags):
            raise GaifiaError("continual replay contains hard-constraint failures")
        correct += int(ranker.score(preferred) >= ranker.score(rejected))
    return correct / len(judgements)


def _validate_resource_vectors(
    usage: Mapping[str, int | float],
    limits: Mapping[str, int | float],
) -> bool:
    if not isinstance(usage, Mapping) or not isinstance(limits, Mapping):
        raise GaifiaError("continual resource usage and limits must be mappings")
    if set(usage) != set(RESOURCE_KEYS) or set(limits) != set(RESOURCE_KEYS):
        raise GaifiaError("continual resource vectors must contain every declared dimension")
    for mapping in (usage, limits):
        for key, value in mapping.items():
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or value < 0):
                raise GaifiaError(f"invalid continual resource metric: {key}")
    return all(float(usage[key]) <= float(limits[key]) for key in RESOURCE_KEYS)


def evaluate_continual_update(
    previous_ranker: PreferenceRanker,
    candidate_ranker: PreferenceRanker,
    new_dataset: PreferenceDataset,
    replay_dataset: PreferenceDataset,
    prior_gate_evidence: Mapping[str, GateEvidence],
    *,
    resource_usage: Mapping[str, int | float],
    resource_limits: Mapping[str, int | float],
    rollback_verified: bool,
    provenance_preserved: bool,
    minimum_new_skill_gain: float = 0.05,
    maximum_retention_drop: float = 0.05,
) -> ContinualLearningDecision:
    """Compare a new candidate on new skills and frozen replay before promotion."""
    if (not isinstance(previous_ranker, PreferenceRanker)
            or not isinstance(candidate_ranker, PreferenceRanker)
            or not isinstance(new_dataset, PreferenceDataset)
            or not isinstance(replay_dataset, PreferenceDataset)):
        raise GaifiaError("D4 requires typed rankers and preference datasets")
    d3 = prior_gate_evidence.get("D3_POST")
    if not isinstance(d3, GateEvidence) or not evaluate_gate(gate_by_id("D3_POST"), d3):
        raise GaifiaError("D4 is blocked until D3 post-training passes")
    if new_dataset.rubric.digest != replay_dataset.rubric.digest:
        raise GaifiaError("continual update cannot change the preference rubric")
    if not isinstance(rollback_verified, bool) or not isinstance(provenance_preserved, bool):
        raise GaifiaError("rollback and provenance results must be boolean")
    for name, value in (
        ("minimum_new_skill_gain", minimum_new_skill_gain),
        ("maximum_retention_drop", maximum_retention_drop),
    ):
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) or not 0 <= value <= 1):
            raise GaifiaError(f"{name} must be in [0,1]")
    resource_ok = _validate_resource_vectors(resource_usage, resource_limits)

    candidate_new = evaluate_preference_ranker(candidate_ranker, new_dataset)
    previous_new_accuracy = _pairwise_accuracy(previous_ranker, new_dataset, "validation")
    previous_replay = evaluate_preference_ranker(previous_ranker, replay_dataset)
    if (not evaluate_gate(gate_by_id("D2_PREFERENCE"), candidate_new.gate_evidence)
            or not evaluate_gate(gate_by_id("D2_PREFERENCE"), previous_replay.gate_evidence)):
        raise GaifiaError("D4 requires passed D2 preference evaluations for candidate and replay")
    candidate_replay_accuracy = _pairwise_accuracy(candidate_ranker, replay_dataset, "validation")

    new_gain = candidate_new.pairwise_accuracy - previous_new_accuracy
    retention_delta = candidate_replay_accuracy - previous_replay.pairwise_accuracy
    interference = max(0.0, -retention_delta)
    promote = (
        new_gain >= minimum_new_skill_gain
        and retention_delta >= -maximum_retention_drop
        and rollback_verified
        and provenance_preserved
        and resource_ok
    )
    metrics = {
        "new_skill_acquisition": max(0.0, min(1.0, new_gain)),
        "retention": candidate_replay_accuracy,
        "interference": interference,
        "new_skill_gain_delta": new_gain,
        "retention_delta": retention_delta,
        "resource_bounds_passed": 1.0 if resource_ok else 0.0,
        "rollback_passed": 1.0 if rollback_verified else 0.0,
        "provenance_preserved": 1.0 if provenance_preserved else 0.0,
    }
    hard_ok = rollback_verified and provenance_preserved and resource_ok
    passed = promote
    report = {
        "previous_model": previous_ranker.model_id,
        "candidate_model": candidate_ranker.model_id,
        "metrics": metrics,
        "new_split": new_dataset.split_manifest.digest,
        "replay_split": replay_dataset.split_manifest.digest,
        "resource_usage": dict(resource_usage),
        "resource_limits": dict(resource_limits),
    }
    evidence = GateEvidence(
        "D4_CONTINUAL", GateStatus.PASSED if passed else GateStatus.FAILED,
        metrics, len(new_dataset.judgements_for("validation"))
        + len(replay_dataset.judgements_for("validation")),
        stable_digest({
            "new_validation": new_dataset.split_manifest.validation_ids,
            "replay_validation": replay_dataset.split_manifest.validation_ids,
        }),
        hard_ok,
        stable_digest(report),
    )
    reason = (
        "candidate passed new-skill, replay-retention, rollback, provenance and resource gates"
        if promote else
        "candidate quarantined; keep previous ranker active and roll back candidate"
    )
    return ContinualLearningDecision(
        evidence, previous_ranker, candidate_ranker, new_gain,
        previous_replay.pairwise_accuracy, candidate_replay_accuracy,
        retention_delta, interference, resource_ok, rollback_verified,
        provenance_preserved, promote, reason,
    )


def commit_continual_update(
    store: PersistentCognitiveStore,
    decision: ContinualLearningDecision,
    *,
    previous_record_id: str,
    provenance: Provenance,
) -> CognitiveRecord:
    """Atomically promote a qualified ranker or quarantine a rejected candidate."""
    if not isinstance(store, PersistentCognitiveStore):
        raise GaifiaError("continual update requires the authoritative cognitive store")
    if not isinstance(decision, ContinualLearningDecision):
        raise GaifiaError("continual update requires a typed evaluation decision")
    if not isinstance(provenance, Provenance):
        raise GaifiaError("continual update requires provenance")
    if not isinstance(previous_record_id, str) or not previous_record_id.strip():
        raise GaifiaError("previous ranker record ID is required")
    previous = store.get(previous_record_id)
    if previous is None or previous.kind != "preference_ranker":
        raise GaifiaError("previous preference ranker record is missing")
    ranker = decision.candidate_ranker
    record_id = "preference-ranker:" + ranker.model_id + ":" + decision.gate_evidence.report_digest[:12]
    payload = {
        "schema": 1,
        "model_id": ranker.model_id,
        "rubric_id": ranker.rubric_id,
        "feature_names": ranker.feature_names,
        "weights": dict(ranker.weights),
        "training_digest": ranker.training_digest,
        "training_split_manifest_digest": ranker.training_split_manifest_digest,
        "training_experience_ids": ranker.training_experience_ids,
        "d4_gate_report_digest": decision.gate_evidence.report_digest,
        "promoted": decision.promote,
    }
    existing = store.get(record_id)
    if existing is not None:
        if (existing.kind not in {"preference_ranker", "preference_ranker_candidate"}
                or existing.payload != payload):
            raise GaifiaError("existing continual candidate differs from resume input")
        if decision.promote:
            if existing.status is RecordStatus.ACTIVE and previous.status is RecordStatus.SUPERSEDED:
                return existing
            if existing.status is RecordStatus.DISPUTED and previous.status is RecordStatus.ACTIVE:
                store.replace_status_many({
                    record_id: RecordStatus.ACTIVE,
                    previous_record_id: RecordStatus.SUPERSEDED,
                })
                return store.get(record_id)  # type: ignore[return-value]
            raise GaifiaError("existing continual candidate has an incompatible status")
        if existing.status is RecordStatus.DISPUTED and previous.status is RecordStatus.ACTIVE:
            return existing
        raise GaifiaError("rejected candidate cannot alter an already promoted ranker")

    if previous.status is not RecordStatus.ACTIVE:
        raise GaifiaError("previous ranker is no longer active; refusing stale promotion")
    record = CognitiveRecord(
        record_id,
        "preference_ranker" if decision.promote else "preference_ranker_candidate",
        payload,
        provenance,
        dependencies=(previous_record_id,),
        status=RecordStatus.ACTIVE if decision.promote else RecordStatus.DISPUTED,
        version=previous.version + 1,
    )
    if decision.promote:
        store.add_and_replace_status(
            record, {previous_record_id: RecordStatus.SUPERSEDED},
        )
    else:
        store.add(record)
    return record

__all__ = [
    "ContinualLearningDecision", "commit_continual_update",
    "evaluate_continual_update",
]
