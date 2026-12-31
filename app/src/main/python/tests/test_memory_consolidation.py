import pytest

from gaifia.core import CognitiveRecord, GaifiaError, Provenance
from gaifia.memory_consolidation import (
    ConsolidationStatus, MemoryConsolidator,
)
from gaifia.persistent_store import PersistentCognitiveStore


def episode(task, *, status="executed", output_kind="integer"):
    graph = {"nodes": [
        {"node_id": f"node-{task}", "operation_id": "math.add", "inputs": {
            "left": {"kind": "integer", "data_digest": "private-a"},
            "right": {"kind": "integer", "data_digest": "private-b"}}}
    ]}
    execution = {"trace": [{"status": "complete", "node_id": f"node-{task}", "operation_id": "math.add", "operation_version": "1"}],
                 "outputs": {f"node-{task}": {"kind": output_kind, "data_digest": task}}}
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


def test_real_episode_shape_ignores_local_node_ids_and_output_data(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    for task in ("task-a", "task-b", "task-c"):
        store.add(episode(task))
    result = MemoryConsolidator(store).consolidate()
    assert len(result) == 1
    assert result[0].status is ConsolidationStatus.PROPOSED


def test_trace_must_match_actual_graph_nodes(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    row = episode("a")
    payload = dict(row.payload)
    payload["execution"] = dict(payload["execution"])
    payload["execution"]["trace"] = [{
        "status": "complete", "node_id": "some-other-node",
        "operation_id": "math.add", "operation_version": "1",
    }]
    store.add(CognitiveRecord(
        record_id="episode:malformed", kind="cognitive_episode",
        payload=payload, provenance=Provenance("malformed", "test")))
    assert MemoryConsolidator(store).consolidate() == ()


def test_task_families_are_not_mixed(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    for task in ("a", "b", "c"):
        row = episode(task)
        payload = dict(row.payload)
        payload["task_family"] = "arithmetic" if task != "c" else "logic"
        store.add(CognitiveRecord(
            record_id=row.record_id, kind=row.kind, payload=payload,
            provenance=row.provenance))
    results = MemoryConsolidator(store).consolidate()
    assert len(results) == 2
    assert all(x.status is ConsolidationStatus.INSUFFICIENT_EVIDENCE for x in results)



def test_operation_versions_are_not_collapsed_into_one_pattern(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    for task in ("a", "b", "c"):
        row = episode(task)
        payload = dict(row.payload)
        payload["execution"] = dict(payload["execution"])
        payload["execution"]["trace"] = [dict(payload["execution"]["trace"][0])]
        payload["execution"]["trace"][0]["operation_version"] = "2" if task == "c" else "1"
        store.add(CognitiveRecord(
            record_id=row.record_id, kind=row.kind, payload=payload,
            provenance=row.provenance))
    results = MemoryConsolidator(store).consolidate()
    assert len(results) == 2
    assert all(x.status is ConsolidationStatus.INSUFFICIENT_EVIDENCE for x in results)
