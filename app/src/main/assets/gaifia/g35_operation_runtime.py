"""G35: deterministic typed cognitive-operation graph and executor."""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Mapping
from .core import BudgetExceeded, GaifiaError, ResourceBudget, stable_digest

class OperationEffect(str, Enum):
    PURE = "pure"
    LOCAL_STATE = "local_state"
    EXTERNAL = "external"

class ExecutionStatus(str, Enum):
    COMPLETE = "complete"
    DEFERRED = "deferred"
    FAILED = "failed"
    BLOCKED = "blocked"

@dataclass(frozen=True, slots=True)
class CognitiveValue:
    kind: str
    data: Any
    provenance: tuple[str, ...] = ()
    def __post_init__(self):
        if not self.kind.strip():
            raise GaifiaError("cognitive value kind must be non-empty")
        if len(set(self.provenance)) != len(self.provenance):
            raise GaifiaError("duplicate value provenance is not allowed")
        # Values must be canonically serializable so audit hashing cannot fail
        # after an operation has already run.
        stable_digest(self.data)

@dataclass(frozen=True, slots=True)
class OutputRef:
    node_id: str

@dataclass(frozen=True, slots=True)
class OperationNode:
    node_id: str
    operation_id: str
    inputs: Mapping[str, CognitiveValue | OutputRef]
    def __post_init__(self):
        if not self.node_id.strip() or not self.operation_id.strip():
            raise GaifiaError("operation node and operation IDs must be non-empty")

@dataclass(frozen=True, slots=True)
class OperationGraph:
    graph_id: str
    nodes: tuple[OperationNode, ...]
    def __post_init__(self):
        if not self.graph_id.strip() or not self.nodes:
            raise GaifiaError("operation graph requires an ID and at least one node")
        ids = [node.node_id for node in self.nodes]
        if len(ids) != len(set(ids)):
            raise GaifiaError("operation graph node IDs must be unique")

@dataclass(frozen=True, slots=True)
class OperationSpec:
    operation_id: str
    version: str
    family: str
    input_kinds: Mapping[str, str]
    output_kind: str
    estimated_steps: int = 1
    estimated_candidates: int = 0
    estimated_records: int = 0
    effect: OperationEffect = OperationEffect.PURE
    def __post_init__(self):
        if not all(x.strip() for x in (self.operation_id, self.version,
                                       self.family, self.output_kind)):
            raise GaifiaError("operation identity, version, family and output kind are required")
        if min(self.estimated_steps, self.estimated_candidates,
               self.estimated_records) < 0:
            raise GaifiaError("operation cost estimates cannot be negative")
        if any(not k.strip() or not v.strip() for k, v in self.input_kinds.items()):
            raise GaifiaError("operation input names and kinds must be non-empty")

@dataclass(frozen=True, slots=True)
class ExecutionPolicy:
    allowed_effects: frozenset[OperationEffect] = frozenset({OperationEffect.PURE})

@dataclass(frozen=True, slots=True)
class OperationTrace:
    ordinal: int
    node_id: str
    operation_id: str
    operation_version: str
    status: ExecutionStatus
    estimated_steps: int
    estimated_candidates: int
    estimated_records: int
    input_digest: str
    output_digest: str | None
    detail: str = ""

@dataclass(frozen=True, slots=True)
class ExecutionResult:
    status: ExecutionStatus
    outputs: Mapping[str, CognitiveValue]
    trace: tuple[OperationTrace, ...]
    trace_digest: str
    reason: str = ""

Handler = Callable[[Mapping[str, CognitiveValue], ResourceBudget], CognitiveValue]

class OperationRegistry:
    """Explicit allow-list of trusted host handlers; never loads generated code."""
    def __init__(self):
        self._entries: dict[str, tuple[OperationSpec, Handler]] = {}
    def register(self, spec: OperationSpec, handler: Handler):
        if spec.operation_id in self._entries:
            raise GaifiaError(f"operation already registered: {spec.operation_id}")
        if not callable(handler):
            raise GaifiaError("operation handler must be callable")
        self._entries[spec.operation_id] = (spec, handler)
    def get(self, operation_id: str):
        return self._entries.get(operation_id)
    def specs(self) -> tuple[OperationSpec, ...]:
        """Return a deterministic read-only snapshot of trusted operation contracts."""
        return tuple(self._entries[key][0] for key in sorted(self._entries))

