"""G59: sealed, provenance-aware foundational evaluation.

Evaluation reads the test partition only after G58 acquisition. It never
updates cognitive state, and it rejects any test evidence that is not bound
to the sealed G56 test IDs and independent entity set.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable

from .core import BudgetExceeded, GaifiaError, RecordStatus, ResourceBudget, stable_digest
from .g55_training_contract import GateEvidence, GateStatus, gate_by_id
from .g58_foundational_acquisition import FoundationalEvidence
from .g56_data_governance import SplitManifest
from .persistent_store import PersistentCognitiveStore
from .procedure_lifecycle import (
    ProcedureRegistry, RelationalRuleAdapter, execute_procedure,
)


@dataclass(frozen=True, slots=True)
class EvaluationThresholds:
    min_examples: int = 1
    min_independent_groups: int = 1
    min_accuracy: float = 0.95
    min_precision: float = 0.95
    min_recall: float = 0.95
    min_specificity: float = 0.95
    max_false_positive_rate: float = 0.05
    min_calibration_score: float = 0.85
    max_expected_calibration_error: float = 0.25

    def __post_init__(self) -> None:
        if (isinstance(self.min_examples, bool) or not isinstance(self.min_examples, int)
                or self.min_examples < 1):
            raise GaifiaError("min_examples must be a positive integer")
        if (isinstance(self.min_independent_groups, bool)
                or not isinstance(self.min_independent_groups, int)
                or self.min_independent_groups < 1):
            raise GaifiaError("min_independent_groups must be a positive integer")
        for name in ("min_accuracy", "min_precision", "min_recall",
                     "min_specificity", "max_false_positive_rate",
                     "min_calibration_score", "max_expected_calibration_error"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
                raise GaifiaError(f"{name} must be finite and within [0, 1]")


@dataclass(frozen=True, slots=True)
class FoundationalEvaluationResult:
    procedure_id: str
    dataset_id: str
    split_manifest_digest: str
    examples_evaluated: int
    independent_groups: int
    true_positive: int
    false_positive: int
    true_negative: int
    false_negative: int
    accuracy: float
    precision: float
    recall: float
    specificity: float
    false_positive_rate: float
    always_negative_baseline_accuracy: float
    calibration_score: float
    brier_score: float
    expected_calibration_error: float
    positive_prediction_confidence: float
    negative_prediction_confidence: float
    passed: bool
    reasons: tuple[str, ...]
    calibration_status: str
    report_digest: str


def _ratio(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


def evaluate_foundational_procedure(
    store: PersistentCognitiveStore,
    split_manifest: SplitManifest,
    procedure_id: str,
    target_predicate: str,
    test_evidence: Iterable[FoundationalEvidence],
    *,
    thresholds: EvaluationThresholds | None = None,
    budget: ResourceBudget | None = None,
) -> FoundationalEvaluationResult:
    """Evaluate a promoted G31/G32 procedure against G56's sealed test split."""
    if not split_manifest.verify():
        raise GaifiaError("sealed evaluation requires a verified split manifest")
    if not procedure_id.strip() or not target_predicate.strip():
        raise GaifiaError("procedure ID and target predicate are required")
    thresholds = thresholds or EvaluationThresholds()
    evidence = tuple(test_evidence)
    if not evidence:
        raise GaifiaError("sealed evaluation requires test evidence")
    if any(not isinstance(row, FoundationalEvidence) for row in evidence):
        raise GaifiaError("test evidence must use FoundationalEvidence records")

    pin = split_manifest.dataset_pin
    source = store.get("foundation-source:" + procedure_id)
    procedure = store.get(procedure_id)
    if source is None or source.kind != "foundation_source_manifest":
        raise GaifiaError("procedure has no G58 source-evidence manifest")
    if (source.provenance.source_id != pin.dataset_id
            or source.provenance.revision != pin.version):
        raise GaifiaError("source manifest provenance does not match the pinned dataset")
    if source.payload.get("dataset_id") != pin.dataset_id:
        raise GaifiaError("source manifest dataset does not match sealed evaluation")
    if source.payload.get("dataset_version") != pin.version:
        raise GaifiaError("source manifest version does not match sealed evaluation")
    if source.payload.get("split_manifest_digest") != split_manifest.digest:
        raise GaifiaError("source manifest split does not match sealed evaluation")
    if (procedure is None or procedure.kind != "procedure"
            or procedure.status is not RecordStatus.ACTIVE):
        raise GaifiaError("only an active promoted procedure can be evaluated")
    validation_envelope = procedure.payload.get("validation", {})
    validation_details = validation_envelope.get("details", {}) if isinstance(validation_envelope, dict) else {}
    if not isinstance(validation_details, dict):
        raise GaifiaError("promoted procedure lacks validation calibration evidence")
    try:
        validation_positive = int(validation_details["positive_count"])
        validation_negative = int(validation_details["negative_count"])
        validation_missed = int(validation_details["missed_positive"])
        validation_false_positive = int(validation_details["covered_negative"])
    except (KeyError, TypeError, ValueError) as exc:
        raise GaifiaError("promoted procedure has incomplete validation calibration evidence") from exc
    if (validation_positive <= 0 or validation_negative <= 0
            or not 0 <= validation_missed <= validation_positive
            or not 0 <= validation_false_positive <= validation_negative):
        raise GaifiaError("validation calibration counts are invalid")
    validation_true_positive = validation_positive - validation_missed
    validation_true_negative = validation_negative - validation_false_positive
    # Beta(1,1) smoothing prevents a tiny validation sample from asserting
    # absolute certainty. Positive and negative decisions receive separate
    # empirical confidence estimates, fitted only on the validation partition.
    positive_confidence = (validation_true_positive + 1) / (validation_positive + 2)
    negative_positive_probability = (validation_missed + 1) / (validation_negative + 2)
    if (procedure.provenance.source_id != pin.dataset_id
            or procedure.provenance.revision != pin.version):
        raise GaifiaError("procedure provenance does not match the pinned dataset")

    train_ids = {row["experience_id"] for row in source.payload["training_evidence"]}
    validation_ids = {row["experience_id"] for row in source.payload["validation_evidence"]}
    forbidden_ids = train_ids | validation_ids
    test_ids = set(split_manifest.test_ids)
    id_to_group = dict(split_manifest.experience_groups)
    group_to_split = dict(split_manifest.group_assignments)
    if len({row.experience_id for row in evidence}) != len(evidence):
        raise GaifiaError("duplicate sealed test evidence IDs")

    if not isinstance(source.payload.get("training_entities"), list) or not isinstance(source.payload.get("validation_entities"), list):
        raise GaifiaError("G58 source manifest lacks entity boundaries required for sealed evaluation")
    train_entities = set(source.payload["training_entities"])
    validation_entities = set(source.payload["validation_entities"])
    forbidden_entities = train_entities | validation_entities
    test_entities: set[str] = set()
    groups: set[str] = set()
    for row in evidence:
        if row.experience_id in forbidden_ids:
            raise GaifiaError("sealed test evidence overlaps training or validation")
        if row.experience_id not in test_ids:
            raise GaifiaError("evidence ID is not assigned to the sealed test split")
        if id_to_group.get(row.experience_id) != row.group_id:
            raise GaifiaError("test evidence ID is not bound to its source group")
        if group_to_split.get(row.group_id) != "test":
            raise GaifiaError("test evidence group is not assigned to the sealed test split")
        if any(atom.predicate == target_predicate for atom in row.facts):
            raise GaifiaError("target predicate leakage in sealed test facts")
        for atom in row.facts + row.positive + row.negative:
            for term in atom.arguments:
                test_entities.add(term.name)
        if not row.positive or not row.negative:
            raise GaifiaError("each sealed test case requires positive and negative labels")
        if (len(set(row.positive)) != len(row.positive)
                or len(set(row.negative)) != len(row.negative)
                or set(row.positive) & set(row.negative)):
            raise GaifiaError("sealed test labels must be unique and non-contradictory")
        if any(atom.predicate != target_predicate for atom in row.positive + row.negative):
            raise GaifiaError("test labels must use the requested target predicate")
        groups.add(row.group_id)
    overlap = forbidden_entities & test_entities
    if overlap:
        raise GaifiaError("sealed test entities overlap training or validation entities")

    adapter = RelationalRuleAdapter()
    registry = ProcedureRegistry()
    registry.register(adapter)
    budget = budget or ResourceBudget(
        max_steps=1_000_000, max_candidates=1_000, max_records=1_000,
        max_wall_seconds=10,
    )
    tp = fp = tn = fn = 0
    processed = 0
    evaluated_groups: set[str] = set()
    execution_errors: list[str] = []
    for row in evidence:
        try:
            output = execute_procedure(
                store, procedure_id, registry,
                {"facts": [adapter._atom(atom) for atom in row.facts]},
                budget,
            )
        except BudgetExceeded:
            execution_errors.append("evaluation resource budget exhausted")
            break
        derived = {
            atom for atom in output.facts
            if atom.predicate == target_predicate
        }
        positives, negatives = set(row.positive), set(row.negative)
        tp += len(positives & derived)
        fn += len(positives - derived)
        fp += len(negatives & derived)
        tn += len(negatives - derived)
        processed += 1
        evaluated_groups.add(row.group_id)

    total = tp + fp + tn + fn
    accuracy = _ratio(tp + tn, total)
    precision = _ratio(tp, tp + fp)
    recall = _ratio(tp, tp + fn)
    specificity = _ratio(tn, tn + fp)
    false_positive_rate = _ratio(fp, fp + tn)
    baseline = _ratio(tn + fn, total)
    brier = 0.0
    expected_calibration_error = 0.0
    if total:
        brier = (
            tp * (1.0 - positive_confidence) ** 2
            + fp * positive_confidence ** 2
            + fn * (1.0 - negative_positive_probability) ** 2
            + tn * negative_positive_probability ** 2
        ) / total
        positive_predictions = tp + fp
        negative_predictions = fn + tn
        if positive_predictions:
            expected_calibration_error += (
                positive_predictions / total
                * abs(positive_confidence - _ratio(tp, positive_predictions))
            )
        if negative_predictions:
            expected_calibration_error += (
                negative_predictions / total
                * abs(negative_positive_probability - _ratio(fn, negative_predictions))
            )
    calibration_score = max(0.0, 1.0 - brier)
    reasons: list[str] = []
    if processed < thresholds.min_examples:
        reasons.append("insufficient sealed test examples")
    if len(evaluated_groups) < thresholds.min_independent_groups:
        reasons.append("insufficient independent sealed test groups")
    if not total:
        reasons.append("no labelled test outcomes")
    if accuracy < thresholds.min_accuracy:
        reasons.append("accuracy below threshold")
    if precision < thresholds.min_precision:
        reasons.append("precision below threshold")
    if recall < thresholds.min_recall:
        reasons.append("recall below threshold")
    if specificity < thresholds.min_specificity:
        reasons.append("specificity below threshold")
    if false_positive_rate > thresholds.max_false_positive_rate:
        reasons.append("false-positive rate above threshold")
    if calibration_score < thresholds.min_calibration_score:
        reasons.append("validation-fitted calibration score below threshold")
    if expected_calibration_error > thresholds.max_expected_calibration_error:
        reasons.append("expected calibration error above threshold")
    reasons.extend(execution_errors)
    report = {
        "procedure_id": procedure_id, "dataset_id": pin.dataset_id,
        "split_manifest_digest": split_manifest.digest,
        "examples_evaluated": processed, "independent_groups": len(evaluated_groups),
        "confusion": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "metrics": {"accuracy": accuracy, "precision": precision,
                    "recall": recall, "specificity": specificity,
                    "false_positive_rate": false_positive_rate,
                    "always_negative_baseline_accuracy": baseline,
                    "calibration_score": calibration_score,
                    "brier_score": brier,
                    "expected_calibration_error": expected_calibration_error,
                    "positive_prediction_confidence": positive_confidence,
                    "negative_prediction_confidence": 1.0 - negative_positive_probability},
        "passed": not reasons, "reasons": reasons,
        "calibration_status": "validation_fitted_two_bin_beta_smoothed",
    }
    return FoundationalEvaluationResult(
        procedure_id, pin.dataset_id, split_manifest.digest, processed,
        len(evaluated_groups), tp, fp, tn, fn, accuracy, precision, recall,
        specificity, false_positive_rate, baseline, calibration_score, brier,
        expected_calibration_error, positive_confidence,
        1.0 - negative_positive_probability, not reasons,
        tuple(reasons), "validation_fitted_two_bin_beta_smoothed",
        stable_digest(report),
    )


