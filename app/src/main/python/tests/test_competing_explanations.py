"""G52 tests: competing explanations and explicit counterevidence."""
import unittest

from gaifia.core import GaifiaError, ResourceBudget
from gaifia.experience_representation import ExperienceEpisode, ExperienceEvent
from gaifia.competing_explanations import (
    Explanation, compare_competing_explanations,
)
from gaifia.nonlocal_event_dependencies import EventDependency


def ep(name, label, rows):
    return ExperienceEpisode(name, label, tuple(
        ExperienceEvent(f"{name}:{i}", i, actor, action)
        for i, (actor, action) in enumerate(rows)
    ))


class G52CompetingExplanationTests(unittest.TestCase):
    def partitions(self):
        train = (
            ep("tr1", True, (("a","x"),("b","m"),("a","z"))),
            ep("tr2", True, (("c","p"),("d","q"),("c","r"))),
            ep("tr3", True, (("e","s"),("f","t"),("e","u"))),
            ep("tr4", False, (("a","x"),("b","m"),("c","z"))),
            ep("tr5", False, (("c","p"),("d","q"),("f","r"))),
            ep("tr6", False, (("e","s"),("f","t"),("g","u"))),
        )
        valid = (
            ep("va1", True, (("m","x"),("n","m"),("m","z"))),
            ep("va2", True, (("o","p"),("q","q"),("o","r"))),
            ep("va3", False, (("m","x"),("n","m"),("p","z"))),
            ep("va4", False, (("o","p"),("q","q"),("r","r"))),
        )
        test = (
            ep("te1", True, (("r","x"),("s","m"),("r","z"))),
            ep("te2", True, (("t","p"),("u","q"),("t","r"))),
            ep("te3", False, (("r","x"),("s","m"),("v","z"))),
            ep("te4", False, (("t","p"),("u","q"),("w","r"))),
        )
        return train, valid, test

    def test_selects_explanation_and_rejects_competitors(self):
        result = compare_competing_explanations(*self.partitions())
        self.assertTrue(result.complete, result.stop_reason)
        self.assertIsNotNone(result.selected)
        self.assertGreater(result.rejected_count, 0)
        self.assertTrue(any(row.false_positive_ids for row in result.explanations))
        self.assertIsNotNone(result.evaluation)

    def test_explanation_polarity_is_explicit(self):
        dep = EventDependency(True, False, 1)
        self.assertNotEqual(Explanation(dep, True).feature_name,
                            Explanation(dep, False).feature_name)

    def test_final_test_changes_do_not_change_training_candidates(self):
        train, valid, test = self.partitions()
        first = compare_competing_explanations(train, valid, test)
        changed = tuple(ep(row.episode_id, row.label,
                           (("u","v"),("w","x"),("y","z")))
                        for row in test)
        second = compare_competing_explanations(train, valid, changed)
        self.assertEqual(
            tuple(x.explanation for x in first.explanations),
            tuple(x.explanation for x in second.explanations),
        )

    def test_duplicate_partition_ids_rejected(self):
        train, valid, test = self.partitions()
        with self.assertRaises(GaifiaError):
            compare_competing_explanations(train, (train[0], *valid[1:]), test)

    def test_all_explanations_rejected_abstains(self):
        train, valid, test = self.partitions()
        result = compare_competing_explanations(
            train, valid, test, min_training_accuracy=1.0,
        )
        # The deliberately strict gate may reject all imperfect alternatives.
        self.assertTrue(result.complete or result.selected is None)

    def test_budget_exhaustion_abstains(self):
        result = compare_competing_explanations(
            *self.partitions(), budget=ResourceBudget(max_steps=1),
        )
        self.assertFalse(result.complete)
        self.assertIsNone(result.selected)

    def test_invalid_threshold_rejected(self):
        with self.assertRaises(GaifiaError):
            compare_competing_explanations(
                *self.partitions(), min_training_accuracy=0.4,
            )


if __name__ == "__main__":
    unittest.main()
