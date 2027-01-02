import json

from phone_training import inspect_memory_views
from gaifia.core import CognitiveRecord, Provenance
from gaifia.persistent_store import PersistentCognitiveStore


def test_phone_memory_views_expose_seven_indexes_over_one_store(tmp_path):
    state = tmp_path / "state"
    store = PersistentCognitiveStore(state / "cognitive-state.json")
    store.add(CognitiveRecord(
        "semantic:1", "semantic_fact",
        {"claim_key": "earth-orbits-sun", "polarity": True},
        Provenance("lesson-1", "human_teaching", revision="1"),
    ))
    store.add(CognitiveRecord(
        "foundation-source:procedure-1", "foundation_source_manifest",
        {"dataset_id": "dataset-1"},
        Provenance("dataset-1", "reviewed_dataset_annotation", revision="v1"),
    ))
    before = store.snapshot()
    report = json.loads(inspect_memory_views(state))
    assert report["single_authoritative_store"] is True
    assert report["integrity"] == "valid"
    assert report["view_counts"]["semantic"] == 1
    assert report["view_counts"]["evidence_history"] == 1
    assert report["views"]["evidence_history"][0]["record_id"] == "foundation-source:procedure-1"
    assert report["views"]["semantic"][0]["record_id"] == "semantic:1"
    assert set(report["views"]) == {
        "working", "episodic", "semantic", "procedural",
        "meta_procedural", "lexical", "evidence_history",
    }
    assert before == PersistentCognitiveStore(state / "cognitive-state.json").snapshot()

def test_phone_selective_forgetting_retracts_one_record_and_invalidates_dependents(tmp_path):
    from phone_training import forget_cognitive_record
    from gaifia.core import RecordStatus
    state = tmp_path / "forget-state"
    store = PersistentCognitiveStore(state / "cognitive-state.json")
    store.add(CognitiveRecord(
        "source", "semantic_fact", {"claim_key": "x", "polarity": True},
        Provenance("lesson", "human_teaching", revision="1"),
    ))
    store.add(CognitiveRecord(
        "derived", "semantic_fact", {"derived_from": "source"},
        Provenance("inference", "gaifia_reasoning", revision="1"),
        dependencies=("source",),
    ))
    result = json.loads(forget_cognitive_record(state, "source"))
    assert result["status"] == "retracted"
    assert result["invalidated_dependents"] == ["derived"]
    assert result["audit_record_preserved"] is True
    reopened = PersistentCognitiveStore(state / "cognitive-state.json")
    assert reopened.get("source").status is RecordStatus.RETRACTED
    assert reopened.get("derived").status is RecordStatus.DISPUTED


