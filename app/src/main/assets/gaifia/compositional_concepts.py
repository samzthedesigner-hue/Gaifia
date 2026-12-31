"""G44: bounded construction of compositional concepts from feature evidence.

G44 extends G41 beyond isolated feature tests. It searches conjunctions of
typed conditions, keeps the search deterministic and budgeted, and only
proposes hypotheses that generalize to a disjoint held-out partition. It does
not infer features from raw language or promote concepts into active memory.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from typing import Iterable

from .concept_discovery import (
    ConceptObservation, FeatureCondition, _conditions, _validate_partition,
)
from .core import BudgetExceeded, ResourceBudget, stable_digest


@dataclass(frozen=True, slots=True)
class ConceptConjunction:
    conditions: tuple[FeatureCondition, ...]

    def __post_init__(self) -> None:
        if not self.conditions:
            raise ValueError("a compositional concept needs at least one condition")
        keys = [_condition_key(item) for item in self.conditions]
        if keys != sorted(keys) or len(keys) != len(set(keys)):
            raise ValueError("concept conditions must be unique and canonically ordered")

    def matches(self, observation: ConceptObservation) -> bool:
        return all(condition.matches(observation) for condition in self.conditions)


@dataclass(frozen=True, slots=True)
class CompositionalConceptHypothesis:
    concept: ConceptConjunction
    training_positive_ids: tuple[str, ...]
    training_negative_ids: tuple[str, ...]
    heldout_positive_ids: tuple[str, ...]
    heldout_negative_ids: tuple[str, ...]
    false_positive_ids: tuple[str, ...]
    false_negative_ids: tuple[str, ...]
    training_digest: str
    heldout_digest: str

    @property
    def heldout_exact(self) -> bool:
        return not self.false_positive_ids and not self.false_negative_ids


@dataclass(frozen=True, slots=True)
class CompositionalDiscoveryResult:
    complete: bool
    hypotheses: tuple[CompositionalConceptHypothesis, ...]
    rejected: tuple[CompositionalConceptHypothesis, ...]
    candidates_examined: int
    steps_used: int
    stop_reason: str | None = None


def _condition_key(condition: FeatureCondition) -> tuple[str, str, str, str]:
    return (condition.feature, condition.operator,
            type(condition.value).__name__, repr(condition.value))


def discover_compositional_concepts(
    training: Iterable[ConceptObservation],
    heldout: Iterable[ConceptObservation],
    *,
    budget: ResourceBudget | None = None,
    max_terms: int = 3,
    max_hypotheses: int = 100,
) -> CompositionalDiscoveryResult:
    """Search conjunctions of up to max_terms typed conditions.

    A candidate must exactly separate both training and held-out entities.
    Search truncation is explicit and never reported as a complete negative
    result. Returned hypotheses retain the entity IDs and partition digests
    needed for independent review.
    """
    if max_terms < 1 or max_hypotheses < 1:
        raise ValueError("max_terms and max_hypotheses must be positive")
    train, test = tuple(training), tuple(heldout)
    _validate_partition(train, test)
    active_budget = budget or ResourceBudget()
    accepted: list[CompositionalConceptHypothesis] = []
    rejected: list[CompositionalConceptHypothesis] = []
    accepted_keys: set[tuple] = set()
    examined = 0
    train_digest, test_digest = stable_digest(train), stable_digest(test)

    try:
        atoms = tuple(sorted(_conditions(train, active_budget), key=_condition_key))
        for size in range(1, min(max_terms, len(atoms)) + 1):
            for chosen in combinations(atoms, size):
                key = tuple(_condition_key(item) for item in chosen)
                # A conjunction containing an already-generalizing simpler
                # conjunction adds no explanatory value and is redundant.
                if any(existing < frozenset(key) for existing in accepted_keys):
                    continue
                active_budget.consume_candidate()
                active_budget.consume_steps()
                examined += 1
                concept = ConceptConjunction(tuple(chosen))
                train_fp = tuple(row.entity_id for row in train
                                 if concept.matches(row) and not row.label)
                train_fn = tuple(row.entity_id for row in train
                                 if not concept.matches(row) and row.label)
                if train_fp or train_fn:
                    continue
                test_fp = tuple(row.entity_id for row in test
                                if concept.matches(row) and not row.label)
                test_fn = tuple(row.entity_id for row in test
                                if not concept.matches(row) and row.label)
                hypothesis = CompositionalConceptHypothesis(
                    concept,
                    tuple(row.entity_id for row in train if row.label),
                    tuple(row.entity_id for row in train if not row.label),
                    tuple(row.entity_id for row in test if row.label),
                    tuple(row.entity_id for row in test if not row.label),
                    test_fp, test_fn, train_digest, test_digest,
                )
                if hypothesis.heldout_exact:
                    accepted.append(hypothesis)
                    accepted_keys.add(frozenset(key))
                else:
                    rejected.append(hypothesis)
                if len(accepted) + len(rejected) >= max_hypotheses:
                    return CompositionalDiscoveryResult(
                        False, tuple(accepted), tuple(rejected), examined,
                        active_budget.steps_used,
                        "hypothesis output limit reached before search completion")
    except BudgetExceeded as exc:
        return CompositionalDiscoveryResult(
            False, tuple(accepted), tuple(rejected), examined,
            active_budget.steps_used, str(exc))

    accepted.sort(key=lambda row: (
        len(row.concept.conditions),
        tuple(_condition_key(item) for item in row.concept.conditions)))
    rejected.sort(key=lambda row: (
        len(row.concept.conditions),
        tuple(_condition_key(item) for item in row.concept.conditions)))
    return CompositionalDiscoveryResult(
        True, tuple(accepted), tuple(rejected), examined,
        active_budget.steps_used,
        None if accepted else "no compositional condition generalized exactly")


__all__ = [
    "CompositionalConceptHypothesis", "CompositionalDiscoveryResult",
    "ConceptConjunction", "discover_compositional_concepts",
]
