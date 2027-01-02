"""G85: fail-closed D0 foundational acquisition and sealed evaluation."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping

from .core import GaifiaError, ResourceBudget, stable_digest
from .g55_training_contract import GateEvidence, GateStatus, gate_by_id
from .g56_data_governance import SplitManifest
from .g58_foundational_acquisition import (
    FoundationalEvidence, FoundationalTask, FoundationalAcquisitionResult,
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
    candidate_state_path: str | None = None


def _preflight_sealed_inputs(
    split_manifest: SplitManifest,
    tasks: tuple[FoundationalTask, ...],
    test_rows: Mapping[str, tuple[FoundationalEvidence, ...]],
) -> None:
    """Validate sealed test identity/group/entity boundaries before any learning."""
    if not split_manifest.verify():
        raise GaifiaError("D0 requires a verified split manifest")
    test_ids = set(split_manifest.test_ids)
    id_to_group = dict(split_manifest.experience_groups)
    group_to_split = dict(split_manifest.group_assignments)
    training_ids = {row.experience_id for task in tasks for row in task.training}
    validation_ids = {row.experience_id for task in tasks for row in task.validation}
    if training_ids & validation_ids:
        raise GaifiaError("training and validation evidence overlap")
    forbidden_ids = training_ids | validation_ids
    training_entities = {
        term.name for task in tasks for row in task.training
        for atom in row.facts + row.positive + row.negative for term in atom.arguments
    }
    validation_entities = {
        term.name for task in tasks for row in task.validation
        for atom in row.facts + row.positive + row.negative for term in atom.arguments
    }
    forbidden_entities = training_entities | validation_entities
    seen_ids: set[str] = set()
    test_entities: set[str] = set()
    for procedure_id, rows in test_rows.items():
        if not rows:
            raise GaifiaError("each D0 task requires non-empty sealed test evidence")
        task = next((item for item in tasks if item.procedure_id == procedure_id), None)
        if task is None:
            raise GaifiaError("sealed evidence has no matching foundational task")
        for row in rows:
            if not isinstance(row, FoundationalEvidence):
                raise GaifiaError("sealed evidence must use FoundationalEvidence records")
            if row.experience_id in forbidden_ids:
                raise GaifiaError("sealed test evidence overlaps training or validation")
            if row.experience_id in seen_ids:
                raise GaifiaError("duplicate sealed test evidence IDs")
            if row.experience_id not in test_ids:
                raise GaifiaError("evidence ID is not assigned to the sealed test split")
            if id_to_group.get(row.experience_id) != row.group_id:
                raise GaifiaError("test evidence ID is not bound to its source group")
            if group_to_split.get(row.group_id) != "test":
                raise GaifiaError("test evidence group is not assigned to the sealed test split")
            if any(atom.predicate == task.target_predicate for atom in row.facts):
                raise GaifiaError("target predicate leakage in sealed test facts")
            if not row.positive or not row.negative:
                raise GaifiaError("each sealed test case requires positive and negative labels")
            if (len(set(row.positive)) != len(row.positive)
                    or len(set(row.negative)) != len(row.negative)
                    or set(row.positive) & set(row.negative)):
                raise GaifiaError("sealed test labels must be unique and non-contradictory")
            if any(atom.predicate != task.target_predicate for atom in row.positive + row.negative):
                raise GaifiaError("test labels must use the requested target predicate")
            seen_ids.add(row.experience_id)
            test_entities.update(
                term.name for atom in row.facts + row.positive + row.negative
                for term in atom.arguments
            )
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
    candidate_state_path: str | Path | None = None,
) -> D0FoundationalReport:
    """Execute real G58 learning and G59 sealed tests, without synthetic passes.

    Candidate acquisition occurs in an isolated store. A blocked D0 report never
    mutates the live cognitive store or promotes an unqualified candidate.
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
    task_by_procedure = {task.procedure_id: task for task in task_rows}
    if (len(task_by_procedure) != len(task_rows)
            or set(test_rows) != set(task_by_procedure)):
        raise GaifiaError("D0 test evidence keys must exactly match unique task procedure IDs")
    _preflight_sealed_inputs(split_manifest, task_rows, test_rows)

    from tempfile import TemporaryDirectory

    if candidate_state_path is None:
        with TemporaryDirectory(prefix="gaifia-d0-candidate-") as candidate_dir:
            candidate_store = PersistentCognitiveStore(Path(candidate_dir) / "candidate.json")
            candidate_store.restore_snapshot(store.snapshot(), allow_replace=True)
            return _run_d0_candidate(
                candidate_store, split_manifest, task_rows, test_rows,
                thresholds=thresholds, budget=budget,
            )

    # Optional durable quarantine for the G67 coordinator. The path must be
    # new: a previous run's candidate is never silently overwritten or reused.
    durable_path = Path(candidate_state_path).expanduser().resolve()
    if durable_path.exists():
        raise GaifiaError("D0 candidate-state path already exists; use a fresh quarantine path")
    durable_path.parent.mkdir(parents=True, exist_ok=True)
    candidate_store = PersistentCognitiveStore(durable_path)
    candidate_store.restore_snapshot(store.snapshot(), allow_replace=True)
    return _run_d0_candidate(
        candidate_store, split_manifest, task_rows, test_rows,
        thresholds=thresholds, budget=budget,
        candidate_state_path=str(durable_path),
    )


