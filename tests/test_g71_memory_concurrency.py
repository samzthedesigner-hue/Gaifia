"""G71: persistent memory transactions remain atomic under thread contention."""
from concurrent.futures import ThreadPoolExecutor
import tempfile
from pathlib import Path

from gaifia.core import CognitiveRecord, Provenance, RecordStatus
from gaifia.persistent_store import PersistentCognitiveStore


def record(index):
    return CognitiveRecord(
        record_id=f"thread-record-{index}",
        kind="semantic_fact",
        payload={"claim_key": f"claim-{index}", "polarity": True},
        provenance=Provenance("concurrency-test", "unit-test", revision="1"),
    )


def test_concurrent_adds_are_serialized_without_lost_updates():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "memory.json"
        store = PersistentCognitiveStore(path)
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(store.add, (record(i) for i in range(80))))
        rows = store.records()
        assert len(rows) == 80
        assert {row.record_id for row in rows} == {f"thread-record-{i}" for i in range(80)}
        reopened = PersistentCognitiveStore(path)
        assert len(reopened.records()) == 80


def test_concurrent_status_batches_do_not_overwrite_each_other():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "memory.json"
        store = PersistentCognitiveStore(path)
        for i in range(40):
            store.add(record(i))
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(
                lambda i: store.replace_status(f"thread-record-{i}", RecordStatus.DISPUTED),
                range(40),
            ))
        assert all(row.status is RecordStatus.DISPUTED for row in store.records())
        assert len(PersistentCognitiveStore(path).records()) == 40
