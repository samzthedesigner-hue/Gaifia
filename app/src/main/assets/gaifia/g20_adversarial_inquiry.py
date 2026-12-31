"""G20: controlled inquiry under noise, missingness, repeats and shift.

The benchmark is synthetic and paired: each strategy sees the same generated
world and the same response channel. Audit labels are withheld until inquiry
ends. Candidate-set misspecification is an explicit experimental condition.
"""
from __future__ import annotations

from dataclasses import dataclass
import random

from .contrastive_discovery import ContrastivePair
from .robust_inquiry import run_robust_inquiry


@dataclass(frozen=True, slots=True)
class G20Condition:
    name: str
    noise_rate: float = 0.0
    missing_rate: float = 0.0
    audit_shift_rate: float = 0.0
    repeat_count: int = 2
    include_target: bool = True


@dataclass(frozen=True, slots=True)
class G20WorldResult:
    seed: int
    condition: str
    strategy: str
    query_count: int
    selected: bool
    audit_accuracy: float | None
    adequate: bool
    surviving_count: int
    missing_count: int
    contradictory_groups: int


@dataclass(frozen=True, slots=True)
class G20Summary:
    condition: str
    strategy: str
    worlds: int
    audited_worlds: int
    selected_worlds: int
    adequate_worlds: int
    mean_queries: float
    mean_audit_accuracy: float
    mean_missing: float
    mean_contradictory_groups: float


@dataclass(frozen=True, slots=True)
class G20Result:
    results: tuple[G20WorldResult, ...]
    summaries: tuple[G20Summary, ...]


DEFAULT_CONDITIONS = (
    G20Condition("clean"),
    G20Condition("noisy", noise_rate=0.15),
    G20Condition("missing", missing_rate=0.25),
    G20Condition("contradictory_repeats", noise_rate=0.35, repeat_count=3),
    G20Condition("distribution_shift", audit_shift_rate=0.5),
    G20Condition("misspecified_candidates", include_target=False),
)


def _world(seed: int, condition: G20Condition, train_items: int, audit_items: int,
           candidate_count: int):
    rng = random.Random(seed * 1009 + sum(map(ord, condition.name)))
    latent_count = train_items + audit_items
    target = {i for i in range(latent_count) if rng.random() < 0.45}
    hypotheses_latent = {}
    if condition.include_target:
        hypotheses_latent["target"] = frozenset(target)
    index = 0
    while len(hypotheses_latent) < candidate_count:
        candidate = frozenset(i for i in range(latent_count) if rng.random() < 0.45)
        matches_target_audit = all(
            (i in candidate) == (i in target)
            for i in range(train_items, latent_count)
        )
        # In the explicit misspecification condition, no candidate is allowed
        # to coincidentally match every held-out target label.
        if (candidate not in hypotheses_latent.values()
                and (condition.include_target or not matches_target_audit)):
            hypotheses_latent[f"candidate-{index}"] = candidate
            index += 1

    training = tuple(
        ContrastivePair(f"g20-{seed}-{condition.name}", f"item-{i}",
                        f"replica-{replica}")
        for i in range(train_items)
        for replica in range(condition.repeat_count)
    )
    audit = tuple(
        ContrastivePair(f"g20-audit-{seed}-{condition.name}", f"audit-{i}", "heldout")
        for i in range(audit_items)
    )
    def latent_index(query):
        if query.context.startswith("g20-audit-"):
            return train_items + int(query.left.split("-")[1])
        return int(query.left.split("-")[1])

    # Candidate extensions cover both partitions. Only training observations
    # enter the selector; the audit partition remains withheld until evaluation.
    hypotheses = {
        name: frozenset(q for q in training + audit if latent_index(q) in positives)
        for name, positives in hypotheses_latent.items()
    }
    responses = {}
    for query in training:
        label = latent_index(query) in target
        if rng.random() < condition.missing_rate:
            responses[query] = None
        else:
            responses[query] = not label if rng.random() < condition.noise_rate else label

    audit_labels = {}
    for query in audit:
        label = latent_index(query) in target
        if rng.random() < condition.audit_shift_rate:
            label = not label
        audit_labels[query] = label
    return hypotheses, training, responses, audit_labels


def _contradictory_groups(training, responses):
    grouped = {}
    for query in training:
        if responses[query] is not None:
            grouped.setdefault(query.left, set()).add(responses[query])
    return sum(len(labels) > 1 for labels in grouped.values())


def run_g20_experiments(
    *, seeds: tuple[int, ...] = tuple(range(20)),
    conditions: tuple[G20Condition, ...] = DEFAULT_CONDITIONS,
    train_items: int = 10,
    audit_items: int = 8,
    candidate_count: int = 5,
    query_budget: int = 20,
) -> G20Result:
    """Run paired disagreement/random experiments across adverse conditions."""
    if not seeds or not conditions:
        raise ValueError("at least one seed and condition are required")
    if train_items < 2 or audit_items < 1 or candidate_count < 2:
        raise ValueError("invalid world dimensions")
    if query_budget < 0 or query_budget > train_items * max(c.repeat_count for c in conditions):
        raise ValueError("query budget exceeds the largest training pool")
    for condition in conditions:
        if not 0 <= condition.noise_rate <= 1:
            raise ValueError("noise_rate must be in [0, 1]")
        if not 0 <= condition.missing_rate <= 1:
            raise ValueError("missing_rate must be in [0, 1]")
        if not 0 <= condition.audit_shift_rate <= 1:
            raise ValueError("audit_shift_rate must be in [0, 1]")
        if condition.repeat_count < 1:
            raise ValueError("repeat_count must be positive")

    rows = []
    for seed in seeds:
        for condition in conditions:
            hypotheses, pool, responses, audit = _world(
                seed, condition, train_items, audit_items, candidate_count
            )
            contradictions = _contradictory_groups(pool, responses)
            for strategy in ("disagreement", "random"):
                result = run_robust_inquiry(
                    hypotheses, pool, responses, audit_labels=audit,
                    strategy=strategy, query_budget=min(query_budget, len(pool)),
                    seed=seed, min_audit_accuracy=1.0,
                )
                rows.append(G20WorldResult(
                    seed, condition.name, strategy, len(result.steps),
                    result.selected_hypothesis is not None, result.audit_accuracy,
                    result.adequate, len(result.surviving_hypotheses),
                    result.missing_responses, contradictions,
                ))

    summaries = []
    for condition in conditions:
        for strategy in ("disagreement", "random"):
            group = [r for r in rows if r.condition == condition.name and r.strategy == strategy]
            audited = [r.audit_accuracy for r in group if r.audit_accuracy is not None]
            summaries.append(G20Summary(
                condition.name, strategy, len(group), len(audited),
                sum(r.selected for r in group), sum(r.adequate for r in group),
                sum(r.query_count for r in group) / len(group),
                sum(audited) / len(audited) if audited else 0.0,
                sum(r.missing_count for r in group) / len(group),
                sum(r.contradictory_groups for r in group) / len(group),
            ))
    return G20Result(tuple(rows), tuple(summaries))


__all__ = [
    "DEFAULT_CONDITIONS", "G20Condition", "G20Result", "G20Summary",
    "G20WorldResult", "run_g20_experiments",
]
