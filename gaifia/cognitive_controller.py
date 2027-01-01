"""G37: one bounded cognitive controller with native typed plan synthesis.

The controller consumes a resolved G34 frame, derives only explicitly typed
bindings from shared memory/activated resources, synthesizes plans from trusted
G35 operation contracts, and executes only permitted pure operations. It is
not unrestricted natural-language understanding or code generation.
"""
from __future__ import annotations
from dataclasses import asdict, dataclass, is_dataclass
from enum import Enum
import time
from collections.abc import Mapping
from .core import CognitiveRecord, GaifiaError, Provenance, ResourceBudget, canonical_json, stable_digest
from .g34_intent_frame import IntentResolution, PermissionScope, ResolutionStatus, SpeechAct, TaskFamily
from .g35_operation_runtime import ExecutionPolicy, ExecutionResult, ExecutionStatus, OperationEffect, OperationGraph, OperationRegistry, execute_graph
from .persistent_store import PersistentCognitiveStore
from .adaptive_planning import AdaptivePlanner, PlanDecision, PlanStatus
from .native_planning import derive_typed_bindings, synthesize_plan_candidates

class ControlStatus(str, Enum):
    EXECUTED = "executed"
    REPLAYED = "replayed"
    NEEDS_CLARIFICATION = "needs_clarification"
    ABSTAINED = "abstained"
    BLOCKED = "blocked"
    DEFERRED = "deferred"
    FAILED = "failed"

@dataclass(frozen=True, slots=True)
class CognitiveControlResult:
    task_id: str
    status: ControlStatus
    reason: str
    memory_record_id: str | None
    execution: ExecutionResult | None = None
    replay_payload: dict | None = None


