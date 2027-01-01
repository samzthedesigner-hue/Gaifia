import json
from phone_training import inspect_memory_inventory
from gaifia.core import CognitiveRecord, Provenance
from gaifia.persistent_store import PersistentCognitiveStore


def test_memory_inventory_reports_one_shared_store_without_mutating_it(tmp_path):
    state = tmp_path / "state"
    store = PersistentCognitiveStore(state / "cognitive-state.json")
    store.add(CognitiveRecord(
        "observation:1", "observation", {"text": "sample"},
        Provenance("source-1", "test", revision="1"),
    ))
    before = store.snapshot()
    result = json.loads(inspect_memory_inventory(state))
    after = PersistentCognitiveStore(state / "cognitive-state.json").snapshot()
    assert result["storage_model"] == "one_shared_provenance_aware_cognitive_store"
    assert result["total_records"] == 1
    assert result["record_kinds"] == {"observation": 1}
    assert result["provenance_source_kinds"] == {"test": 1}
    assert result["read_only"] is True
    assert result["qualification"].startswith("Inventory only")
    assert before == after
