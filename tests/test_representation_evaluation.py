"""G46 tests: validation selection must not consume final-test evidence."""
import unittest

from gaifia.concept_discovery import ConceptObservation
from gaifia.core import GaifiaError
from gaifia.representation_evaluation import evaluate_representation_with_sealed_test


class G46SealedEvaluationTests(unittest.TestCase):
    def _partitions(self):
        train = (
            ConceptObservation("tr1", True, {"left": "a", "right": "a"}),
            ConceptObservation("tr2", True, {"left": "b", "right": "b"}),
            ConceptObservation("tr3", False, {"left": "a", "right": "b"}),
            ConceptObservation("tr4", False, {"left": "b", "right": "a"}),
        )
        validation = (
            ConceptObservation("va1", True, {"left": "c", "right": "c"}),
            ConceptObservation("va2", False, {"left": "c", "right": "d"}),
        )
        final_test = (
            ConceptObservation("te1", True, {"left": "e", "right": "e"}),
            ConceptObservation("te2", False, {"left": "e", "right": "f"}),
        )
        return train, validation, final_test

    def test_selects_on_validation_then_reports_sealed_test(self):
        result = evaluate_representation_with_sealed_test(*self._partitions())
        self.assertTrue(result.complete, result.stop_reason)
        self.assertEqual(result.representation_id, "pairwise_relational")
        self.assertEqual(result.correct, 2)
        self.assertEqual(result.total, 2)
        self.assertEqual(result.accuracy, 1.0)
        self.assertEqual(result.false_positive_ids, ())
        self.assertEqual(result.false_negative_ids, ())
        self.assertNotEqual(result.validation_digest, result.final_test_digest)

    def test_final_test_errors_are_reported_not_used_for_reselection(self):
        train, validation, _ = self._partitions()
        final_test = (
            ConceptObservation("te1", False, {"left": "e", "right": "e"}),
            ConceptObservation("te2", True, {"left": "e", "right": "f"}),
        )
        result = evaluate_representation_with_sealed_test(train, validation, final_test)
        self.assertTrue(result.complete)
        self.assertEqual(result.representation_id, "pairwise_relational")
        self.assertEqual(result.accuracy, 0.0)
        self.assertEqual(set(result.false_positive_ids), {"te1"})
        self.assertEqual(set(result.false_negative_ids), {"te2"})

    def test_rejects_overlap_between_any_partitions(self):
        train, validation, test = self._partitions()
        duplicate = ConceptObservation("va1", True, {"left": "z", "right": "z"})
        with self.assertRaises(GaifiaError):
            evaluate_representation_with_sealed_test(train, (duplicate, validation[1]), test)

    def test_requires_balanced_final_test(self):
        train, validation, _ = self._partitions()
        test = (
            ConceptObservation("te1", True, {"left": "e", "right": "e"}),
            ConceptObservation("te2", True, {"left": "f", "right": "f"}),
        )
        with self.assertRaises(GaifiaError):
            evaluate_representation_with_sealed_test(train, validation, test)

    def test_test_set_is_not_used_when_validation_cannot_select(self):
        train, _, test = self._partitions()
        invalid_selection = (
            ConceptObservation("va1", True, {"left": "x", "right": "y"}),
            ConceptObservation("va2", False, {"left": "x", "right": "y"}),
        )
        result = evaluate_representation_with_sealed_test(train, invalid_selection, test)
        self.assertFalse(result.complete)
        self.assertIsNone(result.representation_id)
        self.assertEqual(result.total, 2)


if __name__ == "__main__":
    unittest.main()
