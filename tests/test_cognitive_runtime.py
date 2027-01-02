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
from gaifia.core import CognitiveRecord, Provenance, stable_digest


def _runtime(tmp_path):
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
        "meta_procedural", "lexical", "evidence_history",
    )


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
    assert result.control is None
    assert len(result.inquiry.questions) == 1
    question = result.inquiry.questions[0]
    assert question.input_name == "resource"
    assert question.expected_kind == "knowledge_resource"
    workspace = CognitiveWorkspace(store).current("task-inquiry")
    assert workspace.open_questions == (question.text,)
    assert store.get("episode:task-inquiry") is None
    inquiry_rows = runtime.memory.view("evidence_history")
    assert len(inquiry_rows) == 1
    assert inquiry_rows[0].kind == "inquiry_evidence"
    assert inquiry_rows[0].payload["answer_status"] == "awaiting_user"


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
    assert store.get("episode:task-native-plan") is not None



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


def test_runtime_text_entrypoint_auto_activates_structured_native_dacs_resources(tmp_path):
    runtime, store, dacs, _ = _runtime(tmp_path)
    store.add(CognitiveRecord(
        "knowledge:dacs-photosynthesis", "semantic_fact",
        {"cognitive_value": {
            "kind": "knowledge_resource",
            "data": {"topic": "photosynthesis",
                     "definition": "light-driven food production"},
        }},
        Provenance("reviewed-lesson", "human_teaching", revision="r1"),
    ))
    result = runtime.run_text("task-auto-dacs", "Explain photosynthesis")
    assert result.status == "executed"
    assert len(result.resource_ids) == 1
    assert result.resource_ids[0].startswith("cognitive:knowledge:dacs-photosynthesis:")
    assert result.control.execution.outputs["n1"].data["topic"] == "photosynthesis"
    assert dacs.stats()["active_task"] is None
    assert dacs.stats()["hot_entries"] == 0
    assert store.get("knowledge:dacs-photosynthesis") is not None


def test_runtime_text_entrypoint_falls_back_to_authoritative_memory_on_dacs_budget_miss(tmp_path):
    runtime, store, dacs, _ = _runtime(tmp_path)
    dacs.warm_limit_bytes = 1
    store.add(CognitiveRecord(
        "knowledge:budget-fallback", "semantic_fact",
        {"cognitive_value": {
            "kind": "knowledge_resource",
            "data": {"topic": "photosynthesis",
                     "definition": "light-driven food production"},
        }},
        Provenance("reviewed-lesson", "human_teaching", revision="r1"),
    ))
    result = runtime.run_text("task-dacs-budget-fallback", "Explain photosynthesis")
    assert result.status == "executed"
    assert result.resource_ids == ()
    assert result.control.execution.outputs["n1"].data["topic"] == "photosynthesis"
    assert result.activation.status == "incomplete"
    assert dacs.stats()["active_task"] is None


def test_runtime_text_entrypoint_abstains_on_unsupported_language(tmp_path):
    runtime, store, _, _ = _runtime(tmp_path)
    result = runtime.run_text("task-unsupported-text", "Please do the impossible thing")
    assert result.status == "abstained"
    assert store.get("episode:task-unsupported-text") is not None


def test_unified_runtime_completes_typed_inquiry_before_native_execution(tmp_path):
    runtime, store, _, _ = _runtime(tmp_path)
    parse = parse_controlled_utterance("Explain photosynthesis")
    payload = {"topic": "photosynthesis",
               "definition": "light-driven food production"}
    result = runtime.run(
        "task-autonomous-inquiry", parse.intent,
        goal="Explain photosynthesis",
        inquiry_answer_provider=lambda question: CognitiveValue(
            question.expected_kind, payload, ("user-typed-evidence",),
        ),
    )
    assert result.status == "executed"
    assert result.inquiry.status == "ready"
    assert len(result.inquiry.questions_asked) == 1
    assert result.control.execution.outputs["n1"].data["topic"] == "photosynthesis"
    workspace = CognitiveWorkspace(store).current("task-autonomous-inquiry")
    assert workspace.open_questions == ()
    evidence = runtime.memory.view("evidence_history")
    inquiry_record = next(row for row in evidence if row.kind == "inquiry_evidence")
    assert inquiry_record.payload["answer_status"] == "accepted"
    assert inquiry_record.payload["accepted_value_digest"] == stable_digest(payload)
    assert inquiry_record.payload["answer_provenance"] == ["user-typed-evidence"]
    assert "accepted_value" not in inquiry_record.payload
    assert store.get("episode:task-autonomous-inquiry") is not None


