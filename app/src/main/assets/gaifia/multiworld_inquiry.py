"""G19: seeded multi-world comparison of active inquiry strategies.

Worlds are generated independently. The selector receives only training-query
responses; a disjoint audit partition is withheld until inquiry terminates.
This is a finite synthetic benchmark, not open-world learning.
"""
from __future__ import annotations

from dataclasses import dataclass
import random

from .contrastive_discovery import ContrastivePair
from .robust_inquiry import run_robust_inquiry


@dataclass(frozen=True, slots=True)
class WorldResult:
    seed: int
    strategy: str
    query_count: int
    selected: bool
    audit_accuracy: float | None
    exact_audit: bool
    surviving_count: int


@dataclass(frozen=True, slots=True)
class StrategySummary:
    strategy: str
    worlds: int
    selected_worlds: int
    exact_audit_worlds: int
    mean_queries: float
    mean_audit_accuracy: float


@dataclass(frozen=True, slots=True)
class MultiWorldResult:
    results: tuple[WorldResult, ...]
    summaries: tuple[StrategySummary, ...]


def _make_world(seed: int, query_count: int, audit_count: int, candidate_count: int):
    rng = random.Random(seed)
    all_queries = tuple(
        ContrastivePair(f"g19-world-{seed}", "source", f"item-{i}")
        for i in range(query_count + audit_count)
    )
    # The target is a generated finite concept. Candidate alternatives are
    # generated independently; the target is included as a known-in-set control.
    target = frozenset(q for q in all_queries if rng.random() < 0.45)
    hypotheses = {"target": target}
    for index in range(candidate_count - 1):
        while True:
            candidate = frozenset(q for q in all_queries if rng.random() < 0.45)
            if candidate not in hypotheses.values():
                break
        hypotheses[f"alternative-{index}"] = candidate
    training = all_queries[:query_count]
    audit = all_queries[query_count:]
    responses = {q: q in target for q in training}
    audit_labels = {q: q in target for q in audit}
    return hypotheses, training, responses, audit_labels


def run_multiworld_comparison(
    *, seeds: tuple[int, ...] = tuple(range(30)),
    query_count: int = 12,
    audit_count: int = 8,
    candidate_count: int = 5,
    query_budget: int = 12,
) -> MultiWorldResult:
    """Compare disagreement with seeded random under identical label budgets."""
    if not seeds:
        raise ValueError("at least one world seed is required")
    if query_count < 2 or audit_count < 1:
        raise ValueError("query_count must be >=2 and audit_count >=1")
    if candidate_count < 2:
        raise ValueError("candidate_count must be >=2")
    if query_budget < 0 or query_budget > query_count:
        raise ValueError("query_budget must be between zero and query_count")

    rows = []
    for seed in seeds:
        hypotheses, training, responses, audit_labels = _make_world(
            seed, query_count, audit_count, candidate_count
        )
        for strategy in ("disagreement", "random"):
            result = run_robust_inquiry(
                hypotheses, training, responses,
                audit_labels=audit_labels,
                strategy=strategy,
                query_budget=query_budget,
                seed=seed,
                min_audit_accuracy=1.0,
            )
            rows.append(WorldResult(
                seed=seed,
                strategy=strategy,
                query_count=len(result.steps),
                selected=result.selected_hypothesis is not None,
                audit_accuracy=result.audit_accuracy,
                exact_audit=result.adequate,
                surviving_count=len(result.surviving_hypotheses),
            ))

    summaries = []
    for strategy in ("disagreement", "random"):
        group = [row for row in rows if row.strategy == strategy]
        accuracies = [row.audit_accuracy or 0.0 for row in group]
        summaries.append(StrategySummary(
            strategy=strategy,
            worlds=len(group),
            selected_worlds=sum(row.selected for row in group),
            exact_audit_worlds=sum(row.exact_audit for row in group),
            mean_queries=sum(row.query_count for row in group) / len(group),
            mean_audit_accuracy=sum(accuracies) / len(accuracies),
        ))
    return MultiWorldResult(tuple(rows), tuple(summaries))


__all__ = [
    "MultiWorldResult", "StrategySummary", "WorldResult",
    "run_multiworld_comparison",
]
