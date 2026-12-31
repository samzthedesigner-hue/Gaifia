"""G15: persistence, integrity, restart and rollback tests."""
import json
import tempfile
import unittest
from pathlib import Path

from gaifia.core import CognitiveRecord, GaifiaError, Provenance, RecordStatus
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


    def test_add_appends_journal_without_rewriting_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"memory.json"
            store=PersistentCognitiveStore(path)
            store.add(record("base",{"value":1}))
            snapshot=path.read_bytes()
            store.add(record("child",{"value":2},("base",)))
            self.assertEqual(path.read_bytes(),snapshot)
            self.assertTrue(Path(str(path)+".journal").is_file())
            reopened=PersistentCognitiveStore(path)
            self.assertEqual(len(reopened.records()),2)

    def test_recovery_discards_only_an_incomplete_final_journal_line(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"memory.json"
            store=PersistentCognitiveStore(path)
            store.add(record("base",{"value":1}))
            store.add(record("child",{"value":2},("base",)))
            journal=Path(str(path)+".journal")
            with journal.open("ab") as stream:
                stream.write(b'{"partial":')
            reopened=PersistentCognitiveStore(path)
            self.assertEqual(len(reopened.records()),2)
            self.assertTrue(journal.read_bytes().endswith(b"\\n"))

if __name__ == "__main__":
    unittest.main()

