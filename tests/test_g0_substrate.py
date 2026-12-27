import unittest

from gaifia.core import (
    Atom, BudgetExceeded, CognitiveRecord, CognitiveStore, GaifiaError,
    Provenance, RecordStatus, ResourceBudget, Term, TermKind,
    canonical_json, stable_digest,
)


class G0SubstrateTests(unittest.TestCase):
    def setUp(self):
        self.source = Provenance("lesson-001", "human_teaching")

    def test_typed_terms_and_atom(self):
        atom = Atom("parent", (Term("alice", type_name="person"),
                               Term("Ben", TermKind.VARIABLE, "person")))
        self.assertEqual(atom.predicate, "parent")
        self.assertEqual(atom.arguments[1].kind, TermKind.VARIABLE)

    def test_invalid_variable_rejected(self):
        with self.assertRaises(GaifiaError):
            Term("lowercase", TermKind.VARIABLE)

    def test_provenance_required(self):
        with self.assertRaises(GaifiaError):
            Provenance("", "web")

    def test_store_requires_dependencies_first(self):
        store = CognitiveStore()
        dependent = CognitiveRecord("r2", "derived", {"x": 2}, self.source,
                                    dependencies=("r1",))
        with self.assertRaises(GaifiaError):
            store.add(dependent)
        store.add(CognitiveRecord("r1", "fact", {"x": 1}, self.source))
        store.add(dependent)
        self.assertEqual(len(store.records()), 2)

    def test_duplicate_ids_rejected(self):
        store = CognitiveStore()
        record = CognitiveRecord("r1", "fact", {}, self.source)
        store.add(record)
        with self.assertRaises(GaifiaError):
            store.add(record)

    def test_status_change_is_versioned(self):
        store = CognitiveStore()
        store.add(CognitiveRecord("r1", "fact", {}, self.source))
        changed = store.replace_status("r1", RecordStatus.DISPUTED)
        self.assertEqual(changed.version, 2)
        self.assertEqual(changed.status, RecordStatus.DISPUTED)

    def test_canonical_serialization_and_digest(self):
        a = {"b": 2, "a": [1, 3]}
        b = {"a": [1, 3], "b": 2}
        self.assertEqual(canonical_json(a), canonical_json(b))
        self.assertEqual(stable_digest(a), stable_digest(b))

    def test_budget_stops_at_limit(self):
        budget = ResourceBudget(max_steps=2, max_candidates=1,
                                max_records=1, max_wall_seconds=5)
        budget.consume_steps(2)
        with self.assertRaises(BudgetExceeded):
            budget.consume_steps(1)
        budget.consume_candidate()
        with self.assertRaises(BudgetExceeded):
            budget.consume_candidate()

    def test_record_serializes_with_slots_and_enums(self):
        record = CognitiveRecord("r1", "fact", {"n": 1}, self.source)
        encoded = canonical_json(record)
        self.assertIn('"status":"active"', encoded)
        self.assertIn('"record_id":"r1"', encoded)

    def test_snapshot_is_deterministic(self):
        store = CognitiveStore()
        store.add(CognitiveRecord("b", "fact", {"n": 2}, self.source))
        store.add(CognitiveRecord("a", "fact", {"n": 1}, self.source))
        self.assertEqual(store.snapshot(), store.snapshot())


if __name__ == "__main__":
    unittest.main()
