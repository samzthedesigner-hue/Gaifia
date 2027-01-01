import json

from phone_training import inspect_memory_views
from gaifia.core import CognitiveRecord, Provenance
from gaifia.persistent_store import PersistentCognitiveStore


def test_phone_memory_views_expose_six_indexes_over_one_store(tmp_path):
    state = tmp_path / "state"
    store = PersistentCognitiveStore(state / "cognitive-state.json")
    store.add(CognitiveRecord(
        "semantic:1", "semantic_fact",
        {"claim_key": "earth-orbits-sun", "polarity": True},
        Provenance("lesson-1", "human_teaching", revision="1"),
    ))
    before = store.snapshot()
    report = json.loads(inspect_memory_views(state))
    assert report["single_authoritative_store"] is True
    assert report["integrity"] == "valid"
    assert report["view_counts"]["semantic"] == 1
    assert report["views"]["semantic"][0]["record_id"] == "semantic:1"
    assert set(report["views"]) == {
        "working", "episodic", "semantic", "procedural",
        "meta_procedural", "lexical",
    }
    assert before == PersistentCognitiveStore(state / "cognitive-state.json").snapshot()
