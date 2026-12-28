"""Bounded, deterministic cognitive operation graph.

The graph is a closed, explicitly registered set of pure operations. It is
not an arbitrary-code runner and does not grant tool or external-action
permissions. Inputs may be literals or references to prior operation outputs.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Mapping
from .core import BudgetExceeded, GaifiaError, ResourceBudget, stable_digest

class ValueType(str, Enum):
    ANY_JSON = "any_json"
    STRING = "string"
    INTEGER = "integer"
    NUMBER = "number"
    BOOLEAN = "boolean"
    OBJECT = "object"
    ARRAY = "array"

class OperationStatus(str, Enum):
    COMPLETED = "completed"
    FAILED = "failed"
    CONTRADICTION = "contradiction"
    DEFERRED = "deferred"
    BLOCKED = "blocked"

@dataclass(frozen=True, slots=True)
class CostEstimate:
    steps: int = 1
    candidates: int = 0
    records: int = 0
    def __post_init__(self):
        if min(self.steps, self.candidates, self.records) < 0:
            raise GaifiaError("operation cost estimates cannot be negative")

@dataclass(frozen=True, slots=True)
class OutputRef:
    operation_id: str
    output_name: str
    def __post_init__(self):
        if not self.operation_id.strip() or not self.output_name.strip():
            raise GaifiaError("output references require operation and output IDs")

@dataclass(frozen=True, slots=True)
class OperationCall:
    operation_id: str
    operation_name: str
    inputs: Mapping[str, Any]
    depends_on: tuple[str, ...] = ()
    def __post_init__(self):
        if not self.operation_id.strip() or not self.operation_name.strip():
            raise GaifiaError("operation call requires IDs")
        if len(set(self.depends_on)) != len(self.depends_on):
            raise GaifiaError("duplicate operation dependencies")

@dataclass(frozen=True, slots=True)
class OperationDefinition:
    name: str
    version: int
    family: str
    input_types: Mapping[str, ValueType]
    output_types: Mapping[str, ValueType]
    handler: Callable[[Mapping[str, Any], ResourceBudget], Mapping[str, Any]]
    estimated_cost: CostEstimate = field(default_factory=CostEstimate)
    precondition: Callable[[Mapping[str, Any]], bool] | None = None
    postcondition: Callable[[Mapping[str, Any], Mapping[str, Any]], bool] | None = None
    pure: bool = True
    def __post_init__(self):
        if not self.name.strip() or not self.family.strip() or self.version < 1:
            raise GaifiaError("invalid operation identity/version")
        if not self.pure:
            raise GaifiaError("only pure operations may be registered in this executor")
        if not callable(self.handler):
            raise GaifiaError("operation handler must be callable")
        if not self.output_types:
            raise GaifiaError("operation must declare at least one output")
        if any(not k.strip() for k in (*self.input_types, *self.output_types)):
            raise GaifiaError("operation ports must have non-empty names")

@dataclass(frozen=True, slots=True)
class OperationTrace:
    operation_id: str
    operation_name: str
    operation_version: int
    family: str
    status: OperationStatus
    input_digest: str
    output_digest: str | None
    estimated_cost: CostEstimate
    actual_steps: int
    actual_candidates: int
    actual_records: int
    reason: str

@dataclass(frozen=True, slots=True)
class GraphResult:
    status: OperationStatus
    outputs: Mapping[str, Mapping[str, Any]]
    trace: tuple[OperationTrace, ...]
    reason: str
    @property
    def complete(self) -> bool:
        return self.status is OperationStatus.COMPLETED

def _matches(value: Any, expected: ValueType) -> bool:
    if expected is ValueType.ANY_JSON:
        return value is None or isinstance(value, (str, int, float, bool, list, dict))
    if expected is ValueType.STRING: return isinstance(value, str)
    if expected is ValueType.INTEGER: return isinstance(value, int) and not isinstance(value, bool)
    if expected is ValueType.NUMBER: return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected is ValueType.BOOLEAN: return isinstance(value, bool)
    if expected is ValueType.OBJECT: return isinstance(value, dict)
    if expected is ValueType.ARRAY: return isinstance(value, (list, tuple))
    return False

class OperationRegistry:
    """Closed registry; operations are supplied by trusted application code."""
    def __init__(self):
        self._definitions: dict[str, OperationDefinition] = {}
    def register(self, definition: OperationDefinition):
        if definition.name in self._definitions:
            raise GaifiaError(f"duplicate operation: {definition.name}")
        self._definitions[definition.name] = definition
    def get(self, name: str) -> OperationDefinition:
        definition = self._definitions.get(name)
        if definition is None: raise GaifiaError(f"unregistered operation: {name}")
        return definition

def _references(value: Any) -> tuple[OutputRef, ...]:
    if isinstance(value, OutputRef): return (value,)
    if isinstance(value, (list, tuple)):
        return tuple(ref for item in value for ref in _references(item))
    if isinstance(value, dict):
        return tuple(ref for item in value.values() for ref in _references(item))
    return ()

def _resolve(value: Any, outputs: Mapping[str, Mapping[str, Any]]) -> Any:
    if isinstance(value, OutputRef):
        try: return outputs[value.operation_id][value.output_name]
        except KeyError as exc: raise GaifiaError("referenced operation output is unavailable") from exc
    if isinstance(value, list): return [_resolve(x, outputs) for x in value]
    if isinstance(value, tuple): return tuple(_resolve(x, outputs) for x in value)
    if isinstance(value, dict): return {k: _resolve(v, outputs) for k, v in value.items()}
    return value

def _compatible(source: ValueType, target: ValueType) -> bool:
    return source is target or target is ValueType.ANY_JSON or (
        source is ValueType.INTEGER and target is ValueType.NUMBER)

def execute_graph(calls: tuple[OperationCall, ...] | list[OperationCall],
                  registry: OperationRegistry, *,
                  budget: ResourceBudget | None = None) -> GraphResult:
    """Validate and execute a DAG in stable topological order."""
    budget = budget or ResourceBudget()
    rows = tuple(calls)
    if not rows: raise GaifiaError("operation graph cannot be empty")
    by_id = {row.operation_id: row for row in rows}
    if len(by_id) != len(rows): raise GaifiaError("operation IDs must be unique")
    definitions = {row.operation_id: registry.get(row.operation_name) for row in rows}
    deps: dict[str, set[str]] = {}
    for row in rows:
        found = set(row.depends_on)
        found.update(ref.operation_id for ref in _references(row.inputs))
        if row.operation_id in found or not found.issubset(by_id):
            raise GaifiaError("invalid or unknown operation dependency")
        deps[row.operation_id] = found
        definition = definitions[row.operation_id]
        if set(row.inputs) != set(definition.input_types):
            raise GaifiaError(f"{row.operation_id}: input ports do not match contract")
        for port, value in row.inputs.items():
            if not _references(value) and not _matches(value, definition.input_types[port]):
                raise GaifiaError(f"{row.operation_id}: invalid literal input type for {port}")
    pending = {key: set(value) for key, value in deps.items()}
    order: list[str] = []
    while pending:
        ready = sorted(key for key, value in pending.items() if not value)
        if not ready: raise GaifiaError("operation graph contains a dependency cycle")
        for key in ready: order.append(key); del pending[key]
        for value in pending.values(): value.difference_update(ready)
    for row in rows:
        definition = definitions[row.operation_id]
        for port, value in row.inputs.items():
            for ref in _references(value):
                source_def = definitions[ref.operation_id]
                if ref.output_name not in source_def.output_types:
                    raise GaifiaError("reference names an undeclared output")
                if not _compatible(source_def.output_types[ref.output_name],
                                   definition.input_types[port]):
                    raise GaifiaError("referenced output type is incompatible")
    outputs: dict[str, Mapping[str, Any]] = {}
    traces: list[OperationTrace] = []
    for op_id in order:
        row, definition = by_id[op_id], definitions[op_id]
        before = (budget.steps_used, budget.candidates_used, budget.records_used)
        input_digest = stable_digest(row.inputs)
        estimate = definition.estimated_cost
        try:
            budget.consume_steps(estimate.steps)
            budget.consume_candidate(estimate.candidates)
            budget.consume_record(estimate.records)
            resolved = {k: _resolve(v, outputs) for k, v in row.inputs.items()}
            if any(not _matches(resolved[k], definition.input_types[k]) for k in resolved):
                raise GaifiaError("resolved input violates operation type contract")
            if definition.precondition is not None and not definition.precondition(resolved):
                traces.append(OperationTrace(op_id, definition.name, definition.version,
                    definition.family, OperationStatus.CONTRADICTION, input_digest, None,
                    estimate, budget.steps_used-before[0], budget.candidates_used-before[1],
                    budget.records_used-before[2], "precondition was not satisfied"))
                return GraphResult(OperationStatus.CONTRADICTION, outputs, tuple(traces),
                                   f"precondition failed: {op_id}")
            result = definition.handler(resolved, budget)
            if not isinstance(result, Mapping) or set(result) != set(definition.output_types):
                raise GaifiaError("handler output ports do not match operation contract")
            if any(not _matches(result[k], definition.output_types[k]) for k in result):
                raise GaifiaError("handler output violates declared type")
            if definition.postcondition is not None and not definition.postcondition(resolved, result):
                traces.append(OperationTrace(op_id, definition.name, definition.version,
                    definition.family, OperationStatus.CONTRADICTION, input_digest, None,
                    estimate, budget.steps_used-before[0], budget.candidates_used-before[1],
                    budget.records_used-before[2], "postcondition was not satisfied"))
                return GraphResult(OperationStatus.CONTRADICTION, outputs, tuple(traces),
                                   f"postcondition failed: {op_id}")
            digest = stable_digest(result)
            outputs[op_id] = dict(result)
            traces.append(OperationTrace(op_id, definition.name, definition.version,
                definition.family, OperationStatus.COMPLETED, input_digest, digest,
                estimate, budget.steps_used-before[0], budget.candidates_used-before[1],
                budget.records_used-before[2], "completed"))
        except BudgetExceeded as exc:
            traces.append(OperationTrace(op_id, definition.name, definition.version,
                definition.family, OperationStatus.DEFERRED, input_digest, None,
                estimate, budget.steps_used-before[0], budget.candidates_used-before[1],
                budget.records_used-before[2], str(exc)))
            return GraphResult(OperationStatus.DEFERRED, outputs, tuple(traces), str(exc))
        except Exception as exc:
            reason = str(exc) or type(exc).__name__
            traces.append(OperationTrace(op_id, definition.name, definition.version,
                definition.family, OperationStatus.FAILED, input_digest, None,
                estimate, budget.steps_used-before[0], budget.candidates_used-before[1],
                budget.records_used-before[2], reason))
            return GraphResult(OperationStatus.FAILED, outputs, tuple(traces),
                               f"{op_id}: {reason}")
    return GraphResult(OperationStatus.COMPLETED, outputs, tuple(traces), "all operations completed")

__all__ = ["CostEstimate", "GraphResult", "OperationCall", "OperationDefinition",
           "OperationRegistry", "OperationStatus", "OperationTrace", "OutputRef",
           "ValueType", "execute_graph"]
