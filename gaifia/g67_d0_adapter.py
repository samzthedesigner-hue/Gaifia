"""G67 adapter for the real G85 D0 foundational stage.

This adapter binds D0 execution to the staged manifest and carries its genuine
held-out evidence into G67. It never upgrades blocked evidence or fabricates a
candidate snapshot. Durable snapshots are digest- and envelope-validated before G67 can
offer their digest to its transactional commit callback; blocked evidence stays blocked.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from .core import GaifiaError, stable_digest
from .g55_training_contract import (\n    GateStatus, TrainingStage, evaluate_gate, gate_by_id,\n)
from .g67_staged_training import StageContext, StageRunResult
from .g85_foundational_stage import D0FoundationalReport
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
    if (not report.promotion_ready or report.blockers
            or not evaluate_gate(gate, report.gate_evidence)):
        raise GaifiaError("D0 candidate is not qualified for promotion")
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
    live_store.compare_and_swap_snapshot(
        snapshot, expected_current_digest=expected_parent_state_digest,
    )
    promoted_digest = stable_digest(live_store.snapshot())
    if promoted_digest != report.candidate_state_digest:
        raise GaifiaError("D0 promotion did not preserve the qualified candidate digest")
    return promoted_digest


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
        if report.split_manifest_digest != context.manifest.split_manifest_digest:
            raise GaifiaError("G85 report split differs from the frozen G67 manifest")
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


__all__ = ["bind_d0_foundational_runner", "commit_d0_candidate_snapshot"]
