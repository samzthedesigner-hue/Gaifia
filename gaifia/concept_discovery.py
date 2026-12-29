"""G41: bounded contrastive discovery of explicit concept dimensions.

This learner proposes simple typed feature conditions that distinguish a
labelled concept from contrast cases. It operates on structured observations,
not raw language, and requires a disjoint held-out set before proposing a
candidate. It does not promote concepts into active knowledge automatically.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Iterable

from .core import BudgetExceeded, GaifiaError, ResourceBudget, stable_digest


Scalar = str | int | float | bool


@dataclass(frozen=True, slots=True)
class ConceptObservation:
    entity_id: str
    label: bool
    features: dict[str, Scalar]

    def __post_init__(self) -> None:
        if not self.entity_id.strip():
            raise GaifiaError("concept observation requires an entity ID")
        if not isinstance(self.label, bool):
            raise GaifiaError("concept label must be boolean")
        if not self.features:
            raise GaifiaError("concept observation requires at least one feature")
        for name, value in self.features.items():
            if not isinstance(name, str) or not name.strip():
                raise GaifiaError("feature names must be non-empty strings")
            if isinstance(value, float) and not math.isfinite(value):
                raise GaifiaError("numeric feature values must be finite")
            if not isinstance(value, (str, int, float, bool)):
                raise GaifiaError("features must be scalar typed values")


@dataclass(frozen=True, slots=True)
class FeatureCondition:
    feature: str
    operator: str
    value: Scalar

    def matches(self, observation: ConceptObservation) -> bool:
        if self.feature not in observation.features:
            return False
        actual = observation.features[self.feature]
        if self.operator == "eq":
            return type(actual) is type(self.value) and actual == self.value
        if self.operator in {"ge", "lt"}:
            if (type(actual) not in (int, float)
                    or type(self.value) not in (int, float)):
                return False
            return actual >= self.value if self.operator == "ge" else actual < self.value
        raise GaifiaError(f"unsupported feature operator: {self.operator}")


@dataclass(frozen=True, slots=True)
class ConceptHypothesis:
    condition: FeatureCondition
    training_positive_ids: tuple[str, ...]
    training_negative_ids: tuple[str, ...]
    heldout_positive_ids: tuple[str, ...]
    heldout_negative_ids: tuple[str, ...]
    heldout_false_positive_ids: tuple[str, ...]
    heldout_false_negative_ids: tuple[str, ...]
    training_digest: str
    heldout_digest: str

    @property
    def heldout_exact(self) -> bool:
        return not self.heldout_false_positive_ids and not self.heldout_false_negative_ids


@dataclass(frozen=True, slots=True)
class ConceptDiscoveryResult:
    complete: bool
    hypotheses: tuple[ConceptHypothesis, ...]
    rejected: tuple[ConceptHypothesis, ...]
    candidates_examined: int
    steps_used: int
    stop_reason: str | None = None


def _validate_partition(training: tuple[ConceptObservation, ...],
                        heldout: tuple[ConceptObservation, ...]) -> None:
    if not training or not heldout:
        raise GaifiaError("training and held-out observations are both required")
    train_ids = [row.entity_id for row in training]
    heldout_ids = [row.entity_id for row in heldout]
    if len(train_ids) != len(set(train_ids)) or len(heldout_ids) != len(set(heldout_ids)):
        raise GaifiaError("entity IDs must be unique within each partition")
    if set(train_ids) & set(heldout_ids):
        raise GaifiaError("training and held-out entity IDs must be disjoint")
    if not any(row.label for row in training) or not any(not row.label for row in training):
        raise GaifiaError("training partition must contain positive and negative examples")
    if not any(row.label for row in heldout) or not any(not row.label for row in heldout):
        raise GaifiaError("held-out partition must contain positive and negative examples")

    feature_names = set(training[0].features)
    if any(set(row.features) != feature_names for row in (*training, *heldout)):
        raise GaifiaError("all observations must provide the same feature names")
    for name in feature_names:
        types = {type(row.features[name]) for row in (*training, *heldout)}
        if len(types) != 1:
            raise GaifiaError(f"feature {name} has inconsistent value types")


def _conditions(training: tuple[ConceptObservation, ...],
                budget: ResourceBudget) -> tuple[FeatureCondition, ...]:
    conditions = []
    for feature in sorted(training[0].features):
        values = [row.features[feature] for row in training]
        distinct = sorted(set(values), key=lambda value: (type(value).__name__, repr(value)))
        for value in distinct:
            budget.consume_candidate()
            conditions.append(FeatureCondition(feature, "eq", value))
        if type(values[0]) in (int, float) and type(values[0]) is not bool:
            numeric = sorted(set(float(value) for value in values))
            for left, right in zip(numeric, numeric[1:]):
                threshold = (left + right) / 2.0
                budget.consume_candidate(2)
                conditions.append(FeatureCondition(feature, "ge", threshold))
                conditions.append(FeatureCondition(feature, "lt", threshold))
    return tuple(conditions)


def discover_concept_dimensions(
    training: Iterable[ConceptObservation],
    heldout: Iterable[ConceptObservation],
    *,
    budget: ResourceBudget | None = None,
    max_hypotheses: int = 100,
) -> ConceptDiscoveryResult:
    """Discover simple feature conditions and verify them on disjoint entities.

    A proposal must perfectly separate the supplied training set and the
    supplied held-out set. All tested hypotheses, including held-out failures,
    remain visible in the result. The search is deterministic and budgeted.
    """
    if max_hypotheses < 1:
        raise GaifiaError("max_hypotheses must be positive")
    train, test = tuple(training), tuple(heldout)
    _validate_partition(train, test)
    active_budget = budget or ResourceBudget()
    accepted, rejected = [], []
    examined = 0
    train_digest = stable_digest(train)
    test_digest = stable_digest(test)
    try:
        for condition in _conditions(train, active_budget):
            active_budget.consume_steps()
            examined += 1
            train_fp = tuple(row.entity_id for row in train
                             if condition.matches(row) and not row.label)
            train_fn = tuple(row.entity_id for row in train
                             if not condition.matches(row) and row.label)
            if train_fp or train_fn:
                continue
            test_fp = tuple(row.entity_id for row in test
                            if condition.matches(row) and not row.label)
            test_fn = tuple(row.entity_id for row in test
                            if not condition.matches(row) and row.label)
            hypothesis = ConceptHypothesis(
                condition=condition,
                training_positive_ids=tuple(row.entity_id for row in train if row.label),
                training_negative_ids=tuple(row.entity_id for row in train if not row.label),
                heldout_positive_ids=tuple(row.entity_id for row in test if row.label),
                heldout_negative_ids=tuple(row.entity_id for row in test if not row.label),
                heldout_false_positive_ids=test_fp,
                heldout_false_negative_ids=test_fn,
                training_digest=train_digest,
                heldout_digest=test_digest,
            )
            if hypothesis.heldout_exact:
                accepted.append(hypothesis)
            else:
                rejected.append(hypothesis)
            if len(accepted) + len(rejected) >= max_hypotheses:
                return ConceptDiscoveryResult(
                    False, tuple(accepted), tuple(rejected), examined,
                    active_budget.steps_used,
                    "hypothesis output limit reached before search completion")
    except BudgetExceeded as exc:
        return ConceptDiscoveryResult(
            False, tuple(accepted), tuple(rejected), examined,
            active_budget.steps_used, str(exc))
    accepted.sort(key=lambda row: (
        row.condition.feature, row.condition.operator,
        type(row.condition.value).__name__, repr(row.condition.value)))
    rejected.sort(key=lambda row: (
        row.condition.feature, row.condition.operator,
        type(row.condition.value).__name__, repr(row.condition.value)))
    return ConceptDiscoveryResult(
        True, tuple(accepted), tuple(rejected), examined,
        active_budget.steps_used,
        None if accepted else "no condition generalized exactly to held-out examples")


__all__ = [
    "ConceptDiscoveryResult", "ConceptHypothesis", "ConceptObservation",
    "FeatureCondition", "discover_concept_dimensions",
]
