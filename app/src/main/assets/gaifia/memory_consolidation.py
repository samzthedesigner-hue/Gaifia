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
    """Return a canonical graph-shape digest only for internally consistent episodes."""
    if payload.get("status") != "executed":
        return None
    graph = payload.get("graph")
    execution = payload.get("execution")
    if not isinstance(graph, dict) or not isinstance(execution, dict):
        return None
    task_family = payload.get("task_family")
    if not isinstance(task_family, str) or not task_family.strip():
        return None
    nodes = graph.get("nodes")
    trace = execution.get("trace")
    outputs = execution.get("outputs")
    if (not isinstance(nodes, list) or not nodes
            or not isinstance(trace, list) or len(trace) != len(nodes)
            or not isinstance(outputs, dict)):
        return None

    # Map concrete node IDs to stable ordinal positions. Input values and
    # provenance are deliberately omitted; edge structure and input kinds stay.
    positions: dict[str, int] = {}
    shape = []
    for ordinal, (node, trace_row) in enumerate(zip(nodes, trace)):
        if not isinstance(node, dict) or not isinstance(trace_row, dict):
            return None
        node_id = node.get("node_id")
        operation_id = node.get("operation_id")
        inputs = node.get("inputs")
        if (not isinstance(node_id, str) or node_id in positions
                or not isinstance(operation_id, str)
                or not isinstance(inputs, dict)):
            return None
        operation_version = trace_row.get("operation_version")
        if (trace_row.get("status") != "complete"
                or trace_row.get("node_id") != node_id
                or trace_row.get("operation_id") != operation_id
                or not isinstance(operation_version, str)
                or not operation_version.strip()):
            return None
        canonical_inputs = {}
        for name, value in sorted(inputs.items()):
            if not isinstance(name, str) or not isinstance(value, dict):
                return None
            ref = value.get("ref")
            if ref is not None:
                if ref not in positions:
                    return None
                canonical_inputs[name] = {"ref_ordinal": positions[ref]}
            else:
                kind = value.get("kind")
                if not isinstance(kind, str) or not kind:
                    return None
                canonical_inputs[name] = {"kind": kind}
        output = outputs.get(node_id)
        if not isinstance(output, dict) or not isinstance(output.get("kind"), str):
            return None
        shape.append({
            "operation_id": operation_id,
            "operation_version": operation_version,
            "inputs": canonical_inputs,
        })
        positions[node_id] = ordinal

    if set(outputs) != set(positions):
        return None
    # Task family is part of the grouping boundary: identical mechanics in
    # different domains are not silently treated as the same learned procedure.
    return stable_digest({
        "schema": 2,
        "task_family": task_family,
        "operation_shape": shape,
    })


def _outcome(payload: dict) -> str:
    graph = payload.get("graph") or {}
    execution = payload.get("execution") or {}
    nodes = graph.get("nodes") or []
    outputs = execution.get("outputs") or {}
    # Normalize by graph order, not concrete node IDs. This allows the same
    # procedure instantiated with different local node names to be compared.
    signature = []
    for node in nodes:
        if not isinstance(node, dict):
            return stable_digest({"invalid": True})
        output = outputs.get(node.get("node_id"))
        if not isinstance(output, dict):
            return stable_digest({"invalid": True})
        signature.append(output.get("kind"))
    return stable_digest({"status": payload.get("status"), "output_kinds": signature})


class MemoryConsolidator:
    """Build reviewable procedure candidates from independent successful episodes."""

    VERSION = "2"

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
                row.record_id for group in outcomes.values() for row in group
            ))
            conflict_ids = tuple(sorted(
                row.record_id for group in outcomes.values() for row in group
            )) if conflicting else ()
            status = (ConsolidationStatus.DISPUTED if conflicting
                      else ConsolidationStatus.PROPOSED)
            record_id = "consolidation:" + digest
            existing = self.store.get(record_id)
            payload = {
                "schema": 2, "consolidator_version": self.VERSION,
                "pattern_digest": digest, "status": status.value,
                "task_family": independent[0].payload.get("task_family"),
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
