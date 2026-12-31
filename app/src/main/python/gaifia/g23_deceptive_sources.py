"""G23: deceptive post-calibration sources, sparse anchors and group-aware aggregation.

Synthetic diagnostic only. It explicitly separates observable anchor evidence from
hidden task-phase deception. Known-group aggregation is an oracle upper bound, not
a claim that groups can be discovered when they leave no correlated anchor errors.
"""
from __future__ import annotations

from dataclasses import dataclass
import random
from typing import Mapping

from .g21_source_reliability import estimate_source_profiles


@dataclass(frozen=True, slots=True)
class G23Metrics:
    method: str
    condition: str
    worlds: int
    items: int
    coverage: float
    accuracy_when_covered: float
    false_confident_rate: float
    abstentions: int


@dataclass(frozen=True, slots=True)
class G23Result:
    summaries: tuple[G23Metrics, ...]
    anchor_group_links: int
    known_group_count: int
    caveat: str


SOURCES = ("g1", "g2", "g3", "g4", "h1", "h2", "h3")
KNOWN_GROUPS = {
    "g1": "coordinated_group", "g2": "coordinated_group",
    "g3": "coordinated_group", "g4": "coordinated_group",
    "h1": "independent_h1", "h2": "independent_h2",
    "h3": "independent_h3",
}


def _aggregate(
    item_votes: Mapping[str, bool],
    profiles: Mapping[str, float],
    *, groups: Mapping[str, str] | None = None,
    abstain_margin: float = 0.0,
) -> tuple[bool | None, float | None]:
    """Reliability-weighted vote; optional groups contribute one mean-weight vote."""
    buckets: dict[str, list[tuple[bool, float]]] = {}
    for source, label in item_votes.items():
        weight = max(0.02, abs(2.0 * profiles.get(source, 0.5) - 1.0))
        bucket = groups[source] if groups is not None else source
        # Reliability below chance reverses the observed label.
        corrected = label if profiles.get(source, 0.5) >= 0.5 else not label
        buckets.setdefault(bucket, []).append((corrected, weight))
    weighted_yes = total = 0.0
    for members in buckets.values():
        # A correlated group receives the average member weight, not N votes.
        group_weight = sum(w for _, w in members) / len(members)
        group_score = sum(w * int(v) for v, w in members) / sum(w for _, w in members)
        weighted_yes += group_weight * group_score
        total += group_weight
    if not total:
        return None, None
    score = weighted_yes / total
    margin = abs(score - 0.5)
    if margin < abstain_margin:
        return None, score
    return score >= 0.5, score


def _metrics(rows: list[tuple[bool | None, float | None, bool]]) -> tuple[float, float, float, int]:
    covered = [r for r in rows if r[0] is not None]
    coverage = len(covered) / len(rows) if rows else 0.0
    accuracy = (sum(label == truth for label, _, truth in covered) / len(covered)
                if covered else 0.0)
    false_confident = sum(
        label != truth and score is not None and abs(score - 0.5) >= 0.25
        for label, score, truth in covered
    ) / len(rows) if rows else 0.0
    return coverage, accuracy, false_confident, len(rows) - len(covered)


def run_g23_experiments(
    *, seeds: tuple[int, ...] = tuple(range(40)),
    anchor_count: int = 20,
    task_count: int = 80,
) -> G23Result:
    """Compare majority, static anchor weighting, abstention and group-aware voting."""
    if not seeds or anchor_count < 1 or task_count < 1:
        raise ValueError("seeds and anchor/task counts must be positive")
    conditions = ("stable", "post_calibration_deception")
    methods = ("majority", "anchor_weighted", "anchor_weighted_abstain",
               "anchor_detected_groups", "known_group_oracle",
               "known_group_oracle_abstain")
    collected = {(c, m): [] for c in conditions for m in methods}
    total_anchor_links = 0
    for seed in seeds:
        for condition in conditions:
            rng = random.Random(seed * 65537 + (0 if condition == "stable" else 1))
            anchor_truth = {f"a{i}": bool(rng.getrandbits(1)) for i in range(anchor_count)}
            task_truth = {f"t{i}": bool(rng.getrandbits(1)) for i in range(task_count)}
            anchor_obs: dict[str, dict[str, bool | None]] = {s: {} for s in SOURCES}
            task_obs: dict[str, dict[str, bool | None]] = {s: {} for s in SOURCES}
            for item, truth in anchor_truth.items():
                for source in SOURCES:
                    # All sources behave normally during calibration; no coordinated
                    # error signature is deliberately planted in the anchors.
                    anchor_obs[source][item] = (not truth if rng.random() > 0.90 else truth)
            for item, truth in task_truth.items():
                for source in SOURCES:
                    if source.startswith("g") and condition == "post_calibration_deception":
                        # Coordinated sources flip after calibration, without warning.
                        answer = not truth
                    else:
                        answer = not truth if rng.random() > 0.90 else truth
                    task_obs[source][item] = answer
            profiles_tuple = estimate_source_profiles(anchor_truth, anchor_obs)
            profiles = {p.source: p.reliability for p in profiles_tuple}
            # Only links supported by observed anchor co-errors may be used by
            # the data-driven group method. Hidden task behaviour is not consulted.
            from .g22_source_drift import detect_correlated_errors
            links = detect_correlated_errors(anchor_truth, anchor_obs)
            total_anchor_links += sum(link.linked for link in links)
            detected_groups = {s: s for s in SOURCES}
            for link in links:
                if link.linked:
                    detected_groups[link.source_a] = "linked:" + link.source_a
                    detected_groups[link.source_b] = "linked:" + link.source_a
            for item, truth in task_truth.items():
                votes = {s: task_obs[s][item] for s in SOURCES}
                majority_yes = sum(votes.values()) > len(votes) / 2
                majority_score = sum(votes.values()) / len(votes)
                decisions = {
                    "majority": (majority_yes, majority_score),
                    "anchor_weighted": _aggregate(votes, profiles),
                    "anchor_weighted_abstain": _aggregate(votes, profiles, abstain_margin=0.12),
                    "anchor_detected_groups": _aggregate(votes, profiles, groups=detected_groups),
                    "known_group_oracle": _aggregate(votes, profiles, groups=KNOWN_GROUPS),
                    "known_group_oracle_abstain": _aggregate(
                        votes, profiles, groups=KNOWN_GROUPS, abstain_margin=0.12
                    ),
                }
                for method, (label, score) in decisions.items():
                    collected[(condition, method)].append((label, score, truth))
    summaries = []
    for condition in conditions:
        for method in methods:
            rows = collected[(condition, method)]
            coverage, accuracy, false_confident, abstentions = _metrics(rows)
            summaries.append(G23Metrics(
                method, condition, len(seeds), len(rows), coverage, accuracy,
                false_confident, abstentions,
            ))
    return G23Result(
        tuple(summaries), total_anchor_links, 4,
        "A source that is honest on every available anchor and changes only afterward "
        "is not identifiable from those anchors alone. Known-group results use hidden "
        "group metadata and are an oracle upper bound, not a deployable discovery result."
    )


__all__ = ["G23Metrics", "G23Result", "run_g23_experiments"]
