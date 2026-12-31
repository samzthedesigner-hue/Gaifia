"""G2: semi-naive incremental evaluation for finite positive Datalog.

The evaluator computes the same least fixed point as the reference naive
forward-chaining engine, but each round requires at least one body premise
from the previous round's delta. This avoids re-enumerating derivations whose
premises were all already known in earlier rounds.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .core import Atom, BudgetExceeded, GaifiaError, ResourceBudget, Term, TermKind
from .reasoning import InferenceResult, Proof, Rule, _apply_partial, _instantiate, unify


def _join_sources(body: tuple[Atom, ...], sources: tuple[tuple[Atom, ...], ...],
                  budget: ResourceBudget, index: int = 0,
                  substitution: dict[str, Term] | None = None,
                  premises: tuple[Atom, ...] = ()):
    substitution = dict(substitution or {})
    if index == len(body):
        yield substitution, premises
        return
    pattern = _apply_partial(body[index], substitution)
    for fact in sources[index]:
        budget.consume_steps()
        candidate = unify(pattern, fact)
        if candidate is None:
            continue
        merged = dict(substitution)
        merged.update(candidate)
        yield from _join_sources(body, sources, budget, index + 1, merged,
                                  premises + (fact,))


def infer_semi_naive(facts: Iterable[Atom], rules: Iterable[Rule],
                     budget: ResourceBudget | None = None) -> InferenceResult:
    """Compute positive closure by evaluating only delta-containing rule joins."""
    budget = budget or ResourceBudget()
    known = set(facts)
    if any(any(t.kind is not TermKind.CONSTANT for t in atom.arguments) for atom in known):
        raise GaifiaError("initial facts must be ground (constant-only)")
    ordered_rules = tuple(sorted(rules, key=lambda rule: rule.rule_id))
    ordered_facts = tuple(sorted(known, key=repr))
    delta = ordered_facts
    proofs: dict[Atom, Proof] = {}
    try:
        while delta:
            delta_set = set(delta)
            new_facts: dict[Atom, Proof] = {}
            for rule in ordered_rules:
                for pivot in range(len(rule.body)):
                    sources = tuple(delta if i == pivot else ordered_facts
                                    for i in range(len(rule.body)))
                    for substitution, premises in _join_sources(
                            rule.body, sources, budget):
                        budget.consume_candidate()
                        conclusion = _instantiate(rule.head, substitution)
                        if conclusion not in known:
                            new_facts.setdefault(
                                conclusion, Proof(conclusion, rule.rule_id, premises))
            if not new_facts:
                break
            known.update(new_facts)
            proofs.update(new_facts)
            delta = tuple(sorted(new_facts, key=repr))
            ordered_facts = tuple(sorted(known, key=repr))
        return InferenceResult(frozenset(known),
                               tuple(proofs[k] for k in sorted(proofs, key=repr)), True)
    except BudgetExceeded as exc:
        return InferenceResult(frozenset(known),
                               tuple(proofs[k] for k in sorted(proofs, key=repr)),
                               False, str(exc))


__all__ = ["infer_semi_naive"]
