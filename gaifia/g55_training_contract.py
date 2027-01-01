"""G55: immutable developmental-training manifests and stage-gate registry.

This module defines orchestration contracts only. It does not claim that D0-D5
learners or their evaluation gates are already implemented.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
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


@dataclass(frozen=True, slots=True)
class StageGate:
    gate_id: str
    stage: TrainingStage
    required_metrics: tuple[str, ...]
    hard_constraints: tuple[str, ...]
    minimum_examples: int = 1

    def __post_init__(self) -> None:
        if not self.gate_id.strip():
            raise GaifiaError("gate_id must be non-empty")
        if self.minimum_examples < 1:
            raise GaifiaError("minimum_examples must be positive")
        if not self.required_metrics:
            raise GaifiaError("a gate must declare required metrics")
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
        for digest_name in ("curriculum_digest", "split_manifest_digest"):
            digest = getattr(self, digest_name)
            if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
                raise GaifiaError(f"{digest_name} must be a lowercase SHA-256 digest")
        if self.seed < 0:
            raise GaifiaError("seed cannot be negative")
        if not self.budgets:
            raise GaifiaError("at least one resource budget is required")
        for key, value in self.budgets.items():
            if not isinstance(key, str) or not key.strip():
                raise GaifiaError("budget names must be non-empty strings")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                raise GaifiaError(f"invalid resource budget: {key}")
        if self.parent_state_digest is not None:
            digest = self.parent_state_digest
            if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
                raise GaifiaError("parent_state_digest must be a lowercase SHA-256 digest")

    @property
    def digest(self) -> str:
        return stable_digest({
            "run_id": self.run_id, "stage": self.stage.value,
            "curriculum_digest": self.curriculum_digest,
            "learner_version": self.learner_version,
            "evaluator_version": self.evaluator_version,
            "split_manifest_digest": self.split_manifest_digest,
            "configuration": dict(self.configuration), "seed": self.seed,
            "budgets": dict(self.budgets),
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
        if self.examples_evaluated < 0:
            raise GaifiaError("examples_evaluated cannot be negative")
        if len(self.held_out_split_digest) != 64 or len(self.report_digest) != 64:
            raise GaifiaError("gate evidence requires SHA-256 digests")
        if any(not isinstance(v, (int, float)) or isinstance(v, bool)
               for v in self.metrics.values()):
            raise GaifiaError("gate metrics must be numeric")


def evaluate_gate(gate: StageGate, evidence: GateEvidence) -> bool:
    """Return True only for complete, passed evidence; never infer missing metrics."""
    if evidence.gate_id != gate.gate_id:
        raise GaifiaError("gate evidence belongs to a different gate")
    if evidence.status is not GateStatus.PASSED:
        return False
    if evidence.examples_evaluated < gate.minimum_examples:
        return False
    if not evidence.hard_constraints_passed:
        return False
    if any(name not in evidence.metrics for name in gate.required_metrics):
        return False
    return True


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
