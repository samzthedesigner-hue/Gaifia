import json
import pytest

from phone_training import run_cognitive_text, teach_language_construction
from gaifia.core import CognitiveRecord, Provenance
from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.programming_learner import ProgrammingTask, ProgrammingTestCase, learn_programming_task
from gaifia.g70_user_correction_learning import UserCorrectionMemory


def test_phone_runtime_asks_then_executes_with_explicit_typed_evidence(tmp_path):
    state = tmp_path / "state"
    first = json.loads(run_cognitive_text(state, "Explain photosynthesis"))
    assert first["status"] == "needs_information"
    assert first["task_id"]
    assert first["continuation_id"]
    assert first["inquiry_questions"]
    assert first["answer_text"].startswith("I need more verified information")
    supplied = json.dumps({
        "knowledge_resource": {
            "topic": "photosynthesis",
            "definition": "A light-driven process used by plants to make sugars.",
        }
    })
    second = json.loads(run_cognitive_text(
        state, "Explain photosynthesis", supplied, task_id=first["continuation_id"],
    ))
    assert second["status"] == "executed"
    assert second["task_id"] == first["task_id"]
    assert second["answer"]["topic"] == "photosynthesis"
    assert "light-driven" in second["answer"]["text"]
    assert second["answer_text"] == "photosynthesis: A light-driven process used by plants to make sugars."
    assert second["execution_authority"] == "unified_cognitive_runtime"
    assert second["external_llm_used"] is False


def test_phone_runtime_uses_persisted_typed_memory_without_reasking(tmp_path):
    state = tmp_path / "state"
    store = PersistentCognitiveStore(state / "cognitive-state.json")
    store.add(CognitiveRecord(
        "knowledge:photosynthesis", "semantic_fact",
        {"cognitive_value": {
            "kind": "knowledge_resource",
            "data": {"topic": "photosynthesis", "definition": "Light-driven sugar production."},
        }},
        Provenance("verified-lesson", "human_teaching", revision="r1"),
    ))
    result = json.loads(run_cognitive_text(state, "Explain photosynthesis"))
    assert result["status"] == "executed"
    assert result["answer"]["text"] == "Light-driven sugar production."
    assert result["answer"]["evidence_provenance"] == [
        "knowledge:photosynthesis", "verified-lesson"
    ]


def test_phone_runtime_executes_learned_programming_procedure_safely(tmp_path):
    state = tmp_path / "state"
    store = PersistentCognitiveStore(state / "cognitive-state.json")
    task = ProgrammingTask(
        "add-two", "Add two integers.", "python",
        "def add(a, b):\n    return a + b\n",
        (ProgrammingTestCase((2, 3), 5),),
        "fixture/mbpp", "1" * 40, "mbpp:add-two",
    )
    learned = learn_programming_task(store, task)
    assert learned.status == "learned"
    result = json.loads(run_cognitive_text(
        state, "Compute the answer",
        json.dumps({"programming_arguments": {"args": [7, 8], "kwargs": {}}}),
    ))
    assert result["status"] == "executed"
    assert result["answer"]["result"] == 15
    assert learned.record_id in result["answer"]["evidence_provenance"]
    assert result["resource_ids"] and result["resource_ids"][0].startswith("cognitive:")


def test_phone_runtime_preserves_abstention_for_unsupported_language(tmp_path):
    result = json.loads(run_cognitive_text(
        tmp_path / "state", "Please do the impossible thing",
    ))
    assert result["status"] == "abstained"
    assert result["answer"] is None
    assert result["answer_text"].startswith("I cannot safely complete")


def test_phone_runtime_persists_typed_knowledge_only_with_explicit_consent(tmp_path):
    state = tmp_path / "state"
    supplied = json.dumps({
        "knowledge_resource": {
            "topic": "photosynthesis",
            "definition": "Light-driven sugar production.",
        }
    })
    taught = json.loads(run_cognitive_text(
        state, "Explain photosynthesis", supplied, persist_bindings=True,
    ))
    assert taught["status"] == "executed"
    assert taught["knowledge_persisted"] is True
    store = PersistentCognitiveStore(state / "cognitive-state.json")
    knowledge = [
        row for row in store.records()
        if row.payload.get("learning_mode") == "explicit_human_teaching"
    ]
    assert len(knowledge) == 1
    assert knowledge[0].provenance.source_kind == "human_teaching"

    recalled = json.loads(run_cognitive_text(state, "Explain photosynthesis", task_id="recalled-photosynthesis"))
    assert recalled["status"] == "executed"
    assert recalled["knowledge_persisted"] is False
    assert recalled["answer"]["text"] == "Light-driven sugar production."


