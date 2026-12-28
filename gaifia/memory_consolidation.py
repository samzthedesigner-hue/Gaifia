"""G39: evidence-gated consolidation of repeated successful task procedures.

Consolidation proposes reusable workflow patterns from independent episodes.
It never converts a single success into knowledge, never merges conflicting
outcomes, and never executes or promotes a proposal automatically.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .core import CognitiveRecord, GaifiaError, Provenance, stable_digest
from .persistent_store import PersistentCognitiveStore


class ConsolidationStatus(str, Enum):
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    PROPOSED = "proposed"
    DISPUTED = "disputed"


@dataclass(frozen=True, slots=True)
class ConsolidationResult:
    pattern_digest: str
    status: ConsolidationStatus
    supporting_episode_ids: tuple[str, ...]
    conflicting_episode_ids: tuple[str, ...]
    record_id: str | None


def _pattern(payload: dict) -> str | None:
    if payload.get("status") != "executed":
        return None
    graph = payload.get("graph")
    execution = payload.get("execution")
    if not isinstance(graph, dict) or not isinstance(execution, dict):
        return None
    nodes = graph.get("nodes")
    trace = execution.get("trace")
    if not isinstance(nodes, list) or not nodes or not isinstance(trace, list):
        return None
    # Exclude concrete input data digests: retain only the declared operation
    # sequence and dependency topology, never a task's private input values.
    shape = []
    for node in nodes:
        if not isinstance(node, dict):
            return None
        inputs = node.get("inputs")
        if not isinstance(inputs, dict):
            return None
        shape.append({
            "operation_id": node.get("operation_id"),
            "input_names": sorted(inputs),
            "dependencies": sorted(
                value["ref"] for value in inputs.values()
                if isinstance(value, dict) and isinstance(value.get("ref"), str)
            ),
        })
    if any(row.get("status") != "complete" for row in trace):
        return None
    return stable_digest({"schema": 1, "operation_shape": shape})


def _outcome(payload: dict) -> str:
    execution = payload.get("execution") or {}
    outputs = execution.get("outputs", {})
    # Output digests are compared to detect incompatible observed results;
    # they are not treated as semantic equivalence across different inputs.
    return stable_digest({"status": payload.get("status"),
                          "output_kinds": sorted(
                              (key, value.get("kind"))
                              for key, value in outputs.items()
                              if isinstance(value, dict))})


class MemoryConsolidator:
    """Build reviewable procedure candidates from independent successful episodes."""

    VERSION = "1"

    def __init__(self, store: PersistentCognitiveStore, *,
                 min_independent_episodes: int = 3, max_scan: int = 1000):
        if min_independent_episodes < 2 or max_scan < 1:
            raise GaifiaError("consolidation requires >=2 episodes and positive scan limit")
        self.store = store
        self.min_independent_episodes = min_independent_episodes
        self.max_scan = max_scan

    def consolidate(self, *, task_family: str | None = None) -> tuple[ConsolidationResult, ...]:
        episodes = [row for row in self.store.records()
                    if row.kind == "cognitive_episode"
                    and (task_family is None or row.payload.get("task_family") == task_family)]
        episodes = sorted(episodes, key=lambda row: row.record_id)[-self.max_scan:]
        groups: dict[str, list[CognitiveRecord]] = {}
        for episode in episodes:
            digest = _pattern(episode.payload)
            if digest is not None:
                groups.setdefault(digest, []).append(episode)

        results = []
        for digest, rows in sorted(groups.items()):
            # A source/task episode is independent only if its task_id differs.
            by_task = {row.payload.get("task_id"): row for row in rows
                       if isinstance(row.payload.get("task_id"), str)}
            independent = tuple(sorted(by_task.values(), key=lambda row: row.record_id))
            if len(independent) < self.min_independent_episodes:
                results.append(ConsolidationResult(
                    digest, ConsolidationStatus.INSUFFICIENT_EVIDENCE,
                    tuple(x.record_id for x in independent), (), None))
                continue
            outcomes: dict[str, list[CognitiveRecord]] = {}
            for row in independent:
                outcomes.setdefault(_outcome(row.payload), []).append(row)
            conflicting = len(outcomes) > 1
            support = tuple(sorted(
                row.record_id for group in outcomes.values()
                for row in group
            ))
            conflict_ids = tuple(sorted(
                row.record_id for outcome, group in outcomes.items()
                if conflicting for row in group
            ))
            status = (ConsolidationStatus.DISPUTED if conflicting
                      else ConsolidationStatus.PROPOSED)
            record_id = "consolidation:" + digest
            existing = self.store.get(record_id)
            payload = {
                "schema": 1, "consolidator_version": self.VERSION,
                "pattern_digest": digest, "status": status.value,
                "task_family": task_family,
                "minimum_independent_episodes": self.min_independent_episodes,
                "supporting_episode_ids": list(support),
                "conflicting_episode_ids": list(conflict_ids),
                "outcome_groups": {
                    key: sorted(row.record_id for row in group)
                    for key, group in sorted(outcomes.items())
                },
                "promotion": "not_authorized",
                "execution": "not_authorized",
            }
            if existing is None:
                self.store.add(CognitiveRecord(
                    record_id=record_id, kind="consolidation_candidate",
                    payload=payload,
                    provenance=Provenance(digest, "episode_consolidation",
                                          revision=self.VERSION),
                    dependencies=tuple(support)))
            else:
                # Append a new versioned observation instead of mutating a prior
                # candidate; this preserves the evidence trail.
                revision = 2
                while self.store.get(f"{record_id}:r{revision}") is not None:
                    revision += 1
                self.store.add(CognitiveRecord(
                    record_id=f"{record_id}:r{revision}",
                    kind="consolidation_review", payload=payload,
                    provenance=Provenance(digest, "episode_consolidation",
                                          revision=str(revision)),
                    dependencies=tuple(support)))
            results.append(ConsolidationResult(
                digest, status, support, conflict_ids, record_id))
        return tuple(results)


__all__ = ["ConsolidationResult", "ConsolidationStatus", "MemoryConsolidator"]
