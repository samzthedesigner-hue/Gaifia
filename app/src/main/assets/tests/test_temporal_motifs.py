"""G48 tests: label-blind temporal motif induction and sealed evaluation."""
import unittest

from gaifia.core import GaifiaError, ResourceBudget
from gaifia.experience_representation import ExperienceEpisode, ExperienceEvent
from gaifia.temporal_motifs import discover_temporal_motifs


def episode(name, label, actions):
    events = tuple(
        ExperienceEvent(f"{name}:e{i}", i, "actor", action)
        for i, action in enumerate(actions)
    )
    return ExperienceEpisode(name, label, events)


class G48TemporalMotifTests(unittest.TestCase):
    def partitions(self):
        train = (
            episode("tr1", True, ("prepare", "execute", "verify", "finish")),
            episode("tr2", True, ("start", "execute", "verify", "finish")),
            episode("tr3", False, ("prepare", "execute", "abandon", "stop")),
            episode("tr4", False, ("start", "execute", "abandon", "stop")),
        )
        validation = (
            episode("va1", True, ("begin", "execute", "verify", "close")),
            episode("va2", False, ("begin", "execute", "abandon", "close")),
        )
        test = (
            episode("te1", True, ("enter", "execute", "verify", "exit")),
            episode("te2", False, ("enter", "execute", "abandon", "exit")),
        )
        return train, validation, test

    def test_mines_label_blind_motifs_and_generalizes_to_sealed_test(self):
        result = discover_temporal_motifs(*self.partitions(), min_support=2)
        self.assertTrue(result.complete, result.stop_reason)
        self.assertTrue(any(m.actions == ("execute", "verify") for m in result.motifs))
        self.assertIsNotNone(result.evaluation)
        self.assertEqual(result.evaluation.total, 2)
        self.assertEqual(result.evaluation.accuracy, 1.0)

    def test_motif_vocabulary_is_mined_only_from_training(self):
        train, validation, test = self.partitions()
        first = discover_temporal_motifs(train, validation, test)
        changed_test = tuple(
            episode(row.episode_id, row.label, ("unseen",) + tuple(e.action for e in row.events))
            for row in test
        )
        second = discover_temporal_motifs(train, validation, changed_test)
        self.assertEqual(first.motifs, second.motifs)

    def test_rejects_partition_identity_overlap(self):
        train, validation, test = self.partitions()
        with self.assertRaises(GaifiaError):
            discover_temporal_motifs(train, (train[0], validation[1]), test)

    def test_requires_both_training_labels(self):
        train, validation, test = self.partitions()
        positives = tuple(episode(row.episode_id, True, tuple(e.action for e in row.events))
                          for row in train)
        with self.assertRaises(GaifiaError):
            discover_temporal_motifs(positives, validation, test)

    def test_budget_exhaustion_is_reported_as_incomplete(self):
        result = discover_temporal_motifs(
            *self.partitions(), budget=ResourceBudget(max_steps=1))
        self.assertFalse(result.complete)
        self.assertIsNone(result.evaluation)
        self.assertIn("budget exhausted", result.stop_reason)

    def test_rejects_invalid_motif_limits(self):
        with self.assertRaises(GaifiaError):
            discover_temporal_motifs(*self.partitions(), max_length=1)


if __name__ == "__main__":
    unittest.main()
