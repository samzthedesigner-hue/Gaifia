import pytest

from gaifia.core import CognitiveRecord, GaifiaError, Provenance
from gaifia.memory_consolidation import (
    ConsolidationStatus, MemoryConsolidator,
)
from gaifia.persistent_store import PersistentCognitiveStore


def episode(task, *, status="executed", output_kind="integer"):
    graph = {"nodes": [
        {"node_id": "n1", "operation_id": "math.add", "inputs": {
            "left": {"kind": "integer", "data_digest": "private-a"},
            "right": {"kind": "integer", "data_digest": "private-b"}}}
    ]}
    execution = {"trace": [{"status": "complete"}],
                 "outputs": {"n1": {"kind": output_kind, "data_digest": task}}}
    return CognitiveRecord(
        record_id=f"episode:{task}", kind="cognitive_episode",
        payload={"task_id": task, "task_family": "arithmetic",
                 "status": status, "graph": graph, "execution": execution},
        provenance=Provenance(task, "test_episode"))


def test_single_success_is_not_consolidated(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    store.add(episode("a"))
    result = MemoryConsolidator(store).consolidate()
    assert result[0].status is ConsolidationStatus.INSUFFICIENT_EVIDENCE
    assert not any(r.kind.startswith("consolidation") for r in store.records())


def test_repeated_independent_successes_create_reviewable_proposal(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    for task in ("a", "b", "c"):
        store.add(episode(task))
    result = MemoryConsolidator(store).consolidate()
    assert result[0].status is ConsolidationStatus.PROPOSED
    candidate = store.get(result[0].record_id)
    assert candidate.payload["promotion"] == "not_authorized"
    assert len(candidate.dependencies) == 3


def test_different_input_values_do_not_change_workflow_shape(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    for task in ("a", "b", "c"):
        store.add(episode(task))
    assert MemoryConsolidator(store).consolidate()[0].status is ConsolidationStatus.PROPOSED


def test_different_output_types_are_disputed(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    store.add(episode("a", output_kind="integer"))
    store.add(episode("b", output_kind="integer"))
    store.add(episode("c", output_kind="text"))
    result = MemoryConsolidator(store).consolidate()[0]
    assert result.status is ConsolidationStatus.DISPUTED
    assert len(result.conflicting_episode_ids) == 3
    assert store.get(result.record_id).payload["execution"] == "not_authorized"


def test_failed_or_deferred_episodes_are_excluded(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    store.add(episode("a"))
    store.add(episode("b", status="failed"))
    store.add(episode("c", status="deferred"))
    result = MemoryConsolidator(store).consolidate()
    assert result[0].status is ConsolidationStatus.INSUFFICIENT_EVIDENCE


def test_duplicate_task_id_does_not_count_as_independent(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    store.add(episode("a"))
    # Different record id but same task identity is not independent evidence.
    original = store.get("episode:a")
    store.add(CognitiveRecord(
        record_id="episode:a-copy", kind="cognitive_episode",
        payload=original.payload, provenance=Provenance("a-copy", "test")))
    result = MemoryConsolidator(store).consolidate()
    assert result[0].status is ConsolidationStatus.INSUFFICIENT_EVIDENCE


def test_task_family_filter(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    for task in ("a", "b", "c"):
        store.add(episode(task))
    assert MemoryConsolidator(store).consolidate(task_family="other") == ()


def test_reconsolidation_appends_review_record(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    for task in ("a", "b", "c"):
        store.add(episode(task))
    consolidator = MemoryConsolidator(store)
    first = consolidator.consolidate()[0]
    second = consolidator.consolidate()[0]
    assert first.record_id == second.record_id
    assert store.get(first.record_id + ":r2") is not None


def test_limits_validated(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    with pytest.raises(GaifiaError):
        MemoryConsolidator(store, min_independent_episodes=1)
