"""G21: anchor-calibrated source reliability and evidence aggregation.

Reliability is estimated only from a disjoint labelled anchor set. Task labels
are used only for final metrics. Weighted vote scores are diagnostics, not
guaranteed calibrated probabilities.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Mapping


@dataclass(frozen=True, slots=True)
class SourceProfile:
    source: str
    anchors_seen: int
    correct: int
    reliability: float


@dataclass(frozen=True, slots=True)
class Decision:
    item: str
    label: bool | None
    score: float | None
    confidence: float | None
    votes: int


@dataclass(frozen=True, slots=True)
class MethodMetrics:
    method: str
    items: int
    coverage: float
    accuracy_when_covered: float
    brier_score: float
    expected_calibration_error: float


@dataclass(frozen=True, slots=True)
class WorldMetrics:
    seed: int
    condition: str
    profiles: tuple[SourceProfile, ...]
    metrics: tuple[MethodMetrics, ...]


@dataclass(frozen=True, slots=True)
class G21Result:
    worlds: tuple[WorldMetrics, ...]
    summaries: tuple[MethodMetrics, ...]


def estimate_source_profiles(
    anchor_truth: Mapping[str, bool],
    anchor_observations: Mapping[str, Mapping[str, bool | None]],
    *, alpha: float = 1.0, beta: float = 1.0,
) -> tuple[SourceProfile, ...]:
    """Estimate each source's accuracy from anchors only (Beta smoothing)."""
    if alpha <= 0 or beta <= 0:
        raise ValueError("prior parameters must be positive")
    profiles = []
    for source in sorted(anchor_observations):
        seen = [(item, label) for item, label in anchor_observations[source].items()
                if item in anchor_truth and label is not None]
        correct = sum(label == anchor_truth[item] for item, label in seen)
        reliability = (correct + alpha) / (len(seen) + alpha + beta)
        profiles.append(SourceProfile(source, len(seen), correct, reliability))
    return tuple(profiles)


def aggregate_evidence(
    task_observations: Mapping[str, Mapping[str, bool | None]],
    profiles: tuple[SourceProfile, ...],
    *, method: str = "weighted", min_confidence: float = 0.60,
) -> tuple[Decision, ...]:
    """Aggregate task observations without seeing task ground truth."""
    if method not in {"weighted", "majority"}:
        raise ValueError("method must be weighted or majority")
    if not 0.5 <= min_confidence <= 1.0:
        raise ValueError("min_confidence must be in [0.5, 1]")
    reliability = {p.source: p.reliability for p in profiles}
    decisions = []
    for item in sorted(task_observations):
        weighted_yes = weighted_total = 0.0
        yes = no = 0
        for source, label in task_observations[item].items():
            if label is None:
                continue
            yes += int(label)
            no += int(not label)
            r = reliability.get(source)
            if method == "weighted" and r is not None:
                weight = abs(2.0 * r - 1.0)
                corrected = label if r >= 0.5 else not label
                weighted_yes += weight * int(corrected)
                weighted_total += weight
        votes = yes + no
        if method == "majority":
            score = yes / votes if votes else None
        else:
            score = weighted_yes / weighted_total if weighted_total else None
        if score is None:
            decisions.append(Decision(item, None, None, None, votes))
            continue
        confidence = max(score, 1.0 - score)
        label = (score >= 0.5) if confidence >= min_confidence else None
        decisions.append(Decision(item, label, score, confidence, votes))
    return tuple(decisions)


def _metrics(method: str, decisions: tuple[Decision, ...],
             truth: Mapping[str, bool]) -> MethodMetrics:
    covered = [d for d in decisions if d.label is not None and d.item in truth]
    accuracy = (sum(d.label == truth[d.item] for d in covered) / len(covered)
                if covered else 0.0)
    scored = [d for d in decisions if d.score is not None and d.item in truth]
    brier = (sum((d.score - float(truth[d.item])) ** 2 for d in scored) / len(scored)
             if scored else 1.0)
    ece = 0.0
    if scored:
        for lower in (0.0, 0.2, 0.4, 0.6, 0.8):
            upper = lower + 0.2
            bucket = [d for d in scored if lower <= d.score < upper
                      or (upper == 1.0 and d.score == 1.0)]
            if bucket:
                confidence = sum(d.score for d in bucket) / len(bucket)
                observed = sum(truth[d.item] for d in bucket) / len(bucket)
                ece += len(bucket) / len(scored) * abs(confidence - observed)
    return MethodMetrics(
        method, len(truth), len(covered) / len(truth) if truth else 0.0,
        accuracy, brier, ece,
    )


