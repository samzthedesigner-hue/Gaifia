"""G41 contrastive concept-dimension discovery tests."""
import unittest

from gaifia.core import GaifiaError, ResourceBudget
from gaifia.concept_discovery import (
    ConceptObservation, FeatureCondition, discover_concept_dimensions,
)


class G41ConceptDiscoveryTests(unittest.TestCase):
    def test_discovers_categorical_dimension_and_checks_heldout(self):
        train = (
            ConceptObservation("a", True, {"habitat": "water", "size": 2}),
            ConceptObservation("b", True, {"habitat": "water", "size": 3}),
            ConceptObservation("c", False, {"habitat": "land", "size": 2}),
            ConceptObservation("d", False, {"habitat": "land", "size": 4}),
        )
        heldout = (
            ConceptObservation("e", True, {"habitat": "water", "size": 8}),
            ConceptObservation("f", False, {"habitat": "land", "size": 8}),
        )
        result = discover_concept_dimensions(train, heldout)
        self.assertTrue(result.complete)
        self.assertTrue(any(
            x.condition == FeatureCondition("habitat", "eq", "water")
            for x in result.hypotheses))

    def test_numeric_threshold_can_form_a_dimension(self):
        train = (
            ConceptObservation("a", True, {"temperature": 31.0}),
            ConceptObservation("b", True, {"temperature": 35.0}),
            ConceptObservation("c", False, {"temperature": 12.0}),
            ConceptObservation("d", False, {"temperature": 18.0}),
        )
        heldout = (
            ConceptObservation("e", True, {"temperature": 33.0}),
            ConceptObservation("f", False, {"temperature": 15.0}),
        )
        result = discover_concept_dimensions(train, heldout)
        self.assertTrue(any(
            x.condition.feature == "temperature"
            and x.condition.operator == "ge"
            and x.heldout_exact for x in result.hypotheses))

    def test_integer_features_support_numeric_thresholds(self):
        train = (
            ConceptObservation("a", True, {"score": 8}),
            ConceptObservation("b", True, {"score": 10}),
            ConceptObservation("c", False, {"score": 1}),
            ConceptObservation("d", False, {"score": 4}),
        )
        heldout = (
            ConceptObservation("e", True, {"score": 9}),
            ConceptObservation("f", False, {"score": 2}),
        )
        result = discover_concept_dimensions(train, heldout)
        self.assertTrue(any(x.condition.feature == "score"
                            and x.condition.operator == "ge"
                            for x in result.hypotheses))

    def test_hypothesis_output_limit_is_reported_as_incomplete(self):
        train = (
            ConceptObservation("a", True, {"x": "a", "y": "a"}),
            ConceptObservation("b", False, {"x": "b", "y": "b"}),
        )
        heldout = (
            ConceptObservation("c", True, {"x": "a", "y": "a"}),
            ConceptObservation("d", False, {"x": "b", "y": "b"}),
        )
        result = discover_concept_dimensions(train, heldout, max_hypotheses=1)
        self.assertFalse(result.complete)
        self.assertIn("output limit", result.stop_reason)

    def test_training_fit_that_fails_heldout_is_rejected(self):
        train = (
            ConceptObservation("a", True, {"colour": "red"}),
            ConceptObservation("b", True, {"colour": "red"}),
            ConceptObservation("c", False, {"colour": "blue"}),
            ConceptObservation("d", False, {"colour": "blue"}),
        )
        heldout = (
            ConceptObservation("e", True, {"colour": "blue"}),
            ConceptObservation("f", False, {"colour": "red"}),
        )
        result = discover_concept_dimensions(train, heldout)
        self.assertEqual(result.hypotheses, ())
        self.assertTrue(result.rejected)

    def test_train_and_heldout_entities_must_be_disjoint(self):
        train = (ConceptObservation("same", True, {"x": "yes"}),
                 ConceptObservation("b", False, {"x": "no"}))
        heldout = (ConceptObservation("same", True, {"x": "yes"}),
                   ConceptObservation("c", False, {"x": "no"}))
        with self.assertRaises(GaifiaError):
            discover_concept_dimensions(train, heldout)

    def test_each_partition_requires_both_labels(self):
        train = (ConceptObservation("a", True, {"x": 1}),
                 ConceptObservation("b", True, {"x": 2}))
        heldout = (ConceptObservation("c", True, {"x": 1}),
                   ConceptObservation("d", False, {"x": 2}))
        with self.assertRaises(GaifiaError):
            discover_concept_dimensions(train, heldout)

    def test_feature_types_must_be_consistent(self):
        train = (ConceptObservation("a", True, {"x": 1}),
                 ConceptObservation("b", False, {"x": 2}))
        heldout = (ConceptObservation("c", True, {"x": "one"}),
                   ConceptObservation("d", False, {"x": "two"}))
        with self.assertRaises(GaifiaError):
            discover_concept_dimensions(train, heldout)

    def test_budget_exhaustion_is_not_reported_as_complete(self):
        train = (ConceptObservation("a", True, {"x": "a"}),
                 ConceptObservation("b", False, {"x": "b"}))
        heldout = (ConceptObservation("c", True, {"x": "a"}),
                   ConceptObservation("d", False, {"x": "b"}))
        result = discover_concept_dimensions(
            train, heldout, budget=ResourceBudget(max_candidates=0))
        self.assertFalse(result.complete)
        self.assertFalse(result.hypotheses)

    def test_same_mechanism_works_in_different_domains(self):
        training = (
            ConceptObservation("p1", True, {"has_wings": True, "mass": 4}),
            ConceptObservation("p2", True, {"has_wings": True, "mass": 6}),
            ConceptObservation("n1", False, {"has_wings": False, "mass": 4}),
            ConceptObservation("n2", False, {"has_wings": False, "mass": 7}),
        )
        heldout = (
            ConceptObservation("p3", True, {"has_wings": True, "mass": 9}),
            ConceptObservation("n3", False, {"has_wings": False, "mass": 9}),
        )
        result = discover_concept_dimensions(training, heldout)
        self.assertTrue(any(x.condition.feature == "has_wings"
                            for x in result.hypotheses))


if __name__ == "__main__":
    unittest.main()
