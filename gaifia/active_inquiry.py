"""G13: cost-bounded active inquiry over competing symbolic hypotheses.

The selector sees only candidate predictions and labels already revealed to it.
Oracle labels are consulted only after a query has been selected.
"""
from __future__ import annotations

from dataclasses import dataclass
import random
from typing import Iterable, Mapping

from .core import BudgetExceeded, ResourceBudget
from .contrastive_discovery import ContrastivePair


@dataclass(frozen=True, slots=True)
class InquiryStep:
    query: ContrastivePair
    label: bool
    surviving_hypotheses: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ActiveInquiryResult:
    strategy: str
    steps: tuple[InquiryStep, ...]
    surviving_hypotheses: tuple[str, ...]
    complete: bool
    stop_reason: str | None = None


def _consistent_hypotheses(hypotheses, revealed):
    return tuple(sorted(
        name for name, predicted_positive in hypotheses.items()
        if all((query in predicted_positive) == label
               for query, label in revealed.items())
    ))


def select_inquiry(
    hypotheses: Mapping[str, Iterable[ContrastivePair]],
    query_pool: Iterable[ContrastivePair],
    revealed_labels: Mapping[ContrastivePair, bool] | None = None,
    *,
    asked_queries: Iterable[ContrastivePair] = (),
    strategy: str = "disagreement",
    seed: int = 0,
    budget: ResourceBudget | None = None,
) -> ContrastivePair | None:
    """Select one query without access to hidden or oracle labels."""
    if strategy not in {"disagreement", "random"}:
        raise ValueError("strategy must be disagreement or random")
    normalized = {name: frozenset(values) for name, values in hypotheses.items()}
    if len(normalized) < 2 or any(not name.strip() for name in normalized):
        raise ValueError("at least two named hypotheses are required")
    pool = tuple(sorted(set(query_pool)))
    revealed = dict(revealed_labels or {})
    if any(query not in pool for query in revealed):
        raise ValueError("revealed labels must belong to the query pool")
    asked = frozenset(asked_queries)
    if not asked.issubset(pool):
        raise ValueError("asked queries must belong to the query pool")
    available = tuple(query for query in pool if query not in revealed and query not in asked)
    if not available:
        return None
    consistent = _consistent_hypotheses(normalized, revealed)
    if not consistent:
        raise ValueError("revealed evidence is inconsistent with every hypothesis")
    if strategy == "random":
        return random.Random(seed).choice(available)

    budget = budget or ResourceBudget()
    best_query = None
    best_score = 0
    for query in available:
        budget.consume_candidate()
        yes_count = sum(query in normalized[name] for name in consistent)
        no_count = len(consistent) - yes_count
        score = yes_count * no_count
        if score > best_score or (
            score == best_score and score > 0
            and (best_query is None or query < best_query)
        ):
            best_score = score
            best_query = query
    return best_query


def run_active_inquiry(
    hypotheses: Mapping[str, Iterable[ContrastivePair]],
    query_pool: Iterable[ContrastivePair],
    oracle_labels: Mapping[ContrastivePair, bool],
    *,
    strategy: str = "disagreement",
    query_budget: int = 10,
    seed: int = 0,
    budget: ResourceBudget | None = None,
) -> ActiveInquiryResult:
    """Run inquiry; reveal an oracle label only after selecting its query."""
    if query_budget < 0:
        raise ValueError("query_budget cannot be negative")
    normalized = {name: frozenset(values) for name, values in hypotheses.items()}
    pool = tuple(sorted(set(query_pool)))
    if any(query not in oracle_labels for query in pool):
        raise ValueError("oracle must define a label for every pool item")
    revealed = {}
    steps = []
    budget = budget or ResourceBudget()
    try:
        for round_index in range(query_budget):
            current = _consistent_hypotheses(normalized, revealed)
            if not current or len(current) <= 1:
                break
            query = select_inquiry(
                normalized, pool, revealed, strategy=strategy,
                seed=seed + round_index, budget=budget,
            )
            if query is None:
                break
            # The oracle is read only after the selector has returned a query.
            label = oracle_labels[query]
            revealed[query] = label
            survivors = _consistent_hypotheses(normalized, revealed)
            steps.append(InquiryStep(query, label, survivors))
        final = _consistent_hypotheses(normalized, revealed)
        return ActiveInquiryResult(
            strategy, tuple(steps), final, True,
            "query budget exhausted" if len(steps) >= query_budget else None,
        )
    except BudgetExceeded as exc:
        final = _consistent_hypotheses(normalized, revealed)
        return ActiveInquiryResult(strategy, tuple(steps), final, False, str(exc))


__all__ = ["ActiveInquiryResult", "InquiryStep", "run_active_inquiry", "select_inquiry"]
