"""G15: persistence, integrity, restart and rollback tests."""
import json
import tempfile
import unittest
import pytest
from pathlib import Path

from gaifia.core import CognitiveRecord, GaifiaError, Provenance, RecordStatus, stable_digest
from gaifia.persistent_store import PersistentCognitiveStore


def record(record_id, payload, dependencies=()):
    return CognitiveRecord(
        record_id=record_id,
        kind="concept",
        payload=payload,
        provenance=Provenance("lesson-1", "human_teaching", revision="r1"),
        dependencies=tuple(dependencies),
    )


class G15PersistentStoreTests(unittest.TestCase):
    def test_records_survive_reopening_with_provenance_and_dependencies(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "memory.json"
            first = PersistentCognitiveStore(path)
            first.add(record("base", {"meaning": "foundation"}))
            first.add(record("derived", {"meaning": "derived"}, ("base",)))
            first.replace_status("base", RecordStatus.DISPUTED)

            reopened = PersistentCognitiveStore(path)
            self.assertEqual(reopened.get("derived").dependencies, ("base",))
            self.assertEqual(reopened.get("base").status, RecordStatus.DISPUTED)
            self.assertEqual(reopened.get("base").provenance.source_id, "lesson-1")
            self.assertEqual(reopened.get("base").version, 2)

    def test_snapshot_restore_rolls_back_a_later_change(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "memory.json"
            store = PersistentCognitiveStore(path)
            store.add(record("fact", {"value": 7}))
            before = store.snapshot()
            store.replace_status("fact", RecordStatus.RETRACTED)
            self.assertEqual(store.get("fact").status, RecordStatus.RETRACTED)
            store.restore(before)
            self.assertEqual(store.get("fact").status, RecordStatus.ACTIVE)
            self.assertEqual(PersistentCognitiveStore(path).get("fact").status,
                             RecordStatus.ACTIVE)

    def test_corrupted_snapshot_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "memory.json"
            store = PersistentCognitiveStore(path)
            store.add(record("fact", {"value": 7}))
            envelope = json.loads(store.snapshot())
            envelope["records"][0]["payload"]["value"] = 99
            path.write_text(json.dumps(envelope), encoding="utf-8")
            with self.assertRaisesRegex(GaifiaError, "integrity"):
                PersistentCognitiveStore(path)

    def test_failed_dependency_add_does_not_change_memory_or_disk(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "memory.json"
            store = PersistentCognitiveStore(path)
            store.add(record("base", {"value": 1}))
            before = path.read_text(encoding="utf-8")
            with self.assertRaises(GaifiaError):
                store.add(record("orphan", {"value": 2}, ("missing",)))
            self.assertEqual(path.read_text(encoding="utf-8"), before)
            self.assertIsNone(store.get("orphan"))

    def test_restore_rejects_invalid_snapshot_without_mutating_current_state(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "memory.json"
            store = PersistentCognitiveStore(path)
            store.add(record("safe", {"value": 3}))
            before = path.read_text(encoding="utf-8")
            with self.assertRaises(GaifiaError):
                store.restore('{"schema_version": 999, "records": [], "digest": "bad"}')
            self.assertEqual(path.read_text(encoding="utf-8"), before)
            self.assertIsNotNone(store.get("safe"))

    def test_dependency_order_in_snapshot_does_not_break_reload(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "memory.json"
            store = PersistentCognitiveStore(path)
            store.add(record("z_parent", {"value": 1}))
            store.add(record("a_child", {"value": 2}, ("z_parent",)))
            reopened = PersistentCognitiveStore(path)
            self.assertEqual(len(reopened.records()), 2)
            self.assertEqual(reopened.get("a_child").dependencies, ("z_parent",))


if __name__ == "__main__":
    unittest.main()


def _add_records_in_child(path, prefix, count):
    from gaifia.core import CognitiveRecord, Provenance
    from gaifia.persistent_store import PersistentCognitiveStore
    store = PersistentCognitiveStore(path)
    for index in range(count):
        store.add(CognitiveRecord(
            f"{prefix}:{index}", "semantic_fact",
            {"claim_key": f"{prefix}:{index}", "polarity": True},
            Provenance(prefix, "multiprocess_test"),
        ))


def test_separate_store_instances_refresh_and_do_not_overwrite_each_other(tmp_path):
    path = tmp_path / "shared-memory.json"
    first = PersistentCognitiveStore(path)
    second = PersistentCognitiveStore(path)
    first.add(CognitiveRecord("one", "semantic_fact", {"value": 1}, Provenance("a", "test")))
    second.add(CognitiveRecord("two", "semantic_fact", {"value": 2}, Provenance("b", "test")))
    assert {row.record_id for row in first.records()} == {"one", "two"}


def test_multiprocess_writers_preserve_all_native_memory_records(tmp_path):
    import multiprocessing
    path = str(tmp_path / "multiprocess-memory.json")
    processes = [
        multiprocessing.Process(target=_add_records_in_child, args=(path, "worker-a", 5)),
        multiprocessing.Process(target=_add_records_in_child, args=(path, "worker-b", 5)),
    ]
    for process in processes:
        process.start()
    for process in processes:
        process.join(20)
        assert process.exitcode == 0
    reopened = PersistentCognitiveStore(path)
    assert len(reopened.records()) == 10


def test_compare_and_swap_rejects_stale_memory_revision(tmp_path):
    from gaifia.core import RecordStatus
    from gaifia.core import CognitiveRecord, Provenance, GaifiaError
    path = tmp_path / "cas-memory.json"
    first = PersistentCognitiveStore(path)
    stale = PersistentCognitiveStore(path)
    first.add(CognitiveRecord("claim", "semantic_fact", {"value": 1}, Provenance("a", "test")))
    stale.get("claim")
    first.replace_status("claim", RecordStatus.RETRACTED)
    replacement = CognitiveRecord("claim-v2", "semantic_fact", {"value": 2}, Provenance("b", "test"))
    with pytest.raises(GaifiaError, match="stale cognitive-memory revision"):
        stale.add_and_replace_status(
            replacement, {"claim": RecordStatus.SUPERSEDED},
            expected_versions={"claim": 1},
        )
    assert {row.record_id for row in PersistentCognitiveStore(path).records()} == {"claim"}



def test_snapshot_compare_and_swap_promotes_candidate_only_from_expected_parent(tmp_path):
    live_path = tmp_path / "live.json"
    candidate_path = tmp_path / "candidate.json"
    live = PersistentCognitiveStore(live_path)
    live.add(record("parent", {"value": "original"}))
    expected_parent = stable_digest(live.snapshot())

    candidate = PersistentCognitiveStore(candidate_path)
    candidate.restore_snapshot(live.snapshot(), allow_replace=True)
    candidate.add(record("learned", {"value": "candidate"}, ("parent",)))
    candidate_snapshot = candidate.snapshot()
    candidate_digest = stable_digest(candidate_snapshot)

    promoted_count = live.compare_and_swap_snapshot(
        candidate_snapshot, expected_current_digest=expected_parent,
    )
    assert promoted_count == 2
    assert stable_digest(live.snapshot()) == candidate_digest
    assert live.get("learned") is not None


def test_snapshot_compare_and_swap_rejects_concurrent_parent_change_without_overwrite(tmp_path):
    path = tmp_path / "live.json"
    live = PersistentCognitiveStore(path)
    live.add(record("parent", {"value": "original"}))
    stale_parent = stable_digest(live.snapshot())
    candidate_snapshot = live.snapshot()

    live.add(record("concurrent", {"value": "newer"}))
    before = live.snapshot()
    with pytest.raises(GaifiaError, match="parent state changed"):
        live.compare_and_swap_snapshot(
            candidate_snapshot, expected_current_digest=stale_parent,
        )
    assert live.snapshot() == before
    assert live.get("concurrent") is not None


def test_atomic_replace_failure_preserves_previous_memory_snapshot(tmp_path, monkeypatch):
    path = tmp_path / "faulted-memory.json"
    store = PersistentCognitiveStore(path)
    store.add(record("stable", {"value": 1}))
    before = path.read_bytes()

    def fail_replace(source, destination):
        raise OSError("simulated atomic replace failure")

    monkeypatch.setattr("gaifia.persistent_store.os.replace", fail_replace)
    with pytest.raises(OSError, match="simulated atomic replace failure"):
        store.add(record("uncommitted", {"value": 2}))

    assert path.read_bytes() == before
    assert store.get("stable") is not None
    assert store.get("uncommitted") is None
    assert not list(tmp_path.glob(".faulted-memory.json.*.tmp"))


def test_file_fsync_failure_preserves_previous_memory_snapshot(tmp_path, monkeypatch):
    import os
    path = tmp_path / "fsync-memory.json"
    store = PersistentCognitiveStore(path)
    store.add(record("stable", {"value": 1}))
    before = path.read_bytes()
    original_fsync = os.fsync
    calls = {"count": 0}

    def fail_first_fsync(fd):
        calls["count"] += 1
        if calls["count"] == 1:
            raise OSError("simulated pre-commit fsync failure")
        return original_fsync(fd)

    monkeypatch.setattr("gaifia.persistent_store.os.fsync", fail_first_fsync)
    with pytest.raises(OSError, match="simulated pre-commit fsync failure"):
        store.add(record("uncommitted", {"value": 2}))

    assert path.read_bytes() == before
    assert store.get("stable") is not None
    assert store.get("uncommitted") is None
    assert not list(tmp_path.glob(".fsync-memory.json.*.tmp"))



def _crash_before_cognitive_store_replace(path):
    import os
    import gaifia.persistent_store as persistent_store_module

    store = PersistentCognitiveStore(path)

    def terminate_before_replace(_source, _destination):
        # The temporary snapshot has already been flushed and fsynced.
        os._exit(73)

    persistent_store_module.os.replace = terminate_before_replace
    store.add(record("interrupted", {"value": "must-not-commit"}))


def test_process_death_before_atomic_replace_keeps_old_snapshot_and_cleans_orphan(tmp_path):
    import multiprocessing

    path = tmp_path / "crash-safe-memory.json"
    store = PersistentCognitiveStore(path)
    store.add(record("durable", {"value": "committed"}))
    previous_bytes = path.read_bytes()

    process = multiprocessing.Process(
        target=_crash_before_cognitive_store_replace, args=(str(path),),
    )
    process.start()
    process.join(20)
    assert process.exitcode == 73
    assert path.read_bytes() == previous_bytes
    assert list(tmp_path.glob(".crash-safe-memory.json.*.tmp"))

    recovered = PersistentCognitiveStore(path)
    assert recovered.get("durable") is not None
    assert recovered.get("interrupted") is None
    assert not list(tmp_path.glob(".crash-safe-memory.json.*.tmp"))

    recovered.add(record("after-recovery", {"value": "new-commit"}))
    reopened = PersistentCognitiveStore(path)
    assert reopened.get("durable") is not None
    assert reopened.get("after-recovery") is not None
    assert reopened.get("interrupted") is None
