"""G85: executable D0 bridge from governed evidence to native learners.

This module deliberately reports a blocked D0 gate when calibrated evaluation is
not available. It never converts intake counts, synthetic fixtures, or successful
data parsing into evidence of learned competence.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping

from .core import GaifiaError, ResourceBudget, stable_digest
from .g55_training_contract import GateEvidence, GateStatus, gate_by_id
from .g56_data_governance import SplitManifest
from .g58_foundational_acquisition import (
    FoundationalAcquisitionResult, FoundationalEvidence, FoundationalTask,
    run_foundational_acquisition,
)
from .g59_foundational_evaluation import (
    EvaluationThresholds, FoundationalEvaluationResult,
    evaluate_foundational_procedure,
)
from .persistent_store import PersistentCognitiveStore


@dataclass(frozen=True, slots=True)
class D0FoundationalReport:
    dataset_id: str
    dataset_version: str
    split_manifest_digest: str
    acquisition: FoundationalAcquisitionResult
    evaluations: tuple[FoundationalEvaluationResult, ...]
    gate_evidence: GateEvidence
    candidate_state_digest: str
    promotion_ready: bool
    blockers: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.dataset_id or not self.dataset_version:
            raise GaifiaError("D0 report requires pinned dataset identity")
        if len(self.split_manifest_digest) != 64:
            raise GaifiaError("D0 report requires a verified split digest")
        if len(self.candidate_state_digest) != 64:
            raise GaifiaError("D0 candidate state digest is invalid")
        if self.promotion_ready and (self.blockers or self.gate_evidence.status is not GateStatus.PASSED):
            raise GaifiaError("D0 cannot be promotion-ready while blocked")


def _preflight_sealed_inputs(
    split_manifest: SplitManifest,
    tasks: tuple[FoundationalTask, ...],
    test_rows: Mapping[str, tuple[FoundationalEvidence, ...]],
) -> None:
    """Reject malformed/leaking sealed inputs before the learner mutates memory."""
    id_to_group = dict(split_manifest.experience_groups)
    group_to_split = dict(split_manifest.group_assignments)
    test_ids = set(split_manifest.test_ids)
    seen_ids: set[str] = set()
    for task in tasks:
        rows = test_rows[task.procedure_id]
        if not rows:
            raise GaifiaError(f"{task.task_id}:sealed test evidence is empty")
        train_entities = {
            term.name
            for row in task.training
            for atom in row.facts + row.positive + row.negative
            for term in atom.arguments
        }
        validation_entities = {
            term.name
            for row in task.validation
            for atom in row.facts + row.positive + row.negative
            for term in atom.arguments
        }
        if train_entities & validation_entities:
            raise GaifiaError(f"{task.task_id}:training and validation entities overlap")
        forbidden_entities = train_entities | validation_entities
        for row in rows:
            if row.experience_id in seen_ids:
                raise GaifiaError("sealed test experience IDs must be globally unique")
            seen_ids.add(row.experience_id)
            if row.experience_id not in test_ids:
                raise GaifiaError("sealed evidence ID is not assigned to the test split")
            if id_to_group.get(row.experience_id) != row.group_id:
                raise GaifiaError("sealed evidence ID is not bound to its source group")
            if group_to_split.get(row.group_id) != "test":
                raise GaifiaError("sealed evidence group is not assigned to the test split")
            if any(atom.predicate == task.target_predicate for atom in row.facts):
                raise GaifiaError("target predicate leakage in sealed test facts")
            if not row.positive or not row.negative:
                raise GaifiaError("each sealed test case requires positive and negative labels")
            if (len(set(row.positive)) != len(row.positive)
                    or len(set(row.negative)) != len(row.negative)
                    or set(row.positive) & set(row.negative)):
                raise GaifiaError("sealed test labels must be unique and non-contradictory")
            if any(atom.predicate != task.target_predicate
                   for atom in row.positive + row.negative):
                raise GaifiaError("sealed test labels must use the task target predicate")
            test_entities = {
                term.name
                for atom in row.facts + row.positive + row.negative
                for term in atom.arguments
            }
            if forbidden_entities & test_entities:
                raise GaifiaError("sealed test entities overlap training or validation entities")


def run_d0_foundational_stage(
    store: PersistentCognitiveStore,
    split_manifest: SplitManifest,
    tasks: Iterable[FoundationalTask],
    test_evidence: Mapping[str, Iterable[FoundationalEvidence]],
    *,
    thresholds: EvaluationThresholds | None = None,
    budget: ResourceBudget | None = None,
) -> D0FoundationalReport:
    """Execute real G58 learning and G59 sealed tests, without synthetic passes.

    A separate, validated calibration evaluator is still required by the D0
    contract. Since G59 currently identifies its deterministic adapter's
    calibration as not estimable, this bridge fails closed rather than inventing
    a calibration score or promoting a candidate on accuracy alone.
    """
    if not isinstance(store, PersistentCognitiveStore):
        raise GaifiaError("D0 requires Gaifia's persistent cognitive store")
    if not isinstance(split_manifest, SplitManifest) or not split_manifest.verify():
        raise GaifiaError("D0 requires a verified three-way split manifest")
    task_rows = tuple(tasks)
    test_rows = {key: tuple(value) for key, value in test_evidence.items()}
    if not task_rows:
        raise GaifiaError("D0 requires reviewed learning tasks")
    if len(test_rows) != len(task_rows):
        raise GaifiaError("each D0 task must have exactly one sealed test evidence set")
    if not test_rows:
        raise GaifiaError("D0 requires sealed test evidence")
    task_by_procedure = {task.procedure_id: task for task in task_rows}
    if len(task_by_procedure) != len(task_rows) or set(test_rows) != set(task_by_procedure):
        raise GaifiaError("D0 test evidence keys must exactly match unique task procedure IDs")
    _preflight_sealed_inputs(split_manifest, task_rows, test_rows)

    acquisition = run_foundational_acquisition(
        store, split_manifest, task_rows, budget=budget,
    )
    evaluations = []
    blockers: list[str] = []
    for task in task_rows:
        acquired = next(row for row in acquisition.task_results if row.task_id == task.task_id)
        if acquired.status != "learned" or not acquired.procedure_id:
            blockers.append(f"{task.task_id}:native learner did not promote a validated procedure")
            continue
        if acquired.procedure_id != task.procedure_id:
            blockers.append(f"{task.task_id}:learner promoted an unexpected procedure identity")
            continue
        try:
            evaluation = evaluate_foundational_procedure(
                store, split_manifest, task.procedure_id, task.target_predicate,
                test_rows[task.procedure_id], thresholds=thresholds, budget=budget,
            )
        except GaifiaError as exc:
            blockers.append(f"{task.task_id}:sealed evaluation failed: {exc}")
            continue
        evaluations.append(evaluation)
        if not evaluation.passed:
            blockers.append(f"{task.task_id}:sealed test thresholds failed")
        if evaluation.calibration_status != "calibrated":
            blockers.append(
                f"{task.task_id}:calibration is not estimable by the current deterministic evaluator"
            )

    complete_evaluation = len(evaluations) == len(task_rows)
    acquisition_rate = len(acquisition.learned) / len(task_rows)
    sealed_accuracy = (
        sum(item.accuracy for item in evaluations) / len(evaluations)
        if evaluations else 0.0
    )
    calibrated = bool(evaluations) and all(
        item.calibration_status == "calibrated" for item in evaluations
    )
    gate = gate_by_id("D0_FOUNDATION")
    # These are descriptive diagnostics, not substitutes for the gate's
    # required held-out acquisition, compositional-transfer or calibration
    # measurements. Sealed accuracy is not transfer evidence.
    metrics = {
        "acquisition_task_success": acquisition_rate,
        "sealed_test_accuracy": sealed_accuracy,
    }
    passed = False  # D0 cannot pass until every required metric is measured.
    if not any("calibration" in item for item in blockers):
        blockers.append("D0 requires an independently validated calibration evaluator")
    blockers.append(
        "D0 compositional transfer has not been measured on a dedicated transfer split"
    )
    blockers.append(
        "D0 held-out acquisition has not been measured independently of training acquisition"
    )
    report_payload = {
        "dataset_id": split_manifest.dataset_pin.dataset_id,
        "dataset_version": split_manifest.dataset_pin.version,
        "split_manifest_digest": split_manifest.digest,
        "acquisition": [
            {"task_id": row.task_id, "status": row.status,
             "procedure_id": row.procedure_id, "reason": row.reason}
            for row in acquisition.task_results
        ],
        "evaluations": [row.report_digest for row in evaluations],
        "metrics": metrics,
        "blockers": blockers,
    }
    evidence = GateEvidence(
        gate.gate_id, GateStatus.PASSED if passed else GateStatus.BLOCKED,
        metrics, sum(row.examples_evaluated for row in evaluations),
        split_manifest.digest, passed, stable_digest(report_payload),
    )
    return D0FoundationalReport(
        split_manifest.dataset_pin.dataset_id,
        split_manifest.dataset_pin.version,
        split_manifest.digest,
        acquisition, tuple(evaluations), evidence,
        stable_digest(store.snapshot()), passed, tuple(blockers),
    )


__all__ = ["D0FoundationalReport", "run_d0_foundational_stage"]
