"""G44 compositional concept construction tests."""
import unittest

from gaifia.concept_discovery import ConceptObservation
from gaifia.compositional_concepts import discover_compositional_concepts
from gaifia.core import ResourceBudget


class G44CompositionalConceptTests(unittest.TestCase):
    def rows(self):
        train = (
            ConceptObservation("t1", True, {"a": "yes", "b": 1}),
            ConceptObservation("t2", True, {"a": "yes", "b": 2}),
            ConceptObservation("t3", False, {"a": "yes", "b": 0}),
            ConceptObservation("t4", False, {"a": "no", "b": 2}),
        )
        heldout = (
            ConceptObservation("h1", True, {"a": "yes", "b": 3}),
            ConceptObservation("h2", False, {"a": "yes", "b": 0}),
            ConceptObservation("h3", False, {"a": "no", "b": 3}),
        )
        return train, heldout

    def test_discovers_two_condition_concept(self):
        train, heldout = self.rows()
        result = discover_compositional_concepts(train, heldout, max_terms=2)
        self.assertTrue(result.complete, result.stop_reason)
        self.assertTrue(result.hypotheses)
        best = result.hypotheses[0]
        self.assertEqual(len(best.concept.conditions), 2)
        self.assertTrue(best.heldout_exact)

    def test_single_feature_discovery_is_not_required(self):
        train, heldout = self.rows()
        result = discover_compositional_concepts(train, heldout, max_terms=2)
        self.assertTrue(any(len(x.concept.conditions) == 2
                            for x in result.hypotheses))

    def test_heldout_failures_are_reported(self):
        train, heldout = self.rows()
        altered = tuple(
            ConceptObservation(row.entity_id, row.label,
                               {"a": row.features["a"], "b": 0})
            if row.entity_id == "h1" else row for row in heldout
        )
        result = discover_compositional_concepts(train, altered, max_terms=2)
        self.assertTrue(result.complete)
        self.assertTrue(result.rejected)

    def test_budget_exhaustion_is_incomplete(self):
        train, heldout = self.rows()
        result = discover_compositional_concepts(
            train, heldout, max_terms=2,
            budget=ResourceBudget(max_candidates=1))
        self.assertFalse(result.complete)
        self.assertIn("budget", result.stop_reason)

    def test_rejects_overlapping_entity_partitions(self):
        train, heldout = self.rows()
        with self.assertRaises(ValueError):
            discover_compositional_concepts(
                train, (train[0], *heldout[1:]), max_terms=2)

    def test_rejects_invalid_search_limits(self):
        train, heldout = self.rows()
        with self.assertRaises(ValueError):
            discover_compositional_concepts(train, heldout, max_terms=0)

    def test_deterministic_order_and_digest(self):
        train, heldout = self.rows()
        first = discover_compositional_concepts(train, heldout, max_terms=2)
        second = discover_compositional_concepts(train, heldout, max_terms=2)
        self.assertEqual(first, second)

    def test_does_not_report_truncated_search_as_complete(self):
        train, heldout = self.rows()
        result = discover_compositional_concepts(
            train, heldout, max_terms=2, max_hypotheses=1)
        self.assertFalse(result.complete)
        self.assertIn("output limit", result.stop_reason)


if __name__ == "__main__":
    unittest.main()
