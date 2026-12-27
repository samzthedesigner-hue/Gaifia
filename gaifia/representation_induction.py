"""G8: evidence-driven selection among bounded representation families.

This controller compares the existing G6 linear-chain and G7 connected-graph
learners under one shared resource budget. It selects only after every family
has completed; an incomplete family cannot be treated as a losing hypothesis.
The families themselves are predefined. G8 selects among them; it does not
yet invent new representation languages.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .branching_induction import induce_branching_rules
from .chain_induction import induce_chain_rules
from .core import Atom, ResourceBudget
from .induction import RuleScore


@dataclass(frozen=True, slots=True)
class RepresentationEvaluation:
    family: str
    candidates: tuple[RuleScore, ...]
    complete: bool
    stop_reason: str | None = None

    @property
    def exact_candidates(self) -> tuple[RuleScore, ...]:
        return tuple(candidate for candidate in self.candidates
                     if candidate.acceptable)


@dataclass(frozen=True, slots=True)
class RepresentationInductionResult:
    evaluations: tuple[RepresentationEvaluation, ...]
    selected_family: str | None
    selected_candidate: RuleScore | None
    complete: bool
    stop_reason: str | None = None
    candidates_used: int = 0
    steps_used: int = 0

    @property
    def selected(self) -> bool:
        return self.complete and self.selected_candidate is not None


def _complexity(candidate: RuleScore, family: str) -> tuple:
    """A transparent MDL-like proxy: atoms, variables, then family tie-break."""
    variables = {
        term.name
        for atom in (candidate.rule.head, *candidate.rule.body)
        for term in atom.arguments
        if term.kind.value == "variable"
    }
    family_rank = {"chain": 0, "connected_graph": 1}
    return (len(candidate.rule.body), len(variables),
            family_rank.get(family, 99), candidate.rule.rule_id)


def induce_representation(
    target_predicate: str,
    background_facts: Iterable[Atom],
    positive_examples: Iterable[Atom],
    negative_examples: Iterable[Atom],
    *,
    chain_min_length: int = 2,
    chain_max_length: int = 3,
    graph_body_length: int = 3,
    graph_max_variables: int = 3,
    budget: ResourceBudget | None = None,
) -> RepresentationInductionResult:
    """Compare chain and connected-graph representations using labelled data.

    Both learners receive exactly the same observations and share one budget.
    A representation is eligible only when its learner completes. If either
    family is incomplete, no winner is declared because the comparison is
    not exhaustive. Exact candidates are ranked by a simple explicit
    complexity proxy; candidates remain proposals, never auto-promoted.
    """
    shared_budget = budget or ResourceBudget()
    facts = tuple(background_facts)
    positives = tuple(positive_examples)
    negatives = tuple(negative_examples)

    chain = induce_chain_rules(
        target_predicate, facts, positives, negatives,
        min_body_length=chain_min_length,
        max_body_length=chain_max_length,
        budget=shared_budget,
    )
    chain_eval = RepresentationEvaluation(
        "chain", chain.candidates, chain.complete, chain.stop_reason
    )

    graph = induce_branching_rules(
        target_predicate, facts, positives, negatives,
        body_length=graph_body_length,
        max_variables=graph_max_variables,
        budget=shared_budget,
    )
    graph_eval = RepresentationEvaluation(
        "connected_graph", graph.candidates, graph.complete,
        graph.stop_reason,
    )
    evaluations = (chain_eval, graph_eval)

    if not all(item.complete for item in evaluations):
        reasons = [f"{item.family}: {item.stop_reason}"
                   for item in evaluations if not item.complete]
        return RepresentationInductionResult(
            evaluations, None, None, False, "; ".join(reasons),
            shared_budget.candidates_used, shared_budget.steps_used,
        )

    eligible = [
        (candidate, evaluation.family)
        for evaluation in evaluations
        for candidate in evaluation.exact_candidates
    ]
    if not eligible:
        selected_family, selected_candidate = None, None
    else:
        selected_candidate, selected_family = min(
            eligible, key=lambda pair: _complexity(pair[0], pair[1])
        )

    return RepresentationInductionResult(
        evaluations, selected_family, selected_candidate, True, None,
        shared_budget.candidates_used, shared_budget.steps_used,
    )


__all__ = [
    "RepresentationEvaluation", "RepresentationInductionResult",
    "induce_representation",
]
