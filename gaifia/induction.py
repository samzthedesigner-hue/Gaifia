"""G3: bounded relational rule induction from labelled examples.

This first learner searches a deliberately small, inspectable hypothesis space:
two-link compositions of binary relations over a shared typed middle entity.
It proposes rules; it does not silently install them into the reasoner.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from typing import Iterable

from .core import Atom, BudgetExceeded, GaifiaError, ResourceBudget, Term, TermKind
from .reasoning import Rule, infer


@dataclass(frozen=True, slots=True)
class RuleScore:
    rule: Rule
    covered_positive: int
    missed_positive: int
    covered_negative: int

    @property
    def acceptable(self) -> bool:
        return self.missed_positive == 0 and self.covered_negative == 0


@dataclass(frozen=True, slots=True)
class InductionResult:
    candidates: tuple[RuleScore, ...]
    complete: bool
    stop_reason: str | None = None


def _variable(name: str, type_name: str) -> Term:
    return Term(name, TermKind.VARIABLE, type_name)


def _ground(examples: Iterable[Atom], target: str) -> tuple[Atom, ...]:
    values = tuple(examples)
    if any(atom.predicate != target for atom in values):
        raise GaifiaError("all labelled examples must use the target predicate")
    if any(any(term.kind is not TermKind.CONSTANT for term in atom.arguments)
           for atom in values):
        raise GaifiaError("labelled examples must be ground")
    if any(len(atom.arguments) != 2 for atom in values):
        raise GaifiaError("G3 currently supports binary target predicates only")
    return values


def induce_two_link_rules(
    target_predicate: str,
    background_facts: Iterable[Atom],
    positive_examples: Iterable[Atom],
    negative_examples: Iterable[Atom],
    budget: ResourceBudget | None = None,
) -> InductionResult:
    """Search typed two-relation compositions and score against labelled pairs.

    The target predicate is excluded from the background to prevent label
    leakage. Only binary background predicates with compatible argument types
    are considered. The returned candidates are proposals, not promoted rules.
    """
    budget = budget or ResourceBudget()
    facts = tuple(background_facts)
    positives = _ground(positive_examples, target_predicate)
    negatives = _ground(negative_examples, target_predicate)
    if not positives:
        raise GaifiaError("at least one positive example is required")
    if set(positives) & set(negatives):
        raise GaifiaError("an example cannot be both positive and negative")
    if any(atom.predicate == target_predicate for atom in facts):
        raise GaifiaError("target facts must not appear in background data")
    target_contexts = {atom.context for atom in (*positives, *negatives)}
    if len(target_contexts) != 1:
        raise GaifiaError("labelled examples must share one context")
    context = next(iter(target_contexts))
    left_type = positives[0].arguments[0].type_name
    right_type = positives[0].arguments[1].type_name
    if any((a.arguments[0].type_name, a.arguments[1].type_name)
           != (left_type, right_type) for a in (*positives, *negatives)):
        raise GaifiaError("labelled examples must have consistent argument types")

    signatures: dict[str, tuple[str, str]] = {}
    for fact in facts:
        if fact.context != context or len(fact.arguments) != 2:
            continue
        if any(term.kind is not TermKind.CONSTANT for term in fact.arguments):
            raise GaifiaError("background facts must be ground")
        signature = (fact.arguments[0].type_name, fact.arguments[1].type_name)
        previous = signatures.setdefault(fact.predicate, signature)
        if previous != signature:
            raise GaifiaError(f"inconsistent signature for predicate {fact.predicate}")

    # The shared middle variable must have one type. Endpoint variables must
    # match the target's declared argument types.
    predicates = tuple(sorted(signatures))
    orientations = ((0, 1), (1, 0))
    candidates: list[RuleScore] = []
    try:
        for first_pred, second_pred in product(predicates, repeat=2):
            first_sig, second_sig = signatures[first_pred], signatures[second_pred]
            for first_orientation, second_orientation in product(orientations, repeat=2):
                x_type = first_sig[first_orientation[0]]
                y_left_type = first_sig[first_orientation[1]]
                y_right_type = second_sig[second_orientation[0]]
                z_type = second_sig[second_orientation[1]]
                if (x_type, z_type) != (left_type, right_type):
                    continue
                if y_left_type != y_right_type:
                    continue
                budget.consume_candidate()
                x, y, z = (_variable("X", x_type), _variable("Y", y_left_type),
                           _variable("Z", z_type))
                first_args = [None, None]
                first_args[first_orientation[0]] = x
                first_args[first_orientation[1]] = y
                second_args = [None, None]
                second_args[second_orientation[0]] = y
                second_args[second_orientation[1]] = z
                head = Atom(target_predicate, (x, z), context)
                body = (
                    Atom(first_pred, tuple(first_args), context),
                    Atom(second_pred, tuple(second_args), context),
                )
                rule_id = f"g3:{first_pred}:{first_orientation[0]}{first_orientation[1]}:{second_pred}:{second_orientation[0]}{second_orientation[1]}"
                rule = Rule(rule_id, head, body)
                result = infer(facts, (rule,), budget)
                if not result.complete:
                    raise BudgetExceeded(result.stop_reason or "inference budget exhausted")
                derived = {a for a in result.facts if a.predicate == target_predicate}
                candidates.append(RuleScore(
                    rule,
                    sum(example in derived for example in positives),
                    sum(example not in derived for example in positives),
                    sum(example in derived for example in negatives),
                ))
        candidates.sort(key=lambda item: (
            not item.acceptable, item.covered_negative, item.missed_positive,
            len(item.rule.body), item.rule.rule_id))
        return InductionResult(tuple(candidates), True)
    except BudgetExceeded as exc:
        candidates.sort(key=lambda item: (
            not item.acceptable, item.covered_negative, item.missed_positive,
            len(item.rule.body), item.rule.rule_id))
        return InductionResult(tuple(candidates), False, str(exc))


@dataclass(frozen=True, slots=True)
class RevisionEvent:
    episode_number: int
    previous_acceptable_rule_ids: tuple[str, ...]
    retained_rule_ids: tuple[str, ...]
    invalidated_rule_ids: tuple[str, ...]
    newly_acceptable_rule_ids: tuple[str, ...]
    result: InductionResult
    committed: bool = True


class InductionSession:
    """In-memory, multi-episode induction with counterexample-led re-evaluation.

    Each episode contributes background facts and labelled examples. The full
    accumulated evidence is re-evaluated; earlier accepted candidates can be
    invalidated. This session is not durable memory or automatic rule promotion.
    """

    def __init__(self, target_predicate: str) -> None:
        if not target_predicate or not target_predicate.strip():
            raise GaifiaError("target predicate must be non-empty")
        self.target_predicate = target_predicate
        self._facts: set[Atom] = set()
        self._positives: set[Atom] = set()
        self._negatives: set[Atom] = set()
        self._last_result: InductionResult | None = None
        self._events: list[RevisionEvent] = []

    @property
    def episode_count(self) -> int:
        return len(self._events)

    @property
    def history(self) -> tuple[RevisionEvent, ...]:
        return tuple(self._events)

    def add_episode(
        self,
        background_facts: Iterable[Atom],
        positive_examples: Iterable[Atom],
        negative_examples: Iterable[Atom],
        budget: ResourceBudget | None = None,
    ) -> RevisionEvent:
        new_facts = set(background_facts)
        new_positives = set(_ground(positive_examples, self.target_predicate))
        new_negatives = set(_ground(negative_examples, self.target_predicate))
        if any(atom.predicate == self.target_predicate for atom in new_facts):
            raise GaifiaError("target facts must not appear in background data")
        if new_positives & new_negatives:
            raise GaifiaError("an example cannot be both positive and negative")
        if (self._positives | new_positives) & (self._negatives | new_negatives):
            raise GaifiaError("new episode contradicts an earlier labelled example")
        combined_facts = self._facts | new_facts
        if combined_facts and len({fact.context for fact in combined_facts}) != 1:
            raise GaifiaError("learning session background must share one context")
        combined_positive = self._positives | new_positives
        if combined_positive and len({
            (a.arguments[0].type_name, a.arguments[1].type_name)
            for a in combined_positive
        }) != 1:
            raise GaifiaError("learning session target types changed between episodes")

        previous = tuple(
            item.rule.rule_id for item in (self._last_result.candidates
                                           if self._last_result else ())
            if item.acceptable
        )
        # Stage the episode locally. Commit session state only after validation
        # and candidate search return, including an explicit incomplete result.
        result = induce_two_link_rules(
            self.target_predicate, combined_facts, combined_positive,
            self._negatives | new_negatives, budget,
        )
        if not result.complete:
            # A partial search cannot invalidate a previously accepted rule.
            # Return the incomplete attempt without committing its evidence.
            return RevisionEvent(
                len(self._events) + 1, previous, previous, (), (), result, False
            )
        current = {item.rule.rule_id for item in result.candidates if item.acceptable}
        previous_set = set(previous)
        event = RevisionEvent(
            len(self._events) + 1,
            previous,
            tuple(sorted(previous_set & current)),
            tuple(sorted(previous_set - current)),
            tuple(sorted(current - previous_set)),
            result,
        )
        self._facts = combined_facts
        self._positives = combined_positive
        self._negatives.update(new_negatives)
        self._last_result = result
        self._events.append(event)
        return event


__all__ = [
    "InductionResult", "InductionSession", "RevisionEvent", "RuleScore",
    "induce_two_link_rules",
]