def _make_world(seed: int, condition: str, anchor_count: int, task_count: int):
    rng = random.Random(seed * 2029 + sum(map(ord, condition)))
    sources = {"reliable": 0.95, "good": 0.85, "weak": 0.65, "bad": 0.35}
    if condition == "adversarial_source":
        sources["bad"] = 0.05
    anchor_truth = {f"anchor-{i}": bool(rng.getrandbits(1))
                    for i in range(anchor_count)}
    task_truth = {f"task-{i}": bool(rng.getrandbits(1))
                  for i in range(task_count)}

    def observations(truth):
        result = {source: {} for source in sources}
        for item, gold in truth.items():
            # A single shared shock flips all sources on an item, creating
            # correlated errors in addition to each source's independent noise.
            common_flip = condition == "correlated_errors" and rng.random() < 0.20
            for source, reliability in sources.items():
                label = not gold if rng.random() > reliability else gold
                if common_flip:
                    label = not label
                result[source][item] = label
        return result

    return anchor_truth, observations(anchor_truth), task_truth, observations(task_truth)


def run_g21_source_reliability(
    *, seeds: tuple[int, ...] = tuple(range(30)),
    conditions: tuple[str, ...] = ("independent", "correlated_errors", "adversarial_source"),
    anchor_count: int = 20, task_count: int = 40,
    min_confidence: float = 0.60,
) -> G21Result:
    """Paired majority-vs-anchor-weighted evaluation across seeded worlds."""
    if not seeds or not conditions:
        raise ValueError("seeds and conditions must be non-empty")
    if anchor_count < 2 or task_count < 1:
        raise ValueError("invalid anchor/task dimensions")
    if any(c not in {"independent", "correlated_errors", "adversarial_source"}
           for c in conditions):
        raise ValueError("unknown source reliability condition")
    worlds = []
    for seed in seeds:
        for condition in conditions:
            anchor_truth, anchor_obs, task_truth, source_task_obs = _make_world(
                seed, condition, anchor_count, task_count
            )
            # The generator stores source -> item; aggregation consumes
            # item -> source so each item's independent evidence is colocated.
            task_obs = {
                item: {source: values[item] for source, values in source_task_obs.items()}
                for item in task_truth
            }
            profiles = estimate_source_profiles(anchor_truth, anchor_obs)
            majority = aggregate_evidence(
                task_obs, profiles, method="majority", min_confidence=min_confidence
            )
            weighted = aggregate_evidence(
                task_obs, profiles, method="weighted", min_confidence=min_confidence
            )
            worlds.append(WorldMetrics(
                seed, condition, profiles,
                (_metrics("majority", majority, task_truth),
                 _metrics("weighted", weighted, task_truth)),
            ))
    summaries = []
    for condition in conditions:
        for method in ("majority", "weighted"):
            group = [m for w in worlds if w.condition == condition for m in w.metrics
                     if m.method == method]
            n = len(group)
            summaries.append(MethodMetrics(
                method=f"{condition}:{method}", items=sum(m.items for m in group),
                coverage=sum(m.coverage for m in group) / n,
                accuracy_when_covered=sum(m.accuracy_when_covered for m in group) / n,
                brier_score=sum(m.brier_score for m in group) / n,
                expected_calibration_error=sum(
                    m.expected_calibration_error for m in group
                ) / n,
            ))
    return G21Result(tuple(worlds), tuple(summaries))


__all__ = [
    "Decision", "G21Result", "MethodMetrics", "SourceProfile", "WorldMetrics",
    "aggregate_evidence", "estimate_source_profiles", "run_g21_source_reliability",
]