def test_unified_runtime_rejects_wrong_type_during_autonomous_inquiry(tmp_path):
    runtime, store, _, _ = _runtime(tmp_path)
    parse = parse_controlled_utterance("Explain photosynthesis")
    result = runtime.run(
        "task-invalid-autonomous-inquiry", parse.intent,
        goal="Explain photosynthesis",
        inquiry_answer_provider=lambda question: CognitiveValue("text", "wrong type"),
    )
    assert result.status == "needs_information"
    assert result.inquiry.status == "invalid_answer"
    assert result.control is None
    inquiry_record = next(
        row for row in runtime.memory.view("evidence_history")
        if row.kind == "inquiry_evidence"
    )
    assert inquiry_record.payload["answer_status"] == "invalid_answer"
    assert inquiry_record.payload["accepted_value_digest"] is None
    assert store.get("episode:task-invalid-autonomous-inquiry") is None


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





def test_runtime_remembers_and_reuses_native_memory_without_external_retrieval(tmp_path):
    runtime, store, _, registry = _runtime(tmp_path)
    runtime.remember(
        "Photosynthesis converts light energy into chemical energy.",
        source_id="lesson-photosynthesis", source_kind="human_teaching",
        record_id="memory:photosynthesis", tags=("biology",),
    )
    assert runtime.recall_memory("photosynthesis light")[0].record_id == "memory:photosynthesis"

    def explain_from_memory(inputs, budget):
        budget.consume_steps()
        return CognitiveValue("answer", {"text": inputs["memory"].data["text"]})

    registry.register(OperationSpec(
        "test.explain_from_memory", "1", "explain",
        {"memory": "memory_text"}, "answer", estimated_steps=1,
    ), explain_from_memory)
    result = runtime.run_text("task-recall-memory", "Explain photosynthesis")
    assert result.status == "executed"
    assert "chemical energy" in result.control.execution.outputs["n1"].data["text"]
    assert store.get("memory:photosynthesis") is not None
    assert runtime.native_memory.status()["external_database_required"] is False

def test_unified_runtime_executes_checkpointed_long_horizon_work_and_commits_validated_outcomes(tmp_path):
    from types import SimpleNamespace
    from gaifia.autonomous_work_controller import (
        AutonomousWorkPlan, WorkAssessment, WorkSubgoal,
    )
    runtime, store, _, _ = _runtime(tmp_path)
    calls = []

    def fake_run_text(task_id, utterance, **kwargs):
        calls.append((task_id, utterance, kwargs["worker_envelope"].allowed_operations))
        return SimpleNamespace(
            task_id=task_id, status="executed", reason="native runtime executed",
            plan=None, control=None, inquiry=None, resource_ids=(),
            worker_proposals={},
        )

    runtime.run_text = fake_run_text
    plan = AutonomousWorkPlan(
        "long-horizon-1", "Complete a verified research task", "research",
        (WorkSubgoal(
            "gather", "Gather and inspect primary evidence", "research",
            success_conditions=("source checked",),
            evidence_requirements=("source:primary",),
            allowed_operations=("read_source",),
        ),),
        source_revision="a" * 40,
    )

    def evaluate(subgoal, execution, context):
        return WorkAssessment(
            True, 0.96, ("source:primary",), stable_digest(execution),
        )

    result = runtime.run_autonomous_work(
        plan, str(tmp_path / "long-work.json"), evaluate,
    )
    assert result["status"] == "completed"
    assert calls[0][2] == ("read_source",)
    outcomes = [row for row in store.records() if row.kind == "validated_autonomous_work_outcome"]
    assert len(outcomes) == 1
    assert outcomes[0].payload["validated"] is True

