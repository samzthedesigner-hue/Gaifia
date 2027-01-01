import pytest

from gaifia.core import CognitiveRecord, Provenance, RecordStatus, GaifiaError
from gaifia.native_memory import NativeCognitiveMemory
from gaifia.persistent_store import PersistentCognitiveStore


def test_native_memory_learns_and_recalls_after_process_restart(tmp_path):
    path = tmp_path / "gaifia-memory.json"
    memory = NativeCognitiveMemory(PersistentCognitiveStore(path))
    saved = memory.learn(
        "Gaifia stores its own learned knowledge locally.",
        source_id="user-session-1", source_kind="user_provided",
        record_id="memory:local-core", tags=("architecture", "memory"),
    )
    assert saved.kind == "native_memory"

    restarted = NativeCognitiveMemory(PersistentCognitiveStore(path))
    recalled = restarted.recall("where is learned knowledge stored?")
    assert [row.record_id for row in recalled] == ["memory:local-core"]
    status = restarted.status()
    assert status["external_database_required"] is False
    assert status["rag_required"] is False


def test_unlearn_retracts_memory_and_blocks_it_from_recall(tmp_path):
    memory = NativeCognitiveMemory(PersistentCognitiveStore(tmp_path / "memory.json"))
    memory.learn("The old answer is incorrect.", source_id="s1",
                 source_kind="user_correction", record_id="memory:old")
    result = memory.unlearn("memory:old")
    assert result.retracted_record_id == "memory:old"
    assert memory.recall("old answer") == ()
    assert memory.store.get("memory:old").status is RecordStatus.RETRACTED


def test_relearn_supersedes_old_memory_and_recalls_corrected_knowledge(tmp_path):
    memory = NativeCognitiveMemory(PersistentCognitiveStore(tmp_path / "memory.json"))
    memory.learn("The capital is Oldtown.", source_id="s1",
                 source_kind="user_provided", record_id="memory:capital")
    revised = memory.relearn(
        "memory:capital", "The capital is Newtown.",
        source_id="s2", source_kind="verified_correction",
    )
    assert revised.replacement_version == 2
    assert memory.store.get("memory:capital").status is RecordStatus.RETRACTED
    assert memory.recall("capital Newtown")[0].payload["text"] == "The capital is Newtown."
    assert memory.recall("capital Oldtown") == ()


def test_unlearning_invalidates_dependent_memory(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    memory = NativeCognitiveMemory(store)
    memory.learn("Source fact A.", source_id="s1", source_kind="test",
                 record_id="memory:a")
    derived = CognitiveRecord(
        "memory:derived", "native_memory",
        {"text": "Derived from fact A.", "tokens": ["derived", "fact"],
         "tags": [], "memory_version": 1},
        Provenance("derived", "test"), dependencies=("memory:a",),
    )
    store.add(derived)
    memory.unlearn("memory:a")
    assert store.get("memory:derived").status is RecordStatus.DISPUTED
    assert all(row.record_id != "memory:derived" for row in memory.recall("derived fact"))


def test_recall_is_bounded_and_validates_limit(tmp_path):
    memory = NativeCognitiveMemory(PersistentCognitiveStore(tmp_path / "memory.json"), max_scan=1)
    memory.learn("first memory", source_id="s1", source_kind="test", record_id="memory:1")
    memory.learn("second memory", source_id="s2", source_kind="test", record_id="memory:2")
    with pytest.raises(GaifiaError, match="scan budget"):
        memory.recall("memory")
    with pytest.raises(GaifiaError, match="limit"):
        memory.recall("memory", limit=0)
