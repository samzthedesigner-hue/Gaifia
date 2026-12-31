"""G40: bounded deterministic selection and revision of trusted task plans.

The planner ranks caller-supplied operation graphs. It does not parse language,
invent executable code, execute plans, grant permissions, or learn a policy.
Execution remains exclusively in the canonical G35 runtime.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable

from .core import CognitiveRecord, GaifiaError, Provenance, ResourceBudget, stable_digest
from .g35_operation_runtime import (
    ExecutionResult, ExecutionStatus, OperationEffect, OperationGraph,
    OperationRegistry, OutputRef, CognitiveValue,
)
from .persistent_store import PersistentCognitiveStore


class PlanStatus(str, Enum):
    SELECTED = "selected"
    NO_FEASIBLE_PLAN = "no_feasible_plan"
    NO_ALTERNATIVE = "no_alternative"


@dataclass(frozen=True, slots=True)
class PlanCandidate:
    plan_id: str
    graph: OperationGraph
    rationale: str = ""


@dataclass(frozen=True, slots=True)
class PlanCost:
    steps: int
    candidates: int
    records: int
    nodes: int
    depth: int

    def ranking_key(self, plan_id: str) -> tuple:
        return (self.steps, self.candidates, self.records, self.nodes,
                self.depth, plan_id)


@dataclass(frozen=True, slots=True)
class PlanAssessment:
    plan_id: str
    graph_digest: str
    cost: PlanCost | None
    feasible: bool
    reason: str


@dataclass(frozen=True, slots=True)
class PlanDecision:
    status: PlanStatus
    selected: PlanCandidate | None
    assessments: tuple[PlanAssessment, ...]
    reason: str


def _assess(candidate: PlanCandidate, registry: OperationRegistry,
            budget: ResourceBudget, target_output_kind: str | None,
            allowed_effects: frozenset[OperationEffect],
            max_nodes: int) -> PlanAssessment:
    graph = candidate.graph
    digest = stable_digest({
        "graph_id": graph.graph_id,
        "nodes": [{
            "node_id": node.node_id, "operation_id": node.operation_id,
            "inputs": {
                name: ({"ref": value.node_id} if isinstance(value, OutputRef)
                       else {"kind": value.kind, "data": value.data,
                             "provenance": list(value.provenance)})
                for name, value in sorted(node.inputs.items())
            },
        } for node in graph.nodes],
    })
    if not candidate.plan_id.strip():
        return PlanAssessment(candidate.plan_id, digest, None, False,
                              "plan ID must be non-empty")
    if len(graph.nodes) > max_nodes:
        return PlanAssessment(candidate.plan_id, digest, None, False,
                              "plan exceeds node limit")

    kinds: dict[str, str] = {}
    depths: dict[str, int] = {}
    steps = candidates = records = 0
    for node in graph.nodes:
        entry = registry.get(node.operation_id)
        if entry is None:
            return PlanAssessment(candidate.plan_id, digest, None, False,
                                  f"unregistered operation: {node.operation_id}")
        spec, _handler = entry
        if spec.effect not in allowed_effects:
            return PlanAssessment(candidate.plan_id, digest, None, False,
                                  f"operation effect not allowed: {node.operation_id}")
        if set(node.inputs) != set(spec.input_kinds):
            return PlanAssessment(candidate.plan_id, digest, None, False,
                                  f"input contract mismatch: {node.node_id}")
        parents = []
        for name, expected in spec.input_kinds.items():
            source = node.inputs[name]
            if isinstance(source, OutputRef):
                actual = kinds.get(source.node_id)
                if actual is None:
                    return PlanAssessment(candidate.plan_id, digest, None, False,
                                          f"forward or missing reference: {source.node_id}")
                parents.append(depths[source.node_id])
            elif isinstance(source, CognitiveValue):
                actual = source.kind
            else:
                return PlanAssessment(candidate.plan_id, digest, None, False,
                                      f"unsupported input source: {node.node_id}.{name}")
            if actual != expected:
                return PlanAssessment(candidate.plan_id, digest, None, False,
                                      f"input kind mismatch: {node.node_id}.{name}")
        kinds[node.node_id] = spec.output_kind
        depths[node.node_id] = (max(parents) + 1) if parents else 1
        # G35 charges one dispatch step plus the declared handler estimate.
        steps += 1 + spec.estimated_steps
        candidates += spec.estimated_candidates
        records += spec.estimated_records

    if target_output_kind is not None and kinds[graph.nodes[-1].node_id] != target_output_kind:
        return PlanAssessment(candidate.plan_id, digest, None, False,
                              "final output kind does not match requested result")
    cost = PlanCost(steps, candidates, records, len(graph.nodes),
                    max(depths.values(), default=0))
    if (steps > budget.max_steps - budget.steps_used
            or candidates > budget.max_candidates - budget.candidates_used
            or records > budget.max_records - budget.records_used
            or cost.depth > budget.max_depth):
        return PlanAssessment(candidate.plan_id, digest, cost, False,
                              "declared plan cost exceeds remaining resource budget")
    return PlanAssessment(candidate.plan_id, digest, cost, True,
                          "typed graph and declared cost fit current budget")


class AdaptivePlanner:
    """Selects and revises among explicit trusted graph candidates."""

    VERSION = "1"

    def __init__(self, registry: OperationRegistry, *,
                 max_nodes: int = 32,
                 allowed_effects: frozenset[OperationEffect] = frozenset({OperationEffect.PURE}),
                 store: PersistentCognitiveStore | None = None):
        if max_nodes < 1:
            raise GaifiaError("max_nodes must be positive")
        self.registry = registry
        self.max_nodes = max_nodes
        self.allowed_effects = allowed_effects
        self.store = store

    def select(self, candidates: Iterable[PlanCandidate], *,
               budget: ResourceBudget | None = None,
               target_output_kind: str | None = None,
               excluded_plan_ids: Iterable[str] = ()) -> PlanDecision:
        rows = tuple(candidates)
        ids = [row.plan_id for row in rows]
        if len(ids) != len(set(ids)):
            raise GaifiaError("plan candidate IDs must be unique")
        excluded = frozenset(excluded_plan_ids)
        active_budget = budget or ResourceBudget()
        assessments = tuple(
            _assess(row, self.registry, active_budget, target_output_kind,
                    self.allowed_effects, self.max_nodes)
            for row in rows
        )
        by_id = {row.plan_id: row for row in rows}
        eligible = [a for a in assessments
                    if a.feasible and a.plan_id not in excluded]
        if not eligible:
            return PlanDecision(PlanStatus.NO_FEASIBLE_PLAN, None, assessments,
                                "no untried candidate satisfies type, effect and budget constraints")
        winner = min(eligible, key=lambda a: a.cost.ranking_key(a.plan_id))
        return PlanDecision(PlanStatus.SELECTED, by_id[winner.plan_id], assessments,
                            "selected lowest declared cost among feasible trusted candidates")

    def revise(self, candidates: Iterable[PlanCandidate], *,
               previous_plan_id: str, previous_result: ExecutionResult,
               budget: ResourceBudget | None = None,
               target_output_kind: str | None = None,
               attempted_plan_ids: Iterable[str] = ()) -> PlanDecision:
        if previous_result.status is ExecutionStatus.COMPLETE:
            return PlanDecision(PlanStatus.NO_ALTERNATIVE, None, (),
                                "completed plan is not retried or replaced")
        excluded = set(attempted_plan_ids)
        excluded.add(previous_plan_id)
        return self.select(candidates, budget=budget,
                           target_output_kind=target_output_kind,
                           excluded_plan_ids=excluded)

    def record_outcome(self, *, task_id: str, attempt: int, plan_id: str,
                       result: ExecutionResult) -> CognitiveRecord:
        """Append an audit observation; one outcome never trains a selection policy."""
        if self.store is None:
            raise GaifiaError("persistent store is required to record plan outcomes")
        if not task_id.strip() or not plan_id.strip() or attempt < 1:
            raise GaifiaError("task, plan and positive attempt identity are required")
        record_id = f"strategy:{task_id}:{attempt:06d}"
        record = CognitiveRecord(
            record_id=record_id, kind="strategy_observation",
            payload={
                "schema": 1, "planner_version": self.VERSION,
                "task_id": task_id, "attempt": attempt, "plan_id": plan_id,
                "execution_status": result.status.value,
                "reason": result.reason, "trace_digest": result.trace_digest,
                "completed_nodes": [row.node_id for row in result.trace
                                    if row.status is ExecutionStatus.COMPLETE],
            },
            provenance=Provenance(task_id, "adaptive_planner",
                                  revision=self.VERSION),
        )
        self.store.add(record)
        return record


__all__ = [
    "AdaptivePlanner", "PlanAssessment", "PlanCandidate", "PlanCost",
    "PlanDecision", "PlanStatus",
]
