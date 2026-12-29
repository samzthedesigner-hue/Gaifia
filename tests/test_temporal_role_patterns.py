"""G49 tests: symbol-renaming invariant temporal role-pattern induction."""
import unittest

from gaifia.core import GaifiaError, ResourceBudget
from gaifia.experience_representation import ExperienceEpisode, ExperienceEvent
from gaifia.temporal_role_patterns import (
    canonical_role_pattern, discover_temporal_role_patterns,
)


def episode(name, label, actions):
    return ExperienceEpisode(
        name, label,
        tuple(ExperienceEvent(f"{name}:e{i}", i, "actor", action)
              for i, action in enumerate(actions)),
    )


class G49TemporalRolePatternTests(unittest.TestCase):
    def partitions(self):
        train = (
            episode("tr1", True, ("prepare", "execute", "prepare", "finish")),
            episode("tr2", True, ("start", "verify", "start", "close")),
            episode("tr3", False, ("prepare", "execute", "abandon", "stop")),
            episode("tr4", False, ("start", "verify", "abandon", "stop")),
        )
        validation = (
            episode("va1", True, ("lift", "carry", "lift", "leave")),
            episode("va2", False, ("lift", "carry", "drop", "leave")),
        )
        test = (
            episode("te1", True, ("push", "roll", "push", "exit")),
            episode("te2", False, ("push", "roll", "halt", "exit")),
        )
        return train, validation, test

    def test_canonical_pattern_ignores_symbol_names_but_preserves_repetition(self):
        self.assertEqual(
            canonical_role_pattern(("alpha", "beta", "alpha")).roles,
            canonical_role_pattern(("x", "y", "x")).roles,
        )
        self.assertNotEqual(
            canonical_role_pattern(("alpha", "beta", "alpha")).roles,
            canonical_role_pattern(("x", "y", "z")).roles,
        )

    def test_discovers_reusable_pattern_across_renamed_domains(self):
        result = discover_temporal_role_patterns(*self.partitions(), min_support=2)
        self.assertTrue(result.complete, result.stop_reason)
        self.assertIn((0, 1, 0), tuple(pattern.roles for pattern in result.patterns))
        self.assertIsNotNone(result.evaluation)
        self.assertEqual(result.evaluation.accuracy, 1.0)

    def test_patterns_are_mined_only_from_training(self):
        train, valid, test = self.partitions()
        first = discover_temporal_role_patterns(train, valid, test)
        changed = tuple(
            episode(row.episode_id, row.label, ("novel",) + tuple(e.action for e in row.events))
            for row in test
        )
        second = discover_temporal_role_patterns(train, valid, changed)
        self.assertEqual(first.patterns, second.patterns)

    def test_rejects_cross_partition_episode_overlap(self):
        train, valid, test = self.partitions()
        with self.assertRaises(GaifiaError):
            discover_temporal_role_patterns(train, (train[0], valid[1]), test)

    def test_budget_exhaustion_is_incomplete(self):
        result = discover_temporal_role_patterns(
            *self.partitions(), budget=ResourceBudget(max_steps=1))
        self.assertFalse(result.complete)
        self.assertIsNone(result.evaluation)
        self.assertIn("budget exhausted", result.stop_reason)

    def test_invalid_pattern_order_is_rejected(self):
        with self.assertRaises(GaifiaError):
            canonical_role_pattern(("a", "b"))  # valid
        from gaifia.temporal_role_patterns import TemporalRolePattern
        with self.assertRaises(GaifiaError):
            TemporalRolePattern((0, 2, 1))


if __name__ == "__main__":
    unittest.main()
