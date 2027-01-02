"""G85: fail-closed D0 foundational acquisition and sealed evaluation."""
from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
from enum import Enum
import json
import os
from pathlib import Path
import tempfile
from typing import Iterable, Mapping

from .core import GaifiaError, ResourceBudget, stable_digest
from .g55_training_contract import GateEvidence, GateStatus, evaluate_gate, gate_by_id
from .g56_data_governance import SplitManifest
from .g85_compositional_transfer import (
    CompositionalTransferChallenge, CompositionalTransferResult,
    evaluate_compositional_transfer,
)
from .g58_foundational_acquisition import (
    FoundationalEvidence, FoundationalTask, FoundationalTaskResult, FoundationalAcquisitionResult,
    run_foundational_acquisition,
)
from .g59_foundational_evaluation import (
    EvaluationThresholds, FoundationalCalibrationResult, FoundationalEvaluationResult,
    evaluate_foundational_calibration, evaluate_foundational_procedure,
)
from .persistent_store import PersistentCognitiveStore


@dataclass(frozen=True, slots=True)
class D0FoundationalReport:
    dataset_id: str
    dataset_version: str
    split_manifest_digest: str
    parent_state_digest: str
    acquisition: FoundationalAcquisitionResult
    evaluations: tuple[FoundationalEvaluationResult, ...]
    calibration_evaluations: tuple[FoundationalCalibrationResult, ...]
    held_out_acquisition: HeldOutAcquisitionResult | None
    compositional_transfer: CompositionalTransferResult | None
    gate_evidence: GateEvidence
    candidate_state_digest: str
    promotion_ready: bool
    blockers: tuple[str, ...]
    candidate_state_path: str | None = None


