"""G45 tests for constructed, evidence-tested representations."""
import tempfile
import unittest
from pathlib import Path

from gaifia.concept_discovery import ConceptObservation
from gaifia.core import GaifiaError, ResourceBudget
from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.representation_construction import (
    DerivedFeature, construct_and_evaluate_representations,
    persist_representation_proposal,
)


class G45RepresentationConstructionTests(unittest.TestCase):
    def test_constructs_relation_missing_from_individual_features(self):
        train = (
            ConceptObservation("t1", True, {"left": "red", "right": "red"}),
            ConceptObservation("t2", True, {"left": "blue", "right": "blue"}),
            ConceptObservation("t3", False, {"left": "red", "right": "blue"}),
            ConceptObservation("t4", False, {"left": "blue", "right": "red"}),
        )
        heldout = (
            ConceptObservation("h1", True, {"left": "green", "right": "green"}),
            ConceptObservation("h2", False, {"left": "green", "right": "yellow"}),
        )
        result = construct_and_evaluate_representations(train, heldout)
        self.assertTrue(result.complete, result.stop_reason)
        self.assertEqual(result.selected_representation_id, "pairwise_relational")
        selected = result.selected
        self.assertIsNotNone(selected)
        self.assertTrue(any(x.condition.feature.startswith("g45_relation_")
                            for x in selected.discovery.hypotheses))

    def test_numeric_order_relation_is_constructed(self):
        train = (
            ConceptObservation("t1", True, {"a": 1, "b": 5}),
            ConceptObservation("t2", True, {"a": 6, "b": 10}),
            ConceptObservation("t3", False, {"a": 4, "b": 2}),
            ConceptObservation("t4", False, {"a": 9, "b": 7}),
        )
        heldout = (
            ConceptObservation("h1", True, {"a": 3, "b": 6}),
            ConceptObservation("h2", False, {"a": 8, "b": 5}),
        )
        result = construct_and_evaluate_representations(train, heldout)
        self.assertTrue(result.complete, result.stop_reason)
        self.assertEqual(result.selected_representation_id, "pairwise_relational")

    def test_reports_budget_exhaustion_as_incomplete(self):
        train = (
            ConceptObservation("t1", True, {"a": "x", "b": "x"}),
            ConceptObservation("t2", False, {"a": "x", "b": "y"}),
        )
        heldout = (
            ConceptObservation("h1", True, {"a": "z", "b": "z"}),
            ConceptObservation("h2", False, {"a": "z", "b": "q"}),
        )
        result = construct_and_evaluate_representations(
            train, heldout, budget=ResourceBudget(max_candidates=0))
        self.assertFalse(result.complete)
        self.assertIsNone(result.selected_representation_id)

    def test_rejects_partition_overlap(self):
        train = (
            ConceptObservation("same", True, {"a": "x", "b": "x"}),
            ConceptObservation("t2", False, {"a": "x", "b": "y"}),
        )
        heldout = (
            ConceptObservation("same", True, {"a": "z", "b": "z"}),
            ConceptObservation("h2", False, {"a": "z", "b": "q"}),
        )
        with self.assertRaises(GaifiaError):
            construct_and_evaluate_representations(train, heldout)

    def test_rejects_invalid_limits(self):
        rows = (
            ConceptObservation("a", True, {"x": "a", "y": "a"}),
            ConceptObservation("b", False, {"x": "a", "y": "b"}),
        )
        with self.assertRaises(GaifiaError):
            construct_and_evaluate_representations(rows, rows, max_derived_features=0)

    def test_derived_feature_is_deterministic(self):
        feature = DerivedFeature("eq", "a", "equal", "b")
        row = ConceptObservation("x", True, {"a": 1, "b": 1})
        self.assertTrue(feature.evaluate(row))
        self.assertEqual(feature.evaluate(row), feature.evaluate(row))

    def test_persists_reviewable_proposal_without_promotion(self):
        train = (
            ConceptObservation("t1", True, {"left": "red", "right": "red"}),
            ConceptObservation("t2", True, {"left": "blue", "right": "blue"}),
            ConceptObservation("t3", False, {"left": "red", "right": "blue"}),
            ConceptObservation("t4", False, {"left": "blue", "right": "red"}),
        )
        heldout = (
            ConceptObservation("h1", True, {"left": "green", "right": "green"}),
            ConceptObservation("h2", False, {"left": "green", "right": "yellow"}),
        )
        result = construct_and_evaluate_representations(train, heldout)
        with tempfile.TemporaryDirectory() as directory:
            store = PersistentCognitiveStore(Path(directory) / "memory.json")
            record_id = persist_representation_proposal(
                result, store, source_id="test-curriculum", task_family="relations")
            record = store.get(record_id)
            self.assertIsNotNone(record)
            self.assertEqual(record.kind, "representation_candidate")
            self.assertEqual(record.payload["promotion"], "not_authorized")
            restored = PersistentCognitiveStore(Path(directory) / "memory.json")
            self.assertEqual(restored.get(record_id).payload, record.payload)

    def test_refuses_to_persist_incomplete_search(self):
        train = (
            ConceptObservation("t1", True, {"a": "x", "b": "x"}),
            ConceptObservation("t2", False, {"a": "x", "b": "y"}),
        )
        heldout = (
            ConceptObservation("h1", True, {"a": "z", "b": "z"}),
            ConceptObservation("h2", False, {"a": "z", "b": "q"}),
        )
        result = construct_and_evaluate_representations(
            train, heldout, budget=ResourceBudget(max_candidates=0))
        with tempfile.TemporaryDirectory() as directory:
            store = PersistentCognitiveStore(Path(directory) / "memory.json")
            with self.assertRaises(GaifiaError):
                persist_representation_proposal(
                    result, store, source_id="test", task_family="relations")
            self.assertEqual(store.records(), ())

    def test_does_not_select_failed_heldout_representation(self):
        train = (
            ConceptObservation("t1", True, {"a": "red", "b": "red"}),
            ConceptObservation("t2", True, {"a": "blue", "b": "blue"}),
            ConceptObservation("t3", False, {"a": "red", "b": "blue"}),
            ConceptObservation("t4", False, {"a": "blue", "b": "red"}),
        )
        heldout = (
            ConceptObservation("h1", True, {"a": "red", "b": "blue"}),
            ConceptObservation("h2", False, {"a": "green", "b": "green"}),
        )
        result = construct_and_evaluate_representations(train, heldout)
        self.assertIsNone(result.selected_representation_id)


if __name__ == "__main__":
    unittest.main()
