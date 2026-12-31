"""G7: bounded branching relational rule induction.

Unlike G6's linear chains, G7 searches connected relational body graphs.
Variables may be shared by multiple atoms, allowing cycles and branches.
Candidates are finite, typed, resource-bounded, and never auto-promoted.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from typing import Iterable, Iterator

from .core import Atom, BudgetExceeded, GaifiaError, ResourceBudget, Term, TermKind
from .induction import RuleScore, _ground
from .reasoning import Rule, infer


@dataclass(frozen=True, slots=True)
class BranchingInductionResult:
    candidates: tuple[RuleScore, ...]
    complete: bool
    stop_reason: str | None = None
    body_length: int = 3
    max_variables: int = 3


def _partitions(slot_count: int, max_variables: int) -> Iterator[tuple[int, ...]]:
    """Yield canonical restricted-growth strings for variable partitions."""
    if slot_count < 1 or max_variables < 1:
        return

    def visit(prefix: tuple[int, ...], largest: int):
        if len(prefix) == slot_count:
            yield prefix
            return
        upper = min(largest + 1, max_variables - 1)
        for value in range(upper + 1):
            yield from visit(prefix + (value,), max(largest, value))

    yield from visit((0,), 0)


def _connected(assignments: tuple[int, ...], atom_count: int) -> bool:
    parent = list(range(max(assignments) + 1))

    def find(value: int) -> int:
        while parent[value] != value:
            parent[value] = parent[parent[value]]
            value = parent[value]
        return value

    for index in range(atom_count):
        left, right = assignments[2 * index:2 * index + 2]
        a, b = find(left), find(right)
        if a != b:
            parent[a] = b
    return len({find(value) for value in range(len(parent))}) == 1


def induce_branching_rules(
    target_predicate: str,
    background_facts: Iterable[Atom],
    positive_examples: Iterable[Atom],
    negative_examples: Iterable[Atom],
    *,
    body_length: int = 3,
    max_variables: int = 3,
    budget: ResourceBudget | None = None,
) -> BranchingInductionResult:
    """Search connected typed binary body graphs of a fixed bounded size.

    Every body atom is a binary background predicate. The same variable may
    occur in any argument position, so candidates include linear chains,
    branches, shared-endpoint constraints, and cycles. The head endpoints
    must be distinct variables in the target's declared argument types.
    """
    if body_length < 2 or max_variables < 2:
        raise GaifiaError("body_length and max_variables must both be >= 2")
    if max_variables > 2 * body_length:
        raise GaifiaError("max_variables cannot exceed the number of argument slots")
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
        if any(term.kind is not TermKind.CONSTANT for term in fact.arguments):
            raise GaifiaError("background facts must be ground")
        signature = (fact.arguments[0].type_name, fact.arguments[1].type_name)
        previous = signatures.setdefault(fact.predicate, signature)
        if previous != signature:
            raise GaifiaError(f"inconsistent signature for predicate {fact.predicate}")

    predicates = tuple(sorted(signatures))
    candidates: list[RuleScore] = []
    seen: set[tuple] = set()
    try:
        partitions = tuple(_partitions(2 * body_length, max_variables))
        for sequence in product(predicates, repeat=body_length):
            for assignment in partitions:
                if not _connected(assignment, body_length):
                    continue
                variable_count = max(assignment) + 1
                variable_types: list[str | None] = [None] * variable_count
                compatible = True
                for atom_index, predicate in enumerate(sequence):
                    signature = signatures[predicate]
                    for side in (0, 1):
                        variable = assignment[2 * atom_index + side]
                        value = signature[side]
                        if variable_types[variable] is None:
                            variable_types[variable] = value
                        elif variable_types[variable] != value:
                            compatible = False
                            break
                    if not compatible:
                        break
                if not compatible:
                    continue
                for head_left, head_right in product(range(variable_count), repeat=2):
                    if head_left == head_right:
                        continue
                    if (variable_types[head_left], variable_types[head_right]) != endpoint_types:
                        continue
                    # Canonicalize body atom order for stable identity and avoid
                    # duplicate candidates caused by permutations of the same body.
                    body_spec = tuple(sorted(
                        (sequence[i], assignment[2 * i], assignment[2 * i + 1])
                        for i in range(body_length)
                    ))
                    key = (body_spec, head_left, head_right, tuple(variable_types))
                    if key in seen:
                        continue
                    seen.add(key)
                    budget.consume_candidate()
                    variables = tuple(
                        Term(f"V{i}", TermKind.VARIABLE, variable_types[i])
                        for i in range(variable_count)
                    )
                    body = tuple(
                        Atom(predicate, (variables[left], variables[right]), context)
                        for predicate, left, right in body_spec
                    )
                    head = Atom(target_predicate,
                                (variables[head_left], variables[head_right]),
                                context)
                    rule_id = "g7:" + repr(key)
                    rule = Rule(rule_id, head, body)
                    evaluated = infer(facts, (rule,), budget)
                    if not evaluated.complete:
                        raise BudgetExceeded(evaluated.stop_reason or
                                             "inference budget exhausted")
                    derived = {a for a in evaluated.facts
                               if a.predicate == target_predicate}
                    candidates.append(RuleScore(
                        rule,
                        sum(example in derived for example in positives),
                        sum(example not in derived for example in positives),
                        sum(example in derived for example in negatives),
                    ))
        candidates.sort(key=lambda item: (
            not item.acceptable, item.covered_negative, item.missed_positive,
            len(item.rule.body), item.rule.rule_id))
        return BranchingInductionResult(tuple(candidates), True, None,
                                        body_length, max_variables)
    except BudgetExceeded as exc:
        candidates.sort(key=lambda item: (
            not item.acceptable, item.covered_negative, item.missed_positive,
            len(item.rule.body), item.rule.rule_id))
        return BranchingInductionResult(tuple(candidates), False, str(exc),
                                        body_length, max_variables)


__all__ = ["BranchingInductionResult", "induce_branching_rules"]