def _trace_digest(trace: tuple[OperationTrace, ...]) -> str:
    return stable_digest([{
        "ordinal": x.ordinal, "node_id": x.node_id,
        "operation_id": x.operation_id, "operation_version": x.operation_version,
        "status": x.status.value, "estimated_steps": x.estimated_steps,
        "estimated_candidates": x.estimated_candidates,
        "estimated_records": x.estimated_records, "input_digest": x.input_digest,
        "output_digest": x.output_digest, "detail": x.detail,
    } for x in trace])

def execute_graph(graph: OperationGraph, registry: OperationRegistry, *,
                  budget: ResourceBudget | None = None,
                  policy: ExecutionPolicy | None = None,
                  execution_guard: Callable[[str, OperationSpec, Mapping[str, CognitiveValue]], None] | None = None,
                  execution_observer: Callable[[str, OperationSpec, Mapping[str, CognitiveValue], ExecutionStatus], None] | None = None) -> ExecutionResult:
    """Execute an ordered DAG; references may point only to earlier nodes."""
    budget = budget or ResourceBudget()
    policy = policy or ExecutionPolicy()

    # Validate the entire graph before executing the first handler. This avoids
    # partial effects when a malformed later node is discovered.
    prepared: list[tuple[OperationSpec, Handler]] = []
    available_kinds: dict[str, str] = {}
    for node in graph.nodes:
        registered = registry.get(node.operation_id)
        if registered is None:
            raise GaifiaError(f"unregistered operation: {node.operation_id}")
        spec, handler = registered
        if set(node.inputs) != set(spec.input_kinds):
            raise GaifiaError(
                f"input names for {node.node_id} do not match operation contract")
        for name, expected in spec.input_kinds.items():
            source = node.inputs[name]
            if isinstance(source, OutputRef):
                actual = available_kinds.get(source.node_id)
                if actual is None:
                    raise GaifiaError(
                        f"operation {node.node_id} references unavailable or later node "
                        f"{source.node_id}")
            elif isinstance(source, CognitiveValue):
                actual = source.kind
            else:
                raise GaifiaError(f"unsupported input source for {node.node_id}.{name}")
            if actual != expected:
                raise GaifiaError(
                    f"input {name} for {node.node_id} requires {expected}, received {actual}")
        prepared.append((spec, handler))
        available_kinds[node.node_id] = spec.output_kind

    outputs: dict[str, CognitiveValue] = {}
    trace: list[OperationTrace] = []
    for ordinal, (node, (spec, handler)) in enumerate(zip(graph.nodes, prepared)):
        resolved: dict[str, CognitiveValue] = {}
        for name, source in node.inputs.items():
            if isinstance(source, OutputRef):
                if source.node_id not in outputs:
                    raise GaifiaError(
                        f"operation {node.node_id} references unavailable or later node {source.node_id}")
                resolved[name] = outputs[source.node_id]
            elif isinstance(source, CognitiveValue):
                resolved[name] = source
            else:
                raise GaifiaError(f"unsupported input source for {node.node_id}.{name}")
        if set(resolved) != set(spec.input_kinds):
            raise GaifiaError(f"input names for {node.node_id} do not match operation contract")
        for name, expected in spec.input_kinds.items():
            if resolved[name].kind != expected:
                raise GaifiaError(
                    f"input {name} for {node.node_id} requires {expected}, received {resolved[name].kind}")
        input_digest = stable_digest(resolved)
        if spec.effect not in policy.allowed_effects:
            trace.append(OperationTrace(
                ordinal, node.node_id, spec.operation_id, spec.version,
                ExecutionStatus.BLOCKED, spec.estimated_steps,
                spec.estimated_candidates, spec.estimated_records,
                input_digest, None, "operation effect is not authorized"))
            rows = tuple(trace)
            return ExecutionResult(ExecutionStatus.BLOCKED, dict(outputs), rows,
                                   _trace_digest(rows), "operation effect is not authorized")
        try:
            # Charge dispatch overhead here. Trusted handlers receive this same
            # budget and must charge their actual steps/candidates/records.
            budget.consume_steps(1)
        except BudgetExceeded as exc:
            trace.append(OperationTrace(
                ordinal, node.node_id, spec.operation_id, spec.version,
                ExecutionStatus.DEFERRED, spec.estimated_steps,
                spec.estimated_candidates, spec.estimated_records,
                input_digest, None, str(exc)))
            rows = tuple(trace)
            return ExecutionResult(ExecutionStatus.DEFERRED, dict(outputs), rows,
                                   _trace_digest(rows), str(exc))
        if execution_guard is not None:
            try:
                execution_guard(node.node_id, spec, resolved)
            except Exception as exc:
                detail = str(exc) or type(exc).__name__
                trace.append(OperationTrace(
                    ordinal, node.node_id, spec.operation_id, spec.version,
                    ExecutionStatus.BLOCKED, spec.estimated_steps,
                    spec.estimated_candidates, spec.estimated_records,
                    input_digest, None, detail))
                rows = tuple(trace)
                return ExecutionResult(ExecutionStatus.BLOCKED, dict(outputs), rows,
                                       _trace_digest(rows), detail)
        try:
            value = handler(resolved, budget)
            if not isinstance(value, CognitiveValue):
                raise GaifiaError("operation handler must return CognitiveValue")
            if value.kind != spec.output_kind:
                raise GaifiaError(
                    f"operation {spec.operation_id} declared {spec.output_kind} but returned {value.kind}")
            lineage = tuple(dict.fromkeys(
                p for source in resolved.values() for p in source.provenance))
            value = CognitiveValue(value.kind, value.data,
                                  tuple(dict.fromkeys((*lineage, *value.provenance))))
        except BudgetExceeded as exc:
            detail = str(exc)
            if execution_observer is not None:
                execution_observer(node.node_id, spec, resolved, ExecutionStatus.DEFERRED)
            trace.append(OperationTrace(
                ordinal, node.node_id, spec.operation_id, spec.version,
                ExecutionStatus.DEFERRED, spec.estimated_steps,
                spec.estimated_candidates, spec.estimated_records,
                input_digest, None, detail))
            rows = tuple(trace)
            return ExecutionResult(ExecutionStatus.DEFERRED, dict(outputs), rows,
                                   _trace_digest(rows), detail)
        except Exception as exc:
            detail = str(exc) or type(exc).__name__
            if execution_observer is not None:
                execution_observer(node.node_id, spec, resolved, ExecutionStatus.FAILED)
            trace.append(OperationTrace(
                ordinal, node.node_id, spec.operation_id, spec.version,
                ExecutionStatus.FAILED, spec.estimated_steps,
                spec.estimated_candidates, spec.estimated_records,
                input_digest, None, detail))
            rows = tuple(trace)
            return ExecutionResult(ExecutionStatus.FAILED, dict(outputs), rows,
                                   _trace_digest(rows), detail)
        if execution_observer is not None:
            execution_observer(node.node_id, spec, resolved, ExecutionStatus.COMPLETE)
        outputs[node.node_id] = value
        trace.append(OperationTrace(
            ordinal, node.node_id, spec.operation_id, spec.version,
            ExecutionStatus.COMPLETE, spec.estimated_steps,
            spec.estimated_candidates, spec.estimated_records,
            input_digest, stable_digest(value)))
    rows = tuple(trace)
    return ExecutionResult(ExecutionStatus.COMPLETE, dict(outputs), rows,
                           _trace_digest(rows), "all graph operations completed")

__all__ = [
    "CognitiveValue", "ExecutionPolicy", "ExecutionResult", "ExecutionStatus",
    "OperationEffect", "OperationGraph", "OperationNode", "OperationRegistry",
    "OperationSpec", "OperationTrace", "OutputRef", "execute_graph",
]