def test_phone_runtime_requires_revision_before_overwriting_active_knowledge(tmp_path):
    state = tmp_path / "state"
    first = json.dumps({"knowledge_resource": {
        "topic": "photosynthesis", "definition": "Definition one.",
    }})
    run_cognitive_text(state, "Explain photosynthesis", first, persist_bindings=True)
    second = json.dumps({"knowledge_resource": {
        "topic": "photosynthesis", "definition": "Different definition.",
    }})
    import pytest
    with pytest.raises(ValueError, match="already has active knowledge"):
        run_cognitive_text(state, "Explain photosynthesis", second,
                           persist_bindings=True)



def test_phone_forget_relearn_and_recompute_dependency_cycle(tmp_path):
    from phone_training import forget_cognitive_record
    from gaifia.memory_views import SharedCognitiveMemory
    from gaifia.core import RecordStatus

    state = tmp_path / "state"
    first = json.dumps({"knowledge_resource": {
        "topic": "photosynthesis", "definition": "Old definition.",
    }})
    run_cognitive_text(state, "Explain photosynthesis", first, persist_bindings=True)
    store = PersistentCognitiveStore(state / "cognitive-state.json")
    old = next(row for row in store.records()
               if row.payload.get("learning_mode") == "explicit_human_teaching")
    store.add(CognitiveRecord(
        "dependent-procedure-v1", "procedure",
        {"procedure_id": "explain-photosynthesis", "revision": 1},
        Provenance("derived", "gaifia_reasoning", revision="1"),
        dependencies=(old.record_id,),
    ))

    forgotten = json.loads(forget_cognitive_record(state, old.record_id))
    assert forgotten["status"] == "retracted"
    new_definition = json.dumps({"knowledge_resource": {
        "topic": "photosynthesis", "definition": "Corrected light-driven definition.",
    }})
    relearned = json.loads(run_cognitive_text(
        state, "Explain photosynthesis", new_definition, persist_bindings=True,
    ))
    assert relearned["status"] == "executed"
    assert relearned["knowledge_persisted"] is True

    store = PersistentCognitiveStore(state / "cognitive-state.json")
    new = next(row for row in store.records()
               if row.payload.get("learning_mode") == "explicit_human_teaching"
               and row.status is RecordStatus.ACTIVE)
    assert new.payload["supersedes_record_id"] == old.record_id
    memory = SharedCognitiveMemory(store)
    queue = memory.recomputation_queue()
    assert len(queue) == 1
    assert queue[0].record_id == "dependent-procedure-v1"
    assert queue[0].replacement_dependencies == (new.record_id,)
    memory.recompute("dependent-procedure-v1", CognitiveRecord(
        "dependent-procedure-v2", "procedure",
        {"procedure_id": "explain-photosynthesis", "revision": 2},
        Provenance("recomputed", "gaifia_reasoning", revision="2"),
        dependencies=(new.record_id,),
    ))
    assert store.get("dependent-procedure-v1").status is RecordStatus.RETRACTED
    reopened = PersistentCognitiveStore(state / "cognitive-state.json")
    assert reopened.get("dependent-procedure-v2").status is RecordStatus.ACTIVE



def test_phone_runtime_explains_only_explicit_bounded_causal_paths(tmp_path):
    state = tmp_path / "state"
    first = json.loads(run_cognitive_text(
        state, "Why does rain cause wet ground?",
    ))
    assert first["status"] == "needs_information"
    assert any("causal_model" in question for question in first["inquiry_questions"])
    model = json.dumps({"causal_model": {"edges": [
        {"cause": "rain", "effect": "runoff",
         "mechanism": "Rainfall produces surface runoff.", "evidence_id": "ev-1"},
        {"cause": "runoff", "effect": "wet ground",
         "mechanism": "Runoff saturates the ground.", "evidence_id": "ev-2"},
    ]}})
    result = json.loads(run_cognitive_text(
        state, "Why does rain cause wet ground?", model,
        task_id=first["continuation_id"],
    ))
    assert result["status"] == "executed"
    assert result["answer"]["path"] == ["rain", "runoff", "wet ground"]
    assert result["answer"]["evidence_ids"] == ["ev-1", "ev-2"]
    assert "Runoff saturates the ground" in result["answer_text"]
    assert result["external_llm_used"] is False



