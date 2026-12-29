"""G53: intervention-paired counterfactual sensitivity experiments.

G53 evaluates whether a training-discovered non-local event relation changes
between matched control/treatment traces when an explicitly randomized
intervention is applied, and whether that relation change predicts an observed
outcome change. It distinguishes randomized intervention evidence from
observational association but does not identify causal mediation or prove
causality without additional assumptions.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .concept_discovery import ConceptObservation
from .core import BudgetExceeded, GaifiaError, ResourceBudget, stable_digest
from .experience_representation import ExperienceEpisode
from .nonlocal_event_dependencies import EventDependency, _has_dependency if False else EventDependency
from .nonlocal_event_dependencies import _mine
from .representation_evaluation import (
    SealedRepresentationEvaluation, evaluate_representation_with_sealed_test,
)


@dataclass(frozen=True, slots=True)
class InterventionPair:
    pair_id: str
    intervention_id: str
    control: ExperienceEpisode
    treated: ExperienceEpisode
    randomized: bool

    def __post_init__(self) -> None:
        if not self.pair_id.strip() or not self.intervention_id.strip():
            raise GaifiaError("pair and intervention IDs must be non-empty")
        if not isinstance(self.control, ExperienceEpisode) or not isinstance(self.treated, ExperienceEpisode):
            raise GaifiaError("control and treated arms must be experience episodes")
        if not isinstance(self.randomized, bool):
            raise GaifiaError("randomized must be boolean")
        if self.control.episode_id == self.treated.episode_id:
            raise GaifiaError("control and treated episode IDs must differ")


@dataclass(frozen=True, slots=True)
class InterventionEvidence:
    dependency: EventDependency
    changed_relation_pair_ids: tuple[str, ...]
    unchanged_relation_pair_ids: tuple[str, ...]
    outcome_changed_pair_ids: tuple[str, ...]
    outcome_unchanged_pair_ids: tuple[str, ...]
    true_positive_pair_ids: tuple[str, ...]
    false_positive_pair_ids: tuple[str, ...]
    true_negative_pair_ids: tuple[str, ...]
    false_negative_pair_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class InterventionSensitivityResult:
    complete: bool
    intervention_id: str
    evaluation: SealedRepresentationEvaluation | None
    selected_dependency: EventDependency | None
    evidence: tuple[InterventionEvidence, ...]
    training_digest: str
    validation_digest: str
    final_test_digest: str
    pairs_processed: int
    stop_reason: str | None = None


def _validate_partitions(train, valid, test):
    if not train or not valid or not test:
        raise GaifiaError("training, validation and final-test intervention pairs are required")
    all_pairs = (*train, *valid, *test)
    if any(not isinstance(pair, InterventionPair) for pair in all_pairs):
        raise GaifiaError("all intervention partitions must contain InterventionPair records")
    pair_ids = [pair.pair_id for pair in all_pairs]
    episode_ids = [episode.episode_id for pair in all_pairs
                   for episode in (pair.control, pair.treated)]
    if len(pair_ids) != len(set(pair_ids)):
        raise GaifiaError("pair IDs must be globally disjoint across partitions")
    if len(episode_ids) != len(set(episode_ids)):
        raise GaifiaError("episode IDs must be globally disjoint across all intervention arms")
    intervention_ids = {pair.intervention_id for pair in all_pairs}
    if len(intervention_ids) != 1:
        raise GaifiaError("all partitions must evaluate the same intervention_id")
    if any(not pair.randomized for pair in all_pairs):
        raise GaifiaError("G53 requires an explicit randomized-assignment attestation")
    if any(not isinstance(event.actor, str) or not event.actor.strip()
           or not isinstance(event.action, str) or not event.action.strip()
           for pair in all_pairs for arm in (pair.control, pair.treated)
           for event in arm.events):
        raise GaifiaError("event actors and actions must be non-empty strings")
    for partition in (train, valid, test):
        outcomes = {pair.control.label != pair.treated.label for pair in partition}
        if outcomes != {False, True}:
            raise GaifiaError("each partition must contain changed and unchanged outcomes")


def _has(episode: ExperienceEpisode, dep: EventDependency) -> bool:
    events = episode.events
    for left in range(len(events)):
        right = left + dep.intervening_events + 1
        if right >= len(events):
            break
        a, b = events[left], events[right]
        if ((a.actor == b.actor) == dep.actor_repeats
                and (a.action == b.action) == dep.action_repeats):
            return True
    return False


def _relation_changed(pair: InterventionPair, dep: EventDependency) -> bool:
    return _has(pair.control, dep) != _has(pair.treated, dep)


def _rows(pairs, dependencies):
    observations = []
    for pair in pairs:
        outcome_changed = pair.control.label != pair.treated.label
        features = {
            "intervention_relation_" + stable_digest((
                dep.actor_repeats, dep.action_repeats,
                dep.intervening_events))[:20]: _relation_changed(pair, dep)
            for dep in dependencies
        }
        observations.append(ConceptObservation(pair.pair_id, outcome_changed, features))
    return tuple(observations)


def _evidence(pairs, dep):
    tp, fp, tn, fn, changed, unchanged, outcome_changed, outcome_unchanged = ([] for _ in range(8))
    for pair in pairs:
        relation_changed = _relation_changed(pair, dep)
        effect = pair.control.label != pair.treated.label
        (changed if relation_changed else unchanged).append(pair.pair_id)
        (outcome_changed if effect else outcome_unchanged).append(pair.pair_id)
        if relation_changed and effect:
            tp.append(pair.pair_id)
        elif relation_changed:
            fp.append(pair.pair_id)
        elif effect:
            fn.append(pair.pair_id)
        else:
            tn.append(pair.pair_id)
    return InterventionEvidence(
        dep, tuple(changed), tuple(unchanged), tuple(outcome_changed),
        tuple(outcome_unchanged), tuple(tp), tuple(fp), tuple(tn), tuple(fn),
    )


def evaluate_intervention_sensitivity(
    training: Iterable[InterventionPair],
    validation: Iterable[InterventionPair],
    final_test: Iterable[InterventionPair],
    *,
    min_support: int = 2,
    max_gap: int = 4,
    max_dependencies: int = 128,
    budget: ResourceBudget | None = None,
) -> InterventionSensitivityResult:
    """Test intervention-induced relation changes with train/validation/test isolation.

    Randomized assignment is a caller attestation, not independently verified.
    A selected relation is evidence of intervention sensitivity associated with
    outcome change; it is not a proven mediator or causal mechanism.
    """
    if (isinstance(min_support, bool) or not isinstance(min_support, int)
            or min_support < 1 or isinstance(max_gap, bool)
            or not isinstance(max_gap, int) or max_gap < 1
            or isinstance(max_dependencies, bool)
            or not isinstance(max_dependencies, int) or max_dependencies < 1):
        raise GaifiaError("support and search limits must be positive integers")
    train, valid, test = tuple(training), tuple(validation), tuple(final_test)
    _validate_partitions(train, valid, test)
    intervention_id = train[0].intervention_id
    train_digest, valid_digest, test_digest = (
        stable_digest(train), stable_digest(valid), stable_digest(test)
    )
    active = budget or ResourceBudget()
    try:
        for pair in (*train, *valid, *test):
            active.consume_candidate()
            active.consume_steps(len(pair.control.events) + len(pair.treated.events))
        training_arms = tuple(arm for pair in train for arm in (pair.control, pair.treated))
        dependencies = _mine(
            training_arms, min_support=min_support, max_gap=max_gap,
            max_dependencies=max_dependencies, budget=active,
        )
        if not dependencies:
            return InterventionSensitivityResult(
                False, intervention_id, None, None, (), train_digest,
                valid_digest, test_digest, len(train) + len(valid) + len(test),
                "no recurring non-local relation found in training arms",
            )
        for dep in dependencies:
            active.consume_candidate()
        evaluation = evaluate_representation_with_sealed_test(
            _rows(train, dependencies), _rows(valid, dependencies),
            _rows(test, dependencies), budget=active,
        )
        selected = None
        if evaluation.complete and evaluation.condition is not None:
            selected = next((dep for dep in dependencies
                             if ("intervention_relation_" + stable_digest((
                                 dep.actor_repeats, dep.action_repeats,
                                 dep.intervening_events))[:20])
                             == evaluation.condition.feature
                             and evaluation.condition.operator == "eq"
                             and evaluation.condition.value is True), None)
        records = tuple(_evidence(train, dep) for dep in dependencies)
        if not evaluation.complete or selected is None:
            return InterventionSensitivityResult(
                False, intervention_id, evaluation, None, records,
                train_digest, valid_digest, test_digest,
                len(train) + len(valid) + len(test),
                evaluation.stop_reason or "validation did not select a positive relation-change hypothesis",
            )
        return InterventionSensitivityResult(
            True, intervention_id, evaluation, selected, records,
            train_digest, valid_digest, test_digest,
            len(train) + len(valid) + len(test), evaluation.stop_reason,
        )
    except BudgetExceeded as exc:
        return InterventionSensitivityResult(
            False, intervention_id, None, None, (), train_digest,
            valid_digest, test_digest, 0, str(exc),
        )


__all__ = [
    "InterventionPair", "InterventionEvidence", "InterventionSensitivityResult",
    "evaluate_intervention_sensitivity",
]
