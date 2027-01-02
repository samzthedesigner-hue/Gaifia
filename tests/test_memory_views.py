import tempfile
import unittest
from pathlib import Path

from gaifia.core import CognitiveRecord, Provenance, RecordStatus, GaifiaError
from gaifia.memory_views import SharedCognitiveMemory
from gaifia.persistent_store import PersistentCognitiveStore


def rec(record_id, kind, payload=None, dependencies=()):
    return CognitiveRecord(
        record_id=record_id, kind=kind, payload=payload or {},
        provenance=Provenance("test-source", "unit-test", revision="1"),
        dependencies=tuple(dependencies),
    )


class SharedCognitiveMemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "memory.json"
        self.store = PersistentCognitiveStore(self.path)
        self.memory = SharedCognitiveMemory(self.store)

    def test_seven_views_are_indexes_over_one_store(self):
        rows = [
            rec("w", "working_memory"),
            rec("e", "cognitive_episode"),
            rec("s", "semantic_fact"),
            rec("p", "procedure"),
            rec("m", "meta_policy"),
            rec("l", "language_construction"),
            rec("evidence", "foundation_source_manifest"),
            rec("qualification", "qualification_evidence"),
        ]
        for row in rows:
            self.store.add(row)
        self.assertEqual(self.memory.view_names,
                         ("working", "episodic", "semantic", "procedural",
                          "meta_procedural", "lexical", "evidence_history"))
        self.assertEqual([len(self.memory.view(name)) for name in self.memory.view_names],
                         [1, 1, 1, 1, 1, 1, 2])
        self.assertEqual(len(self.store.records()), 8)
        self.assertEqual([row.record_id for row in self.memory.view("evidence_history")],
                         ["evidence", "qualification"])
        self.assertTrue(self.memory.consistency_report()["single_authoritative_store"])

    def test_consistency_report_detects_active_dependents_of_retracted_sources(self):
        self.store.add(rec("source", "semantic_fact"))
        self.store.add(rec("derived", "semantic_fact", dependencies=("source",)))
        self.store.replace_status_many({"source": RecordStatus.RETRACTED})
        report = self.memory.consistency_report()
        self.assertEqual(report["integrity"], "invalid")
        self.assertEqual(report["active_records_with_inactive_dependencies"],
                         ["derived->source:retracted"])

    def test_consistency_report_identifies_unclassified_records_without_guessing(self):
        self.store.add(rec("observation", "unclassified_observation"))
        report = self.memory.consistency_report()
        self.assertEqual(report["unclassified_record_ids"], ["observation"])
        self.assertEqual(report["multiply_indexed_record_ids"], [])
        self.assertEqual(report["integrity"], "valid")

    def test_unknown_kind_is_not_guessed_into_a_logical_view(self):
        self.store.add(rec("unknown", "unclassified_observation"))
        self.assertEqual(self.memory.memberships("unknown"), ())

    def test_retraction_atomically_disputes_transitive_dependents(self):
        self.store.add(rec("source", "semantic_fact"))
        self.store.add(rec("derived", "semantic_fact", dependencies=("source",)))
        self.store.add(rec("procedure", "procedure", dependencies=("derived",)))
        result = self.memory.retract("source")
        self.assertEqual(result.invalidated_record_ids, ("derived", "procedure"))
        self.assertEqual(self.store.get("source").status, RecordStatus.RETRACTED)
        self.assertEqual(self.store.get("derived").status, RecordStatus.DISPUTED)
        self.assertEqual(self.store.get("procedure").status, RecordStatus.DISPUTED)
        reopened = PersistentCognitiveStore(self.path)
        self.assertEqual(reopened.get("procedure").status, RecordStatus.DISPUTED)

    def test_retraction_rejects_a_concurrent_new_dependent(self):
        self.store.add(rec("source", "semantic_fact"))
        original = self.store.replace_status_many

        def concurrent_add(changes, **kwargs):
            self.store.add(rec("late-dependent", "semantic_fact",
                               dependencies=("source",)))
            return original(changes, **kwargs)

        self.store.replace_status_many = concurrent_add
        with self.assertRaisesRegex(GaifiaError, "stale cognitive-memory snapshot"):
            self.memory.retract("source")
        self.assertEqual(self.store.get("source").status, RecordStatus.ACTIVE)
        self.assertEqual(self.store.get("late-dependent").status, RecordStatus.ACTIVE)

    def test_revision_rejects_a_concurrent_new_dependent(self):
        self.store.add(rec("source-v1", "semantic_fact"))
        original = self.store.add_and_replace_status

        def concurrent_add(record, changes, **kwargs):
            self.store.add(rec("late-dependent", "semantic_fact",
                               dependencies=("source-v1",)))
            return original(record, changes, **kwargs)

        self.store.add_and_replace_status = concurrent_add
        with self.assertRaisesRegex(GaifiaError, "stale cognitive-memory snapshot"):
            self.memory.revise("source-v1", rec("source-v2", "semantic_fact"))
        self.assertEqual(self.store.get("source-v1").status, RecordStatus.ACTIVE)
        self.assertIsNone(self.store.get("source-v2"))
        self.assertEqual(self.store.get("late-dependent").status, RecordStatus.ACTIVE)

    def test_retraction_does_not_mutate_when_record_is_unknown(self):
        before = self.store.snapshot()
        with self.assertRaisesRegex(GaifiaError, "unknown"):
            self.memory.retract("missing")
        self.assertEqual(self.store.snapshot(), before)

    def test_opposite_claims_are_reported_and_can_be_disputed(self):
        self.store.add(rec("claim-a", "semantic_fact",
                           {"claim_key": "water-boils-at-100c", "polarity": True}))
        self.store.add(rec("claim-b", "semantic_fact",
                           {"claim_key": "water-boils-at-100c", "polarity": False}))
        conflicts = self.memory.contradictions()
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0].record_ids, ("claim-a", "claim-b"))
        changed = self.memory.mark_contradictions_disputed()
        self.assertEqual(changed, ("claim-a", "claim-b"))
        self.assertEqual(self.store.get("claim-a").status, RecordStatus.DISPUTED)
        self.assertEqual(self.store.get("claim-b").status, RecordStatus.DISPUTED)

    def test_claims_with_different_keys_are_not_confused(self):
        self.store.add(rec("a", "semantic_fact", {"claim_key": "x", "polarity": True}))
        self.store.add(rec("b", "semantic_fact", {"claim_key": "y", "polarity": False}))
        self.assertEqual(self.memory.contradictions(), ())

    def test_atomic_status_batch_rejects_missing_member_without_partial_change(self):
        self.store.add(rec("present", "semantic_fact"))
        before = self.store.snapshot()
        with self.assertRaisesRegex(GaifiaError, "unknown records"):
            self.store.replace_status_many({
                "present": RecordStatus.RETRACTED,
                "missing": RecordStatus.DISPUTED,
            })
        self.assertEqual(self.store.snapshot(), before)

    def test_memory_view_and_consistency_scans_are_bounded(self):
        self.store.add(rec("one", "semantic_fact"))
        self.store.add(rec("two", "foundation_source_manifest"))
        bounded = SharedCognitiveMemory(self.store, max_scan=1)
        with self.assertRaisesRegex(GaifiaError, "view scan exceeds"):
            bounded.view("semantic")
        with self.assertRaisesRegex(GaifiaError, "consistency scan exceeds"):
            bounded.consistency_report()

    def test_dependency_scan_is_bounded(self):
        self.store.add(rec("source", "semantic_fact"))
        self.store.add(rec("second", "semantic_fact"))
        bounded = SharedCognitiveMemory(self.store, max_scan=1)
        with self.assertRaisesRegex(GaifiaError, "record budget"):
            bounded.dependent_records("source")


    def test_revision_atomically_supersedes_source_and_disputes_dependents(self):
        self.store.add(rec("source-v1", "semantic_fact", {"claim_key": "sky", "polarity": True}))
        self.store.add(rec("derived-v1", "semantic_fact", dependencies=("source-v1",)))
        replacement = rec("source-v2", "semantic_fact",
                          {"claim_key": "sky", "polarity": False})
        result = self.memory.revise("source-v1", replacement)
        self.assertEqual(result.prior_record_id, "source-v1")
        self.assertEqual(result.replacement_record_id, "source-v2")
        self.assertEqual(result.invalidated_record_ids, ("derived-v1",))
        self.assertEqual(result.replacement_version, 2)
        self.assertEqual(self.store.get("source-v1").status, RecordStatus.RETRACTED)
        self.assertEqual(self.store.get("derived-v1").status, RecordStatus.DISPUTED)
        revised = self.store.get("source-v2")
        self.assertEqual(revised.status, RecordStatus.ACTIVE)
        self.assertEqual(revised.version, 2)
        self.assertEqual(revised.payload["supersedes_record_id"], "source-v1")
        reopened = PersistentCognitiveStore(self.path)
        self.assertEqual(reopened.get("source-v2").payload["polarity"], False)
        self.assertEqual(reopened.get("derived-v1").status, RecordStatus.DISPUTED)

    def test_revision_failure_leaves_prior_state_unchanged(self):
        self.store.add(rec("source-v1", "semantic_fact"))
        before = self.store.snapshot()
        replacement = rec("source-v2", "semantic_fact", dependencies=("missing",))
        with self.assertRaisesRegex(GaifiaError, "missing"):
            self.memory.revise("source-v1", replacement)
        self.assertEqual(self.store.snapshot(), before)


    def test_recompute_queue_waits_for_repaired_prerequisites(self):
        self.store.add(rec("source-v1", "semantic_fact", {"claim_key": "x", "polarity": True}))
        self.store.add(rec("derived-v1", "semantic_fact", {"value": 1},
                           dependencies=("source-v1",)))
        self.store.add(rec("procedure-v1", "procedure", {"value": 2},
                           dependencies=("derived-v1",)))
        self.memory.retract("source-v1")
        self.assertEqual(self.memory.recomputation_queue(), ())

        self.memory.revise("source-v1", rec(
            "source-v2", "semantic_fact", {"claim_key": "x", "polarity": False}))
        ready = self.memory.recomputation_queue()
        self.assertEqual([item.record_id for item in ready], ["derived-v1"])
        self.assertEqual(ready[0].replacement_dependencies, ("source-v2",))
        with self.assertRaisesRegex(GaifiaError, "blocked from recomputation"):
            self.memory.recompute("procedure-v1", rec(
                "procedure-v2", "procedure", {"value": 2},
                dependencies=("derived-v1",)))

        self.memory.recompute("derived-v1", rec(
            "derived-v2", "semantic_fact", {"value": 3},
            dependencies=("source-v2",)))
        ready = self.memory.recomputation_queue()
        self.assertEqual([item.record_id for item in ready], ["procedure-v1"])
        self.assertEqual(ready[0].replacement_dependencies, ("derived-v2",))
        self.memory.recompute("procedure-v1", rec(
            "procedure-v2", "procedure", {"value": 4},
            dependencies=("derived-v2",)))
        self.assertEqual(self.memory.recomputation_queue(), ())
        self.assertEqual(self.store.get("source-v2").status, RecordStatus.ACTIVE)
        self.assertEqual(self.store.get("derived-v2").status, RecordStatus.ACTIVE)
        self.assertEqual(self.store.get("procedure-v2").status, RecordStatus.ACTIVE)
        self.assertEqual(self.memory.consistency_report()["integrity"], "valid")

if __name__ == "__main__":
    unittest.main()
