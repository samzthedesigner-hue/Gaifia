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

    def __post_init__(self) -> None:
        if (isinstance(self.min_examples, bool) or not isinstance(self.min_examples, int)
                or self.min_examples < 1):
            raise GaifiaError("min_examples must be a positive integer")
        if (isinstance(self.min_independent_groups, bool)
                or not isinstance(self.min_independent_groups, int)
                or self.min_independent_groups < 1):
            raise GaifiaError("min_independent_groups must be a positive integer")
        for name in ("min_accuracy", "min_precision", "min_recall",
                     "min_specificity", "max_false_positive_rate"):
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
    passed: bool
    reasons: tuple[str, ...]
    calibration_status: str
    report_digest: str


@dataclass(frozen=True, slots=True)
class FoundationalCalibrationResult:
    procedure_id: str
    dataset_id: str
    split_manifest_digest: str
    examples_evaluated: int
    independent_groups: int
    brier_score: float
    expected_calibration_error: float
    calibration_score: float
    passed: bool
    reasons: tuple[str, ...]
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
    evaluation_split: str = "test",
) -> FoundationalEvaluationResult:
    """Evaluate a promoted procedure on a disjoint G56 test or calibration split."""
    if not split_manifest.verify():
        raise GaifiaError("foundational evaluation requires a verified split manifest")
    if evaluation_split not in {"test", "validation"}:
        raise GaifiaError("evaluation split must be test or validation")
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
    if (procedure.provenance.source_id != pin.dataset_id
            or procedure.provenance.revision != pin.version):
        raise GaifiaError("procedure provenance does not match the pinned dataset")

    train_ids = {row["experience_id"] for row in source.payload["training_evidence"]}
    validation_ids = {row["experience_id"] for row in source.payload["validation_evidence"]}
    forbidden_ids = train_ids | validation_ids
    test_ids = set(
        split_manifest.test_ids if evaluation_split == "test"
        else split_manifest.validation_ids
    )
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
        if group_to_split.get(row.group_id) != evaluation_split:
            raise GaifiaError("evidence group is not assigned to the requested evaluation split")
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
    reasons.extend(execution_errors)
    report = {
        "procedure_id": procedure_id, "dataset_id": pin.dataset_id,
        "split_manifest_digest": split_manifest.digest,
        "examples_evaluated": processed, "independent_groups": len(evaluated_groups),
        "confusion": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "metrics": {"accuracy": accuracy, "precision": precision,
                    "recall": recall, "specificity": specificity,
                    "false_positive_rate": false_positive_rate,
                    "always_negative_baseline_accuracy": baseline},
        "passed": not reasons, "reasons": reasons,
        "calibration_status": (
            "hard_decision_calibration_sample" if evaluation_split == "validation"
            else "not_estimable_deterministic_binary_adapter"
        ),
    }
    return FoundationalEvaluationResult(
        procedure_id, pin.dataset_id, split_manifest.digest, processed,
        len(evaluated_groups), tp, fp, tn, fn, accuracy, precision, recall,
        specificity, false_positive_rate, baseline, not reasons,
        tuple(reasons), (
            "hard_decision_calibration_sample" if evaluation_split == "validation"
            else "not_estimable_deterministic_binary_adapter"
        ),
        stable_digest(report),
    )


def evaluate_foundational_calibration(
    store: PersistentCognitiveStore,
    split_manifest: SplitManifest,
    procedure_id: str,
    target_predicate: str,
    calibration_evidence: Iterable[FoundationalEvidence],
    *,
    thresholds: EvaluationThresholds | None = None,
    budget: ResourceBudget | None = None,
    max_calibration_error: float = 0.05,
) -> FoundationalCalibrationResult:
    """Measure hard-decision calibration on a disjoint validation-group slice.

    The relational adapter emits deterministic entail/not-entail decisions, not
    probabilities. This evaluator therefore reports Brier score and ECE for
    the explicit 0/1 confidence contract; it never labels these as probabilistic
    confidence estimates.
    """
    if (isinstance(max_calibration_error, bool)
            or not isinstance(max_calibration_error, (int, float))
            or not math.isfinite(max_calibration_error)
            or not 0 <= max_calibration_error <= 1):
        raise GaifiaError("maximum calibration error must be within [0, 1]")
    result = evaluate_foundational_procedure(
        store, split_manifest, procedure_id, target_predicate,
        calibration_evidence, thresholds=thresholds, budget=budget,
        evaluation_split="validation",
    )
    total = (result.true_positive + result.false_positive
             + result.true_negative + result.false_negative)
    errors = result.false_positive + result.false_negative
    brier = _ratio(errors, total)
    ece = _ratio(errors, total)
    reasons = list(result.reasons)
    if ece > max_calibration_error:
        reasons.append("hard-decision expected calibration error above threshold")
    passed = result.passed and not reasons
    payload = {
        "procedure_id": procedure_id,
        "dataset_id": result.dataset_id,
        "split_manifest_digest": result.split_manifest_digest,
        "examples_evaluated": result.examples_evaluated,
        "independent_groups": result.independent_groups,
        "confidence_contract": "deterministic_binary_0_or_1",
        "brier_score": brier,
        "expected_calibration_error": ece,
        "max_calibration_error": max_calibration_error,
        "passed": passed,
        "reasons": reasons,
    }
    return FoundationalCalibrationResult(
        procedure_id, result.dataset_id, result.split_manifest_digest,
        result.examples_evaluated, result.independent_groups,
        brier, ece, 1.0 - ece, passed, tuple(reasons), stable_digest(payload),
    )


__all__ = [
    "EvaluationThresholds", "FoundationalCalibrationResult",
    "FoundationalEvaluationResult", "evaluate_foundational_calibration",
    "evaluate_foundational_procedure",
]
