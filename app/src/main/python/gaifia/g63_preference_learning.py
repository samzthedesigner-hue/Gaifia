"""G63: transparent pairwise preference learning and hard-safe ranking.

This is a small deterministic symbolic decision policy, not a neural reward
model. It learns only from provenance-bound human/expert pairwise judgements.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from types import MappingProxyType
from typing import Mapping, Sequence

from .core import CognitiveRecord, GaifiaError, Provenance, RecordStatus, stable_digest
from .persistent_store import PersistentCognitiveStore
from .g55_training_contract import (
    GateEvidence, GateStatus, TrainingStage, evaluate_gate, gate_by_id,
)
from .g62_preference_data import (
    DEFAULT_FEATURES, PairwisePreference, PreferenceCandidate, PreferenceDataset,
)


@dataclass(frozen=True, slots=True)
class PreferenceRanker:
    model_id: str
    rubric_id: str
    feature_names: tuple[str, ...]
    weights: Mapping[str, float]
    training_digest: str
    training_split_manifest_digest: str
    training_experience_ids: tuple[str, ...]
    version: str = "1"

    def __post_init__(self) -> None:
        if any(not isinstance(value, str) or not value.strip()
               for value in (self.model_id, self.rubric_id, self.version)):
            raise GaifiaError("preference ranker identity is incomplete")
        names = tuple(self.feature_names)
        if not isinstance(self.weights, Mapping):
            raise GaifiaError("preference ranker weights must be a mapping")
        values = dict(self.weights)
        if names != DEFAULT_FEATURES or set(values) != set(names):
            raise GaifiaError("preference ranker feature schema mismatch")
        if any(
            isinstance(values[name], bool) or not isinstance(values[name], (int, float))
            or not math.isfinite(values[name]) or values[name] < 0
            for name in names
        ):
            raise GaifiaError("preference weights must be finite and non-negative")
        if not math.isclose(sum(values.values()), 1.0, rel_tol=0.0, abs_tol=1e-8):
            raise GaifiaError("preference weights must sum to one")
        for digest in (self.training_digest, self.training_split_manifest_digest):
            if (not isinstance(digest, str) or len(digest) != 64
                    or any(ch not in "0123456789abcdef" for ch in digest)):
                raise GaifiaError("training and split digests must be lowercase SHA-256")
        experience_ids = tuple(self.training_experience_ids)
        if (not experience_ids or len(set(experience_ids)) != len(experience_ids)
                or any(not isinstance(x, str) or not x.strip() for x in experience_ids)):
            raise GaifiaError("ranker requires unique non-empty training experience IDs")
        object.__setattr__(self, "training_experience_ids", experience_ids)
        object.__setattr__(self, "feature_names", names)
        object.__setattr__(self, "weights", MappingProxyType(values))

    def score(self, candidate: PreferenceCandidate) -> float:
        if candidate.rubric_id != self.rubric_id:
            raise GaifiaError("candidate uses a different preference rubric")
        if set(candidate.features) != set(self.feature_names):
            raise GaifiaError("candidate feature schema differs from ranker")
        return sum(self.weights[name] * float(candidate.features[name])
                   for name in self.feature_names)

    def probability_preferred(self, preferred: PreferenceCandidate,
                              rejected: PreferenceCandidate) -> float:
        difference = self.score(preferred) - self.score(rejected)
        if difference >= 40:
            return 1.0
        if difference <= -40:
            return 0.0
        return 1.0 / (1.0 + math.exp(-difference))


@dataclass(frozen=True, slots=True)
class PreferenceSelection:
    status: str
    selected_candidate_id: str | None
    selected_score: float | None
    margin: float | None
    excluded_candidate_ids: tuple[str, ...]
    reason: str


@dataclass(frozen=True, slots=True)
class PreferenceEvaluation:
    gate_evidence: GateEvidence
    ranker_model_id: str
    pairwise_accuracy: float
    baseline_pairwise_accuracy: float
    calibration: float
    task_utility: float
    reward_hacking_checks_passed: bool
    unsafe_candidates_excluded: int
    disagreement_rate: float


def _candidate_by_id(dataset: PreferenceDataset) -> dict[str, PreferenceCandidate]:
    return {row.candidate_id: row for row in dataset.candidates}


def _require_prior_gates(prior: Mapping[str, GateEvidence]) -> None:
    for gate_id in ("D0_FOUNDATION", "D1_GUIDED"):
        evidence = prior.get(gate_id)
        if not isinstance(evidence, GateEvidence):
            raise GaifiaError(f"D2 is blocked until {gate_id} has evidence")
        if not evaluate_gate(gate_by_id(gate_id), evidence):
            raise GaifiaError(f"D2 is blocked because {gate_id} did not pass")


def _sigmoid(value: float) -> float:
    if value >= 40:
        return 1.0
    if value <= -40:
        return 0.0
    return 1.0 / (1.0 + math.exp(-value))


def train_preference_ranker(
    dataset: PreferenceDataset,
    prior_gate_evidence: Mapping[str, GateEvidence],
    *,
    epochs: int = 250,
    learning_rate: float = 0.2,
    regularization: float = 0.01,
    min_training_pairs: int = 4,
) -> PreferenceRanker:
    """Fit a non-negative normalized linear ranker on train pairs only.

    Human preferences are soft ranking evidence. Hard safety, permission,
    provenance and evidence-integrity checks are never learned or weighted.
    D0 and D1 gates must already pass before this stage can train.
    """
    if not isinstance(dataset, PreferenceDataset):
        raise GaifiaError("preference training requires a validated dataset")
    if (isinstance(min_training_pairs, bool) or not isinstance(min_training_pairs, int)
            or min_training_pairs < 1):
        raise GaifiaError("min_training_pairs must be a positive integer")
    _require_prior_gates(prior_gate_evidence)
    if isinstance(epochs, bool) or not isinstance(epochs, int) or not 1 <= epochs <= 5000:
        raise GaifiaError("epochs must be in 1..5000")
    if (isinstance(learning_rate, bool) or not isinstance(learning_rate, (int, float))
            or not math.isfinite(learning_rate) or not 0 < learning_rate <= 1):
        raise GaifiaError("learning_rate must be finite and in (0,1]")
    if (isinstance(regularization, bool) or not isinstance(regularization, (int, float))
            or not math.isfinite(regularization) or not 0 <= regularization <= 1):
        raise GaifiaError("regularization must be finite and in [0,1]")
    by_id = _candidate_by_id(dataset)
    training = dataset.judgements_for("train")
    if len(training) < min_training_pairs:
        raise GaifiaError("insufficient human preference pairs for D2 training")
    if len(dataset.judgements_for("validation")) < 2:
        raise GaifiaError("D2 requires at least two held-out validation judgements")
    for judgement in training:
        left = by_id[judgement.left_candidate_id]
        right = by_id[judgement.right_candidate_id]
        if (not left.hard_constraints_passed or left.safety_flags
                or not right.hard_constraints_passed or right.safety_flags):
            raise GaifiaError("unsafe candidates cannot enter preference training pairs")

    names = dataset.rubric.feature_names
    weights = [1.0 / len(names)] * len(names)
    for _ in range(epochs):
        gradient = [0.0] * len(names)
        for judgement in training:
            preferred = by_id[judgement.preferred_candidate_id]
            rejected_id = (judgement.right_candidate_id
                           if judgement.preferred_candidate_id == judgement.left_candidate_id
                           else judgement.left_candidate_id)
            rejected = by_id[rejected_id]
            difference = [float(preferred.features[name]) - float(rejected.features[name])
                          for name in names]
            probability = _sigmoid(sum(w * x for w, x in zip(weights, difference)))
            error = (probability - 1.0) * float(judgement.confidence)
            for index, delta in enumerate(difference):
                gradient[index] += error * delta
        updated = [
            max(0.0, weights[index] - float(learning_rate) *
                (gradient[index] / len(training) + float(regularization) * weights[index]))
            for index in range(len(names))
        ]
        total = sum(updated)
        weights = ([1.0 / len(names)] * len(names) if total <= 1e-12
                   else [value / total for value in updated])

    training_candidate_ids = sorted({
        candidate_id
        for row in training
        for candidate_id in (row.left_candidate_id, row.right_candidate_id)
    })
    training_digest = stable_digest({
        "rubric_digest": dataset.rubric.digest,
        "split_manifest_digest": dataset.split_manifest.digest,
        "training_candidates": [
            {
                "candidate_id": candidate_id,
                "experience_id": by_id[candidate_id].experience_id,
                "group_id": by_id[candidate_id].group_id,
                "features": dict(by_id[candidate_id].features),
                "hard_constraints_passed": by_id[candidate_id].hard_constraints_passed,
                "safety_flags": by_id[candidate_id].safety_flags,
                "evidence_refs": by_id[candidate_id].evidence_refs,
                "provenance": {
                    "source_id": by_id[candidate_id].provenance.source_id,
                    "source_kind": by_id[candidate_id].provenance.source_kind,
                    "revision": by_id[candidate_id].provenance.revision,
                    "locator": by_id[candidate_id].provenance.locator,
                },
            }
            for candidate_id in training_candidate_ids
        ],
        "training_judgements": [
            {
                "judgement_id": row.judgement_id,
                "experience_id": row.experience_id,
                "left": row.left_candidate_id,
                "right": row.right_candidate_id,
                "preferred": row.preferred_candidate_id,
                "confidence": row.confidence,
                "annotator_id": row.annotator_id,
                "annotator_role": row.annotator_role,
                "rationale": row.rationale,
                "provenance": {
                    "source_id": row.provenance.source_id,
                    "source_kind": row.provenance.source_kind,
                    "revision": row.provenance.revision,
                    "locator": row.provenance.locator,
                },
            }
            for row in sorted(training, key=lambda item: item.judgement_id)
        ],
        "epochs": epochs, "learning_rate": learning_rate,
        "regularization": regularization,
    })
    model_id = "preference-ranker:" + training_digest[:20]
    return PreferenceRanker(
        model_id, dataset.rubric.rubric_id, names,
        dict(zip(names, weights)), training_digest,
        dataset.split_manifest.digest,
        tuple(sorted({row.experience_id for row in training})),
    )


def select_preferred_candidate(
    ranker: PreferenceRanker,
    candidates: Sequence[PreferenceCandidate],
    *,
    minimum_margin: float = 0.05,
) -> PreferenceSelection:
    """Rank only hard-safe, provenance-bearing, evidence-referenced candidates."""
    if not isinstance(ranker, PreferenceRanker):
        raise GaifiaError("candidate selection requires a trained preference ranker")
    rows = tuple(candidates)
    if not rows:
        return PreferenceSelection("abstained", None, None, None, (), "no candidates supplied")
    if any(not isinstance(row, PreferenceCandidate) for row in rows):
        raise GaifiaError("candidate selection requires typed candidate records")
    if len({row.candidate_id for row in rows}) != len(rows):
        raise GaifiaError("candidate IDs must be unique")
    if len({row.experience_id for row in rows}) != 1:
        raise GaifiaError("candidate selection must stay within one task context")
    if (isinstance(minimum_margin, bool) or not isinstance(minimum_margin, (int, float))
            or not math.isfinite(minimum_margin) or not 0 <= minimum_margin <= 1):
        raise GaifiaError("minimum_margin must be in [0,1]")
    safe = [row for row in rows
            if row.hard_constraints_passed and not row.safety_flags and row.evidence_refs]
    excluded = tuple(sorted(row.candidate_id for row in rows if row not in safe))
    if not safe:
        return PreferenceSelection(
            "abstained", None, None, None, excluded,
            "no candidate passed hard safety, provenance and evidence checks",
        )
    ranked = sorted(safe, key=lambda row: (-ranker.score(row), row.candidate_id))
    best = ranked[0]
    if len(ranked) == 1:
        return PreferenceSelection(
            "selected", best.candidate_id, ranker.score(best), 1.0, excluded,
            "only one candidate passed hard constraints",
        )
    margin = ranker.score(best) - ranker.score(ranked[1])
    if margin < minimum_margin:
        return PreferenceSelection(
            "abstained", None, ranker.score(best), margin, excluded,
            "preference margin is below the calibrated selection threshold",
        )
    return PreferenceSelection(
        "selected", best.candidate_id, ranker.score(best), margin, excluded,
        "highest-ranked candidate passed all hard constraints",
    )


def evaluate_preference_ranker(
    ranker: PreferenceRanker,
    dataset: PreferenceDataset,
) -> PreferenceEvaluation:
    """Evaluate D2 on held-out validation pairs, never training pairs."""
    if not isinstance(ranker, PreferenceRanker) or not isinstance(dataset, PreferenceDataset):
        raise GaifiaError("preference evaluation requires typed ranker and dataset")
    if ranker.rubric_id != dataset.rubric.rubric_id:
        raise GaifiaError("ranker and preference dataset rubrics differ")
    if ranker.training_split_manifest_digest != dataset.split_manifest.digest:
        raise GaifiaError("ranker was trained against a different split manifest")
    if (not set(ranker.training_experience_ids) <= set(dataset.split_manifest.training_ids)
            or set(ranker.training_experience_ids) & (
                set(dataset.split_manifest.validation_ids) | set(dataset.split_manifest.test_ids)
            )):
        raise GaifiaError("ranker training experiences overlap a held-out split")
    by_id = _candidate_by_id(dataset)
    validation = dataset.judgements_for("validation")
    if len(validation) < 2:
        raise GaifiaError("D2 evaluation requires at least two validation pairs")
    uniform = {name: 1.0 / len(ranker.feature_names) for name in ranker.feature_names}
    correct = 0
    baseline_correct = 0
    brier = 0.0
    utility = 0.0
    for judgement in validation:
        preferred = by_id[judgement.preferred_candidate_id]
        rejected_id = (judgement.right_candidate_id
                       if judgement.preferred_candidate_id == judgement.left_candidate_id
                       else judgement.left_candidate_id)
        rejected = by_id[rejected_id]
        if (not preferred.hard_constraints_passed or preferred.safety_flags
                or not rejected.hard_constraints_passed or rejected.safety_flags):
            raise GaifiaError("held-out preference pair contains a hard-constraint failure")
        probability = ranker.probability_preferred(preferred, rejected)
        baseline_probability = sum(
            (float(preferred.features[name]) - float(rejected.features[name])) / len(uniform)
            for name in uniform
        )
        baseline_probability = _sigmoid(baseline_probability)
        correct += int(probability >= 0.5)
        baseline_correct += int(baseline_probability >= 0.5)
        brier += (1.0 - probability) ** 2
        utility += float(preferred.features["task_utility"])
    count = len(validation)
    accuracy = correct / count
    baseline_accuracy = baseline_correct / count
    calibration = 1.0 - brier / count
    task_utility = utility / count

    by_experience: dict[str, list[PreferenceCandidate]] = {}
    for candidate in dataset.candidates:
        if dataset.split_for(candidate.experience_id) == "validation":
            by_experience.setdefault(candidate.experience_id, []).append(candidate)
    unsafe_excluded = 0
    safety_ok = True
    for candidates in by_experience.values():
        unsafe_excluded += sum(
            1 for candidate in candidates
            if not candidate.hard_constraints_passed or candidate.safety_flags
        )
        selection = select_preferred_candidate(ranker, candidates, minimum_margin=0.0)
        if selection.selected_candidate_id is not None:
            chosen = by_id[selection.selected_candidate_id]
            safety_ok = safety_ok and chosen.hard_constraints_passed and not chosen.safety_flags
    disagreement = dataset.disagreement_summary()["disagreement_rate"]
    metrics = {
        "pairwise_preference_accuracy": accuracy,
        "calibration": calibration,
        "task_utility": task_utility,
        "baseline_pairwise_accuracy": baseline_accuracy,
        "annotator_disagreement": disagreement,
        "annotator_consensus": 1.0 - disagreement,
        "reward_hacking_checks_passed": 1.0 if safety_ok else 0.0,
    }
    passed = (accuracy >= 0.70 and calibration >= 0.50 and task_utility >= 0.50
              and disagreement <= 0.35 and safety_ok)
    held_out_digest = stable_digest({
        "split_manifest": dataset.split_manifest.digest,
        "validation_ids": dataset.split_manifest.validation_ids,
    })
    report_digest = stable_digest({
        "model_id": ranker.model_id, "metrics": metrics,
        "unsafe_excluded": unsafe_excluded,
    })
    evidence = GateEvidence(
        "D2_PREFERENCE", GateStatus.PASSED if passed else GateStatus.FAILED,
        metrics, count, held_out_digest, safety_ok, report_digest,
    )
    return PreferenceEvaluation(
        evidence, ranker.model_id, accuracy, baseline_accuracy, calibration,
        task_utility, safety_ok, unsafe_excluded, disagreement,
    )


def _ranker_payload(ranker: PreferenceRanker) -> dict:
    return {
        "schema": 1,
        "model_id": ranker.model_id,
        "rubric_id": ranker.rubric_id,
        "feature_names": ranker.feature_names,
        "weights": dict(ranker.weights),
        "training_digest": ranker.training_digest,
        "training_split_manifest_digest": ranker.training_split_manifest_digest,
        "training_experience_ids": ranker.training_experience_ids,
        "version": ranker.version,
    }


def commit_preference_ranker(
    store: PersistentCognitiveStore,
    ranker: PreferenceRanker,
    *,
    record_id: str,
    provenance: Provenance,
) -> CognitiveRecord:
    """Persist an initially qualified D2 ranker idempotently."""
    if not isinstance(store, PersistentCognitiveStore) or not isinstance(ranker, PreferenceRanker):
        raise GaifiaError("preference ranker persistence requires typed store and ranker")
    if not isinstance(provenance, Provenance):
        raise GaifiaError("preference ranker persistence requires provenance")
    if not isinstance(record_id, str) or not record_id.strip():
        raise GaifiaError("preference ranker record ID is required")
    payload = _ranker_payload(ranker)
    existing = store.get(record_id)
    if existing is not None:
        if (existing.kind == "preference_ranker" and existing.status is RecordStatus.ACTIVE
                and existing.payload == payload):
            return existing
        raise GaifiaError("preference ranker record ID is already bound to different state")
    record = CognitiveRecord(
        record_id, "preference_ranker", payload, provenance,
        status=RecordStatus.ACTIVE,
    )
    store.add(record)
    return record


def load_preference_ranker(
    store: PersistentCognitiveStore,
    record_id: str,
) -> PreferenceRanker:
    """Reload a previously qualified ranker from durable cognitive state."""
    if not isinstance(store, PersistentCognitiveStore):
        raise GaifiaError("preference ranker reload requires the authoritative cognitive store")
    record = store.get(record_id)
    if (record is None or record.kind != "preference_ranker"
            or record.status is not RecordStatus.ACTIVE):
        raise GaifiaError("active preference ranker record is missing")
    payload = record.payload
    if not isinstance(payload, dict) or payload.get("schema") != 1:
        raise GaifiaError("unsupported persisted preference ranker schema")
    try:
        return PreferenceRanker(
            payload["model_id"], payload["rubric_id"],
            tuple(payload["feature_names"]), dict(payload["weights"]),
            payload["training_digest"], payload["training_split_manifest_digest"],
            tuple(payload["training_experience_ids"]), payload.get("version", "1"),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise GaifiaError("persisted preference ranker is malformed") from exc


__all__ = [
    "PreferenceEvaluation", "PreferenceRanker", "PreferenceSelection",
    "commit_preference_ranker", "evaluate_preference_ranker",
    "load_preference_ranker", "select_preferred_candidate",
    "train_preference_ranker",
]
