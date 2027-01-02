"""G67: sequential, resumable D0-D5 training orchestration.

Stage runners produce quarantined candidate-state digests and gate evidence.
The coordinator commits only after the corresponding held-out gate passes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import tempfile
from types import MappingProxyType
from typing import Callable, Mapping

from .core import GaifiaError, ResourceBudget, stable_digest
from .g55_training_contract import (
    DEFAULT_GATES, GateEvidence, GateStatus, StageGate, TrainingRunManifest,
    TrainingStage, evaluate_gate,
)


STAGE_ORDER = tuple(TrainingStage)
_GATE_BY_STAGE = {gate.stage: gate for gate in DEFAULT_GATES}


def _valid_digest(value: str) -> bool:
    return (isinstance(value, str) and len(value) == 64
            and all(ch in "0123456789abcdef" for ch in value))


def expected_stage_split_digest(
    manifest: TrainingRunManifest | "StagedTrainingManifest",
    stage: TrainingStage,
) -> str:
    """Resolve the immutable split pin for one stage, with legacy fallback."""
    if stage not in STAGE_ORDER:
        raise GaifiaError("unknown developmental stage for split resolution")
    configuration = manifest.configuration
    stage_digests = configuration.get("stage_split_manifest_digests")
    if stage_digests is None:
        return manifest.split_manifest_digest
    if not isinstance(stage_digests, Mapping):
        raise GaifiaError("stage_split_manifest_digests must be a mapping")
    digest = stage_digests.get(stage.value)
    if not isinstance(digest, str) or not _valid_digest(digest):
        raise GaifiaError("developmental stage has no valid frozen split digest")
    return digest


def combined_stage_split_digest(stage_digests: Mapping[str, str]) -> str:
    """Create the run-level digest binding all six independent stage splits."""
    expected = {stage.value for stage in STAGE_ORDER}
    if not isinstance(stage_digests, Mapping) or set(stage_digests) != expected:
        raise GaifiaError("a complete split map for all six stages is required")
    if any(not isinstance(value, str) or not _valid_digest(value)
           for value in stage_digests.values()):
        raise GaifiaError("every stage split must be a lowercase SHA-256 digest")
    return stable_digest({key: stage_digests[key] for key in sorted(stage_digests)})


def _freeze_stage_config(value):
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze_stage_config(item)
                                 for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_stage_config(item) for item in value)
    if isinstance(value, set):
        return frozenset(_freeze_stage_config(item) for item in value)
    return value


def _thaw_stage_config(value):
    if isinstance(value, Mapping):
        return {key: _thaw_stage_config(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_thaw_stage_config(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return sorted(_thaw_stage_config(item) for item in value)
    return value


@dataclass(frozen=True, slots=True)
class StagedTrainingManifest:
    run_id: str
    curriculum_digest: str
    learner_version: str
    evaluator_version: str
    split_manifest_digest: str
    configuration: Mapping[str, object]
    seed: int
    budgets: Mapping[str, int | float]
    parent_state_digest: str

    def __post_init__(self) -> None:
        TrainingRunManifest(
            self.run_id, TrainingStage.FOUNDATIONAL_ACQUISITION,
            self.curriculum_digest, self.learner_version, self.evaluator_version,
            self.split_manifest_digest, self.configuration, self.seed,
            self.budgets, self.parent_state_digest,
        )
        if not _valid_digest(self.parent_state_digest):
            raise GaifiaError("staged training requires an initial parent-state digest")
        stage_digests = self.configuration.get("stage_split_manifest_digests")
        if stage_digests is not None:
            combined = combined_stage_split_digest(stage_digests)
            if self.split_manifest_digest != combined:
                raise GaifiaError("run split digest must bind the complete stage-specific split map")
        object.__setattr__(self, "configuration", _freeze_stage_config(self.configuration))
        object.__setattr__(self, "budgets", MappingProxyType(dict(self.budgets)))

    @property
    def digest(self) -> str:
        return stable_digest({
            "run_id": self.run_id,
            "curriculum_digest": self.curriculum_digest,
            "learner_version": self.learner_version,
            "evaluator_version": self.evaluator_version,
            "split_manifest_digest": self.split_manifest_digest,
            "configuration": _thaw_stage_config(self.configuration),
            "seed": self.seed,
            "budgets": dict(self.budgets),
            "parent_state_digest": self.parent_state_digest,
            "stage_order": [stage.value for stage in STAGE_ORDER],
        })

    def stage_manifest(self, stage: TrainingStage, parent_state_digest: str) -> TrainingRunManifest:
        if stage not in STAGE_ORDER or not _valid_digest(parent_state_digest):
            raise GaifiaError("invalid stage or parent-state digest")
        return TrainingRunManifest(
            self.run_id, stage, self.curriculum_digest,
            self.learner_version, self.evaluator_version,
            self.split_manifest_digest, self.configuration, self.seed,
            self.budgets, parent_state_digest,
        )


@dataclass(frozen=True, slots=True)
def create_staged_training_manifest(
    *,
    run_id: str,
    curriculum_digest: str,
    learner_version: str,
    evaluator_version: str,
    stage_split_digests: Mapping[str, str],
    configuration: Mapping[str, Any],
    seed: int,
    budgets: Mapping[str, int | float],
    parent_state_digest: str,
) -> StagedTrainingManifest:
    """Build a run manifest that cryptographically binds all six stage splits."""
    if not isinstance(configuration, Mapping):
        raise GaifiaError("staged training configuration must be a mapping")
    if "stage_split_manifest_digests" in configuration:
        raise GaifiaError("stage split pins must be supplied through the dedicated argument")
    split_digest = combined_stage_split_digest(stage_split_digests)
    config = dict(configuration)
    config["stage_split_manifest_digests"] = dict(stage_split_digests)
    return StagedTrainingManifest(
        run_id, curriculum_digest, learner_version, evaluator_version,
        split_digest, config, seed, budgets, parent_state_digest,
    )


class StageContext:
    stage: TrainingStage
    manifest: TrainingRunManifest
    prior_gate_evidence: Mapping[str, GateEvidence]
    parent_state_digest: str
    budget: ResourceBudget
    progress_state: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "prior_gate_evidence",
                           MappingProxyType(dict(self.prior_gate_evidence)))
        object.__setattr__(self, "progress_state",
                           MappingProxyType(dict(self.progress_state)))


@dataclass(frozen=True, slots=True)
class StageRunResult:
    candidate_state_digest: str
    gate_evidence: GateEvidence
    complete: bool = True
    progress_state: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not _valid_digest(self.candidate_state_digest):
            raise GaifiaError("stage candidate state requires a SHA-256 digest")
        if not isinstance(self.gate_evidence, GateEvidence):
            raise GaifiaError("stage runner must return typed gate evidence")
        if not isinstance(self.complete, bool):
            raise GaifiaError("stage completion flag must be boolean")
        if not isinstance(self.progress_state, Mapping):
            raise GaifiaError("stage progress state must be a mapping")
        object.__setattr__(self, "progress_state",
                           MappingProxyType(dict(self.progress_state)))
        if not self.complete and self.gate_evidence.status is GateStatus.PASSED:
            raise GaifiaError("an incomplete stage cannot return passed gate evidence")


@dataclass(frozen=True, slots=True)
class StagedTrainingReport:
    status: str
    completed_stages: tuple[TrainingStage, ...]
    next_stage: TrainingStage | None
    current_state_digest: str
    failed_stage: TrainingStage | None
    failure_reason: str | None


def _encode_evidence(evidence: GateEvidence) -> dict:
    return {
        "gate_id": evidence.gate_id,
        "status": evidence.status.value,
        "metrics": dict(evidence.metrics),
        "examples_evaluated": evidence.examples_evaluated,
        "held_out_split_digest": evidence.held_out_split_digest,
        "hard_constraints_passed": evidence.hard_constraints_passed,
        "report_digest": evidence.report_digest,
    }


def _decode_evidence(raw: Mapping[str, object]) -> GateEvidence:
    try:
        return GateEvidence(
            str(raw["gate_id"]), GateStatus(str(raw["status"])),
            dict(raw["metrics"]), int(raw["examples_evaluated"]),
            str(raw["held_out_split_digest"]), bool(raw["hard_constraints_passed"]),
            str(raw["report_digest"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise GaifiaError("staged training journal contains invalid gate evidence") from exc


class StagedTrainingOrchestrator:
    def __init__(self, state_dir: str | os.PathLike[str]):
        self.state_dir = Path(state_dir)
        self.journal_path = self.state_dir / "staged-training-journal.json"

    @staticmethod
    def _atomic_write(path: Path, payload: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(
            prefix=f".{path.name}.", suffix=".tmp", dir=path.parent,
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, sort_keys=True, indent=2, allow_nan=False)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        except Exception:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
            raise

    def _save(self, journal: dict) -> None:
        body = {key: value for key, value in journal.items() if key != "checkpoint_digest"}
        journal["checkpoint_digest"] = stable_digest(body)
        self._atomic_write(self.journal_path, journal)

    def _load(self, manifest: StagedTrainingManifest) -> dict:
        try:
            journal = json.loads(self.journal_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise GaifiaError(f"cannot read staged training checkpoint: {exc}") from exc
        digest = journal.pop("checkpoint_digest", None)
        if not isinstance(digest, str) or stable_digest(journal) != digest:
            raise GaifiaError("staged training checkpoint digest mismatch")
        journal["checkpoint_digest"] = digest
        if journal.get("schema") != 1 or journal.get("manifest_digest") != manifest.digest:
            raise GaifiaError("staged training manifest changed; refusing unsafe resume")
        if journal.get("run_id") != manifest.run_id:
            raise GaifiaError("staged training run identity changed")
        if journal.get("status") == "failed":
            raise GaifiaError("failed stage requires a new reviewed training manifest")
        return journal

    @staticmethod
    def _budget(manifest: TrainingRunManifest) -> ResourceBudget:
        values = dict(manifest.budgets)
        return ResourceBudget(
            max_steps=int(values.get("max_steps", 100_000)),
            max_candidates=int(values.get("max_candidates", 1_000)),
            max_records=int(values.get("max_records", 100_000)),
            max_wall_seconds=float(values.get("max_wall_seconds", 60.0)),
            max_depth=int(values.get("max_depth", 128)),
        )

    @staticmethod
    def _report(journal: dict) -> StagedTrainingReport:
        completed = tuple(TrainingStage(row["stage"]) for row in journal["completed"])
        index = int(journal["next_stage_index"])
        next_stage = STAGE_ORDER[index] if index < len(STAGE_ORDER) else None
        failed_raw = journal.get("failed_stage")
        failed = TrainingStage(failed_raw) if failed_raw else None
        return StagedTrainingReport(
            journal["status"], completed, next_stage,
            journal["current_state_digest"], failed,
            journal.get("failure_reason"),
        )

    def run(
        self,
        manifest: StagedTrainingManifest,
        stage_runners: Mapping[TrainingStage, Callable[[StageContext], StageRunResult]],
        commit_candidate: Callable[[TrainingStage, str, str], str],
        *,
        max_stages: int = len(STAGE_ORDER),
        resume: bool = False,
    ) -> StagedTrainingReport:
        if not isinstance(manifest, StagedTrainingManifest):
            raise GaifiaError("staged training requires a frozen manifest")
        if not isinstance(stage_runners, Mapping) or set(stage_runners) != set(STAGE_ORDER):
            raise GaifiaError("all six D0-D5 stage runners must be registered")
        if not callable(commit_candidate):
            raise GaifiaError("candidate commit callback is required")
        if (isinstance(max_stages, bool) or not isinstance(max_stages, int)
                or not 1 <= max_stages <= len(STAGE_ORDER)):
            raise GaifiaError("max_stages must be in 1..6")

        if self.journal_path.exists():
            if not resume:
                raise GaifiaError("training checkpoint exists; explicit resume is required")
            journal = self._load(manifest)
        else:
            if resume:
                raise GaifiaError("no staged training checkpoint exists to resume")
            journal = {
                "schema": 1, "run_id": manifest.run_id,
                "manifest_digest": manifest.digest,
                "next_stage_index": 0,
                "current_state_digest": manifest.parent_state_digest,
                "completed": [], "status": "paused",
                "stage_progress": {}, "failure_reason": None,
            }
            self._save(journal)

        if journal["status"] == "complete":
            return self._report(journal)
        if journal["status"] == "failed":
            raise GaifiaError("failed stage requires a new reviewed training manifest")

        completed_this_call = 0
        pending = journal.get("pending_commit")
        if pending is not None:
            try:
                if not isinstance(pending, dict):
                    raise GaifiaError("staged training pending commit is malformed")
                index = journal.get("next_stage_index")
                if (isinstance(index, bool) or not isinstance(index, int)
                        or not 0 <= index < len(STAGE_ORDER)):
                    raise GaifiaError("pending commit has no valid next-stage cursor")
                stage = TrainingStage(pending.get("stage"))
                if stage is not STAGE_ORDER[index]:
                    raise GaifiaError("pending commit does not match the next staged-training stage")
                parent_digest = pending.get("parent_state_digest")
                candidate_digest = pending.get("candidate_state_digest")
                stage_digest = pending.get("stage_manifest_digest")
                if (parent_digest != journal["current_state_digest"]
                        or not _valid_digest(parent_digest)
                        or not _valid_digest(candidate_digest)
                        or not _valid_digest(stage_digest)):
                    raise GaifiaError("pending commit digests do not match the staged journal")
                stage_manifest = manifest.stage_manifest(stage, parent_digest)
                if stage_manifest.digest != stage_digest:
                    raise GaifiaError("pending commit stage manifest changed")
                evidence = _decode_evidence(pending.get("gate_evidence", {}))
                stage_gate = _GATE_BY_STAGE[stage]
                if evidence.gate_id != stage_gate.gate_id or not evaluate_gate(stage_gate, evidence):
                    raise GaifiaError("pending commit does not contain passing stage-gate evidence")
                committed_digest = commit_candidate(stage, candidate_digest, parent_digest)
                if committed_digest != candidate_digest:
                    raise GaifiaError("pending commit recovery returned a different state digest")
                journal["completed"].append({
                    "stage": stage.value,
                    "candidate_state_digest": candidate_digest,
                    "parent_state_digest": parent_digest,
                    "stage_manifest_digest": stage_digest,
                    "gate_evidence": _encode_evidence(evidence),
                })
                journal["current_state_digest"] = candidate_digest
                journal["stage_progress"] = {}
                journal["next_stage_index"] = index + 1
                journal.pop("pending_commit", None)
                journal["status"] = (
                    "complete" if journal["next_stage_index"] == len(STAGE_ORDER) else "paused"
                )
                journal["failure_reason"] = None
                self._save(journal)
                completed_this_call = 1
            except Exception as exc:
                journal["status"] = "paused"
                pending_stage = (pending.get("stage", "unknown")
                                 if isinstance(pending, dict) else "unknown")
                journal["failure_reason"] = (
                    f"pending {pending_stage} commit recovery interrupted: "
                    f"{type(exc).__name__}: {exc}"
                )
                self._save(journal)
                return self._report(journal)

        while journal["next_stage_index"] < len(STAGE_ORDER) and completed_this_call < max_stages:
            stage = STAGE_ORDER[journal["next_stage_index"]]
            stage_gate: StageGate = _GATE_BY_STAGE[stage]
            stage_manifest = manifest.stage_manifest(stage, journal["current_state_digest"])
            prior = {
                row["gate_evidence"]["gate_id"]: _decode_evidence(row["gate_evidence"])
                for row in journal["completed"]
            }
            context = StageContext(
                stage, stage_manifest, prior, journal["current_state_digest"],
                self._budget(stage_manifest), journal.get("stage_progress", {}),
            )
            try:
                result = stage_runners[stage](context)
                if not isinstance(result, StageRunResult):
                    raise GaifiaError("stage runner returned an invalid result")
                if result.gate_evidence.gate_id != stage_gate.gate_id:
                    raise GaifiaError("stage runner returned evidence for the wrong gate")
                if not result.complete:
                    if result.gate_evidence.status not in {GateStatus.NOT_RUN, GateStatus.BLOCKED}:
                        raise GaifiaError("incomplete stage must return NOT_RUN or BLOCKED evidence")
                    journal["status"] = "paused"
                    journal["stage_progress"] = dict(result.progress_state)
                    journal["failure_reason"] = None
                    self._save(journal)
                    return self._report(journal)
                if "stage_split_manifest_digests" in stage_manifest.configuration:
                    expected_split = expected_stage_split_digest(stage_manifest, stage)
                    if result.gate_evidence.held_out_split_digest != expected_split:
                        raise GaifiaError(
                            "stage gate evidence is not bound to its frozen stage-specific split"
                        )
                if not evaluate_gate(stage_gate, result.gate_evidence):
                    journal["status"] = "failed"
                    journal["failed_stage"] = stage.value
                    journal["failure_reason"] = "held-out stage gate failed"
                    journal["failed_gate_evidence"] = _encode_evidence(result.gate_evidence)
                    self._save(journal)
                    return self._report(journal)
                pending_commit = {
                    "stage": stage.value,
                    "candidate_state_digest": result.candidate_state_digest,
                    "parent_state_digest": journal["current_state_digest"],
                    "stage_manifest_digest": stage_manifest.digest,
                    "gate_evidence": _encode_evidence(result.gate_evidence),
                }
                journal["pending_commit"] = pending_commit
                self._save(journal)
                committed_digest = commit_candidate(
                    stage, result.candidate_state_digest, journal["current_state_digest"],
                )
                if committed_digest != result.candidate_state_digest:
                    raise GaifiaError("commit callback returned a different state digest")
            except Exception as exc:
                journal["status"] = "paused"
                journal["failure_reason"] = f"{stage.value} interrupted: {type(exc).__name__}: {exc}"
                self._save(journal)
                return self._report(journal)

            journal["completed"].append({
                "stage": stage.value,
                "candidate_state_digest": result.candidate_state_digest,
                "parent_state_digest": journal["current_state_digest"],
                "stage_manifest_digest": stage_manifest.digest,
                "gate_evidence": _encode_evidence(result.gate_evidence),
            })
            journal["current_state_digest"] = result.candidate_state_digest
            journal.pop("pending_commit", None)
            journal["stage_progress"] = {}
            journal["next_stage_index"] += 1
            journal["status"] = (
                "complete" if journal["next_stage_index"] == len(STAGE_ORDER) else "paused"
            )
            journal["failure_reason"] = None
            self._save(journal)
            completed_this_call += 1

        return self._report(journal)


__all__ = [
    "STAGE_ORDER", "StageContext", "StageRunResult", "StagedTrainingManifest",
    "expected_stage_split_digest", "combined_stage_split_digest",
    "create_staged_training_manifest",
    "StagedTrainingOrchestrator", "StagedTrainingReport",
]