def _d0_jsonable(value):
    if isinstance(value, Enum):
        return value.value
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: _d0_jsonable(getattr(value, field.name))
                for field in fields(value)}
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise GaifiaError("D0 report mapping keys must be strings")
        return {key: _d0_jsonable(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_d0_jsonable(item) for item in value]
    raise GaifiaError("D0 report contains an unsupported value type")


def _decode_d0_report(payload) -> D0FoundationalReport:
    if not isinstance(payload, dict):
        raise GaifiaError("D0 report payload must be an object")
    try:
        acquisition_raw = payload["acquisition"]
        if not isinstance(acquisition_raw, dict):
            raise GaifiaError("D0 acquisition report is malformed")
        task_results = []
        for raw in acquisition_raw["task_results"]:
            row = dict(raw)
            row["stages"] = tuple(row["stages"])
            task_results.append(FoundationalTaskResult(**row))
        acquisition = FoundationalAcquisitionResult(
            acquisition_raw["dataset_id"], acquisition_raw["dataset_version"],
            acquisition_raw["split_manifest_digest"], tuple(task_results),
        )
        evaluations = []
        for raw in payload["evaluations"]:
            row = dict(raw); row["reasons"] = tuple(row["reasons"])
            evaluations.append(FoundationalEvaluationResult(**row))
        calibrations = []
        for raw in payload["calibration_evaluations"]:
            row = dict(raw); row["reasons"] = tuple(row["reasons"])
            calibrations.append(FoundationalCalibrationResult(**row))
        held_raw = payload["held_out_acquisition"]
        held_out = None
        if held_raw is not None:
            row = dict(held_raw); row["reasons"] = tuple(row["reasons"])
            held_out = HeldOutAcquisitionResult(**row)
        transfer_raw = payload["compositional_transfer"]
        transfer = None
        if transfer_raw is not None:
            row = dict(transfer_raw); row["reasons"] = tuple(row["reasons"])
            transfer = CompositionalTransferResult(**row)
        gate_raw = payload["gate_evidence"]
        gate = GateEvidence(
            gate_raw["gate_id"], GateStatus(gate_raw["status"]),
            gate_raw["metrics"], gate_raw["examples_evaluated"],
            gate_raw["held_out_split_digest"], gate_raw["hard_constraints_passed"],
            gate_raw["report_digest"],
        )
        report = D0FoundationalReport(
            payload["dataset_id"], payload["dataset_version"],
            payload["split_manifest_digest"], payload["parent_state_digest"],
            acquisition, tuple(evaluations), tuple(calibrations), held_out,
            transfer, gate, payload["candidate_state_digest"],
            payload["promotion_ready"], tuple(payload["blockers"]),
            payload.get("candidate_state_path"),
        )
    except GaifiaError:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise GaifiaError(f"D0 report contains invalid typed evidence: {exc}") from exc
    if stable_digest(_d0_jsonable(report)) != stable_digest(payload):
        raise GaifiaError("D0 report contains unsupported or non-canonical fields")
    return report


def persist_d0_report(report: D0FoundationalReport, path: str | Path) -> str:
    """Persist a typed G85 report atomically for D0 commit recovery after restart."""
    if not isinstance(report, D0FoundationalReport):
        raise GaifiaError("D0 report persistence requires a typed report")
    target = Path(path)
    payload = _d0_jsonable(report)
    digest = stable_digest(payload)
    raw = json.dumps(
        {"schema": 1, "payload": payload, "digest": digest},
        sort_keys=True, separators=(",", ":"), allow_nan=False,
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        try:
            if target.read_text(encoding="utf-8") == raw:
                return digest
        except OSError as exc:
            raise GaifiaError(f"cannot read existing D0 report: {exc}") from exc
        raise GaifiaError("D0 report path already contains different evidence")
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=target.parent,
        prefix="." + target.name + ".", suffix=".tmp", delete=False,
    ) as stream:
        temporary = Path(stream.name)
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        os.link(temporary, target)
    except FileExistsError as exc:
        if target.read_text(encoding="utf-8") != raw:
            raise GaifiaError("D0 report path was concurrently written with different evidence") from exc
    finally:
        temporary.unlink(missing_ok=True)
    return digest


def load_d0_report(path: str | Path) -> D0FoundationalReport:
    """Load and verify a persisted typed G85 report without rerunning acquisition."""
    try:
        envelope = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GaifiaError(f"cannot load persisted D0 report: {exc}") from exc
    if (not isinstance(envelope, dict) or envelope.get("schema") != 1
            or not isinstance(envelope.get("payload"), dict)
            or not isinstance(envelope.get("digest"), str)
            or stable_digest(envelope["payload"]) != envelope["digest"]):
        raise GaifiaError("persisted D0 report failed its integrity check")
    report = _decode_d0_report(envelope["payload"])
    if stable_digest(_d0_jsonable(report)) != envelope["digest"]:
        raise GaifiaError("persisted D0 report failed typed reconstruction")
    return report


@dataclass(frozen=True, slots=True)
class HeldOutAcquisitionChallenge:
    split_manifest: SplitManifest
    tasks: tuple[FoundationalTask, ...]
    test_evidence: Mapping[str, tuple[FoundationalEvidence, ...]]


@dataclass(frozen=True, slots=True)
class HeldOutAcquisitionResult:
    dataset_id: str
    dataset_version: str
    split_manifest_digest: str
    tasks_attempted: int
    tasks_learned: int
    acquisition_rate: float
    mean_sealed_accuracy: float
    score: float
    passed: bool
    reasons: tuple[str, ...]
    report_digest: str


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


def _preflight_calibration_inputs(
    split_manifest: SplitManifest,
    tasks: tuple[FoundationalTask, ...],
    calibration_rows: Mapping[str, tuple[FoundationalEvidence, ...]],
) -> None:
    """Require a disjoint validation-group slice for calibration."""
    if not calibration_rows:
        return
    validation_ids = set(split_manifest.validation_ids)
    id_to_group = dict(split_manifest.experience_groups)
    group_to_split = dict(split_manifest.group_assignments)
    used_ids = {row.experience_id for task in tasks
                for row in task.training + task.validation}
    used_groups = {row.group_id for task in tasks
                   for row in task.training + task.validation}
    used_entities = {
        term.name for task in tasks for row in task.training + task.validation
        for atom in row.facts + row.positive + row.negative for term in atom.arguments
    }
    seen_ids: set[str] = set()
    seen_groups: set[str] = set()
    for procedure_id, rows in calibration_rows.items():
        task = next((item for item in tasks if item.procedure_id == procedure_id), None)
        if task is None or not rows:
            raise GaifiaError("each calibration set must match a task and be non-empty")
        procedure_groups: set[str] = set()
        for row in rows:
            if not isinstance(row, FoundationalEvidence):
                raise GaifiaError("calibration evidence must use FoundationalEvidence records")
            if row.experience_id in used_ids or row.experience_id in seen_ids:
                raise GaifiaError("calibration evidence overlaps or duplicates acquisition evidence")
            if row.experience_id not in validation_ids:
                raise GaifiaError("calibration evidence is not assigned to the validation split")
            if id_to_group.get(row.experience_id) != row.group_id:
                raise GaifiaError("calibration evidence ID is not bound to its source group")
            if group_to_split.get(row.group_id) != "validation":
                raise GaifiaError("calibration evidence group is not assigned to validation")
            if row.group_id in used_groups or row.group_id in seen_groups:
                raise GaifiaError("calibration evidence must use independent source groups")
            if any(atom.predicate == task.target_predicate for atom in row.facts):
                raise GaifiaError("target predicate leakage in calibration facts")
            if not row.positive or not row.negative:
                raise GaifiaError("each calibration case requires positive and negative labels")
            if (len(set(row.positive)) != len(row.positive)
                    or len(set(row.negative)) != len(row.negative)
                    or set(row.positive) & set(row.negative)):
                raise GaifiaError("calibration labels must be unique and non-contradictory")
            if any(atom.predicate != task.target_predicate
                   for atom in row.positive + row.negative):
                raise GaifiaError("calibration labels must use the requested target predicate")
            entities = {
                term.name for atom in row.facts + row.positive + row.negative
                for term in atom.arguments
            }
            if used_entities & entities:
                raise GaifiaError("calibration entities overlap training or validation evidence")
            seen_ids.add(row.experience_id)
            seen_groups.add(row.group_id)
            procedure_groups.add(row.group_id)
            used_entities.update(entities)
        if len(procedure_groups) < 2:
            raise GaifiaError("calibration evidence requires at least two independent source groups")


def _preflight_held_out_dataset_identity(
    baseline_split: SplitManifest,
    challenge: HeldOutAcquisitionChallenge,
) -> None:
    if not isinstance(challenge, HeldOutAcquisitionChallenge):
        raise GaifiaError("held-out acquisition requires a typed challenge bundle")
    if not isinstance(challenge.split_manifest, SplitManifest):
        raise GaifiaError("held-out acquisition split manifest is invalid")
    if (challenge.split_manifest.dataset_pin.dataset_id == baseline_split.dataset_pin.dataset_id
            and challenge.split_manifest.dataset_pin.version == baseline_split.dataset_pin.version):
        raise GaifiaError("held-out acquisition must use a separately pinned dataset revision")


def _evaluate_held_out_acquisition(
    baseline_store: PersistentCognitiveStore,
    baseline_split: SplitManifest,
    baseline_tasks: tuple[FoundationalTask, ...],
    baseline_test_rows: Mapping[str, tuple[FoundationalEvidence, ...]],
    calibration_rows: Mapping[str, tuple[FoundationalEvidence, ...]],
    challenge: HeldOutAcquisitionChallenge,
    *,
    thresholds: EvaluationThresholds | None,
    budget: ResourceBudget | None,
) -> HeldOutAcquisitionResult:
    if not isinstance(challenge, HeldOutAcquisitionChallenge):
        raise GaifiaError("held-out acquisition requires a typed challenge bundle")
    split = challenge.split_manifest
    if not isinstance(split, SplitManifest) or not split.verify():
        raise GaifiaError("held-out acquisition requires a verified independent split")
    if (split.dataset_pin.dataset_id == baseline_split.dataset_pin.dataset_id
            and split.dataset_pin.version == baseline_split.dataset_pin.version):
        raise GaifiaError("held-out acquisition must use a separately pinned dataset revision")
    tasks = tuple(challenge.tasks)
    test_rows = {key: tuple(value) for key, value in challenge.test_evidence.items()}
    if not tasks or len({task.procedure_id for task in tasks}) != len(tasks):
        raise GaifiaError("held-out acquisition requires unique non-empty tasks")
    if set(test_rows) != {task.procedure_id for task in tasks}:
        raise GaifiaError("held-out acquisition test evidence must match every challenge task")
    _preflight_sealed_inputs(split, tasks, test_rows)
    existing = {row.record_id for row in baseline_store.records()}
    for task in tasks:
        if task.procedure_id in existing or ("foundation-source:" + task.procedure_id) in existing:
            raise GaifiaError("held-out acquisition task collides with existing cognitive memory")

    baseline_entities = {
        term.name for task in baseline_tasks
        for row in task.training + task.validation
        for atom in row.facts + row.positive + row.negative for term in atom.arguments
    }
    baseline_entities.update(
        term.name for rows in calibration_rows.values() for row in rows
        for atom in row.facts + row.positive + row.negative for term in atom.arguments
    )
    baseline_entities.update(
        term.name for rows in baseline_test_rows.values() for row in rows
        for atom in row.facts + row.positive + row.negative for term in atom.arguments
    )
    challenge_entities = {
        term.name for task in tasks for row in task.training + task.validation
        for atom in row.facts + row.positive + row.negative for term in atom.arguments
    }
    challenge_entities.update(
        term.name for rows in test_rows.values() for row in rows
        for atom in row.facts + row.positive + row.negative for term in atom.arguments
    )
    if baseline_entities & challenge_entities:
        raise GaifiaError("held-out acquisition entities overlap the original D0 dataset")

    from tempfile import TemporaryDirectory
    with TemporaryDirectory(prefix="gaifia-heldout-acquisition-") as directory:
        isolated = PersistentCognitiveStore(Path(directory) / "challenge.json")
        isolated.restore_snapshot(baseline_store.snapshot(), allow_replace=True)
        acquisition = run_foundational_acquisition(isolated, split, tasks, budget=budget)
        evaluations: list[FoundationalEvaluationResult] = []
        reasons: list[str] = []
        for task in tasks:
            learned = next(row for row in acquisition.task_results if row.task_id == task.task_id)
            if learned.status != "learned" or learned.procedure_id != task.procedure_id:
                reasons.append(task.task_id + ":held-out task was not acquired")
                continue
            evaluation = evaluate_foundational_procedure(
                isolated, split, task.procedure_id, task.target_predicate,
                test_rows[task.procedure_id], thresholds=thresholds, budget=budget,
            )
            evaluations.append(evaluation)
            if not evaluation.passed:
                reasons.append(task.task_id + ":held-out sealed evaluation failed")
        learned_count = len(acquisition.learned)
        acquisition_rate = learned_count / len(tasks)
        accuracy = (sum(row.accuracy for row in evaluations) / len(evaluations)
                    if evaluations else 0.0)
        if learned_count != len(tasks):
            reasons.append("held-out acquisition rate below complete task coverage")
        if len(evaluations) != len(tasks):
            reasons.append("held-out sealed evaluation coverage is incomplete")
        if accuracy < 0.95:
            reasons.append("held-out sealed accuracy below threshold")
        score = min(acquisition_rate, accuracy)
        payload = {
            "dataset_id": split.dataset_pin.dataset_id,
            "dataset_version": split.dataset_pin.version,
            "split_manifest_digest": split.digest,
            "tasks_attempted": len(tasks), "tasks_learned": learned_count,
            "acquisition_rate": acquisition_rate,
            "mean_sealed_accuracy": accuracy,
            "evaluation_digests": [row.report_digest for row in evaluations],
            "reasons": reasons,
        }
        return HeldOutAcquisitionResult(
            split.dataset_pin.dataset_id, split.dataset_pin.version, split.digest,
            len(tasks), learned_count, acquisition_rate, accuracy, score,
            not reasons, tuple(reasons), stable_digest(payload),
        )


def run_d0_foundational_stage(
    store: PersistentCognitiveStore,
    split_manifest: SplitManifest,
    tasks: Iterable[FoundationalTask],
    test_evidence: Mapping[str, Iterable[FoundationalEvidence]],
    *,
    calibration_evidence: Mapping[str, Iterable[FoundationalEvidence]] | None = None,
    held_out_acquisition: HeldOutAcquisitionChallenge | None = None,
    compositional_transfer: CompositionalTransferChallenge | None = None,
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
    calibration_rows = {
        key: tuple(value) for key, value in (calibration_evidence or {}).items()
    }
    if not task_rows:
        raise GaifiaError("D0 requires reviewed learning tasks")
    if len(test_rows) != len(task_rows):
        raise GaifiaError("each D0 task must have exactly one sealed test evidence set")
    task_by_procedure = {task.procedure_id: task for task in task_rows}
    if (len(task_by_procedure) != len(task_rows)
            or set(test_rows) != set(task_by_procedure)):
        raise GaifiaError("D0 test evidence keys must exactly match unique task procedure IDs")
    _preflight_sealed_inputs(split_manifest, task_rows, test_rows)
    if set(calibration_rows) - set(task_by_procedure):
        raise GaifiaError("calibration evidence contains an unknown procedure ID")
    _preflight_calibration_inputs(split_manifest, task_rows, calibration_rows)
    calibration_entities = {
        term.name for rows in calibration_rows.values() for row in rows
        for atom in row.facts + row.positive + row.negative for term in atom.arguments
    }
    test_entities = {
        term.name for rows in test_rows.values() for row in rows
        for atom in row.facts + row.positive + row.negative for term in atom.arguments
    }
    if calibration_entities & test_entities:
        raise GaifiaError("calibration entities overlap the sealed test entities")
    if held_out_acquisition is not None:
        _preflight_held_out_dataset_identity(split_manifest, held_out_acquisition)
    if (held_out_acquisition is not None and compositional_transfer is not None
            and held_out_acquisition.split_manifest.dataset_pin.dataset_id
            == compositional_transfer.split_manifest.dataset_pin.dataset_id):
        raise GaifiaError("held-out acquisition and transfer require separate pinned datasets")

    from tempfile import TemporaryDirectory
    parent_snapshot = store.snapshot()
    parent_state_digest = stable_digest(parent_snapshot)

    if candidate_state_path is None:
        with TemporaryDirectory(prefix="gaifia-d0-candidate-") as candidate_dir:
            candidate_store = PersistentCognitiveStore(Path(candidate_dir) / "candidate.json")
            candidate_store.restore_snapshot(parent_snapshot, allow_replace=True)
            return _run_d0_candidate(
                candidate_store, split_manifest, task_rows, test_rows, calibration_rows,
                held_out_acquisition, compositional_transfer,
                parent_state_digest=parent_state_digest,
                thresholds=thresholds, budget=budget,
            )

    # Optional durable quarantine for the G67 coordinator. The path must be
    # new: a previous run's candidate is never silently overwritten or reused.
    durable_path = Path(candidate_state_path).expanduser().resolve()
    if durable_path.exists():
        raise GaifiaError("D0 candidate-state path already exists; use a fresh quarantine path")
    durable_path.parent.mkdir(parents=True, exist_ok=True)
    candidate_store = PersistentCognitiveStore(durable_path)
    candidate_store.restore_snapshot(parent_snapshot, allow_replace=True)
    return _run_d0_candidate(
        candidate_store, split_manifest, task_rows, test_rows, calibration_rows,
        held_out_acquisition, compositional_transfer,
        parent_state_digest=parent_state_digest,
        thresholds=thresholds, budget=budget,
        candidate_state_path=str(durable_path),
    )


def _run_d0_candidate(
    candidate_store: PersistentCognitiveStore,
    split_manifest: SplitManifest,
    task_rows: tuple[FoundationalTask, ...],
    test_rows: Mapping[str, tuple[FoundationalEvidence, ...]],
    calibration_rows: Mapping[str, tuple[FoundationalEvidence, ...]],
    held_out_acquisition: HeldOutAcquisitionChallenge | None,
    compositional_transfer: CompositionalTransferChallenge | None,
    *,
    parent_state_digest: str,
    thresholds: EvaluationThresholds | None,
    budget: ResourceBudget | None,
    candidate_state_path: str | None = None,
) -> D0FoundationalReport:
    acquisition = run_foundational_acquisition(
        candidate_store, split_manifest, task_rows, budget=budget,
    )
    evaluations: list[FoundationalEvaluationResult] = []
    calibration_evaluations: list[FoundationalCalibrationResult] = []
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
        calibration_rows_for_task = calibration_rows.get(task.procedure_id, ())
        if not calibration_rows_for_task:
            blockers.append(f"{task.task_id}:independent calibration evidence is missing")
            continue
        try:
            calibration = evaluate_foundational_calibration(
                candidate_store, split_manifest, task.procedure_id,
                task.target_predicate, calibration_rows_for_task,
                thresholds=thresholds, budget=budget,
            )
        except GaifiaError as exc:
            blockers.append(f"{task.task_id}:independent calibration failed: {exc}")
            continue
        calibration_evaluations.append(calibration)
        if not calibration.passed:
            blockers.append(f"{task.task_id}:independent calibration thresholds failed")

    acquisition_rate = len(acquisition.learned) / len(task_rows)
    sealed_accuracy = (
        sum(item.accuracy for item in evaluations) / len(evaluations)
        if evaluations else 0.0
    )
    gate = gate_by_id("D0_FOUNDATION")
    calibration_score = (
        sum(row.calibration_score for row in calibration_evaluations) / len(calibration_evaluations)
        if calibration_evaluations else 0.0
    )
    held_out_result = None
    if held_out_acquisition is None:
        blockers.append("D0 held-out acquisition challenge is missing")
        held_out_score = 0.0
    else:
        try:
            held_out_result = _evaluate_held_out_acquisition(
                candidate_store, split_manifest, task_rows, test_rows,
                calibration_rows, held_out_acquisition,
                thresholds=thresholds, budget=budget,
            )
            held_out_score = held_out_result.score
            if not held_out_result.passed:
                blockers.extend("held-out acquisition: " + reason
                                for reason in held_out_result.reasons)
        except GaifiaError as exc:
            held_out_score = 0.0
            blockers.append("D0 held-out acquisition failed: " + str(exc))
    transfer_result = None
    if compositional_transfer is None:
        blockers.append("D0 compositional transfer challenge is missing")
        transfer_score = 0.0
    else:
        try:
            excluded = set()
            if held_out_acquisition is not None:
                for challenge_task in held_out_acquisition.tasks:
                    for row in challenge_task.training + challenge_task.validation:
                        excluded.update(term.name for atom in row.facts + row.positive + row.negative
                                        for term in atom.arguments)
                for rows in held_out_acquisition.test_evidence.values():
                    for row in rows:
                        excluded.update(term.name for atom in row.facts + row.positive + row.negative
                                        for term in atom.arguments)
            transfer_result = evaluate_compositional_transfer(
                candidate_store, split_manifest, task_rows, test_rows,
                calibration_rows, compositional_transfer,
                excluded_entities=excluded, budget=budget,
            )
            transfer_score = transfer_result.score
            if not transfer_result.passed:
                blockers.extend("compositional transfer: " + reason
                                for reason in transfer_result.reasons)
        except GaifiaError as exc:
            transfer_score = 0.0
            blockers.append("D0 compositional transfer failed: " + str(exc))
    metrics = {
        "acquisition_task_success": acquisition_rate,
        "sealed_test_accuracy": sealed_accuracy,
        "calibration": calibration_score,
        "held_out_acquisition": held_out_score,
        "compositional_transfer": transfer_score,
    }
    report_payload = {
        "dataset_id": split_manifest.dataset_pin.dataset_id,
        "parent_state_digest": parent_state_digest,
        "dataset_version": split_manifest.dataset_pin.version,
        "split_manifest_digest": split_manifest.digest,
        "acquisition": [
            {"task_id": row.task_id, "status": row.status,
             "procedure_id": row.procedure_id, "reason": row.reason}
            for row in acquisition.task_results
        ],
        "evaluations": [row.report_digest for row in evaluations],
        "calibration_evaluations": [row.report_digest for row in calibration_evaluations],
        "held_out_acquisition": (
            held_out_result.report_digest if held_out_result is not None else None
        ),
        "compositional_transfer": (
            transfer_result.report_digest if transfer_result is not None else None
        ),
        "metrics": metrics, "blockers": blockers,
    }
    retained = all(
        (candidate_store.get("foundation-source:" + task.procedure_id) is not None
         and candidate_store.get(task.procedure_id) is not None)
        for task in task_rows
    )
    if not retained:
        blockers.append("D0 candidate did not retain every learned source manifest and procedure")
    report_payload["blockers"] = list(blockers)
    report_payload["retention_passed"] = retained
    hard_constraints_passed = not blockers
    evidence = GateEvidence(
        gate.gate_id, GateStatus.PASSED if hard_constraints_passed else GateStatus.BLOCKED,
        metrics,
        sum(row.examples_evaluated for row in evaluations)
        + sum(row.examples_evaluated for row in calibration_evaluations)
        + (held_out_result.tasks_attempted if held_out_result is not None else 0)
        + (transfer_result.cases_examined if transfer_result is not None else 0),
        split_manifest.digest, hard_constraints_passed, stable_digest(report_payload),
    )
    candidate_snapshot = candidate_store.snapshot()
    candidate_digest = stable_digest(candidate_snapshot)
    if candidate_state_path is not None:
        persisted = Path(candidate_state_path).read_text(encoding="utf-8")
        if stable_digest(persisted) != candidate_digest:
            raise GaifiaError("durable D0 candidate snapshot differs from the evaluated candidate")
    promotion_ready = not blockers and evaluate_gate(gate, evidence)
    return D0FoundationalReport(
        split_manifest.dataset_pin.dataset_id,
        split_manifest.dataset_pin.version,
        split_manifest.digest, parent_state_digest,
        acquisition, tuple(evaluations), tuple(calibration_evaluations),
        held_out_result, transfer_result, evidence,
        candidate_digest, promotion_ready, tuple(blockers), candidate_state_path,
    )


__all__ = [
    "CompositionalTransferChallenge", "CompositionalTransferResult",
    "D0FoundationalReport", "HeldOutAcquisitionChallenge",
    "HeldOutAcquisitionResult", "load_d0_report", "persist_d0_report",
    "run_d0_foundational_stage",
]
