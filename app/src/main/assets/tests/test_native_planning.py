import pytest

from gaifia.core import GaifiaError
from gaifia.g35_operation_runtime import (
    CognitiveValue, OperationEffect, OperationRegistry, OperationSpec,
)
from gaifia.native_planning import synthesize_plan_candidates


def registry():
    value = OperationRegistry()
    value.register(OperationSpec("seed", "1", "general", {"x": "integer"},
                                "integer", estimated_steps=1),
                   lambda inputs, budget: CognitiveValue("integer", inputs["x"].data + 1))
    value.register(OperationSpec("render", "1", "explain", {"number": "integer"},
                                "answer", estimated_steps=1),
                   lambda inputs, budget: CognitiveValue("answer", str(inputs["number"].data)))
    value.register(OperationSpec("unsafe", "1", "explain", {"number": "integer"},
                                "answer", effect=OperationEffect.EXTERNAL),
                   lambda inputs, budget: CognitiveValue("answer", "unsafe"))
    return value


def test_native_planner_composes_trusted_typed_operations():
    plans = synthesize_plan_candidates(
        registry(), "explain", {"integer": (CognitiveValue("integer", 4),)},
        max_nodes=2,
    )
    composed = [p for p in plans if len(p.graph.nodes) == 2]
    assert composed
    assert [n.operation_id for n in composed[0].graph.nodes] == ["seed", "render"]


def test_native_planner_does_not_include_external_effects():
    plans = synthesize_plan_candidates(
        registry(), "explain", {"integer": (CognitiveValue("integer", 4),)},
    )
    assert all(node.operation_id != "unsafe"
               for plan in plans for node in plan.graph.nodes)


def test_native_planner_is_deterministic():
    args = (registry(), "explain", {"integer": (CognitiveValue("integer", 4),)})
    first = synthesize_plan_candidates(*args)
    second = synthesize_plan_candidates(*args)
    assert [p.plan_id for p in first] == [p.plan_id for p in second]


def test_native_planner_rejects_mismatched_bindings_and_unbounded_limits():
    with pytest.raises(GaifiaError, match="match their declared"):
        synthesize_plan_candidates(registry(), "explain",
                                   {"integer": (CognitiveValue("text", "bad"),)})
    with pytest.raises(GaifiaError, match="max_nodes"):
        synthesize_plan_candidates(registry(), "explain", {}, max_nodes=0)
