"""G67 adapter for the real G85 D0 foundational stage.

This adapter binds D0 execution to the staged manifest and carries its genuine
held-out evidence into G67. It never upgrades blocked evidence or fabricates a
candidate snapshot. Durable snapshots are digest- and envelope-validated before G67 can
offer their digest to its transactional commit callback; blocked evidence stays blocked.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable
import math

from .core import GaifiaError, RecordStatus, stable_digest
from .g55_training_contract import (
    GateStatus, TrainingStage, evaluate_gate, gate_by_id,
)
from .g67_staged_training import (
    StageContext, StageRunResult, expected_stage_split_digest,
)
from .g58_foundational_acquisition import FoundationalAcquisitionResult
from .g59_foundational_evaluation import (
    FoundationalCalibrationResult, FoundationalEvaluationResult,
)
from .g85_foundational_stage import (
    D0FoundationalReport, HeldOutAcquisitionResult,
    load_d0_report, persist_d0_report,
)
from .g85_compositional_transfer import CompositionalTransferResult
from .persistent_store import PersistentCognitiveStore


def commit_d0_candidate_snapshot(
    live_store: PersistentCognitiveStore,
    report: D0FoundationalReport,
    *,
    expected_parent_state_digest: str,
) -> str:
    """Promote a passed, durable D0 candidate with an atomic parent-state CAS."""
    if not isinstance(live_store, PersistentCognitiveStore):
        raise GaifiaError("D0 promotion requires the authoritative persistent cognitive store")
    if not isinstance(report, D0FoundationalReport):
        raise GaifiaError("D0 promotion requires its typed foundational report")
    gate = gate_by_id("D0_FOUNDATION")
    if (report.parent_state_digest != expected_parent_state_digest):
        raise GaifiaError("D0 report parent state does not match the staged parent digest")
    if (not report.promotion_ready or report.blockers
            or report.gate_evidence.held_out_split_digest != report.split_manifest_digest
            or not evaluate_gate(gate, report.gate_evidence)):
        raise GaifiaError("D0 candidate is not qualified for promotion")
    if (not isinstance(report.acquisition, FoundationalAcquisitionResult)
            or report.acquisition.dataset_id != report.dataset_id
            or report.acquisition.dataset_version != report.dataset_version
            or report.acquisition.split_manifest_digest != report.split_manifest_digest):
        raise GaifiaError("D0 report and acquisition provenance do not match")
    if report.candidate_state_path is None:
        raise GaifiaError("D0 candidate has no durable snapshot locator")
    candidate_path = Path(report.candidate_state_path)
    if not candidate_path.is_file():
        raise GaifiaError("D0 durable candidate snapshot is missing")
    snapshot = candidate_path.read_text(encoding="utf-8")
    if stable_digest(snapshot) != report.candidate_state_digest:
        raise GaifiaError("D0 durable candidate snapshot digest mismatch")
    validated = PersistentCognitiveStore(candidate_path)
    if stable_digest(validated.snapshot()) != report.candidate_state_digest:
        raise GaifiaError("D0 durable candidate snapshot failed store validation")
    task_results = tuple(report.acquisition.task_results)
    learned_tasks = tuple(
        row for row in task_results
        if row.status == "learned" and row.procedure_id
    )
    if not learned_tasks or len(learned_tasks) != len(task_results):
        raise GaifiaError("D0 candidate does not contain complete foundational acquisition")
    if (len(report.evaluations) != len(learned_tasks)
            or any(not isinstance(row, FoundationalEvaluationResult) or not row.passed
                   or row.split_manifest_digest != report.split_manifest_digest
                   for row in report.evaluations)):
        raise GaifiaError("D0 candidate is missing passed sealed evaluations")
    if (len(report.calibration_evaluations) != len(learned_tasks)
            or any(not isinstance(row, FoundationalCalibrationResult) or not row.passed
                   or row.independent_groups < 2
                   for row in report.calibration_evaluations)):
        raise GaifiaError("D0 candidate is missing independent calibration evidence")
    held_out = report.held_out_acquisition
    if (not isinstance(held_out, HeldOutAcquisitionResult) or not held_out.passed
            or held_out.tasks_attempted < 1
            or held_out.tasks_learned != held_out.tasks_attempted
            or held_out.dataset_id == report.dataset_id):
        raise GaifiaError("D0 candidate is missing passed held-out acquisition evidence")
    transfer = report.compositional_transfer
    if (not isinstance(transfer, CompositionalTransferResult) or not transfer.passed
            or transfer.procedures_evaluated != len(learned_tasks)
            or transfer.cases_examined < 2 or transfer.independent_groups < 2
            or transfer.dataset_id in {report.dataset_id, held_out.dataset_id}):
        raise GaifiaError("D0 candidate is missing passed compositional-transfer evidence")
    expected_metrics = {
        "calibration": sum(row.calibration_score for row in report.calibration_evaluations)
                       / len(report.calibration_evaluations),
        "held_out_acquisition": held_out.score,
        "compositional_transfer": transfer.score,
    }
    for name, expected in expected_metrics.items():
        actual = report.gate_evidence.metrics.get(name)
        if (isinstance(actual, bool) or not isinstance(actual, (int, float))
                or not math.isclose(float(actual), float(expected), rel_tol=0.0, abs_tol=1e-9)):
            raise GaifiaError("D0 gate metrics do not match the typed qualification evidence")
    for task in learned_tasks:
        source = validated.get("foundation-source:" + task.procedure_id)
        procedure = validated.get(task.procedure_id)
        if (source is None or source.kind != "foundation_source_manifest"
                or source.status is not RecordStatus.ACTIVE
                or source.payload.get("dataset_id") != report.dataset_id
                or source.payload.get("dataset_version") != report.dataset_version
                or source.payload.get("split_manifest_digest") != report.split_manifest_digest
                or source.provenance.source_id != report.dataset_id
                or source.provenance.revision != report.dataset_version):
            raise GaifiaError("D0 candidate is missing its matching active source manifest")
        if (procedure is None or procedure.kind != "procedure"
                or procedure.status is not RecordStatus.ACTIVE
                or procedure.provenance.source_id != report.dataset_id
                or procedure.provenance.revision != report.dataset_version):
            raise GaifiaError("D0 candidate is missing its matching active learned procedure")
    current_digest = stable_digest(live_store.snapshot())
    if current_digest == report.candidate_state_digest:
        # Recovery after a crash between D0 promotion and G67 journal commit.
        return report.candidate_state_digest
    current_digest = stable_digest(live_store.snapshot())
    if current_digest != report.candidate_state_digest:
        live_store.compare_and_swap_snapshot(
            snapshot, expected_current_digest=expected_parent_state_digest,
        )
    promoted_digest = stable_digest(live_store.snapshot())
    if promoted_digest != report.candidate_state_digest:
        raise GaifiaError("D0 promotion did not preserve the qualified candidate digest")
    return promoted_digest


@dataclass(frozen=True, slots=True)
class D0CampaignBinding:
    runner: Callable[[StageContext], StageRunResult]
    commit: Callable[[str, str], str]


def bind_d0_foundational_runner(
    execute: Callable[[], D0FoundationalReport],
) -> Callable[[StageContext], StageRunResult]:
    """Create a G67 D0 runner around an explicitly prepared G85 workload.

    The workload closure must capture the reviewed store, pinned split,
    training tasks and sealed test evidence. The context check prevents reuse
    under a different stage or split. G85's candidate store is isolated; only a
    passing report with promotion_ready=True may be offered to G67.
    """
    if not callable(execute):
        raise GaifiaError("D0 adapter requires a real G85 execution callback")

    def run(context: StageContext) -> StageRunResult:
        if not isinstance(context, StageContext):
            raise GaifiaError("D0 adapter requires a typed staged context")
        if context.stage is not TrainingStage.FOUNDATIONAL_ACQUISITION:
            raise GaifiaError("G85 adapter can execute only the D0 stage")
        report = execute()
        if not isinstance(report, D0FoundationalReport):
            raise GaifiaError("G85 callback did not return a D0FoundationalReport")
        if report.split_manifest_digest != expected_stage_split_digest(
            context.manifest, TrainingStage.FOUNDATIONAL_ACQUISITION,
        ):
            raise GaifiaError("G85 report split differs from the frozen G67 manifest")
        if report.parent_state_digest != context.parent_state_digest:
            raise GaifiaError("G85 report parent state differs from the frozen G67 parent")
        if report.gate_evidence.gate_id != "D0_FOUNDATION":
            raise GaifiaError("G85 report returned the wrong D0 gate")
        if report.candidate_state_path is not None:
            candidate_path = Path(report.candidate_state_path)
            if not candidate_path.is_file():
                raise GaifiaError("G85 durable candidate snapshot is missing")
            raw_snapshot = candidate_path.read_text(encoding="utf-8")
            if stable_digest(raw_snapshot) != report.candidate_state_digest:
                raise GaifiaError("G85 durable candidate snapshot digest mismatch")
            validated = PersistentCognitiveStore(candidate_path)
            if stable_digest(validated.snapshot()) != report.candidate_state_digest:
                raise GaifiaError("G85 durable candidate snapshot failed store validation")
        if report.promotion_ready and (
            report.candidate_state_path is None
            or report.gate_evidence.status is not GateStatus.PASSED
            or report.blockers
        ):
            raise GaifiaError(
                "G85 cannot offer D0 promotion without a durable snapshot and passed evidence"
            )
        return StageRunResult(
            report.candidate_state_digest,
            report.gate_evidence,
            complete=True,
        )

    return run


def bind_d0_foundational_campaign(
    execute: Callable[[], D0FoundationalReport],
    live_store: PersistentCognitiveStore,
    *,
    report_path: str | Path | None = None,
    candidate_state_path: str | Path | None = None,
) -> D0CampaignBinding:
    """Bind the real G85 runner and its G85-specific atomic promotion callback."""
    if not callable(execute) or not isinstance(live_store, PersistentCognitiveStore):
        raise GaifiaError("D0 campaign binding requires an execution callback and live store")
    if report_path is not None and not isinstance(report_path, (str, Path)):
        raise GaifiaError("D0 report path must be a filesystem path")
    if candidate_state_path is not None and not isinstance(candidate_state_path, (str, Path)):
        raise GaifiaError("D0 candidate path must be a filesystem path")
    report_file = Path(report_path) if report_path is not None else None
    candidate_file = Path(candidate_state_path) if candidate_state_path is not None else None
    if report_file is not None and candidate_file is not None:
        if report_file.resolve() == candidate_file.resolve():
            raise GaifiaError("D0 report and candidate snapshot paths must be distinct")
    state: dict[str, object] = {}

    def obtain_report() -> D0FoundationalReport:
        if report_file is not None and report_file.is_file():
            return load_d0_report(report_file)
        # A candidate without its report cannot be safely promoted. It is an
        # orphan from an interrupted pre-journal run and can be rebuilt.
        if candidate_file is not None:
            candidate_file.unlink(missing_ok=True)
        report = execute()
        if not isinstance(report, D0FoundationalReport):
            raise GaifiaError("G85 callback did not return a D0FoundationalReport")
        if report_file is not None:
            persist_d0_report(report, report_file)
        return report

    def run(context: StageContext) -> StageRunResult:
        if not isinstance(context, StageContext):
            raise GaifiaError("D0 campaign requires a typed stage context")
        parent_digest = stable_digest(live_store.snapshot())
        if parent_digest != context.parent_state_digest:
            raise GaifiaError("D0 campaign context is bound to a stale parent memory state")
        report = obtain_report()
        state["report"] = report
        state["parent_digest"] = parent_digest
        return bind_d0_foundational_runner(lambda: report)(context)

    def commit(candidate_digest: str, parent_digest: str) -> str:
        report = state.get("report")
        if not isinstance(report, D0FoundationalReport):
            if report_file is None:
                raise GaifiaError("D0 commit report is unavailable after process restart")
            report = load_d0_report(report_file)
            state["report"] = report
        bound_parent = state.get("parent_digest", report.parent_state_digest)
        if (bound_parent != parent_digest
                or report.parent_state_digest != parent_digest
                or report.candidate_state_digest != candidate_digest):
            raise GaifiaError("D0 commit request does not match its persisted G85 report")
        promoted = commit_d0_candidate_snapshot(
            live_store, report, expected_parent_state_digest=parent_digest,
        )
        return promoted

    return D0CampaignBinding(run, commit)


__all__ = [
    "D0CampaignBinding", "bind_d0_foundational_campaign",
    "bind_d0_foundational_runner", "commit_d0_candidate_snapshot",
]