def _run_d0_candidate(
    candidate_store: PersistentCognitiveStore,
    split_manifest: SplitManifest,
    task_rows: tuple[FoundationalTask, ...],
    test_rows: Mapping[str, tuple[FoundationalEvidence, ...]],
    *,
    thresholds: EvaluationThresholds | None,
    budget: ResourceBudget | None,
    candidate_state_path: str | None = None,
) -> D0FoundationalReport:
    acquisition = run_foundational_acquisition(
        candidate_store, split_manifest, task_rows, budget=budget,
    )
    evaluations: list[FoundationalEvaluationResult] = []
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
                candidate_store, split_manifest, task.procedure_id, task.target_predicate,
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

    acquisition_rate = len(acquisition.learned) / len(task_rows)
    sealed_accuracy = (
        sum(item.accuracy for item in evaluations) / len(evaluations)
        if evaluations else 0.0
    )
    gate = gate_by_id("D0_FOUNDATION")
    metrics = {
        "acquisition_task_success": acquisition_rate,
        "sealed_test_accuracy": sealed_accuracy,
    }
    # Accuracy alone is insufficient. Keep the gate blocked until independent
    # calibration, held-out acquisition and compositional-transfer evidence exist.
    blockers.extend((
        "D0 requires an independently validated calibration evaluator",
        "D0 compositional transfer has not been measured on a dedicated transfer split",
        "D0 held-out acquisition has not been measured independently of training acquisition",
    ))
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
        "metrics": metrics, "blockers": blockers,
    }
    evidence = GateEvidence(
        gate.gate_id, GateStatus.BLOCKED, metrics,
        sum(row.examples_evaluated for row in evaluations),
        split_manifest.digest, False, stable_digest(report_payload),
    )
    candidate_snapshot = candidate_store.snapshot()
    candidate_digest = stable_digest(candidate_snapshot)
    if candidate_state_path is not None:
        persisted = Path(candidate_state_path).read_text(encoding="utf-8")
        if stable_digest(persisted) != candidate_digest:
            raise GaifiaError("durable D0 candidate snapshot differs from the evaluated candidate")
    return D0FoundationalReport(
        split_manifest.dataset_pin.dataset_id,
        split_manifest.dataset_pin.version,
        split_manifest.digest,
        acquisition, tuple(evaluations), evidence,
        candidate_digest, False, tuple(blockers), candidate_state_path,
    )


__all__ = ["D0FoundationalReport", "run_d0_foundational_stage"]
