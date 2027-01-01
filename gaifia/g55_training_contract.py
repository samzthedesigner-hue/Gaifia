"""G55: immutable developmental-training manifests and stage-gate registry."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from types import MappingProxyType
from typing import Any, Mapping

from .core import GaifiaError, stable_digest


class TrainingStage(str, Enum):
    FOUNDATIONAL_ACQUISITION = "D0"
    GUIDED_COMPETENCE = "D1"
    PREFERENCE_JUDGEMENT = "D2"
    POST_TRAINING = "D3"
    CONTINUAL_LEARNING = "D4"
    QUALIFICATION = "D5"


class GateStatus(str, Enum):
    NOT_RUN = "not_run"
    PASSED = "passed"
    FAILED = "failed"
    BLOCKED = "blocked"


def _freeze(value: Any) -> Any:
    """Recursively snapshot JSON-compatible data into immutable containers."""
    if isinstance(value, Mapping):
        if any(not isinstance(k, str) or not k for k in value):
            raise GaifiaError("manifest mapping keys must be non-empty strings")
        return MappingProxyType({k: _freeze(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v) for v in value)
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return value
    raise GaifiaError(f"manifest contains unsupported/non-finite value: {type(value).__name__}")


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_thaw(v) for v in value]
    return value


def _valid_digest(value: str) -> bool:
    return (isinstance(value, str) and len(value) == 64
            and all(c in "0123456789abcdef" for c in value))


@dataclass(frozen=True, slots=True)
class StageGate:
    gate_id: str
    stage: TrainingStage
    required_metrics: tuple[str, ...]
    hard_constraints: tuple[str, ...]
    minimum_examples: int = 1

    def __post_init__(self) -> None:
        if not isinstance(self.gate_id, str) or not self.gate_id.strip():
            raise GaifiaError("gate_id must be non-empty")
        object.__setattr__(self, "required_metrics", tuple(self.required_metrics))
        object.__setattr__(self, "hard_constraints", tuple(self.hard_constraints))
        if isinstance(self.minimum_examples, bool) or self.minimum_examples < 1:
            raise GaifiaError("minimum_examples must be positive")
        if not self.required_metrics or any(not x for x in self.required_metrics):
            raise GaifiaError("a gate must declare non-empty required metrics")
        if len(set(self.required_metrics)) != len(self.required_metrics):
            raise GaifiaError("duplicate required metrics")


@dataclass(frozen=True, slots=True)
class TrainingRunManifest:
    run_id: str
    stage: TrainingStage
    curriculum_digest: str
    learner_version: str
    evaluator_version: str
    split_manifest_digest: str
    configuration: Mapping[str, Any]
    seed: int
    budgets: Mapping[str, int | float]
    parent_state_digest: str | None = None

    def __post_init__(self) -> None:
        for name in ("run_id", "curriculum_digest", "learner_version",
                     "evaluator_version", "split_manifest_digest"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise GaifiaError(f"{name} must be non-empty")
        for name in ("curriculum_digest", "split_manifest_digest"):
            if not _valid_digest(getattr(self, name)):
                raise GaifiaError(f"{name} must be a lowercase SHA-256 digest")
        if isinstance(self.seed, bool) or not isinstance(self.seed, int) or self.seed < 0:
            raise GaifiaError("seed must be a non-negative integer")
        if not isinstance(self.configuration, Mapping):
            raise GaifiaError("configuration must be a mapping")
        if not isinstance(self.budgets, Mapping) or not self.budgets:
            raise GaifiaError("at least one resource budget is required")
        frozen_config = _freeze(self.configuration)
        frozen_budgets = _freeze(self.budgets)
        for key, value in frozen_budgets.items():
            if not key.strip() or isinstance(value, bool) or not isinstance(value, (int, float)):
                raise GaifiaError(f"invalid resource budget: {key}")
            if not math.isfinite(value) or value < 0:
                raise GaifiaError(f"invalid resource budget: {key}")
        object.__setattr__(self, "configuration", frozen_config)
        object.__setattr__(self, "budgets", frozen_budgets)
        if self.parent_state_digest is not None and not _valid_digest(self.parent_state_digest):
            raise GaifiaError("parent_state_digest must be a lowercase SHA-256 digest")

    @property
    def digest(self) -> str:
        return stable_digest({
            "run_id": self.run_id, "stage": self.stage.value,
            "curriculum_digest": self.curriculum_digest,
            "learner_version": self.learner_version,
            "evaluator_version": self.evaluator_version,
            "split_manifest_digest": self.split_manifest_digest,
            "configuration": _thaw(self.configuration), "seed": self.seed,
            "budgets": _thaw(self.budgets),
            "parent_state_digest": self.parent_state_digest,
        })

    def assert_resume_compatible(self, other: "TrainingRunManifest") -> None:
        if self.digest != other.digest:
            raise GaifiaError("training run manifest changed; refusing checkpoint resume")


@dataclass(frozen=True, slots=True)
class GateEvidence:
    gate_id: str
    status: GateStatus
    metrics: Mapping[str, float]
    examples_evaluated: int
    held_out_split_digest: str
    hard_constraints_passed: bool
    report_digest: str

    def __post_init__(self) -> None:
        if isinstance(self.examples_evaluated, bool) or self.examples_evaluated < 0:
            raise GaifiaError("examples_evaluated cannot be negative")
        if not _valid_digest(self.held_out_split_digest) or not _valid_digest(self.report_digest):
            raise GaifiaError("gate evidence requires lowercase SHA-256 digests")
        if not isinstance(self.metrics, Mapping):
            raise GaifiaError("gate metrics must be a mapping")
        copied = dict(self.metrics)
        for key, value in copied.items():
            if not isinstance(key, str) or not key:
                raise GaifiaError("metric names must be non-empty strings")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise GaifiaError("gate metrics must be finite numeric values")
        object.__setattr__(self, "metrics", MappingProxyType(copied))


def evaluate_gate(gate: StageGate, evidence: GateEvidence) -> bool:
    if evidence.gate_id != gate.gate_id:
        raise GaifiaError("gate evidence belongs to a different gate")
    if evidence.status is not GateStatus.PASSED:
        return False
    if evidence.examples_evaluated < gate.minimum_examples:
        return False
    if not evidence.hard_constraints_passed:
        return False
    return all(name in evidence.metrics for name in gate.required_metrics)


DEFAULT_GATES: tuple[StageGate, ...] = (
    StageGate("D0_FOUNDATION", TrainingStage.FOUNDATIONAL_ACQUISITION,
              ("held_out_acquisition", "compositional_transfer", "calibration"),
              ("no_leakage", "provenance_complete", "resource_bounds", "retention")),
    StageGate("D1_GUIDED", TrainingStage.GUIDED_COMPETENCE,
              ("task_success", "constraint_following", "unseen_wording_transfer"),
              ("no_leakage", "permission_boundary", "D0_non_regression")),
    StageGate("D2_PREFERENCE", TrainingStage.PREFERENCE_JUDGEMENT,
              ("pairwise_preference_accuracy", "calibration", "task_utility"),
              ("reward_hacking_checks", "safety_non_regression", "annotator_provenance")),
    StageGate("D3_POST", TrainingStage.POST_TRAINING,
              ("integrated_task_success", "evidence_fidelity", "abstention_calibration"),
              ("safety", "tool_permissions", "critical_regressions_absent")),
    StageGate("D4_CONTINUAL", TrainingStage.CONTINUAL_LEARNING,
              ("new_skill_acquisition", "retention", "interference"),
              ("rollback_passed", "provenance_preserved", "resource_bounds")),
    StageGate("D5_QUALIFICATION", TrainingStage.QUALIFICATION,
              ("cross_domain_transfer", "reasoning", "robustness"),
              ("sealed_test_intact", "all_prior_gates_passed", "critical_failures_absent")),
)


def gate_by_id(gate_id: str) -> StageGate:
    for gate in DEFAULT_GATES:
        if gate.gate_id == gate_id:
            return gate
    raise GaifiaError(f"unknown developmental stage gate: {gate_id}")


__all__ = [
    "DEFAULT_GATES", "GateEvidence", "GateStatus", "StageGate",
    "TrainingRunManifest", "TrainingStage", "evaluate_gate", "gate_by_id",
]
