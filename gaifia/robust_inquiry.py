"""G18: robust inquiry with explicit missingness and post-inquiry adequacy audit.

The selector sees only hypotheses, the query pool and answers revealed so far.
The audit set is kept separate and is consulted only after query selection ends.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping

from .active_inquiry import select_inquiry
from .contrastive_discovery import ContrastivePair
from .core import BudgetExceeded, ResourceBudget


@dataclass(frozen=True, slots=True)
class RobustInquiryResult:
    steps: tuple[tuple[ContrastivePair, bool | None], ...]
    surviving_hypotheses: tuple[str, ...]
    selected_hypothesis: str | None
    audit_accuracy: float | None
    adequate: bool
    complete: bool
    missing_responses: int
    stop_reason: str | None = None


def run_robust_inquiry(
    hypotheses: Mapping[str, Iterable[ContrastivePair]],
    query_pool: Iterable[ContrastivePair],
    responses: Mapping[ContrastivePair, bool | None],
    *,
    audit_labels: Mapping[ContrastivePair, bool] | None = None,
    strategy: str = "disagreement",
    query_budget: int = 10,
    min_audit_accuracy: float = 1.0,
    seed: int = 0,
    budget: ResourceBudget | None = None,
) -> RobustInquiryResult:
    """Run bounded inquiry; None is missing, never coerced to False.

    audit_labels are held out from selection and used only after inquiry to
    detect candidate-set misspecification or poor transfer to an audit domain.
    This is a deterministic harness: noise/shift are represented by the
    supplied response and audit mappings, not generated internally.
    """
    if query_budget < 0:
        raise ValueError("query_budget cannot be negative")
    if not 0.0 <= min_audit_accuracy <= 1.0:
        raise ValueError("min_audit_accuracy must be in [0, 1]")
    pool = tuple(sorted(set(query_pool)))
    if not pool or any(q not in responses for q in pool):
        raise ValueError("responses must define every query-pool item")
    if any(value not in (True, False, None) for value in responses.values()):
        raise ValueError("responses must be True, False, or None")
    audit = dict(audit_labels or {})
    if any(not isinstance(value, bool) for value in audit.values()):
        raise ValueError("audit labels must be boolean")
    normalized = {name: frozenset(values) for name, values in hypotheses.items()}
    revealed: dict[ContrastivePair, bool] = {}
    steps: list[tuple[ContrastivePair, bool | None]] = []
    missing = 0
    budget = budget or ResourceBudget()
    try:
        for round_index in range(min(query_budget, len(pool))):
            available = tuple(q for q in pool if q not in {
                item for item, _ in steps
            })
            if not available:
                break
            current = tuple(sorted(
                name for name, positives in normalized.items()
                if all((q in positives) == label for q, label in revealed.items())
            ))
            if len(current) <= 1:
                break
            # Pass the complete inquiry pool: the selector itself excludes
            # previously revealed items. Passing only `available` would make
            # prior revealed labels look foreign on the second round.
            query = select_inquiry(
                normalized, pool, revealed,
                asked_queries=(item for item, _ in steps),
                strategy=strategy, seed=seed + round_index, budget=budget,
            )
            if query is None:
                break
            response = responses[query]
            steps.append((query, response))
            if response is None:
                missing += 1
            else:
                revealed[query] = response
        survivors = tuple(sorted(
            name for name, positives in normalized.items()
            if all((q in positives) == label for q, label in revealed.items())
        ))
        candidate = survivors[0] if len(survivors) == 1 else None
        accuracy = None
        adequate = False
        if candidate is not None and audit:
            predicted = normalized[candidate]
            accuracy = sum((q in predicted) == label
                           for q, label in audit.items()) / len(audit)
            adequate = accuracy >= min_audit_accuracy
        # A unique version-space survivor is only a candidate. It is not
        # selected as a winner until an independent adequacy audit passes.
        selected = candidate if adequate else None
        return RobustInquiryResult(
            tuple(steps), survivors, selected, accuracy, adequate, True,
            missing, None,
        )
    except BudgetExceeded as exc:
        survivors = tuple(sorted(
            name for name, positives in normalized.items()
            if all((q in positives) == label for q, label in revealed.items())
        ))
        return RobustInquiryResult(
            tuple(steps), survivors, None, None, False, False, missing, str(exc)
        )


__all__ = ["RobustInquiryResult", "run_robust_inquiry"]
