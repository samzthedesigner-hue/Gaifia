"""G45: bounded construction and evaluation of derived representations.

G45 builds explicit pairwise relations from typed structured observations,
then compares the original and derived feature spaces on disjoint entities.
It is a proposal mechanism, not raw-language parsing or semantic promotion.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from typing import Iterable

from .concept_discovery import (
    ConceptDiscoveryResult, ConceptObservation, discover_concept_dimensions,
)
from .core import (
    BudgetExceeded, CognitiveRecord, GaifiaError, Provenance, ResourceBudget,
    stable_digest,
)
from .persistent_store import PersistentCognitiveStore


@dataclass(frozen=True, slots=True)
class DerivedFeature:
    name: str
    left_feature: str
    operator: str
    right_feature: str

    def evaluate(self, row: ConceptObservation) -> bool:
        left, right = row.features[self.left_feature], row.features[self.right_feature]
        if self.operator == "equal":
            return type(left) is type(right) and left == right
        if self.operator == "less_than":
            return type(left) is type(right) and type(left) in (int, float) and left < right
        if self.operator == "greater_than":
            return type(left) is type(right) and type(left) in (int, float) and left > right
        raise GaifiaError(f"unsupported derived feature operator: {self.operator}")


@dataclass(frozen=True, slots=True)
class RepresentationEvaluation:
    representation_id: str
    derived_features: tuple[DerivedFeature, ...]
    discovery: ConceptDiscoveryResult
    complexity: int


@dataclass(frozen=True, slots=True)
class RepresentationConstructionResult:
    complete: bool
    evaluations: tuple[RepresentationEvaluation, ...]
    selected_representation_id: str | None
    candidates_constructed: int
    steps_used: int
    stop_reason: str | None = None

    @property
    def selected(self) -> RepresentationEvaluation | None:
        return next((item for item in self.evaluations
                     if item.representation_id == self.selected_representation_id), None)


def _validate_schema(rows: tuple[ConceptObservation, ...]) -> tuple[str, ...]:
    if not rows:
        raise GaifiaError("representation construction requires observations")
    names = tuple(sorted(rows[0].features))
    if not names:
        raise GaifiaError("observations require features")
    for row in rows:
        if tuple(sorted(row.features)) != names:
            raise GaifiaError("all observations must share the same feature schema")
    return names


def _derive_features(names: tuple[str, ...], train: tuple[ConceptObservation, ...],
                     budget: ResourceBudget, max_features: int
                     ) -> tuple[DerivedFeature, ...]:
    derived: list[DerivedFeature] = []
    for left_name, right_name in combinations(names, 2):
        left_type = type(train[0].features[left_name])
        right_type = type(train[0].features[right_name])
        if left_type is not right_type:
            continue
        operators = ["equal"]
        if left_type in (int, float) and left_type is not bool:
            operators.extend(("less_than", "greater_than"))
        for operator in operators:
            budget.consume_candidate()
            budget.consume_steps()
            digest = stable_digest((left_name, operator, right_name))[:12]
            if len(derived) >= max_features:
                raise BudgetExceeded("derived representation feature limit reached")
            derived.append(DerivedFeature(
                f"g45_relation_{digest}", left_name, operator, right_name))
    return tuple(derived)


def _augment(rows: tuple[ConceptObservation, ...],
             derived: tuple[DerivedFeature, ...]
             ) -> tuple[ConceptObservation, ...]:
    return tuple(ConceptObservation(
        row.entity_id, row.label,
        {**row.features, **{feature.name: feature.evaluate(row)
                            for feature in derived}},
    ) for row in rows)


def construct_and_evaluate_representations(
    training: Iterable[ConceptObservation],
    heldout: Iterable[ConceptObservation],
    *,
    budget: ResourceBudget | None = None,
    max_derived_features: int = 100,
    max_hypotheses_per_representation: int = 100,
) -> RepresentationConstructionResult:
    """Compare original and pairwise-derived feature representations.

    Pairwise relations are generated from the training schema, applied
    identically to held-out observations, and evaluated by the G41 learner.
    A representation is selectable only when its search completed and at
    least one hypothesis generalized exactly to held-out entities.
    """
    if max_derived_features < 1 or max_hypotheses_per_representation < 1:
        raise GaifiaError("representation and hypothesis limits must be positive")
    train, test = tuple(training), tuple(heldout)
    # G41 enforces label balance, unique IDs, disjoint partitions and type checks.
    names = _validate_schema(train)
    _validate_schema(test)
    if set(row.entity_id for row in train) & set(row.entity_id for row in test):
        raise GaifiaError("training and held-out entity IDs must be disjoint")
    active = budget or ResourceBudget()
    evaluations: list[RepresentationEvaluation] = []
    constructed = 0
    try:
        base = discover_concept_dimensions(
            train, test, budget=active,
            max_hypotheses=max_hypotheses_per_representation)
        evaluations.append(RepresentationEvaluation(
            "original", (), base, 0))
        derived = _derive_features(names, train, active, max_derived_features)
        constructed = len(derived)
        if derived:
            augmented_train, augmented_test = _augment(train, derived), _augment(test, derived)
            relational = discover_concept_dimensions(
                augmented_train, augmented_test, budget=active,
                max_hypotheses=max_hypotheses_per_representation)
            evaluations.append(RepresentationEvaluation(
                "pairwise_relational", derived, relational, len(derived)))
    except BudgetExceeded as exc:
        selected = _select(evaluations)
        return RepresentationConstructionResult(
            False, tuple(evaluations), selected, constructed,
            active.steps_used, str(exc))

    incomplete = [item for item in evaluations if not item.discovery.complete]
    selected = _select(evaluations)
    return RepresentationConstructionResult(
        not incomplete, tuple(evaluations), selected, constructed,
        active.steps_used,
        "one or more representation evaluations were incomplete"
        if incomplete else (None if selected else
                            "no tested representation generalized exactly"))


def _select(evaluations: list[RepresentationEvaluation]) -> str | None:
    eligible = [item for item in evaluations
                if item.discovery.complete and item.discovery.hypotheses]
    if not eligible:
        return None
    eligible.sort(key=lambda item: (
        item.complexity,
        min(len(hypothesis.condition.feature)
            + len(hypothesis.condition.operator)
            + len(repr(hypothesis.condition.value))
            for hypothesis in item.discovery.hypotheses),
        item.representation_id,
    ))
    return eligible[0].representation_id


def persist_representation_proposal(
    result: RepresentationConstructionResult,
    store: PersistentCognitiveStore,
    *,
    source_id: str,
    task_family: str,
) -> str:
    """Persist a completed, held-out-tested proposal without promoting it."""
    if not source_id.strip() or not task_family.strip():
        raise GaifiaError("proposal provenance requires source_id and task_family")
    selected = result.selected
    if not result.complete or selected is None:
        raise GaifiaError("only complete evidence-tested representations can be proposed")
    hypotheses = selected.discovery.hypotheses
    if not hypotheses:
        raise GaifiaError("selected representation has no successful hypotheses")
    payload = {
        "schema": 1,
        "task_family": task_family,
        "representation_id": selected.representation_id,
        "derived_features": [
            {
                "name": item.name,
                "left_feature": item.left_feature,
                "operator": item.operator,
                "right_feature": item.right_feature,
            } for item in selected.derived_features
        ],
        "hypotheses": [
            {
                "condition": {
                    "feature": item.condition.feature,
                    "operator": item.condition.operator,
                    "value": item.condition.value,
                },
                "training_positive_ids": list(item.training_positive_ids),
                "training_negative_ids": list(item.training_negative_ids),
                "heldout_positive_ids": list(item.heldout_positive_ids),
                "heldout_negative_ids": list(item.heldout_negative_ids),
                "training_digest": item.training_digest,
                "heldout_digest": item.heldout_digest,
            } for item in hypotheses
        ],
        "evidence": "disjoint held-out examples; caller attests provenance",
        "promotion": "not_authorized",
        "execution": "not_authorized",
    }
    digest = stable_digest(payload)
    record_id = "representation:g45:" + digest
    existing = store.get(record_id)
    if existing is not None:
        return record_id
    store.add(CognitiveRecord(
        record_id=record_id,
        kind="representation_candidate",
        payload=payload,
        provenance=Provenance(source_id, "g45_representation_construction",
                              revision="1"),
    ))
    return record_id


__all__ = [
    "DerivedFeature", "RepresentationConstructionResult",
    "RepresentationEvaluation", "construct_and_evaluate_representations",
    "persist_representation_proposal",
]
