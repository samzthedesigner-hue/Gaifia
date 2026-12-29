"""G51: bounded non-local event-dependency discovery.

Unlike contiguous-window mining, G51 examines ordered endpoint pairs with one
or more intervening events. It proposes structural dependencies based only on
actor/action identity relations and separation, then evaluates a frozen
training-only vocabulary through G46's sealed protocol. These are correlations,
not causal claims.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Iterable

from .concept_discovery import ConceptObservation
from .core import BudgetExceeded, GaifiaError, ResourceBudget, stable_digest
from .experience_representation import ExperienceEpisode
from .representation_evaluation import (
    SealedRepresentationEvaluation, evaluate_representation_with_sealed_test,
)


@dataclass(frozen=True, slots=True, order=True)
class EventDependency:
    """Ordered endpoint relation with an exact intervening-event count."""
    actor_repeats: bool
    action_repeats: bool
    intervening_events: int

    def __post_init__(self) -> None:
        if not isinstance(self.actor_repeats, bool) or not isinstance(self.action_repeats, bool):
            raise GaifiaError("dependency identity relations must be boolean")
        if (isinstance(self.intervening_events, bool)
                or not isinstance(self.intervening_events, int)
                or self.intervening_events < 1):
            raise GaifiaError("non-local dependencies require at least one intervening event")


@dataclass(frozen=True, slots=True)
class DependencyResult:
    complete: bool
    evaluation: SealedRepresentationEvaluation | None
    dependencies: tuple[EventDependency, ...]
    training_digest: str
    validation_digest: str
    final_test_digest: str
    episodes_processed: int
    event_pairs_examined: int
    candidates_examined: int
    stop_reason: str | None = None


def _validate_partitions(train, validation, test) -> None:
    if not train or not validation or not test:
        raise GaifiaError("training, validation and final-test episodes are required")
    rows = (*train, *validation, *test)
    ids = [row.episode_id for row in rows]
    if len(ids) != len(set(ids)):
        raise GaifiaError("episode IDs must be globally disjoint across partitions")
    if not any(row.label for row in train) or not any(not row.label for row in train):
        raise GaifiaError("training episodes must contain positive and negative labels")
    for row in rows:
        if not isinstance(row, ExperienceEpisode):
            raise GaifiaError("all partitions must contain ExperienceEpisode records")
        for event in row.events:
            if not isinstance(event.actor, str) or not event.actor.strip():
                raise GaifiaError("event actors must be non-empty strings")
            if not isinstance(event.action, str) or not event.action.strip():
                raise GaifiaError("event actions must be non-empty strings")


def _mine(train, *, min_support: int, max_gap: int, max_dependencies: int,
          budget: ResourceBudget) -> tuple[EventDependency, ...]:
    support: Counter[EventDependency] = Counter()
    for episode in train:
        seen: set[EventDependency] = set()
        events = episode.events
        for left in range(len(events)):
            stop = min(len(events), left + max_gap + 2)
            for right in range(left + 2, stop):
                budget.consume_steps()
                a, b = events[left], events[right]
                seen.add(EventDependency(
                    a.actor == b.actor,
                    a.action == b.action,
                    right - left - 1,
                ))
        for candidate in seen:
            budget.consume_candidate()
            support[candidate] += 1
    ranked = sorted(
        (item for item, count in support.items() if count >= min_support),
        key=lambda item: (-support[item], item.intervening_events,
                          not item.actor_repeats, not item.action_repeats),
    )
    if len(ranked) > max_dependencies:
        raise BudgetExceeded("non-local dependency output limit reached")
    return tuple(ranked)


def _represent(episodes, dependencies):
    rows = []
    for episode in episodes:
        features = {}
        events = episode.events
        for dependency in dependencies:
            present = False
            for left in range(len(events)):
                right = left + dependency.intervening_events + 1
                if right >= len(events):
                    break
                a, b = events[left], events[right]
                if ((a.actor == b.actor) == dependency.actor_repeats
                        and (a.action == b.action) == dependency.action_repeats):
                    present = True
                    break
            key = stable_digest((dependency.actor_repeats,
                                 dependency.action_repeats,
                                 dependency.intervening_events))[:16]
            features["nonlocal_dependency_" + key] = present
        rows.append(ConceptObservation(episode.episode_id, episode.label, features))
    return tuple(rows)


def discover_nonlocal_event_dependencies(
    training: Iterable[ExperienceEpisode],
    validation: Iterable[ExperienceEpisode],
    final_test: Iterable[ExperienceEpisode],
    *,
    min_support: int = 2,
    max_gap: int = 4,
    max_dependencies: int = 128,
    budget: ResourceBudget | None = None,
) -> DependencyResult:
    """Discover separated-event identity dependencies without reading labels.

    max_gap counts intervening events (minimum one). The event order is retained;
    actor/action symbols are compared only for equality. Candidate relations are
    mined from training episodes only, then frozen for G46 evaluation.
    """
    if (isinstance(min_support, bool) or not isinstance(min_support, int)
            or min_support < 1 or isinstance(max_gap, bool)
            or not isinstance(max_gap, int) or max_gap < 1
            or isinstance(max_dependencies, bool)
            or not isinstance(max_dependencies, int) or max_dependencies < 1):
        raise GaifiaError("min_support, max_gap and max_dependencies must be positive integers")
    train, valid, test = tuple(training), tuple(validation), tuple(final_test)
    _validate_partitions(train, valid, test)
    active = budget or ResourceBudget()
    total_pairs = sum(max(0, len(row.events) * (len(row.events) - 1) // 2)
                      for row in (*train, *valid, *test))
    try:
        for row in (*train, *valid, *test):
            active.consume_candidate()
            active.consume_steps(len(row.events))
        dependencies = _mine(
            train, min_support=min_support, max_gap=max_gap,
            max_dependencies=max_dependencies, budget=active,
        )
        if not dependencies:
            return DependencyResult(
                False, None, (), stable_digest(train), stable_digest(valid),
                stable_digest(test), len(train) + len(valid) + len(test),
                total_pairs, active.candidates_used,
                "no recurring non-local dependency met the support threshold",
            )
        evaluation = evaluate_representation_with_sealed_test(
            _represent(train, dependencies), _represent(valid, dependencies),
            _represent(test, dependencies), budget=active,
        )
        return DependencyResult(
            evaluation.complete, evaluation, dependencies, stable_digest(train),
            stable_digest(valid), stable_digest(test),
            len(train) + len(valid) + len(test), total_pairs,
            active.candidates_used, evaluation.stop_reason,
        )
    except BudgetExceeded as exc:
        return DependencyResult(
            False, None, (), stable_digest(train), stable_digest(valid),
            stable_digest(test), 0, total_pairs, active.candidates_used, str(exc),
        )


__all__ = ["EventDependency", "DependencyResult",
           "discover_nonlocal_event_dependencies"]
