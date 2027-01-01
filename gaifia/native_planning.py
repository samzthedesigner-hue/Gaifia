"""Bounded native synthesis of typed plans from trusted operations and task bindings.

No source code is generated or imported. Every graph node references an
already-registered handler; planning composes only declared typed contracts.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from itertools import product

from .core import GaifiaError, RecordStatus, stable_digest
from .g35_operation_runtime import (
    CognitiveValue, OperationEffect, OperationGraph, OperationNode,
    OperationRegistry, OutputRef,
)
from .adaptive_planning import PlanCandidate


_TASK_FAMILY_OPERATION_FAMILIES = {
    "explain": frozenset({"explanation", "language", "reasoning", "general"}),
    "compute": frozenset({"computation", "arithmetic", "general"}),
    "learn": frozenset({"learning", "acquisition", "general"}),
    "investigate": frozenset({"relational_inference", "incremental_relational_inference", "inquiry", "reasoning", "general"}),
    "create": frozenset({"creation", "construction", "generation", "general"}),
    "transform": frozenset({"transformation", "language", "general"}),
    "retrieve": frozenset({"retrieval", "memory", "general"}),
    "act": frozenset({"action"}),
}



def derive_typed_bindings(
    store,
    resources: Mapping[str, object] | None = None,
    *,
    max_records: int = 5_000,
    max_values: int = 1_024,
) -> dict[str, tuple[CognitiveValue, ...]]:
    """Derive typed planner inputs from active shared memory and DACS resources.

    A source is eligible only when it explicitly stores a cognitive_value
    object with kind and data. Raw text is never guessed into a type.
    Provenance is attached to every derived value.
    """
    if isinstance(max_records, bool) or not isinstance(max_records, int) or max_records < 1:
        raise GaifiaError("max_records must be positive")
    if isinstance(max_values, bool) or not isinstance(max_values, int) or max_values < 1:
        raise GaifiaError("max_values must be positive")
    rows = store.records(status=RecordStatus.ACTIVE)
    if len(rows) > max_records:
        raise GaifiaError("native binding scan exceeds its record budget")
    logical_memory = SharedCognitiveMemory(store, max_scan=max_records)
    available: dict[str, list[CognitiveValue]] = {}

    def add(spec, provenance):
        if not isinstance(spec, Mapping):
            return
        kind, data = spec.get("kind"), spec.get("data")
        if not isinstance(kind, str) or not kind.strip() or "data" not in spec:
            return
        if sum(len(values) for values in available.values()) >= max_values:
            raise GaifiaError("native binding count exceeds its value budget")
        unique_provenance = tuple(dict.fromkeys(x for x in provenance if isinstance(x, str) and x))
        value = CognitiveValue(kind, data, unique_provenance)
        available.setdefault(kind, []).append(value)

    for record in rows:
        memberships = logical_memory.memberships(record.record_id)
        if not memberships:
            continue
        add(record.payload.get("cognitive_value"),
            (record.record_id, record.provenance.source_id,
             "memory_views:" + ",".join(memberships)))
    if resources is not None:
        if not isinstance(resources, Mapping):
            raise GaifiaError("activated resources must be a mapping")
        for resource_id, payload in sorted(resources.items()):
            if isinstance(payload, Mapping):
                add(payload.get("cognitive_value"), ("dacs:" + str(resource_id),))
    return {kind: tuple(values) for kind, values in sorted(available.items())}


def synthesize_plan_candidates(
    registry: OperationRegistry,
    task_family: str,
    bindings: Mapping[str, Sequence[CognitiveValue]],
    *,
    max_nodes: int = 4,
    max_candidates: int = 64,
    allowed_effects: frozenset[OperationEffect] = frozenset({OperationEffect.PURE}),
) -> tuple[PlanCandidate, ...]:
    """Build bounded acyclic plans from typed evidence and trusted contracts.

    A task-family operation (or a general operation) may terminate a plan.
    Intermediate operations may be composed when their output kind satisfies a
    later input. Bindings are already-admitted typed evidence, never guessed
    from raw natural language.
    """
    if not isinstance(task_family, str) or not task_family.strip():
        raise GaifiaError("task family is required for native planning")
    if isinstance(max_nodes, bool) or not isinstance(max_nodes, int) or not 1 <= max_nodes <= 32:
        raise GaifiaError("max_nodes must be within 1..32")
    if isinstance(max_candidates, bool) or not isinstance(max_candidates, int) or not 1 <= max_candidates <= 4096:
        raise GaifiaError("max_candidates must be within 1..4096")
    if not isinstance(bindings, Mapping):
        raise GaifiaError("typed task bindings must be a mapping")

    available: dict[str, tuple[CognitiveValue, ...]] = {}
    for kind, values in bindings.items():
        if not isinstance(kind, str) or not kind.strip():
            raise GaifiaError("binding kinds must be non-empty strings")
        if isinstance(values, CognitiveValue):
            values = (values,)
        else:
            values = tuple(values)
        if any(not isinstance(value, CognitiveValue) or value.kind != kind for value in values):
            raise GaifiaError("every task binding must match its declared cognitive kind")
        available[kind] = values

    specs = tuple(spec for spec in registry.specs() if spec.effect in allowed_effects)
    states = [((), {}, frozenset())]
    candidates: dict[str, PlanCandidate] = {}
    for depth in range(1, max_nodes + 1):
        next_states = []
        for nodes, output_kinds, used_ops in states:
            for spec in specs:
                if spec.operation_id in used_ops:
                    continue
                choices = {}
                for name, required_kind in spec.input_kinds.items():
                    options = [("value", value) for value in available.get(required_kind, ())]
                    options.extend(("ref", node_id) for node_id, kind in output_kinds.items()
                                   if kind == required_kind)
                    if not options:
                        break
                    choices[name] = tuple(options)
                else:
                    names = sorted(choices)
                    combinations = product(*(choices[name] for name in names)) if names else [()]
                    for combination in combinations:
                        inputs = {}
                        for name, (source_kind, source) in zip(names, combination):
                            inputs[name] = source if source_kind == "value" else OutputRef(source)
                        node_id = f"n{depth}"
                        node = OperationNode(node_id, spec.operation_id, inputs)
                        graph_nodes = (*nodes, node)
                        new_kinds = {**output_kinds, node_id: spec.output_kind}
                        if spec.family in _TASK_FAMILY_OPERATION_FAMILIES.get(
                            task_family, frozenset({task_family})
                        ):
                            graph_data = [
                                (item.node_id, item.operation_id,
                                 {key: (("ref", val.node_id) if isinstance(val, OutputRef)
                                        else ("value", val.kind, val.data))
                                  for key, val in sorted(item.inputs.items())})
                                for item in graph_nodes
                            ]
                            graph_id = "native-" + stable_digest({
                                "task_family": task_family, "nodes": graph_data
                            })[:20]
                            graph = OperationGraph(graph_id, graph_nodes)
                            candidates[graph_id] = PlanCandidate(
                                graph_id, graph,
                                "native typed composition from trusted operation contracts",
                            )
                        if depth < max_nodes and len(candidates) < max_candidates:
                            next_states.append((graph_nodes, new_kinds,
                                                used_ops | {spec.operation_id}))
                            if len(next_states) >= max_candidates * 8:
                                return tuple(candidates[key] for key in sorted(candidates))
                        if len(candidates) >= max_candidates:
                            return tuple(candidates[key] for key in sorted(candidates))
        states = next_states
        if not states:
            break
    return tuple(candidates[key] for key in sorted(candidates))


__all__ = ["derive_typed_bindings", "synthesize_plan_candidates"]
