import hashlib
import json

from gaifia.adaptive_planning import PlanCandidate
from gaifia.cognitive_runtime import UnifiedCognitiveRuntime
from gaifia.cognitive_workspace import CognitiveWorkspace
from gaifia.dacs import ActivationRequirements, DemandActivatedSubsystems, ResourceDescriptor
from gaifia.g35_operation_runtime import (
    CognitiveValue, OperationGraph, OperationNode, OperationRegistry, OperationSpec,
)
from gaifia.language_frontend import parse_controlled_utterance
from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.core import CognitiveRecord, Provenance


def _runtime(tmp_path):
    tmp_path.mkdir(parents=True, exist_ok=True)
    state = tmp_path / "state"
    state.mkdir()
    store = PersistentCognitiveStore(state / "memory.json")
    dacs = DemandActivatedSubsystems(state / "resources")
    registry = OperationRegistry()

    def use_resource(inputs, budget):
        budget.consume_steps()
        row = inputs["resource"].data
        return CognitiveValue("answer", {"topic": row["topic"], "definition": row["definition"]})

    registry.register(OperationSpec(
        "test.use_resource", "1", "explain",
        {"resource": "knowledge_resource"}, "answer", estimated_steps=1,
    ), use_resource)
    return UnifiedCognitiveRuntime(store, registry, dacs), store, dacs, registry


def _register_resource(dacs, root):
    payload = {"topic": "photosynthesis", "definition": "light-driven food production"}
    raw = json.dumps(payload, sort_keys=True).encode()
    (root / "science.json").write_bytes(raw)
    dacs.register(ResourceDescriptor(
        "science.photosynthesis", "science.json", "r1",
        hashlib.sha256(raw).hexdigest(), len(raw), "application/json",
        "global", (), "active", ("science", "biology"), ("explain",), 2,
    ))


def test_runtime_uses_same_authoritative_store_for_all_memory_views(tmp_path):
    runtime, store, _, _ = _runtime(tmp_path)
    assert runtime.memory.store is store
    assert runtime.memory.view_names == (
        "working", "episodic", "semantic", "procedural",
        "meta_procedural", "lexical",
    )

def test_runtime_exposes_shared_memory_retraction_and_consistency(tmp_path):
    runtime, store, _, _ = _runtime(tmp_path)
    store.add(CognitiveRecord(
        "source-fact", "semantic_fact", {"claim_key": "rain", "polarity": True},
        Provenance("human-source", "verified_fact", "v1", "fact/rain"),
    ))
    store.add(CognitiveRecord(
        "derived-concept", "semantic_concept", {"claim_key": "rain-derived"},
        Provenance("gaifia", "induction", "v1", "concept/rain"),
        dependencies=("source-fact",),
    ))
    assert runtime.memory_view("semantic")
    invalidation = runtime.retract_memory("source-fact")
    assert invalidation.invalidated_record_ids == ("derived-concept",)
    assert store.get("derived-concept").status.value == "disputed"
    assert runtime.memory_consistency_report()["integrity"] == "valid"

def test_runtime_portable_state_round_trip(tmp_path):
    runtime, store, _, _ = _runtime(tmp_path / "source")
    store.add(CognitiveRecord(
        "portable-semantic", "semantic_fact", {"claim_key": "water"},
        Provenance("human-source", "verified_fact", "v1", "fact/water"),
    ))
    package_path = tmp_path / "gaifia-state.json"
    exported = runtime.export_portable_state(package_path)
    assert exported["includes_provider_credentials"] is False
    assert exported["includes_dataset_corpora"] is False
    restored_runtime, restored_store, _, _ = _runtime(tmp_path / "destination")
    imported = restored_runtime.import_portable_state(package_path)
    assert imported["record_count"] == 1
    assert restored_store.get("portable-semantic") is not None
    assert restored_runtime.memory_view("semantic")[0].record_id == "portable-semantic"

def test_runtime_resolves_discourse_and_learns_explicit_correction(tmp_path):
    runtime, store, _, _ = _runtime(tmp_path)
    runtime.run_text("water-first", "Water is cold.")
    corrected = runtime.run_text("water-correction", "No, water is not cold.")
    assert corrected.context_resolution.status.value == "correction"
    assert corrected.correction_report is not None
    assert corrected.correction_report.active_support_count == 1
    corrections = [
        row for row in runtime.memory_view("lexical")
        if row.kind == "language_correction"
    ]
    assert len(corrections) == 1
    assert corrections[0].payload["corrected_text"] == "water is not cold."

