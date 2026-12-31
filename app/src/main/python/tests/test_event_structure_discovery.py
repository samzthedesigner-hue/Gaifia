"""G50 tests: compositional actor/action/order structure induction."""
import unittest

from gaifia.core import GaifiaError, ResourceBudget
from gaifia.experience_representation import ExperienceEpisode, ExperienceEvent
from gaifia.event_structure_discovery import (
    canonical_event_structure, discover_compositional_event_structures,
)


def episode(name, label, rows):
    events = tuple(
        ExperienceEvent(f"{name}:e{i}", i, actor, action)
        for i, (actor, action) in enumerate(rows)
    )
    return ExperienceEpisode(name, label, events)


class G50EventStructureTests(unittest.TestCase):
    def partitions(self):
        train = (
            episode("tr1", True, (("a", "prepare"), ("b", "act"), ("a", "verify"))),
            episode("tr2", True, (("x", "begin"), ("y", "move"), ("x", "check"))),
            episode("tr3", False, (("a", "prepare"), ("b", "act"), ("c", "abandon"))),
            episode("tr4", False, (("x", "begin"), ("y", "move"), ("z", "stop"))),
        )
        validation = (
            episode("va1", True, (("m", "open"), ("n", "work"), ("m", "confirm"))),
            episode("va2", False, (("m", "open"), ("n", "work"), ("p", "quit"))),
        )
        test = (
            episode("te1", True, (("r", "enter"), ("s", "process"), ("r", "approve"))),
            episode("te2", False, (("r", "enter"), ("s", "process"), ("t", "cancel"))),
        )
        return train, validation, test

    def test_canonicalization_preserves_joint_roles_and_order_not_names(self):
        first = canonical_event_structure((
            ExperienceEvent("a", 0, "alice", "open"),
            ExperienceEvent("b", 1, "bob", "work"),
            ExperienceEvent("c", 2, "alice", "close"),
        ))
        renamed = canonical_event_structure((
            ExperienceEvent("x", 0, "one", "start"),
            ExperienceEvent("y", 1, "two", "move"),
            ExperienceEvent("z", 2, "one", "finish"),
        ))
        changed_actor = canonical_event_structure((
            ExperienceEvent("p", 0, "one", "start"),
            ExperienceEvent("q", 1, "two", "move"),
            ExperienceEvent("r", 2, "three", "finish"),
        ))
        self.assertEqual(first, renamed)
        self.assertNotEqual(first, changed_actor)

    def test_compositional_structure_transfers_to_renamed_experiences(self):
        result = discover_compositional_event_structures(
            *self.partitions(), min_support=2, max_length=3,
        )
        self.assertTrue(result.complete, result.stop_reason)
        self.assertIn(((0, 0), (1, 1), (0, 2)),
                      tuple(pattern.relations for pattern in result.patterns))
        self.assertIsNotNone(result.evaluation)
        self.assertEqual(result.evaluation.accuracy, 1.0)

    def test_vocabulary_is_mined_only_from_training(self):
        train, validation, test = self.partitions()
        first = discover_compositional_event_structures(train, validation, test)
        changed_test = tuple(
            episode(row.episode_id, row.label,
                    tuple((event.actor + "_new", event.action + "_new")
                          for event in row.events))
            for row in test
        )
        second = discover_compositional_event_structures(train, validation, changed_test)
        self.assertEqual(first.patterns, second.patterns)

    def test_rejects_partition_identity_overlap(self):
        train, validation, test = self.partitions()
        with self.assertRaises(GaifiaError):
            discover_compositional_event_structures(
                train, (train[0], validation[1]), test,
            )

    def test_reports_no_pattern_instead_of_forcing_analogy(self):
        train = (
            episode("a", True, (("a", "x"), ("b", "y"))),
            episode("b", False, (("c", "z"), ("d", "w"))),
        )
        validation = (
            episode("v1", True, (("e", "p"), ("f", "q"))),
            episode("v2", False, (("g", "r"), ("h", "s"))),
        )
        test = (
            episode("t1", True, (("i", "m"), ("j", "n"))),
            episode("t2", False, (("k", "o"), ("l", "p"))),
        )
        result = discover_compositional_event_structures(train, validation, test, min_support=3)
        self.assertFalse(result.complete)
        self.assertIsNone(result.evaluation)
        self.assertIn("no recurring", result.stop_reason)

    def test_budget_exhaustion_is_incomplete(self):
        result = discover_compositional_event_structures(
            *self.partitions(), budget=ResourceBudget(max_steps=1),
        )
        self.assertFalse(result.complete)
        self.assertIsNone(result.evaluation)
        self.assertIn("budget exhausted", result.stop_reason)

    def test_invalid_pattern_limits_are_rejected(self):
        with self.assertRaises(GaifiaError):
            discover_compositional_event_structures(*self.partitions(), max_length=1)


if __name__ == "__main__":
    unittest.main()