def _json_safe(value):
    """Convert cognitive values to bounded JSON-compatible structures."""
    if is_dataclass(value):
        return _json_safe(asdict(value))
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_safe(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        return _json_safe(to_dict())
    raise TypeError("cognitive output is not JSON-compatible")


def _intent_data(resolution: IntentResolution) -> dict:
    if resolution.frame is None:
        return {"resolution": resolution.status.value, "reason": resolution.reason}
    selected = resolution.frame.selected
    return {
        "resolution": resolution.status.value,
        "source_text_digest": resolution.frame.source_text_digest,
        "candidate": {
            "candidate_id": selected.candidate_id,
            "speech_act": selected.speech_act.value,
            "task_family": selected.task_family.value,
            "desired_outcome": selected.desired_outcome,
            "constraints": list(selected.constraints),
            "context_references": list(selected.context_references),
            "evidence": [{"start": x.start, "end": x.end} for x in selected.evidence],
            "confidence": selected.confidence,
            "confidence_basis": selected.confidence_basis,
            "proposed_permission": selected.permission.value,
            "ambiguity_notes": list(selected.ambiguity_notes),
        },
        "permission_granted": PermissionScope.NONE.value,
        "requires_clarification": resolution.frame.requires_clarification,
    }

def _graph_data(graph: OperationGraph | None) -> dict | None:
    if graph is None:
        return None
    from .g35_operation_runtime import OutputRef
    return {
        "graph_id": graph.graph_id,
        "nodes": [{
            "node_id": node.node_id,
            "operation_id": node.operation_id,
            "inputs": {
                name: ({"ref": value.node_id} if isinstance(value, OutputRef)
                       else {"kind": value.kind, "data_digest": stable_digest(_json_safe(value.data)),
                             "provenance": list(value.provenance)})
                for name, value in sorted(node.inputs.items())
            },
        } for node in graph.nodes],
    }

def _execution_data(result: ExecutionResult) -> dict:
    return {
        "status": result.status.value, "reason": result.reason,
        "trace_digest": result.trace_digest,
        "outputs": {
            key: {"kind": value.kind, "data_digest": stable_digest(value.data),
                  "provenance": list(value.provenance)}
            for key, value in sorted(result.outputs.items())
        },
        "trace": [{
            "ordinal": row.ordinal, "node_id": row.node_id,
            "operation_id": row.operation_id, "operation_version": row.operation_version,
            "status": row.status.value, "estimated_steps": row.estimated_steps,
            "estimated_candidates": row.estimated_candidates,
            "estimated_records": row.estimated_records,
            "input_digest": row.input_digest, "output_digest": row.output_digest,
            "detail": row.detail,
        } for row in result.trace],
    }


def _replay_outputs(result: ExecutionResult | None) -> dict:
    """Persist small JSON-safe pure outputs so idempotent replay can return them."""
    if result is None:
        return {}
    outputs = {}
    total_bytes = 0
    for key, value in sorted(result.outputs.items()):
        payload = {"kind": value.kind, "data": value.data,
                   "provenance": list(value.provenance)}
        try:
            payload["data"] = _json_safe(payload["data"])
            encoded = canonical_json(payload).encode("utf-8")
        except (TypeError, ValueError):
            continue
        if len(encoded) > 16 * 1024 or total_bytes + len(encoded) > 32 * 1024:
            continue
        outputs[key] = payload
        total_bytes += len(encoded)
    return outputs


def _has_incomplete_payload(result: ExecutionResult) -> bool:
    """Catch handlers that return a partial domain result inside a completed dispatch."""
    for value in result.outputs.values():
        if getattr(value.data, "complete", None) is False:
            return True
        if isinstance(value.data, dict) and value.data.get("complete") is False:
            return True
    return False

def _planner_data(decision: PlanDecision | None) -> dict | None:
    if decision is None:
        return None
    return {
        "status": decision.status.value,
        "reason": decision.reason,
        "selected_plan_id": decision.selected.plan_id if decision.selected else None,
        "assessments": [{
            "plan_id": row.plan_id,
            "graph_digest": row.graph_digest,
            "cost": asdict(row.cost) if row.cost is not None else None,
            "feasible": row.feasible,
            "reason": row.reason,
        } for row in decision.assessments],
    }


class CognitiveController:
    """One transparent control loop over intent, native planning and memory.

    Native plans compose registered typed handlers only. PURE operations are
    enabled; external side effects and automatic permission grants remain off.
    """
    VERSION = "2"
    def __init__(self, store: PersistentCognitiveStore, registry: OperationRegistry,
                 *, max_graph_nodes: int = 32):
        if max_graph_nodes < 1:
            raise GaifiaError("max_graph_nodes must be positive")
        self.store, self.registry = store, registry
        self.max_graph_nodes = max_graph_nodes

    def run(self, task_id: str, resolution: IntentResolution,
            graph: OperationGraph | None = None, *,
            budget: ResourceBudget | None = None,
            planner_decision: PlanDecision | None = None) -> CognitiveControlResult:
        if not isinstance(task_id, str) or not task_id.strip():
            raise GaifiaError("task_id must be a non-empty string")
        if not isinstance(resolution, IntentResolution):
            raise GaifiaError("controller requires a typed intent resolution")
        if graph is not None and not isinstance(graph, OperationGraph):
            raise GaifiaError("controller graph must be a trusted OperationGraph")
        if budget is not None and not isinstance(budget, ResourceBudget):
            raise GaifiaError("controller budget must be a ResourceBudget")
        if planner_decision is not None and not isinstance(planner_decision, PlanDecision):
            raise GaifiaError("planner decision must be a typed native planning result")
        intent, graph_data = _intent_data(resolution), _graph_data(graph)
        planner_data = _planner_data(planner_decision)
        request_digest = stable_digest({"controller_version": self.VERSION,
                                        "intent": intent, "graph": graph_data,
                                        "planner": planner_data})
        record_id = "episode:" + task_id
        prior = self.store.get(record_id)
        if prior is not None:
            if prior.kind != "cognitive_episode" or prior.payload.get("request_digest") != request_digest:
                raise GaifiaError("task ID already belongs to a different cognitive episode")
            return CognitiveControlResult(task_id, ControlStatus.REPLAYED,
                "identical task already has a durable episode; execution was not repeated",
                record_id, replay_payload=prior.payload)

        execution = None
        active_budget = budget or ResourceBudget()
        if resolution.status is ResolutionStatus.NEEDS_CLARIFICATION:
            status, reason = ControlStatus.NEEDS_CLARIFICATION, resolution.reason
        elif resolution.status is ResolutionStatus.ABSTAINED or resolution.frame is None:
            status, reason = ControlStatus.ABSTAINED, resolution.reason
        else:
            frame, candidate = resolution.frame, resolution.frame.selected
            if frame.requires_clarification or candidate.ambiguity_notes:
                status, reason = ControlStatus.NEEDS_CLARIFICATION, "intent frame retains unresolved ambiguity"
            elif candidate.task_family is TaskFamily.UNKNOWN:
                status, reason = ControlStatus.ABSTAINED, "task family is unknown; no operation will be selected"
            elif candidate.task_family is TaskFamily.ACT:
                status, reason = ControlStatus.BLOCKED, "no action-authorization service is enabled"
            elif candidate.speech_act in {SpeechAct.STATEMENT, SpeechAct.SUGGESTION, SpeechAct.QUOTED_CONTENT}:
                status, reason = ControlStatus.BLOCKED, "this speech act does not request execution"
            elif graph is None:
                status, reason = ControlStatus.ABSTAINED, (
                    "native planner: " + planner_decision.reason
                    if planner_decision is not None
                    else "no trusted operation graph was supplied by a planner"
                )
            elif len(graph.nodes) > self.max_graph_nodes:
                status, reason = ControlStatus.DEFERRED, "operation graph exceeds the controller node limit"
            else:
                try:
                    execution = execute_graph(
                        graph, self.registry, budget=active_budget,
                        policy=ExecutionPolicy(frozenset({OperationEffect.PURE})))
                    if execution.status is ExecutionStatus.COMPLETE and _has_incomplete_payload(execution):
                        status, reason = ControlStatus.DEFERRED, (
                            "operation returned a partial domain result; it is not a completed task")
                    elif execution.status is ExecutionStatus.COMPLETE:
                        status, reason = ControlStatus.EXECUTED, execution.reason
                    elif execution.status is ExecutionStatus.DEFERRED:
                        status, reason = ControlStatus.DEFERRED, execution.reason
                    elif execution.status is ExecutionStatus.BLOCKED:
                        status, reason = ControlStatus.BLOCKED, execution.reason
                    else:
                        status, reason = ControlStatus.FAILED, execution.reason
                except GaifiaError as exc:
                    status, reason = ControlStatus.FAILED, str(exc)

        payload = {
            "schema": 1, "controller_version": self.VERSION, "task_id": task_id,
            "request_digest": request_digest,
            "task_family": (resolution.frame.selected.task_family.value
                            if resolution.frame else TaskFamily.UNKNOWN.value),
            "intent": intent, "graph": graph_data, "planner": planner_data,
            "status": status.value, "reason": reason,
            "budget": {
                "limits": {"steps": active_budget.max_steps,
                           "candidates": active_budget.max_candidates,
                           "records": active_budget.max_records,
                           "depth": active_budget.max_depth,
                           "wall_seconds": active_budget.max_wall_seconds},
                "usage": {"steps": active_budget.steps_used,
                          "candidates": active_budget.candidates_used,
                          "records": active_budget.records_used,
                          "wall_seconds": max(0.0, time.monotonic() - active_budget._started)},
            },
            "execution": _execution_data(execution) if execution is not None else None,
            "replay_outputs": _replay_outputs(execution),
        }
        self.store.add(CognitiveRecord(
            record_id=record_id, kind="cognitive_episode", payload=payload,
            provenance=Provenance(task_id, "cognitive_control_episode", revision=self.VERSION)))
        return CognitiveControlResult(task_id, status, reason, record_id, execution)

    def run_autonomous(
        self,
        task_id: str,
        resolution: IntentResolution,
        *,
        resources: Mapping[str, object] | None = None,
        budget: ResourceBudget | None = None,
        max_candidates: int = 64,
        target_output_kind: str | None = None,
    ) -> CognitiveControlResult:
        """Derive typed bindings, synthesize a bounded plan, then use canonical G35 execution.

        This is native plan generation over trusted operation contracts. It is
        not unrestricted language understanding or code generation. Ambiguous,
        unknown, action and non-execution speech acts still abstain or block.
        """
        if not isinstance(resolution, IntentResolution):
            raise GaifiaError("autonomous control requires a typed intent resolution")
        if (resolution.frame is None or resolution.status is not ResolutionStatus.RESOLVED
                or resolution.frame.requires_clarification
                or resolution.frame.selected.ambiguity_notes
                or resolution.frame.selected.task_family in {TaskFamily.UNKNOWN, TaskFamily.ACT}
                or resolution.frame.selected.speech_act in {
                    SpeechAct.STATEMENT, SpeechAct.SUGGESTION, SpeechAct.QUOTED_CONTENT,
                }):
            return self.run(task_id, resolution, None, budget=budget)
        active_budget = budget or ResourceBudget()
        if not isinstance(active_budget, ResourceBudget):
            raise GaifiaError("autonomous controller budget must be a ResourceBudget")
        if (isinstance(max_candidates, bool) or not isinstance(max_candidates, int)
                or not 1 <= max_candidates <= 4096):
            raise GaifiaError("max_candidates must be within 1..4096")
        if active_budget.max_records < 1 or active_budget.max_candidates < 1:
            candidates = ()
        else:
            bindings = derive_typed_bindings(
                self.store, resources,
                max_records=active_budget.max_records,
                max_values=active_budget.max_candidates,
            )
            candidates = synthesize_plan_candidates(
                self.registry, resolution.frame.selected.task_family.value, bindings,
                max_nodes=self.max_graph_nodes,
                max_candidates=min(max_candidates, active_budget.max_candidates),
                allowed_effects=frozenset({OperationEffect.PURE}),
            )
        planner = AdaptivePlanner(
            self.registry, max_nodes=self.max_graph_nodes,
            allowed_effects=frozenset({OperationEffect.PURE}), store=self.store,
        )
        decision = planner.select(
            candidates, budget=active_budget, target_output_kind=target_output_kind,
        )
        selected_graph = decision.selected.graph if decision.status is PlanStatus.SELECTED else None
        return self.run(
            task_id, resolution, selected_graph, budget=active_budget,
            planner_decision=decision,
        )

    def recall_episodes(self, *, task_family: TaskFamily | None = None,
                        limit: int = 20):
        """Recall recorded episodes; this is not semantic consolidation."""
        if limit < 0:
            raise GaifiaError("memory recall limit cannot be negative")
        rows = [r for r in self.store.records()
                if r.kind == "cognitive_episode" and
                (task_family is None or r.payload.get("task_family") == task_family.value)]
        return tuple(sorted(rows, key=lambda row: row.record_id)[-limit:] if limit else ())

__all__ = ["CognitiveControlResult", "CognitiveController", "ControlStatus"]
