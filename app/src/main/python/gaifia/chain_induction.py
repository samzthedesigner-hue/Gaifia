"""G6: bounded variable-length typed relational chain induction.

The learner searches chains of binary relations with a shared typed variable
between adjacent links. It extends the G3 grammar without changing its API.
Candidates remain proposals and are evaluated by the existing inference oracle.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from typing import Iterable

from .core import Atom, BudgetExceeded, GaifiaError, ResourceBudget, Term, TermKind
from .induction import RuleScore, _ground
from .reasoning import Rule, infer


@dataclass(frozen=True, slots=True)
class ChainInductionResult:
    candidates: tuple[RuleScore, ...]
    complete: bool
    stop_reason: str | None = None
    min_body_length: int = 2
    max_body_length: int = 3


def _var(index: int, type_name: str) -> Term:
    return Term(f"V{index}", TermKind.VARIABLE, type_name)


def induce_chain_rules(
    target_predicate: str,
    background_facts: Iterable[Atom],
    positive_examples: Iterable[Atom],
    negative_examples: Iterable[Atom],
    *,
    min_body_length: int = 2,
    max_body_length: int = 3,
    budget: ResourceBudget | None = None,
) -> ChainInductionResult:
    """Induce typed binary relation chains within an explicit length bound.

    Each body is a linear chain: X0-R1-X1-...-Rn-Xn. Every relation may be
    traversed in either argument orientation. Relation sequences are generated
    from observed binary predicate signatures; no target-specific pattern is
    hard-coded. Search and inference share one resource budget.
    """
    if min_body_length < 1 or max_body_length < min_body_length:
        raise GaifiaError("invalid chain body-length bounds")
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
    contexts = {a.context for a in (*positives, *negatives)}
    if len(contexts) != 1:
        raise GaifiaError("labelled examples must share one context")
    context = next(iter(contexts))
    endpoint_types = (positives[0].arguments[0].type_name,
                      positives[0].arguments[1].type_name)
    if any((a.arguments[0].type_name, a.arguments[1].type_name) != endpoint_types
           for a in (*positives, *negatives)):
        raise GaifiaError("labelled examples must have consistent argument types")

    signatures: dict[str, tuple[str, str]] = {}
    for fact in facts:
        if fact.context != context or len(fact.arguments) != 2:
            continue
        if any(t.kind is not TermKind.CONSTANT for t in fact.arguments):
            raise GaifiaError("background facts must be ground")
        signature = (fact.arguments[0].type_name, fact.arguments[1].type_name)
        old = signatures.setdefault(fact.predicate, signature)
        if old != signature:
            raise GaifiaError(f"inconsistent signature for predicate {fact.predicate}")

    predicates = tuple(sorted(signatures))
    candidates: list[RuleScore] = []
    try:
        for length in range(min_body_length, max_body_length + 1):
            for sequence in product(predicates, repeat=length):
                for orientations in product((0, 1), repeat=length):
                    types: list[str] = []
                    for pred, orientation in zip(sequence, orientations):
                        sig = signatures[pred]
                        source, destination = sig[orientation], sig[1 - orientation]
                        if not types:
                            types.append(source)
                        elif types[-1] != source:
                            break
                        types.append(destination)
                    else:
                        if (types[0], types[-1]) != endpoint_types:
                            continue
                        budget.consume_candidate()
                        variables = [_var(i, types[i]) for i in range(length + 1)]
                        body = tuple(
                            Atom(pred, (variables[i], variables[i + 1])
                                 if orientation == 0 else
                                 (variables[i + 1], variables[i]), context)
                            for i, (pred, orientation) in
                            enumerate(zip(sequence, orientations))
                        )
                        head = Atom(target_predicate,
                                    (variables[0], variables[-1]), context)
                        rule_id = "g6:" + ":".join(
                            f"{pred}:{orientation}" for pred, orientation
                            in zip(sequence, orientations)
                        )
                        rule = Rule(rule_id, head, body)
                        inferred = infer(facts, (rule,), budget)
                        if not inferred.complete:
                            raise BudgetExceeded(inferred.stop_reason or
                                                 "inference budget exhausted")
                        derived = {a for a in inferred.facts
                                   if a.predicate == target_predicate}
                        candidates.append(RuleScore(
                            rule,
                            sum(a in derived for a in positives),
                            sum(a not in derived for a in positives),
                            sum(a in derived for a in negatives),
                        ))
        candidates.sort(key=lambda item: (
            not item.acceptable, item.covered_negative, item.missed_positive,
            len(item.rule.body), item.rule.rule_id))
        return ChainInductionResult(tuple(candidates), True, None,
                                    min_body_length, max_body_length)
    except BudgetExceeded as exc:
        candidates.sort(key=lambda item: (
            not item.acceptable, item.covered_negative, item.missed_positive,
            len(item.rule.body), item.rule.rule_id))
        return ChainInductionResult(tuple(candidates), False, str(exc),
                                    min_body_length, max_body_length)


__all__ = ["ChainInductionResult", "induce_chain_rules"]
