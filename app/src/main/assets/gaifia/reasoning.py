"""G1: bounded positive relational inference with inspectable proof traces.

Finite, function-free Horn rules only. No negation, host-code execution, or
open-ended term construction is supported in this first inference gate.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .core import Atom, BudgetExceeded, GaifiaError, ResourceBudget, Term, TermKind


@dataclass(frozen=True, slots=True)
class Rule:
    rule_id: str
    head: Atom
    body: tuple[Atom, ...]

    def __post_init__(self) -> None:
        if not self.rule_id.strip() or not self.body:
            raise GaifiaError("rule requires an id and a non-empty body")
        head_vars = {t.name for t in self.head.arguments if t.kind is TermKind.VARIABLE}
        body_vars = {t.name for atom in self.body for t in atom.arguments
                     if t.kind is TermKind.VARIABLE}
        if not head_vars.issubset(body_vars):
            raise GaifiaError("unsafe rule: every head variable must occur in the body")
        types: dict[str, str] = {}
        for atom in (*self.body, self.head):
            for term in atom.arguments:
                if term.kind is TermKind.VARIABLE:
                    previous = types.setdefault(term.name, term.type_name)
                    if previous != term.type_name:
                        raise GaifiaError(f"inconsistent type for variable {term.name}")


@dataclass(frozen=True, slots=True)
class Proof:
    conclusion: Atom
    rule_id: str
    premises: tuple[Atom, ...]


@dataclass(frozen=True, slots=True)
class InferenceResult:
    facts: frozenset[Atom]
    proofs: tuple[Proof, ...]
    complete: bool
    stop_reason: str | None = None


def _compatible(left: Term, right: Term) -> bool:
    return left.type_name == right.type_name


def unify(pattern: Atom, ground: Atom) -> dict[str, Term] | None:
    """Unify a pattern atom with a ground atom, preserving variable types."""
    if (pattern.predicate != ground.predicate or pattern.context != ground.context
            or len(pattern.arguments) != len(ground.arguments)):
        return None
    substitution: dict[str, Term] = {}
    for expected, actual in zip(pattern.arguments, ground.arguments):
        if not _compatible(expected, actual):
            return None
        if expected.kind is TermKind.CONSTANT:
            if expected.name != actual.name or actual.kind is not TermKind.CONSTANT:
                return None
        else:
            if actual.kind is not TermKind.CONSTANT:
                return None
            bound = substitution.get(expected.name)
            if bound is not None and bound != actual:
                return None
            substitution[expected.name] = actual
    return substitution


def _instantiate(atom: Atom, substitution: dict[str, Term]) -> Atom:
    args = []
    for term in atom.arguments:
        if term.kind is TermKind.VARIABLE:
            value = substitution.get(term.name)
            if value is None:
                raise GaifiaError(f"unbound variable during rule instantiation: {term.name}")
            args.append(value)
        else:
            args.append(term)
    return Atom(atom.predicate, tuple(args), atom.context)


def _apply_partial(atom: Atom, substitution: dict[str, Term]) -> Atom:
    """Apply known bindings while leaving not-yet-bound variables intact."""
    return Atom(atom.predicate,
                tuple(substitution.get(t.name, t) if t.kind is TermKind.VARIABLE else t
                      for t in atom.arguments),
                atom.context)


def _join_body(body: tuple[Atom, ...], facts: tuple[Atom, ...],
               budget: ResourceBudget, index: int = 0,
               substitution: dict[str, Term] | None = None,
               premises: tuple[Atom, ...] = ()):
    substitution = dict(substitution or {})
    if index == len(body):
        yield substitution, premises
        return
    pattern = body[index]
    for fact in facts:
        budget.consume_steps()
        candidate = unify(_apply_partial(pattern, substitution), fact)
        if candidate is None:
            continue
        merged = dict(substitution)
        merged.update(candidate)
        yield from _join_body(body, facts, budget, index + 1, merged,
                              premises + (fact,))


def infer(facts: Iterable[Atom], rules: Iterable[Rule],
          budget: ResourceBudget | None = None) -> InferenceResult:
    """Compute finite positive closure; stop explicitly if a budget is exhausted."""
    budget = budget or ResourceBudget()
    known = set(facts)
    if any(any(t.kind is not TermKind.CONSTANT for t in atom.arguments) for atom in known):
        raise GaifiaError("initial facts must be ground (constant-only)")
    ordered_rules = tuple(sorted(rules, key=lambda r: r.rule_id))
    proofs: dict[Atom, Proof] = {}
    try:
        changed = True
        while changed:
            changed = False
            ordered_facts = tuple(sorted(known, key=lambda a: (a.predicate, a.context,
                                    tuple((t.type_name, t.name) for t in a.arguments))))
            for rule in ordered_rules:
                for substitution, premises in _join_body(rule.body, ordered_facts, budget):
                    budget.consume_candidate()
                    conclusion = _instantiate(rule.head, substitution)
                    if conclusion not in known:
                        known.add(conclusion)
                        proofs[conclusion] = Proof(conclusion, rule.rule_id, premises)
                        changed = True
        return InferenceResult(frozenset(known),
                               tuple(proofs[k] for k in sorted(proofs, key=repr)), True)
    except BudgetExceeded as exc:
        return InferenceResult(frozenset(known),
                               tuple(proofs[k] for k in sorted(proofs, key=repr)),
                               False, str(exc))


def query(atom: Atom, facts: Iterable[Atom]) -> tuple[Atom, ...]:
    """Return deterministic ground matches for a query pattern."""
    matches = [fact for fact in facts if unify(atom, fact) is not None]
    return tuple(sorted(matches, key=repr))


__all__ = ["InferenceResult", "Proof", "Rule", "infer", "query", "unify"]
