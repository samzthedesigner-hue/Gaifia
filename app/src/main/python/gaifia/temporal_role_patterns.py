"""G49: induce symbol-invariant temporal role patterns from event streams.

Action tokens are replaced by first-occurrence role indices inside each
contiguous window. This preserves equality/repetition structure while
abstracting away literal symbol names.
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
class TemporalRolePattern:
    roles: tuple[int, ...]

    def __post_init__(self) -> None:
        if len(self.roles) < 2 or self.roles[0] != 0:
            raise GaifiaError("role patterns require at least two positions and start at role 0")
        seen: set[int] = set()
        next_role = 0
        for role in self.roles:
            if isinstance(role, bool) or not isinstance(role, int) or role < 0:
                raise GaifiaError("role indices must be non-negative integers")
            if role not in seen:
                if role != next_role:
                    raise GaifiaError("role indices must follow first-occurrence order")
                seen.add(role)
                next_role += 1


@dataclass(frozen=True, slots=True)
class TemporalRolePatternResult:
    complete: bool
    evaluation: SealedRepresentationEvaluation | None
    patterns: tuple[TemporalRolePattern, ...]
    training_digest: str
    validation_digest: str
    final_test_digest: str
    episodes_processed: int
    events_processed: int
    candidates_examined: int
    stop_reason: str | None = None


def canonical_role_pattern(tokens: Iterable[str]) -> TemporalRolePattern:
    """Map arbitrary symbols to stable local roles by first occurrence."""
    mapping: dict[str, int] = {}
    roles = []
    for token in tokens:
        if not isinstance(token, str) or not token.strip():
            raise GaifiaError("event action tokens must be non-empty strings")
        if token not in mapping:
            mapping[token] = len(mapping)
        roles.append(mapping[token])
    return TemporalRolePattern(tuple(roles))


def _validate(
    train: tuple[ExperienceEpisode, ...],
    valid: tuple[ExperienceEpisode, ...],
    test: tuple[ExperienceEpisode, ...],
) -> None:
    if not train or not valid or not test:
        raise GaifiaError("training, validation and final-test episodes are required")
    rows = (*train, *valid, *test)
    ids = [row.episode_id for row in rows]
    if len(ids) != len(set(ids)):
        raise GaifiaError("episode IDs must be globally disjoint across partitions")
    if not any(row.label for row in train) or not any(not row.label for row in train):
        raise GaifiaError("training episodes must contain positive and negative labels")


def _mine(
    train: tuple[ExperienceEpisode, ...], *, min_support: int,
    max_length: int, max_patterns: int, budget: ResourceBudget,
) -> tuple[TemporalRolePattern, ...]:
    support: Counter[tuple[int, ...]] = Counter()
    for episode in train:
        actions = tuple(event.action for event in episode.events)
        seen: set[tuple[int, ...]] = set()
        for width in range(2, min(max_length, len(actions)) + 1):
            for start in range(len(actions) - width + 1):
                budget.consume_steps()
                pattern = canonical_role_pattern(actions[start:start + width]).roles
                seen.add(pattern)
        for pattern in seen:
            budget.consume_candidate()
            support[pattern] += 1
    ranked = [
        (pattern, count) for pattern, count in support.items()
        if count >= min_support
    ]
    ranked.sort(key=lambda item: (-item[1], len(item[0]), item[0]))
    if len(ranked) > max_patterns:
        raise BudgetExceeded("temporal role-pattern output limit reached")
    return tuple(TemporalRolePattern(pattern) for pattern, _ in ranked)


def _rows(
    episodes: tuple[ExperienceEpisode, ...],
    patterns: tuple[TemporalRolePattern, ...],
) -> tuple[ConceptObservation, ...]:
    result = []
    for episode in episodes:
        actions = tuple(event.action for event in episode.events)
        features = {}
        for pattern in patterns:
            width = len(pattern.roles)
            present = any(
                canonical_role_pattern(actions[start:start + width]).roles == pattern.roles
                for start in range(len(actions) - width + 1)
            )
            features["role_pattern_" + stable_digest(pattern.roles)[:16]] = present
        features["event_count"] = len(actions)
        result.append(ConceptObservation(episode.episode_id, episode.label, features))
    return tuple(result)


def discover_temporal_role_patterns(
    training: Iterable[ExperienceEpisode],
    validation: Iterable[ExperienceEpisode],
    final_test: Iterable[ExperienceEpisode],
    *,
    min_support: int = 2,
    max_length: int = 4,
    max_patterns: int = 128,
    budget: ResourceBudget | None = None,
) -> TemporalRolePatternResult:
    """Discover recurring temporal equality patterns without token identities.

    Pattern mining uses training traces only and never reads labels. The
    canonical pattern vocabulary is frozen before validation selection and
    sealed final-test evaluation. This is role-structure abstraction, not
    semantic role understanding.
    """
    if min_support < 1 or max_length < 2 or max_patterns < 1:
        raise GaifiaError("pattern limits must be positive (max_length >= 2)")
    train, valid, test = tuple(training), tuple(validation), tuple(final_test)
    _validate(train, valid, test)
    active = budget or ResourceBudget()
    total_events = sum(len(row.events) for row in (*train, *valid, *test))
    try:
        for row in (*train, *valid, *test):
            active.consume_candidate()
            active.consume_steps(len(row.events))
        patterns = _mine(
            train, min_support=min_support, max_length=max_length,
            max_patterns=max_patterns, budget=active,
        )
        if not patterns:
            raise GaifiaError("no recurring temporal role patterns met the support threshold")
        evaluation = evaluate_representation_with_sealed_test(
            _rows(train, patterns), _rows(valid, patterns), _rows(test, patterns),
            budget=active,
        )
        return TemporalRolePatternResult(
            evaluation.complete, evaluation, patterns, stable_digest(train),
            stable_digest(valid), stable_digest(test), len(train) + len(valid) + len(test),
            total_events, active.candidates_used, evaluation.stop_reason,
        )
    except BudgetExceeded as exc:
        return TemporalRolePatternResult(
            False, None, (), stable_digest(train), stable_digest(valid),
            stable_digest(test), 0, total_events, active.candidates_used, str(exc),
        )


__all__ = [
    "TemporalRolePattern", "TemporalRolePatternResult", "canonical_role_pattern",
    "discover_temporal_role_patterns",
]
