"""G11: discover recurring typed relational motifs directly from observations.

This miner does not require previously induced target rules or a task-specific
predicate name. It proposes binary intermediate relations for repeated
two-atom paths. Proposals are descriptive abstractions, not trusted facts.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from itertools import combinations
from typing import Iterable

from .core import Atom, BudgetExceeded, ResourceBudget, Term, TermKind
from .reasoning import Rule


@dataclass(frozen=True, slots=True)
class MotifProposal:
    definition: Rule
    support: int
    supporting_pairs: tuple[tuple[str, str], ...]
    source_predicates: tuple[str, str]


@dataclass(frozen=True, slots=True)
class MotifDiscoveryResult:
    proposals: tuple[MotifProposal, ...]
    complete: bool
    observations_examined: int
    candidate_motifs_examined: int
    stop_reason: str | None = None


def _pattern(first: Atom, second: Atom, shared: Term) -> tuple:
    """Canonical path pattern with typed external endpoints."""
    left = next(t for t in first.arguments if t != shared)
    right = next(t for t in second.arguments if t != shared)
    # Encode orientation explicitly; shared variable may be either argument.
    shared_first = first.arguments.index(shared)
    shared_second = second.arguments.index(shared)
    return (
        first.predicate, first.context,
        (shared_first, left.type_name, shared.type_name),
        second.predicate,
        (shared_second, shared.type_name, right.type_name),
        left.type_name, right.type_name,
    )


def discover_recurrent_motifs(
    observations: Iterable[Atom],
    *,
    min_support: int = 2,
    max_proposals: int = 100,
    budget: ResourceBudget | None = None,
) -> MotifDiscoveryResult:
    """Mine recurring typed two-edge paths from ground binary observations.

    Support counts distinct ordered endpoint pairs for each canonical path
    pattern. Input relation names are data, not hard-coded task cues. The
    output defines a new predicate over path endpoints. No target labels or
    previously induced rules are required.
    """
    if min_support < 2:
        raise ValueError("min_support must be at least 2")
    if max_proposals < 1:
        raise ValueError("max_proposals must be positive")
    budget = budget or ResourceBudget()
    facts = tuple(observations)
    groups: dict[tuple, set[tuple[str, str]]] = {}
    example_terms: dict[tuple, tuple[Term, Term]] = {}
    examined = 0
    try:
        for fact in facts:
            budget.consume_steps()
            if len(fact.arguments) != 2 or any(
                t.kind is not TermKind.CONSTANT for t in fact.arguments
            ):
                continue
            examined += 1

        by_context: dict[str, list[Atom]] = {}
        for fact in facts:
            if len(fact.arguments) == 2 and all(
                t.kind is TermKind.CONSTANT for t in fact.arguments
            ):
                by_context.setdefault(fact.context, []).append(fact)

        for context, rows in sorted(by_context.items()):
            for first, second in combinations(rows, 2):
                budget.consume_candidate()
                if first == second:
                    continue
                # A directed path first: left -> shared -> right.
                for i, shared_a in enumerate(first.arguments):
                    for j, shared_b in enumerate(second.arguments):
                        if shared_a != shared_b:
                            continue
                        left = first.arguments[1-i]
                        right = second.arguments[1-j]
                        if left.name == right.name or left.type_name == "" or right.type_name == "":
                            continue
                        key = _pattern(first, second, shared_a)
                        groups.setdefault(key, set()).add((left.name, right.name))
                        example_terms.setdefault(key, (left, right))
        proposals = []
        for key, pairs in groups.items():
            budget.consume_candidate()
            if len(pairs) < min_support:
                continue
            first_pred, motif_context, first_sig, second_pred, second_sig, left_type, right_type = key
            digest = hashlib.sha256(repr(key).encode()).hexdigest()[:12]
            x = Term("X", TermKind.VARIABLE, left_type)
            y = Term("Y", TermKind.VARIABLE, right_type)
            middle_type = first_sig[2]
            m = Term("M", TermKind.VARIABLE, middle_type)
            first_shared_index = first_sig[0]
            second_shared_index = second_sig[0]
            first_args = (m, x) if first_shared_index == 0 else (x, m)
            second_args = (y, m) if second_shared_index == 1 else (m, y)
            # second_sig stores shared argument position; orient accordingly.
            second_args = (m, y) if second_shared_index == 0 else (y, m)
            body = (
                Atom(first_pred, first_args, motif_context),
                Atom(second_pred, second_args, motif_context),
            )
            head = Atom(f"g11_motif_{digest}", (x, y), context)
            definition = Rule(f"g11:motif:{digest}", head, body)
            proposals.append(MotifProposal(
                definition, len(pairs), tuple(sorted(pairs)),
                (first_pred, second_pred),
            ))
        proposals.sort(key=lambda p: (-p.support, p.definition.head.predicate))
        return MotifDiscoveryResult(
            tuple(proposals[:max_proposals]), True, examined,
            budget.candidates_used, None,
        )
    except BudgetExceeded as exc:
        return MotifDiscoveryResult(
            (), False, examined, budget.candidates_used, str(exc)
        )


__all__ = ["MotifDiscoveryResult", "MotifProposal", "discover_recurrent_motifs"]
