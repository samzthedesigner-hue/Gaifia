"""G46: sealed final evaluation for constructed representations.

G45 compares representations on a held-out partition while selecting among
them. Reusing that same partition as a final performance claim would make it
validation data, not an untouched test. G46 separates training, validation
(selection), and final test (one-time reporting). The final test is never passed
to the G45 constructor or used to choose a representation or hypothesis.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .concept_discovery import ConceptObservation, FeatureCondition, _validate_partition
from .core import GaifiaError, ResourceBudget, stable_digest
from .representation_construction import (
    RepresentationConstructionResult, construct_and_evaluate_representations,
)


@dataclass(frozen=True, slots=True)
class SealedRepresentationEvaluation:
    complete: bool
    representation_id: str | None
    condition: FeatureCondition | None
    validation_digest: str
    final_test_digest: str
    final_test_positive_ids: tuple[str, ...]
    final_test_negative_ids: tuple[str, ...]
    false_positive_ids: tuple[str, ...]
    false_negative_ids: tuple[str, ...]
    correct: int
    total: int
    accuracy: float
    construction: RepresentationConstructionResult
    stop_reason: str | None = None


def _validate_three_partitions(
    training: tuple[ConceptObservation, ...],
    validation: tuple[ConceptObservation, ...],
    final_test: tuple[ConceptObservation, ...],
) -> None:
    _validate_partition(training, validation)
    # The shared validator enforces both labels, unique IDs, and matching
    # schemas. Validate test against training, then check all three together.
    _validate_partition(training, final_test)
    ids = [row.entity_id for row in (*training, *validation, *final_test)]
    if len(ids) != len(set(ids)):
        raise GaifiaError("training, validation and final-test entity IDs must be globally disjoint")
    schema = set(training[0].features)
    if any(set(row.features) != schema
           for row in (*validation, *final_test)):
        raise GaifiaError("all three partitions must share one feature schema")


def evaluate_representation_with_sealed_test(
    training: Iterable[ConceptObservation],
    validation: Iterable[ConceptObservation],
    final_test: Iterable[ConceptObservation],
    *,
    budget: ResourceBudget | None = None,
) -> SealedRepresentationEvaluation:
    """Select on train/validation, then evaluate exactly one selected rule on test.

    This function makes no claim that caller-supplied partitions are genuinely
    independent or representative. It enforces identity disjointness and
    records partition digests; provenance and split integrity remain caller
    responsibilities. The final-test examples are not supplied to G45.
    """
    train, valid, test = tuple(training), tuple(validation), tuple(final_test)
    _validate_three_partitions(train, valid, test)
    validation_digest = stable_digest(valid)
    test_digest = stable_digest(test)

    construction = construct_and_evaluate_representations(
        train, valid, budget=budget,
    )
    selected = construction.selected
    if not construction.complete or selected is None:
        return SealedRepresentationEvaluation(
            False, None, None, validation_digest, test_digest,
            tuple(row.entity_id for row in test if row.label),
            tuple(row.entity_id for row in test if not row.label),
            (), (), 0, len(test), 0.0, construction,
            construction.stop_reason or "no complete validation-selected representation",
        )

    # G41 returns deterministically sorted hypotheses. Freeze exactly one
    # simplest validated condition before reading final-test labels.
    hypotheses = selected.discovery.hypotheses
    if not hypotheses:
        raise GaifiaError("selected representation has no validated condition")
    chosen = min(hypotheses, key=lambda item: (
        item.condition.feature, item.condition.operator,
        type(item.condition.value).__name__, repr(item.condition.value),
    )).condition

    false_positive: list[str] = []
    false_negative: list[str] = []
    correct = 0
    positives = tuple(row.entity_id for row in test if row.label)
    negatives = tuple(row.entity_id for row in test if not row.label)
    for row in test:
        # Apply the selected representation's exact construction to final
        # observations; never refit or derive new operators from test labels.
        if selected.derived_features:
            from .concept_discovery import ConceptObservation
            final_row = ConceptObservation(
                row.entity_id, row.label,
                {**row.features, **{
                    feature.name: feature.evaluate(row)
                    for feature in selected.derived_features
                }},
            )
        else:
            final_row = row
        predicted = chosen.matches(final_row)
        if predicted == row.label:
            correct += 1
        elif predicted:
            false_positive.append(row.entity_id)
        else:
            false_negative.append(row.entity_id)
    return SealedRepresentationEvaluation(
        True, selected.representation_id, chosen,
        validation_digest, test_digest, positives, negatives,
        tuple(false_positive), tuple(false_negative), correct, len(test),
        correct / len(test), construction,
        None if correct == len(test) else "selected validation hypothesis did not generalize perfectly",
    )


__all__ = ["SealedRepresentationEvaluation", "evaluate_representation_with_sealed_test"]