def test_runtime_asks_when_discourse_antecedent_is_ambiguous(tmp_path):
    runtime, _, _, _ = _runtime(tmp_path)
    runtime.run_text("water", "Water is cold.")
    runtime.run_text("air", "Air is warm.")
    result = runtime.run_text("ambiguous-pronoun", "It is not hot.")
    assert result.status == "needs_information"
    assert result.context_resolution.status.value == "needs_clarification"
    assert "unique recent antecedent" in result.reason

def test_runtime_restores_bounded_discourse_from_shared_store(tmp_path):
    runtime, store, dacs, registry = _runtime(tmp_path)
    runtime.run_text("first-turn", "Water is cold.")
    restarted = UnifiedCognitiveRuntime(store, registry, dacs)
    result = restarted.run_text("second-turn", "It is not warm.")
    assert result.context_resolution.status.value == "resolved"
    assert "water" in result.context_resolution.resolved_text.casefold()
    assert any(row.kind == "discourse_turn" for row in restarted.memory_view("working"))

def test_runtime_exposes_bounded_g72_typed_inquiry_loop(tmp_path):
    runtime, _, _, _ = _runtime(tmp_path)
    report = runtime.run_typed_inquiry(
        "explain",
        lambda question: CognitiveValue(
            question.expected_kind, {"topic": "water", "definition": "H2O"},
            ("user:reviewer-1",),
        ),
        max_questions=2,
    )
    assert report.status == "ready"
    assert len(report.questions_asked) == 1
    assert len(report.answers_accepted) == 1
    assert report.bindings["knowledge_resource"][0].data["topic"] == "water"
    stored = runtime.memory_view("working")
    assert len(stored) == 1
    assert stored[0].payload["question_id"] == report.answers_accepted[0].question_id



def test_unified_runtime_activates_only_relevant_resource_and_executes(tmp_path):
    runtime, store, dacs, registry = _runtime(tmp_path)
    _register_resource(dacs, dacs.root)
    parse = parse_controlled_utterance("Explain photosynthesis")

    def plan_factory(resources):
        assert set(resources) == {"science.photosynthesis"}
        graph = OperationGraph("science-answer", (
            OperationNode("answer", "test.use_resource", {
                "resource": CognitiveValue("knowledge_resource", resources["science.photosynthesis"])
            }),
        ))
        return (PlanCandidate("use-science-resource", graph),)

    result = runtime.run(
        "task-photosynthesis", parse.intent, plan_factory,
        resource_requirements=ActivationRequirements(
            domain_tags=("science",), task_families=("explain",)),
        goal="Explain photosynthesis",
    )
    assert result.status == "executed"
    assert result.resource_ids == ("science.photosynthesis",)
    assert result.control.execution.outputs["answer"].data["topic"] == "photosynthesis"
    assert store.get("episode:task-photosynthesis") is not None
    assert CognitiveWorkspace(store).current("task-photosynthesis").goal == "Explain photosynthesis"
    assert dacs.stats()["active_task"] is None


def test_unified_runtime_defers_on_resource_miss_without_claiming_unknown(tmp_path):
    runtime, store, dacs, _ = _runtime(tmp_path)
    parse = parse_controlled_utterance("Explain photosynthesis")
    result = runtime.run(
        "task-resource-miss", parse.intent, (),
        resource_requirements=ActivationRequirements(domain_tags=("rare-domain",)),
    )
    assert result.status == "deferred_resources"
    assert result.control is None
    assert "not proof" in result.reason
    assert store.get("episode:task-resource-miss") is None
    assert dacs.stats()["active_task"] is None


def test_unified_runtime_asks_for_missing_typed_evidence_and_persists_question(tmp_path):
    runtime, store, _, _ = _runtime(tmp_path)
    parse = parse_controlled_utterance("Explain photosynthesis")
    result = runtime.run(
        "task-inquiry", parse.intent, goal="Explain photosynthesis",
    )
    assert result.status == "needs_information"
    assert result.control is not None
    assert result.control.status.value == "abstained"
    assert len(result.inquiry.questions) == 1
    question = result.inquiry.questions[0]
    assert question.input_name == "resource"
    assert question.expected_kind == "knowledge_resource"
    workspace = CognitiveWorkspace(store).current("task-inquiry")
    assert workspace.open_questions == (question.text,)
    episode = store.get("episode:task-inquiry")
    assert episode is not None
    assert episode.payload["planner"]["status"] == "no_feasible_plan"


