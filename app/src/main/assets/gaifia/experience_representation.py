"""G47: derive bounded structural representations from event experiences.

The input is an explicitly supplied event trace with episode-level labels.
This module derives task-neutral structural descriptors (counts, diversity,
repetition and ordering) without treating event names as natural-language
meaning or inferring causality. The resulting representation is evaluated
through G46's train/validation/sealed-test protocol.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .concept_discovery import ConceptObservation
from .core import BudgetExceeded, GaifiaError, ResourceBudget, stable_digest
from .representation_evaluation import (
    SealedRepresentationEvaluation, evaluate_representation_with_sealed_test,
)


@dataclass(frozen=True, slots=True)
class ExperienceEvent:
    event_id: str
    occurred_at: int
    actor: str
    action: str

    def __post_init__(self) -> None:
        if not self.event_id.strip() or not self.actor.strip() or not self.action.strip():
            raise GaifiaError("event ID, actor and action must be non-empty")
        if isinstance(self.occurred_at, bool) or not isinstance(self.occurred_at, int):
            raise GaifiaError("event timestamp must be an integer")


@dataclass(frozen=True, slots=True)
class ExperienceEpisode:
    episode_id: str
    label: bool
    events: tuple[ExperienceEvent, ...]

    def __post_init__(self) -> None:
        if not self.episode_id.strip():
            raise GaifiaError("experience episode requires an ID")
        if not isinstance(self.label, bool):
            raise GaifiaError("episode label must be boolean")
        if not self.events:
            raise GaifiaError("experience episode requires at least one event")
        if len({event.event_id for event in self.events}) != len(self.events):
            raise GaifiaError("event IDs must be unique within an episode")
        if tuple(sorted(self.events, key=lambda event: (event.occurred_at, event.event_id))) != self.events:
            raise GaifiaError("events must be supplied in deterministic chronological order")
        if len({event.occurred_at for event in self.events}) != len(self.events):
            raise GaifiaError("event timestamps must be strictly increasing within an episode")


@dataclass(frozen=True, slots=True)
class ExperienceRepresentationResult:
    complete: bool
    evaluation: SealedRepresentationEvaluation | None
    training_digest: str
    validation_digest: str
    final_test_digest: str
    episodes_processed: int
    events_processed: int
    feature_names: tuple[str, ...]
    stop_reason: str | None = None


def _represent_episode(episode: ExperienceEpisode) -> ConceptObservation:
    events = episode.events
    actors = tuple(event.actor for event in events)
    actions = tuple(event.action for event in events)
    unique_actors = len(set(actors))
    unique_actions = len(set(actions))
    repeated_actions = len(actions) - unique_actions
    transitions = sum(left != right for left, right in zip(actions, actions[1:]))
    features = {
        "event_count": len(events),
        "actor_count": unique_actors,
        "action_count": unique_actions,
        "repeated_action_count": repeated_actions,
        "action_transition_count": transitions,
        "duration": events[-1].occurred_at - events[0].occurred_at,
        "all_events_same_actor": unique_actors == 1,
        "first_action_repeats_at_end": len(events) > 1 and actions[0] == actions[-1],
    }
    return ConceptObservation(episode.episode_id, episode.label, features)


def construct_experience_representations(
    training: Iterable[ExperienceEpisode],
    validation: Iterable[ExperienceEpisode],
    final_test: Iterable[ExperienceEpisode],
    *,
    budget: ResourceBudget | None = None,
) -> ExperienceRepresentationResult:
    """Build event-trace descriptors and evaluate using sealed G46 evidence.

    Episode IDs must be disjoint across all partitions. The final-test episodes
    are transformed by the same fixed descriptor function but are not supplied
    to representation selection or concept discovery.
    """
    train, valid, test = tuple(training), tuple(validation), tuple(final_test)
    if not train or not valid or not test:
        raise GaifiaError("training, validation and final-test episodes are required")
    all_episodes = (*train, *valid, *test)
    ids = [episode.episode_id for episode in all_episodes]
    if len(ids) != len(set(ids)):
        raise GaifiaError("episode IDs must be globally disjoint across partitions")
    active = budget or ResourceBudget()
    processed_events = 0
    try:
        for episode in all_episodes:
            active.consume_candidate()
            active.consume_steps()
            for _event in episode.events:
                active.consume_steps()
                processed_events += 1
    except BudgetExceeded as exc:
        return ExperienceRepresentationResult(
            False, None, stable_digest(train), stable_digest(valid),
            stable_digest(test), 0, processed_events, (), str(exc),
        )

    train_rows = tuple(_represent_episode(row) for row in train)
    validation_rows = tuple(_represent_episode(row) for row in valid)
    test_rows = tuple(_represent_episode(row) for row in test)
    names = tuple(sorted(train_rows[0].features))
    if any(tuple(sorted(row.features)) != names
           for row in (*train_rows, *validation_rows, *test_rows)):
        raise GaifiaError("constructed experience representations have inconsistent schemas")

    evaluation = evaluate_representation_with_sealed_test(
        train_rows, validation_rows, test_rows, budget=active,
    )
    return ExperienceRepresentationResult(
        evaluation.complete, evaluation, stable_digest(train),
        stable_digest(valid), stable_digest(test), len(all_episodes),
        processed_events, names, evaluation.stop_reason,
    )


__all__ = [
    "ExperienceEvent", "ExperienceEpisode", "ExperienceRepresentationResult",
    "construct_experience_representations",
]