def test_phone_runtime_replays_prior_answer_without_losing_realized_text(tmp_path):
    state = tmp_path / "state"
    supplied = json.dumps({"knowledge_resource": {
        "topic": "gravity", "definition": "Mass attracts mass.",
    }})
    first = json.loads(run_cognitive_text(state, "Explain gravity", supplied))
    replay = json.loads(run_cognitive_text(state, "Explain gravity", supplied))
    assert first["status"] == "executed"
    assert replay["status"] == "replayed"
    assert replay["answer"] == first["answer"]
    assert replay["answer_text"] == first["answer_text"]

def test_phone_cognitive_task_input_limits(tmp_path):
    from phone_training import run_cognitive_text
    with pytest.raises(ValueError, match="1..512"):
        run_cognitive_text(str(tmp_path / "empty"), "", "{}")
    with pytest.raises(ValueError, match="64 KiB"):
        run_cognitive_text(str(tmp_path / "oversized"), "explain photosynthesis",
                           " " * (64 * 1024 + 1))
    oversized = json.dumps({
        "knowledge_resource": {
            "topic": "photosynthesis", "definition": "x" * 8193,
        }
    })
    with pytest.raises(ValueError, match="8192"):
        run_cognitive_text(str(tmp_path / "long-definition"),
                           "explain photosynthesis", oversized)


def test_phone_runtime_computes_bounded_counterfactual_from_structural_equations(tmp_path):
    state = tmp_path / "state"
    first = json.loads(run_cognitive_text(state, "What if rain were absent?"))
    assert first["status"] == "needs_information"
    assert any("causal_model" in question for question in first["inquiry_questions"])
    model = json.dumps({"causal_model": {
        "variables": [
            {"name": "rain", "value": True},
            {"name": "runoff", "value": True},
            {"name": "wet ground", "value": True},
        ],
        "equations": [
            {"effect": "runoff", "parents": ["rain"],
             "operator": "all", "evidence_id": "eq-runoff"},
            {"effect": "wet ground", "parents": ["runoff"],
             "operator": "all", "evidence_id": "eq-wet-ground"},
        ],
    }})
    result = json.loads(run_cognitive_text(
        state, "What if rain were absent?", model,
        task_id=first["continuation_id"],
    ))
    assert result["status"] == "executed"
    assert result["answer"]["baseline"] == {
        "rain": True, "runoff": True, "wet ground": True,
    }
    assert result["answer"]["counterfactual"] == {
        "rain": False, "runoff": False, "wet ground": False,
    }
    assert result["answer"]["changed_variables"] == [
        "rain", "runoff", "wet ground",
    ]
    assert result["answer"]["evidence_ids"] == ["eq-runoff", "eq-wet-ground"]
    assert "runoff=false" in result["answer_text"]
    assert result["external_llm_used"] is False



def test_phone_runtime_rejects_cyclic_counterfactual_structural_model(tmp_path):
    model = json.dumps({"causal_model": {
        "variables": [{"name": "a", "value": True}, {"name": "b", "value": True}],
        "equations": [
            {"effect": "a", "parents": ["b"], "operator": "all", "evidence_id": "e1"},
            {"effect": "b", "parents": ["a"], "operator": "all", "evidence_id": "e2"},
        ],
    }})
    with pytest.raises(ValueError, match="contain a cycle"):
        run_cognitive_text(tmp_path / "state", "What if a is absent?", model)


def test_phone_runtime_rejects_counterfactual_model_with_false_baseline(tmp_path):
    model = json.dumps({"causal_model": {
        "variables": [{"name": "rain", "value": False},
                      {"name": "runoff", "value": True}],
        "equations": [
            {"effect": "runoff", "parents": ["rain"],
             "operator": "all", "evidence_id": "eq-runoff"},
        ],
    }})
    result = json.loads(run_cognitive_text(
        tmp_path / "state", "What if rain is absent?", model,
    ))
    assert result["status"] == "failed"
    assert "baseline contradicts" in result["reason"]



