"""G47 tests for experience-to-structural-representation construction."""
import unittest

from gaifia.core import GaifiaError, ResourceBudget
from gaifia.experience_representation import (
    ExperienceEpisode, ExperienceEvent, construct_experience_representations,
)


def episode(name, label, actions, actor="person"):
    events = tuple(
        ExperienceEvent(f"{name}:e{i}", i, actor, action)
        for i, action in enumerate(actions)
    )
    return ExperienceEpisode(name, label, events)


class G47ExperienceRepresentationTests(unittest.TestCase):
    def _partitions(self):
        train = (
            episode("tr1", True, ("open", "move", "open")),
            episode("tr2", True, ("turn", "wait", "turn")),
            episode("tr3", False, ("open", "move", "close")),
            episode("tr4", False, ("turn", "wait", "leave")),
        )
        validation = (
            episode("va1", True, ("lift", "carry", "lift")),
            episode("va2", False, ("lift", "carry", "drop")),
        )
        test = (
            episode("te1", True, ("push", "roll", "push")),
            episode("te2", False, ("push", "roll", "stop")),
        )
        return train, validation, test

    def test_constructs_event_descriptors_and_uses_sealed_test(self):
        result = construct_experience_representations(*self._partitions())
        self.assertTrue(result.complete, result.stop_reason)
        self.assertEqual(result.episodes_processed, 8)
        self.assertEqual(result.events_processed, 24)
        self.assertIn("repeated_action_count", result.feature_names)
        self.assertIsNotNone(result.evaluation)
        self.assertEqual(result.evaluation.total, 2)
        self.assertEqual(result.evaluation.accuracy, 1.0)

    def test_event_representation_is_invariant_to_renamed_action_symbols(self):
        train, validation, test = self._partitions()
        renamed = tuple(
            ExperienceEpisode(
                row.episode_id, row.label,
                tuple(ExperienceEvent(e.event_id, e.occurred_at, e.actor,
                                      "symbol_" + e.action) for e in row.events),
            ) for row in train
        )
        a = construct_experience_representations(train, validation, test)
        b = construct_experience_representations(renamed, validation, test)
        self.assertEqual(a.feature_names, b.feature_names)
        self.assertEqual(a.evaluation.accuracy, b.evaluation.accuracy)

    def test_rejects_episode_identity_overlap(self):
        train, validation, test = self._partitions()
        duplicate = ExperienceEpisode("va1", True, (
            ExperienceEvent("duplicate:event", 0, "person", "x"),
        ))
        with self.assertRaises(GaifiaError):
            construct_experience_representations(train, (duplicate, validation[1]), test)

    def test_rejects_nonchronological_or_duplicate_timestamps(self):
        with self.assertRaises(GaifiaError):
            ExperienceEpisode("bad", True, (
                ExperienceEvent("e2", 2, "a", "x"),
                ExperienceEvent("e1", 1, "a", "y"),
            ))
        with self.assertRaises(GaifiaError):
            ExperienceEpisode("bad2", True, (
                ExperienceEvent("e1", 1, "a", "x"),
                ExperienceEvent("e2", 1, "a", "y"),
            ))

    def test_budget_exhaustion_is_incomplete_not_a_negative_result(self):
        result = construct_experience_representations(
            *self._partitions(), budget=ResourceBudget(max_steps=1))
        self.assertFalse(result.complete)
        self.assertIsNone(result.evaluation)
        self.assertIn("budget exhausted", result.stop_reason)

    def test_requires_all_three_partitions(self):
        train, validation, _ = self._partitions()
        with self.assertRaises(GaifiaError):
            construct_experience_representations(train, validation, ())


if __name__ == "__main__":
    unittest.main()