def test_unified_runtime_derives_native_bindings_from_activated_dacs_resource(tmp_path):
    runtime, store, dacs, _ = _runtime(tmp_path)
    payload = {"cognitive_value": {
        "kind": "knowledge_resource",
        "data": {"topic": "photosynthesis",
                 "definition": "light-driven food production"},
    }}
    raw = json.dumps(payload, sort_keys=True).encode()
    (dacs.root / "science-native.json").write_bytes(raw)
    dacs.register(ResourceDescriptor(
        "science.native", "science-native.json", "r1",
        hashlib.sha256(raw).hexdigest(), len(raw), "application/json",
        "global", (), "active", ("science",), ("explain",), 2,
    ))
    parse = parse_controlled_utterance("Explain photosynthesis")
    result = runtime.run(
        "task-dacs-native", parse.intent,
        resource_requirements=ActivationRequirements(
            domain_tags=("science",), task_families=("explain",)),
    )
    assert result.status == "executed"
    assert result.control.execution.outputs["n1"].data["topic"] == "photosynthesis"
    assert store.get("episode:task-dacs-native") is not None


def test_unified_runtime_uses_shared_memory_to_supply_native_plan(tmp_path):
    runtime, store, _, _ = _runtime(tmp_path)
    store.add(CognitiveRecord(
        "knowledge:photosynthesis", "semantic_fact",
        {"cognitive_value": {
            "kind": "knowledge_resource",
            "data": {"topic": "photosynthesis",
                     "definition": "light-driven food production"},
        }},
        Provenance("lesson-photosynthesis", "human_teaching", revision="r1"),
    ))
    parse = parse_controlled_utterance("Explain photosynthesis")
    result = runtime.run("task-memory-plan", parse.intent)
    assert result.status == "executed"
    assert result.control.execution.outputs["n1"].data["topic"] == "photosynthesis"
    assert store.get("episode:task-memory-plan") is not None


def test_unified_runtime_synthesizes_native_plan_without_host_candidates(tmp_path):
    runtime, store, dacs, registry = _runtime(tmp_path)
    parse = parse_controlled_utterance("Explain photosynthesis")
    result = runtime.run(
        "task-native-plan", parse.intent,
        bindings={"knowledge_resource": (
            CognitiveValue("knowledge_resource", {
                "topic": "photosynthesis", "definition": "light-driven food production"
            }),
        )},
    )
    assert result.status == "executed"
    assert result.plan.selected.rationale.startswith("native typed composition")
    assert result.control.execution.outputs["n1"].data["topic"] == "photosynthesis"
    episode = store.get("episode:task-native-plan")
    assert episode is not None
    assert episode.payload["planner"]["status"] == "selected"
    assert episode.payload["planner"]["selected_plan_id"] == result.plan.selected.plan_id



def test_runtime_text_entrypoint_uses_controlled_parser_and_shared_cognition(tmp_path):
    runtime, store, _, _ = _runtime(tmp_path)
    store.add(CognitiveRecord(
        "knowledge:text-entry", "semantic_fact",
        {"cognitive_value": {
            "kind": "knowledge_resource",
            "data": {"topic": "photosynthesis",
                     "definition": "light-driven food production"},
        }},
        Provenance("lesson-text-entry", "human_teaching", revision="r1"),
    ))
    result = runtime.run_text("task-text-entry", "Explain photosynthesis")
    assert result.status == "executed"
    assert result.control.execution.outputs["n1"].data["topic"] == "photosynthesis"
    assert store.get("episode:task-text-entry") is not None


def test_runtime_text_entrypoint_abstains_on_unsupported_language(tmp_path):
    runtime, store, _, _ = _runtime(tmp_path)
    result = runtime.run_text("task-unsupported-text", "Please do the impossible thing")
    assert result.status == "abstained"
    assert store.get("episode:task-unsupported-text") is not None


def test_runtime_clears_persisted_inquiry_after_typed_answer_executes(tmp_path):
    runtime, store, _, _ = _runtime(tmp_path)
    parse = parse_controlled_utterance("Explain photosynthesis")
    first = runtime.run("task-resolved-inquiry", parse.intent,
                        goal="Explain photosynthesis")
    assert first.status == "needs_information"
    answered = runtime.run(
        "task-resolved-inquiry", parse.intent,
        bindings={"knowledge_resource": CognitiveValue(
            "knowledge_resource", {"topic": "photosynthesis",
                                   "definition": "light-driven food production"})},
        goal="Explain photosynthesis",
    )
    assert answered.status == "executed"
    workspace = CognitiveWorkspace(store).current("task-resolved-inquiry")
    assert workspace.open_questions == ()