def test_phone_runtime_validates_cross_domain_analogy_without_auto_promotion(tmp_path):
    state = tmp_path / "state"
    first = json.loads(run_cognitive_text(state, "Explain analogy transfer"))
    assert first["status"] == "needs_information"
    assert any("transfer_request" in question for question in first["inquiry_questions"])
    request = json.dumps({"transfer_request": {
        "source_domain_id": "biology", "target_domain_id": "economics",
        "target_context": "economy", "source_id": "reviewed-dataset",
        "revision": "rev-7", "license": "CC-BY-4.0",
        "source_rule": {
            "rule_id": "bio-rule",
            "head": {"predicate": "eats", "arguments": [
                {"name": "x", "type_name": "animal"},
                {"name": "y", "type_name": "food"},
            ]},
            "body": [
                {"predicate": "hungry", "arguments": [
                    {"name": "x", "type_name": "animal"},
                ]},
                {"predicate": "available", "arguments": [
                    {"name": "y", "type_name": "food"},
                ]},
            ],
        },
        "target_rule": {
            "rule_id": "econ-rule",
            "head": {"predicate": "consumes", "arguments": [
                {"name": "x", "type_name": "person"},
                {"name": "y", "type_name": "product"},
            ]},
            "body": [
                {"predicate": "needs", "arguments": [
                    {"name": "x", "type_name": "person"},
                ]},
                {"predicate": "available", "arguments": [
                    {"name": "y", "type_name": "product"},
                ]},
            ],
        },
        "examples": [
            {"case_id": "positive", "expected": True, "facts": [
                {"predicate": "needs", "arguments": [
                    {"name": "alice", "type_name": "person"},
                ]},
                {"predicate": "available", "arguments": [
                    {"name": "apple", "type_name": "product"},
                ]},
            ]},
            {"case_id": "negative", "expected": False, "facts": [
                {"predicate": "needs", "arguments": [
                    {"name": "bob", "type_name": "person"},
                ]},
            ]},
        ],
    }})
    result = json.loads(run_cognitive_text(
        state, "Explain analogy transfer", request,
        task_id=first["continuation_id"],
    ))
    assert result["status"] == "executed", result
    report = result["answer"]["transfer_report"]
    assert result["answer"]["validated"] is True
    assert report["cases_examined"] == 2
    assert report["correct_cases"] == 2
    assert report["transfer_score"] == 1.0
    assert report["promotion"] == "not_performed"
    assert "2/2 target cases" in result["answer_text"]





def test_phone_repeated_corrections_from_one_user_are_not_independent_sources(tmp_path):
    state = tmp_path / "state"
    for _ in range(3):
        run_cognitive_text(state, "Water is cold.")
        run_cognitive_text(state, "No, water is not cold.")
    store = PersistentCognitiveStore(state / "cognitive-state.json")
    corrections = [row for row in store.records() if row.kind == "language_correction"]
    assert len(corrections) == 3
    assert {row.provenance.source_id for row in corrections} == {"phone-user"}
    learner = UserCorrectionMemory(store)
    assert learner.suggest("Water is cold.", "controlled-language-dialogue") is None

def test_phone_runtime_learns_and_persists_human_labelled_multilingual_constructions(tmp_path):
    from gaifia.language_frontend import load_language_lexicon, parse_controlled_utterance, ParseStatus
    state = tmp_path / "state"
    relation = json.loads(teach_language_construction(
        state, "ig", "human-reviewer",
        utterance="Ụlọ nwere ụzọ", subject="Ụlọ",
        canonical_relation="has", object_phrase="ụzọ",
    ))
    action = json.loads(teach_language_construction(
        state, "ig", "human-reviewer", action_form="kọwaa",
        action_family="explain",
    ))
    assert relation["status"] == "learned"
    assert action["status"] == "learned"
    store = PersistentCognitiveStore(state / "cognitive-state.json")
    lexicon = load_language_lexicon(store.records())
    parsed_relation = parse_controlled_utterance("Ụlọ nwere ụzọ", lexicon=lexicon)
    parsed_action = parse_controlled_utterance("kọwaa ụda", lexicon=lexicon)
    assert parsed_relation.status is ParseStatus.PARSED
    assert parsed_relation.meaning.relation == "has"
    assert parsed_action.status is ParseStatus.PARSED
    assert parsed_action.meaning.task_family.value == "explain"
    repeated = json.loads(teach_language_construction(
        state, "ig", "human-reviewer", action_form="kọwaa",
        action_family="explain",
    ))
    assert repeated["status"] == "already_learned"