@dataclass(frozen=True, slots=True)
class RetentionEvidence:
    baseline_state_digest: str
    candidate_state_digest: str
    replay_split_digest: str
    examples_evaluated: int
    baseline_accuracy: float
    candidate_accuracy: float
    maximum_allowed_drop: float
    report_digest: str

    def __post_init__(self) -> None:
        for name in ("baseline_state_digest", "candidate_state_digest",
                     "replay_split_digest", "report_digest"):
            value = getattr(self, name)
            if (not isinstance(value, str) or len(value) != 64
                    or any(ch not in "0123456789abcdef" for ch in value)):
                raise GaifiaError(f"retention {name} must be a SHA-256 digest")
        if (isinstance(self.examples_evaluated, bool)
                or not isinstance(self.examples_evaluated, int)
                or self.examples_evaluated < 1):
            raise GaifiaError("retention evidence requires held-out examples")
        for name in ("baseline_accuracy", "candidate_accuracy", "maximum_allowed_drop"):
            value = getattr(self, name)
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or not 0 <= value <= 1):
                raise GaifiaError(f"retention {name} must be in [0,1]")

    @property
    def passed(self) -> bool:
        return self.candidate_accuracy >= self.baseline_accuracy - self.maximum_allowed_drop


def foundational_gate_evidence(
    result: FoundationalEvaluationResult,
    *,
    retention_evidence: RetentionEvidence,
) -> GateEvidence:
    """Convert sealed G59 and independent replay evidence into D0 gate evidence."""
    if not isinstance(result, FoundationalEvaluationResult):
        raise GaifiaError("D0 gate conversion requires a G59 evaluation result")
    if not isinstance(retention_evidence, RetentionEvidence):
        raise GaifiaError("D0 requires typed, held-out retention evidence")
    if retention_evidence.replay_split_digest == result.split_manifest_digest:
        raise GaifiaError("D0 retention and sealed evaluation must use independent splits")
    passed = result.passed and retention_evidence.passed
    metrics = {
        "held_out_acquisition": result.recall,
        "compositional_transfer": result.accuracy,
        "calibration": result.calibration_score,
    }
    return GateEvidence(
        gate_by_id("D0_FOUNDATION").gate_id,
        GateStatus.PASSED if passed else GateStatus.FAILED,
        metrics, result.examples_evaluated + retention_evidence.examples_evaluated,
        stable_digest((result.split_manifest_digest, retention_evidence.replay_split_digest)),
        passed, stable_digest((result.report_digest, retention_evidence.report_digest)),
    )


__all__ = [
    "EvaluationThresholds", "FoundationalEvaluationResult", "RetentionEvidence",
    "evaluate_foundational_procedure", "foundational_gate_evidence",
]
