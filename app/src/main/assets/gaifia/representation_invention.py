"""G9: bounded invention of reusable intermediate relational predicates.

G9 factors a repeated proper prefix from multiple independently induced chain
rules into one explicitly defined intermediate relation. This is a constrained
form of relational abstraction / common-subexpression invention, not arbitrary
predicate invention or unconstrained program synthesis.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from typing import Iterable

from .core import Atom, BudgetExceeded, ResourceBudget, Term, TermKind
from .reasoning import Rule


@dataclass(frozen=True, slots=True)
class IntermediateInventionResult:
    definition_rule: Rule | None
    rewritten_rules: tuple[Rule, ...]
    shared_prefix_length: int
    complete: bool
    stop_reason: str | None = None
    candidates_examined: int = 0

    @property
    def invented(self) -> bool:
        return self.complete and self.definition_rule is not None


def _variable_names(rule: Rule, atoms: Iterable[Atom]) -> set[str]:
    return {
        term.name
        for atom in atoms
        for term in atom.arguments
        if term.kind is TermKind.VARIABLE
    }


def _atom_pattern(atom: Atom, variable_order: dict[str, int]) -> tuple:
    arguments = []
    for term in atom.arguments:
        if term.kind is TermKind.VARIABLE:
            arguments.append(("v", term.type_name, variable_order[term.name]))
        else:
            arguments.append(("c", term.type_name, term.name))
    return atom.predicate, atom.context, tuple(arguments)


def _rule_prefix_pattern(rule: Rule, length: int) -> tuple:
    order: dict[str, int] = {}
    for atom in rule.body[:length]:
        for term in atom.arguments:
            if term.kind is TermKind.VARIABLE and term.name not in order:
                order[term.name] = len(order)
    return tuple(_atom_pattern(atom, order) for atom in rule.body[:length])


def _boundary(rule: Rule, prefix_length: int) -> tuple[Term, Term] | None:
    prefix = rule.body[:prefix_length]
    suffix = rule.body[prefix_length:]
    prefix_vars = _variable_names(rule, prefix)
    suffix_vars = _variable_names(rule, suffix)
    shared = prefix_vars & suffix_vars
    start = rule.head.arguments[0]
    if (len(shared) != 1 or start.kind is not TermKind.VARIABLE
            or start.name not in prefix_vars or start.name in suffix_vars):
        return None
    boundary_name = next(iter(shared))
    boundary_term = next(
        term for atom in prefix for term in atom.arguments
        if term.kind is TermKind.VARIABLE and term.name == boundary_name
    )
    return start, boundary_term


def invent_shared_intermediate_relation(
    rules: Iterable[Rule],
    *,
    min_prefix_length: int = 2,
    budget: ResourceBudget | None = None,
) -> IntermediateInventionResult:
    """Factor the longest common proper body prefix shared by distinct rules.

    Rules must be ordered chain rules with the same typed prefix structure.
    Every rule must have a single variable boundary between prefix and suffix,
    and the first head argument must be the prefix's external start variable.
    The invented predicate is defined by the common prefix and replaces that
    prefix in every supplied rule. Rules remain proposals.
    """
    values = tuple(rules)
    shared_budget = budget or ResourceBudget()
    if len(values) < 2:
        return IntermediateInventionResult(
            None, (), 0, True, "at least two rules are required", 0
        )
    if len({rule.head.predicate for rule in values}) < 2:
        return IntermediateInventionResult(
            None, (), 0, True, "rules must describe distinct target predicates", 0
        )
    if min_prefix_length < 1:
        raise ValueError("min_prefix_length must be positive")
    if len({rule.head.context for rule in values}) != 1:
        return IntermediateInventionResult(
            None, (), 0, True, "rules must share one semantic context", 0
        )
    if len({len(rule.body) for rule in values}) < 1:
        return IntermediateInventionResult(None, (), 0, True, None, 0)

    max_cut = min(len(rule.body) for rule in values) - 1
    examined = 0
    try:
        for cut in range(max_cut, min_prefix_length - 1, -1):
            shared_budget.consume_candidate()
            examined += 1
            pattern = _rule_prefix_pattern(values[0], cut)
            if any(_rule_prefix_pattern(rule, cut) != pattern
                   for rule in values[1:]):
                continue
            boundaries = [_boundary(rule, cut) for rule in values]
            if any(value is None for value in boundaries):
                continue

            first_start, first_boundary = boundaries[0]
            if any(
                start.type_name != first_start.type_name
                or boundary.type_name != first_boundary.type_name
                for start, boundary in boundaries[1:]
            ):
                continue

            prefix = values[0].body[:cut]
            signature = repr(pattern).encode("utf-8")
            digest = hashlib.sha256(signature).hexdigest()[:12]
            predicate = f"g9_intermediate_{digest}"
            invented_head = Atom(
                predicate, (first_start, first_boundary),
                values[0].head.context,
            )
            definition = Rule(
                f"g9:define:{digest}", invented_head, prefix
            )

            rewritten = []
            for rule, pair in zip(values, boundaries):
                start, boundary = pair
                invented_atom = Atom(
                    predicate, (start, boundary), rule.head.context
                )
                rewritten.append(Rule(
                    f"g9:rewrite:{rule.rule_id}",
                    rule.head,
                    (invented_atom, *rule.body[cut:]),
                ))
            return IntermediateInventionResult(
                definition, tuple(rewritten), cut, True, None, examined
            )

        return IntermediateInventionResult(
            None, (), 0, True, "no reusable common prefix found", examined
        )
    except BudgetExceeded as exc:
        return IntermediateInventionResult(
            None, (), 0, False, str(exc), examined
        )


__all__ = [
    "IntermediateInventionResult",
    "invent_shared_intermediate_relation",
]
