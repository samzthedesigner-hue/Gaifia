"""G52: competing explanations with explicit contradiction rejection.

Candidate explanations are derived from G51's label-blind non-local event
relations. Each candidate predicts the positive class when a relation is
present (or absent). Training contradictions are measured before filtering;
survivors are compared on validation and exactly one frozen explanation is
evaluated on the sealed final test through G46. No causal interpretation is
assigned to temporal co-occurrence.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .concept_discovery import ConceptObservation
from .core import BudgetExceeded, GaifiaError, ResourceBudget, stable_digest
from .experience_representation import ExperienceEpisode
from .nonlocal_event_dependencies import EventDependency, _mine
from .representation_evaluation import (
    SealedRepresentationEvaluation, evaluate_representation_with_sealed_test,
)


@dataclass(frozen=True, slots=True, order=True)
class Explanation:
    dependency: EventDependency
    expected_present: bool

    @property
    def feature_name(self) -> str:
        digest = stable_digest((self.dependency.actor_repeats,
                                self.dependency.action_repeats,
                                self.dependency.intervening_events,
                                self.expected_present))[:20]
        return "explanation_" + digest


@dataclass(frozen=True, slots=True)
class ExplanationEvidence:
    explanation: Explanation
    true_positive_ids: tuple[str, ...]
    false_positive_ids: tuple[str, ...]
    true_negative_ids: tuple[str, ...]
    false_negative_ids: tuple[str, ...]
    training_accuracy: float
    validation_accuracy: float | None
    rejected: bool
    rejection_reason: str | None = None


@dataclass(frozen=True, slots=True)
class CompetingExplanationResult:
    complete: bool
    evaluation: SealedRepresentationEvaluation | None
    selected: Explanation | None
    explanations: tuple[ExplanationEvidence, ...]
    rejected_count: int
    training_digest: str
    validation_digest: str
    final_test_digest: str
    stop_reason: str | None = None


def _has_dependency(episode: ExperienceEpisode, dep: EventDependency) -> bool:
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


def _predict(episode: ExperienceEpisode, explanation: Explanation) -> bool:
    return _has_dependency(episode, explanation.dependency) == explanation.expected_present


def _evidence(rows, explanation):
    tp, fp, tn, fn = [], [], [], []
    for row in rows:
        predicted = _predict(row, explanation)
        if predicted and row.label:
            tp.append(row.episode_id)
        elif predicted:
            fp.append(row.episode_id)
        elif row.label:
            fn.append(row.episode_id)
        else:
            tn.append(row.episode_id)
    return tp, fp, tn, fn


def _accuracy(evidence) -> float:
    tp, fp, tn, fn = evidence
    total = len(tp) + len(fp) + len(tn) + len(fn)
    return (len(tp) + len(tn)) / total if total else 0.0


def _observations(rows, explanations):
    return tuple(ConceptObservation(
        row.episode_id, row.label,
        {item.feature_name: _predict(row, item) for item in explanations},
    ) for row in rows)


def compare_competing_explanations(
    training: Iterable[ExperienceEpisode],
    validation: Iterable[ExperienceEpisode],
    final_test: Iterable[ExperienceEpisode],
    *,
    min_support: int = 2,
    max_gap: int = 4,
    max_dependencies: int = 128,
    min_training_accuracy: float = 0.75,
    budget: ResourceBudget | None = None,
) -> CompetingExplanationResult:
    """Generate, contradict, filter and sealed-test competing explanations."""
    if (isinstance(min_training_accuracy, bool)
            or not isinstance(min_training_accuracy, (int, float))
            or not 0.5 <= min_training_accuracy <= 1.0):
        raise GaifiaError("min_training_accuracy must be between 0.5 and 1.0")
    if (isinstance(min_support, bool) or not isinstance(min_support, int)
            or min_support < 1 or isinstance(max_gap, bool)
            or not isinstance(max_gap, int) or max_gap < 1
            or isinstance(max_dependencies, bool)
            or not isinstance(max_dependencies, int) or max_dependencies < 1):
        raise GaifiaError("support and search limits must be positive integers")
    train, valid, test = tuple(training), tuple(validation), tuple(final_test)
    if not train or not valid or not test:
        raise GaifiaError("training, validation and final-test episodes are required")
    all_rows = (*train, *valid, *test)
    if any(not isinstance(row, ExperienceEpisode) for row in all_rows):
        raise GaifiaError("all partitions must contain ExperienceEpisode records")
    ids = [row.episode_id for row in all_rows]
    if len(ids) != len(set(ids)):
        raise GaifiaError("episode IDs must be globally disjoint across partitions")
    if not any(row.label for row in train) or not any(not row.label for row in train):
        raise GaifiaError("training must contain positive and negative episodes")
    for row in all_rows:
        for event in row.events:
            if not isinstance(event.actor, str) or not event.actor.strip() or not isinstance(event.action, str) or not event.action.strip():
                raise GaifiaError("event actor and action must be non-empty strings")

    active = budget or ResourceBudget()
    train_digest, valid_digest, test_digest = (
        stable_digest(train), stable_digest(valid), stable_digest(test)
    )
    try:
        for row in all_rows:
            active.consume_candidate()
            active.consume_steps(len(row.events))
        dependencies = _mine(
            train, min_support=min_support, max_gap=max_gap,
            max_dependencies=max_dependencies, budget=active,
        )
        candidates = tuple(
            Explanation(dep, polarity)
            for dep in dependencies for polarity in (True, False)
        )
        if not candidates:
            return CompetingExplanationResult(
                False, None, None, (), 0, train_digest, valid_digest,
                test_digest, "no recurring non-local relations to explain",
            )

        evidence_rows = []
        survivors = []
        for item in candidates:
            active.consume_candidate()
            train_ev = _evidence(train, item)
            score = _accuracy(train_ev)
            rejected = score < min_training_accuracy
            reason = ("training contradictions exceed the configured tolerance"
                      if rejected else None)
            evidence_rows.append((item, train_ev, score, rejected, reason))
            if not rejected:
                survivors.append(item)

        if not survivors:
            records = tuple(ExplanationEvidence(
                item, tuple(ev[0]), tuple(ev[1]), tuple(ev[2]), tuple(ev[3]),
                score, None, True, reason
            ) for item, ev, score, _, reason in evidence_rows)
            return CompetingExplanationResult(
                False, None, None, records, len(records), train_digest,
                valid_digest, test_digest,
                "all candidate explanations were rejected by training counterevidence",
            )

        evaluation = evaluate_representation_with_sealed_test(
            _observations(train, survivors),
            _observations(valid, survivors),
            _observations(test, survivors),
            budget=active,
        )
        selected = None
        if evaluation.complete and evaluation.condition is not None:
            matched = next((item for item in survivors
                            if item.feature_name == evaluation.condition.feature
                            and evaluation.condition.operator == "eq"
                            and type(evaluation.condition.value) is bool), None)
            if matched is not None:
                # G41 may express the same classifier as feature == False.
                # Resolve that complement to the explicitly represented
                # opposite-polarity explanation instead of silently abstaining.
                selected = (matched if evaluation.condition.value
                            else Explanation(matched.dependency,
                                             not matched.expected_present))

        records = []
        for item, train_ev, score, rejected, reason in evidence_rows:
            valid_score = None
            if not rejected:
                valid_score = _accuracy(_evidence(valid, item))
                if selected is not None and item != selected:
                    rejected = True
                    reason = "not selected by validation after competing explanations"
            records.append(ExplanationEvidence(
                item, tuple(train_ev[0]), tuple(train_ev[1]),
                tuple(train_ev[2]), tuple(train_ev[3]), score,
                valid_score, rejected, reason,
            ))
        if not evaluation.complete:
            return CompetingExplanationResult(
                False, evaluation, None, tuple(records),
                sum(row.rejected for row in records), train_digest,
                valid_digest, test_digest, evaluation.stop_reason,
            )
        if selected is None:
            return CompetingExplanationResult(
                False, evaluation, None, tuple(records),
                sum(row.rejected for row in records), train_digest,
                valid_digest, test_digest,
                "validation did not select a positive-polarity explanation",
            )
        return CompetingExplanationResult(
            True, evaluation, selected, tuple(records),
            sum(row.rejected for row in records), train_digest,
            valid_digest, test_digest, evaluation.stop_reason,
        )
    except BudgetExceeded as exc:
        return CompetingExplanationResult(
            False, None, None, (), 0, train_digest, valid_digest,
            test_digest, str(exc),
        )


__all__ = [
    "Explanation", "ExplanationEvidence", "CompetingExplanationResult",
    "compare_competing_explanations",
]
