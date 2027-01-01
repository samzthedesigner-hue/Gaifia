import pytest

from gaifia.core import CognitiveRecord, GaifiaError, Provenance, RecordStatus
from gaifia.g35_operation_runtime import (
    CognitiveValue, OperationEffect, OperationRegistry, OperationSpec,
)
from gaifia.native_planning import derive_typed_bindings, synthesize_plan_candidates
from gaifia.persistent_store import PersistentCognitiveStore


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

def test_intent_family_aliases_select_registered_operation_families():
    operations = OperationRegistry()
    operations.register(
        OperationSpec(
            "infer.path", "1", "relational_inference",
            {"seed": "integer"}, "path",
        ),
        lambda inputs, budget: CognitiveValue("path", inputs["seed"].data),
    )
    plans = synthesize_plan_candidates(
        operations, "investigate", {"integer": (CognitiveValue("integer", 7),)},
    )
    assert len(plans) == 1
    assert plans[0].graph.nodes[0].operation_id == "infer.path"

def test_native_bindings_are_read_through_shared_logical_memory_views(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    store.add(CognitiveRecord(
        "semantic-seed", "semantic_fact",
        {"cognitive_value": {"kind": "integer", "data": 9}},
        Provenance("human-source", "verified_fact", "v1", "fact/9"),
        status=RecordStatus.ACTIVE,
    ))
    bindings = derive_typed_bindings(store)
    assert bindings["integer"][0].data == 9
    assert "memory_views:semantic" in bindings["integer"][0].provenance




def test_native_bindings_are_explicit_provenance_aware_and_active_only(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    store.add(CognitiveRecord(
        "typed", "semantic_fact",
        {"cognitive_value": {"kind": "integer", "data": 42}},
        Provenance("lesson-1", "human_teaching", revision="r1"),
    ))
    store.add(CognitiveRecord(
        "raw", "language_observation", {"source_text": "the answer is 42"},
        Provenance("lesson-2", "human_teaching", revision="r1"),
    ))
    store.add(CognitiveRecord(
        "disputed", "semantic_fact",
        {"cognitive_value": {"kind": "integer", "data": 99}},
        Provenance("lesson-3", "human_teaching", revision="r1"),
        status=RecordStatus.DISPUTED,
    ))
    bindings = derive_typed_bindings(store, {
        "resource-1": {"cognitive_value": {"kind": "text", "data": "verified"}}
    })
    assert [value.data for value in bindings["integer"]] == [42]
    assert bindings["integer"][0].provenance == ("typed", "lesson-1")
    assert bindings["text"][0].provenance == ("dacs:resource-1",)
    assert "source_text" not in bindings


def test_native_planner_rejects_mismatched_bindings_and_unbounded_limits():
    with pytest.raises(GaifiaError, match="match its declared"):
        synthesize_plan_candidates(registry(), "explain",
                                   {"integer": (CognitiveValue("text", "bad"),)})
    with pytest.raises(GaifiaError, match="max_nodes"):
        synthesize_plan_candidates(registry(), "explain", {}, max_nodes=0)
