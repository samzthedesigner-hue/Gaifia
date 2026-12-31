"""G50: compose actor, action and temporal relations into event structures.

Each contiguous event window is abstracted by two independent first-occurrence
role maps (actor identity and action identity). The resulting pattern preserves
actor continuity, action repetition, cross-position role binding and order
without preserving literal names. Patterns are mined on training traces only.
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


@dataclass(frozen=True, slots=True)
class EventStructurePattern:
    """Canonical ordered window: (actor-role, action-role) per event."""
    relations: tuple[tuple[int, int], ...]

    def __post_init__(self) -> None:
        if len(self.relations) < 2:
            raise GaifiaError("event structures require at least two ordered events")
        actor_seen: set[int] = set()
        action_seen: set[int] = set()
        next_actor = next_action = 0
        for pair in self.relations:
            if not isinstance(pair, tuple) or len(pair) != 2:
                raise GaifiaError("each event relation must contain actor and action roles")
            actor, action = pair
            for role, seen, expected, dimension in (
                (actor, actor_seen, next_actor, "actor"),
                (action, action_seen, next_action, "action"),
            ):
                if isinstance(role, bool) or not isinstance(role, int) or role < 0:
                    raise GaifiaError(f"{dimension} roles must be non-negative integers")
                if role not in seen:
                    if role != expected:
                        raise GaifiaError(f"{dimension} roles must follow first-occurrence order")
                    seen.add(role)
                    if dimension == "actor":
                        next_actor += 1
                    else:
                        next_action += 1


@dataclass(frozen=True, slots=True)
class EventStructureResult:
    complete: bool
    evaluation: SealedRepresentationEvaluation | None
    patterns: tuple[EventStructurePattern, ...]
    training_digest: str
    validation_digest: str
    final_test_digest: str
    episodes_processed: int
    events_processed: int
    candidates_examined: int
    stop_reason: str | None = None


def canonical_event_structure(
    events: Iterable[object],
) -> EventStructurePattern:
    """Canonicalize event actor/action identities while retaining event order."""
    actor_roles: dict[str, int] = {}
    action_roles: dict[str, int] = {}
    relations = []
    for event in events:
        actor = getattr(event, "actor", None)
        action = getattr(event, "action", None)
        if not isinstance(actor, str) or not actor.strip():
            raise GaifiaError("event actors must be non-empty strings")
        if not isinstance(action, str) or not action.strip():
            raise GaifiaError("event actions must be non-empty strings")
        if actor not in actor_roles:
            actor_roles[actor] = len(actor_roles)
        if action not in action_roles:
            action_roles[action] = len(action_roles)
        relations.append((actor_roles[actor], action_roles[action]))
    return EventStructurePattern(tuple(relations))


def _validate_partitions(
    train: tuple[ExperienceEpisode, ...],
    validation: tuple[ExperienceEpisode, ...],
    test: tuple[ExperienceEpisode, ...],
) -> None:
    if not train or not validation or not test:
        raise GaifiaError("training, validation and final-test episodes are required")
    all_rows = (*train, *validation, *test)
    ids = [row.episode_id for row in all_rows]
    if len(ids) != len(set(ids)):
        raise GaifiaError("episode IDs must be globally disjoint across partitions")
    if not any(row.label for row in train) or not any(not row.label for row in train):
        raise GaifiaError("training episodes must contain positive and negative labels")


def _mine_patterns(
    training: tuple[ExperienceEpisode, ...], *, min_support: int,
    max_length: int, max_patterns: int, budget: ResourceBudget,
) -> tuple[EventStructurePattern, ...]:
    support: Counter[tuple[tuple[int, int], ...]] = Counter()
    for episode in training:
        events = episode.events
        observed: set[tuple[tuple[int, int], ...]] = set()
        for width in range(2, min(max_length, len(events)) + 1):
            for start in range(len(events) - width + 1):
                budget.consume_steps()
                observed.add(canonical_event_structure(events[start:start + width]).relations)
        for pattern in observed:
            budget.consume_candidate()
            support[pattern] += 1
    ranked = [(pattern, count) for pattern, count in support.items()
              if count >= min_support]
    ranked.sort(key=lambda item: (-item[1], len(item[0]), item[0]))
    if len(ranked) > max_patterns:
        raise BudgetExceeded("event-structure output limit reached")
    return tuple(EventStructurePattern(pattern) for pattern, _ in ranked)


def _represent(
    episodes: tuple[ExperienceEpisode, ...],
    patterns: tuple[EventStructurePattern, ...],
) -> tuple[ConceptObservation, ...]:
    rows = []
    for episode in episodes:
        features = {}
        for pattern in patterns:
            width = len(pattern.relations)
            present = any(
                canonical_event_structure(episode.events[start:start + width]).relations
                == pattern.relations
                for start in range(len(episode.events) - width + 1)
            )
            features["event_structure_" + stable_digest(pattern.relations)[:16]] = present
        rows.append(ConceptObservation(episode.episode_id, episode.label, features))
    return tuple(rows)


def discover_compositional_event_structures(
    training: Iterable[ExperienceEpisode],
    validation: Iterable[ExperienceEpisode],
    final_test: Iterable[ExperienceEpisode],
    *,
    min_support: int = 2,
    max_length: int = 4,
    max_patterns: int = 128,
    budget: ResourceBudget | None = None,
) -> EventStructureResult:
    """Mine joint actor/action/order invariants, then evaluate sealed transfer.

    Labels are not consulted during pattern mining. Actor and action names are
    independently canonicalized, while event order and cross-event equality
    relationships are retained. Only training episodes define the vocabulary.
    """
    if min_support < 1 or max_length < 2 or max_patterns < 1:
        raise GaifiaError("pattern limits must be positive (max_length >= 2)")
    train, valid, test = tuple(training), tuple(validation), tuple(final_test)
    _validate_partitions(train, valid, test)
    active = budget or ResourceBudget()
    total_events = sum(len(row.events) for row in (*train, *valid, *test))
    try:
        for episode in (*train, *valid, *test):
            active.consume_candidate()
            active.consume_steps(len(episode.events))
        patterns = _mine_patterns(
            train, min_support=min_support, max_length=max_length,
            max_patterns=max_patterns, budget=active,
        )
        if not patterns:
            return EventStructureResult(
                False, None, (), stable_digest(train), stable_digest(valid),
                stable_digest(test), len(train) + len(valid) + len(test),
                total_events, active.candidates_used,
                "no recurring joint actor/action/order structure met the support threshold",
            )
        evaluation = evaluate_representation_with_sealed_test(
            _represent(train, patterns), _represent(valid, patterns),
            _represent(test, patterns), budget=active,
        )
        return EventStructureResult(
            evaluation.complete, evaluation, patterns, stable_digest(train),
            stable_digest(valid), stable_digest(test),
            len(train) + len(valid) + len(test), total_events,
            active.candidates_used, evaluation.stop_reason,
        )
    except BudgetExceeded as exc:
        return EventStructureResult(
            False, None, (), stable_digest(train), stable_digest(valid),
            stable_digest(test), 0, total_events, active.candidates_used, str(exc),
        )


__all__ = [
    "EventStructurePattern", "EventStructureResult", "canonical_event_structure",
    "discover_compositional_event_structures",
]
