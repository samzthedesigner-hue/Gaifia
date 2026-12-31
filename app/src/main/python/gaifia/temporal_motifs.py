"""G48: discover recurring temporal motifs directly from event streams.

Motif candidates are mined from training traces without consulting episode
labels. The frozen motif vocabulary is then applied to all partitions and
evaluated with G46's train/validation/sealed-test protocol.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from itertools import combinations
from typing import Iterable

from .concept_discovery import ConceptObservation
from .core import BudgetExceeded, GaifiaError, ResourceBudget, stable_digest
from .experience_representation import ExperienceEpisode
from .representation_evaluation import (
    SealedRepresentationEvaluation, evaluate_representation_with_sealed_test,
)


@dataclass(frozen=True, slots=True)
class TemporalMotif:
    actions: tuple[str, ...]

    def __post_init__(self) -> None:
        if len(self.actions) < 2 or any(not item.strip() for item in self.actions):
            raise GaifiaError("temporal motifs require at least two non-empty actions")


@dataclass(frozen=True, slots=True)
class TemporalMotifResult:
    complete: bool
    evaluation: SealedRepresentationEvaluation | None
    motifs: tuple[TemporalMotif, ...]
    training_digest: str
    validation_digest: str
    final_test_digest: str
    episodes_processed: int
    events_processed: int
    candidates_examined: int
    stop_reason: str | None = None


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
    for row in all_rows:
        if not row.events:
            raise GaifiaError("episodes must contain events")


def _mine_motifs(
    training: tuple[ExperienceEpisode, ...],
    *,
    min_support: int,
    max_length: int,
    max_motifs: int,
    budget: ResourceBudget,
) -> tuple[TemporalMotif, ...]:
    support: Counter[tuple[str, ...]] = Counter()
    for episode in training:
        actions = tuple(event.action for event in episode.events)
        observed: set[tuple[str, ...]] = set()
        for width in range(2, min(max_length, len(actions)) + 1):
            for start in range(len(actions) - width + 1):
                budget.consume_steps()
                observed.add(actions[start:start + width])
        for motif in observed:
            budget.consume_candidate()
            support[motif] += 1
    candidates = [
        (motif, count) for motif, count in support.items()
        if count >= min_support
    ]
    candidates.sort(key=lambda item: (
        -item[1], len(item[0]), stable_digest(item[0])
    ))
    if len(candidates) > max_motifs:
        raise BudgetExceeded("temporal motif output limit reached")
    return tuple(TemporalMotif(motif) for motif, _ in candidates)


def _observations(
    episodes: tuple[ExperienceEpisode, ...],
    motifs: tuple[TemporalMotif, ...],
) -> tuple[ConceptObservation, ...]:
    rows = []
    for episode in episodes:
        actions = tuple(event.action for event in episode.events)
        features = {}
        for motif in motifs:
            width = len(motif.actions)
            present = any(
                actions[start:start + width] == motif.actions
                for start in range(len(actions) - width + 1)
            )
            features["motif_" + stable_digest(motif.actions)[:16]] = present
        # A constant schema is not useful to G41; retain a typed episode-size
        # feature so an empty motif vocabulary fails explicitly downstream
        # only if no discriminative condition exists.
        features["event_count"] = len(actions)
        rows.append(ConceptObservation(episode.episode_id, episode.label, features))
    return tuple(rows)


def discover_temporal_motifs(
    training: Iterable[ExperienceEpisode],
    validation: Iterable[ExperienceEpisode],
    final_test: Iterable[ExperienceEpisode],
    *,
    min_support: int = 2,
    max_length: int = 4,
    max_motifs: int = 128,
    budget: ResourceBudget | None = None,
) -> TemporalMotifResult:
    """Mine repeated ordered action motifs without using labels for mining.

    Motifs are mined exclusively from training traces. Their binary occurrence
    features are frozen before validation selection and sealed final testing.
    This discovers recurring symbol sequences, not their natural-language
    meaning or causal role.
    """
    if min_support < 1 or max_length < 2 or max_motifs < 1:
        raise GaifiaError("motif limits must be positive (max_length >= 2)")
    train, valid, test = tuple(training), tuple(validation), tuple(final_test)
    _validate_partitions(train, valid, test)
    active = budget or ResourceBudget()
    events = sum(len(row.events) for row in (*train, *valid, *test))
    try:
        for row in (*train, *valid, *test):
            active.consume_candidate()
            active.consume_steps(len(row.events))
        motifs = _mine_motifs(
            train, min_support=min_support, max_length=max_length,
            max_motifs=max_motifs, budget=active,
        )
        if not motifs:
            raise GaifiaError("no recurring temporal motifs met the support threshold")
        train_rows = _observations(train, motifs)
        validation_rows = _observations(valid, motifs)
        test_rows = _observations(test, motifs)
        evaluation = evaluate_representation_with_sealed_test(
            train_rows, validation_rows, test_rows, budget=active,
        )
        return TemporalMotifResult(
            evaluation.complete, evaluation, motifs, stable_digest(train),
            stable_digest(valid), stable_digest(test), len(train) + len(valid) + len(test),
            events, active.candidates_used, evaluation.stop_reason,
        )
    except BudgetExceeded as exc:
        return TemporalMotifResult(
            False, None, (), stable_digest(train), stable_digest(valid),
            stable_digest(test), 0, events, active.candidates_used, str(exc),
        )


__all__ = ["TemporalMotif", "TemporalMotifResult", "discover_temporal_motifs"]
