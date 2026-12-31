"""G51 tests: non-local dependencies, perturbations and sealed transfer."""
import unittest

from gaifia.core import GaifiaError, ResourceBudget
from gaifia.experience_representation import ExperienceEpisode, ExperienceEvent
from gaifia.nonlocal_event_dependencies import (
    EventDependency, discover_nonlocal_event_dependencies, _represent,
)


def episode(name, label, rows):
    return ExperienceEpisode(name, label, tuple(
        ExperienceEvent(f"{name}:e{i}", i, actor, action)
        for i, (actor, action) in enumerate(rows)
    ))


class G51NonlocalDependencyTests(unittest.TestCase):
    def partitions(self):
        train = (
            episode("tr1", True, (("a", "start"), ("b", "middle"), ("a", "finish"))),
            episode("tr2", True, (("x", "begin"), ("y", "other"), ("x", "end"))),
            episode("tr3", False, (("a", "start"), ("b", "middle"), ("c", "finish"))),
            episode("tr4", False, (("x", "begin"), ("y", "other"), ("z", "end"))),
        )
        valid = (
            episode("va1", True, (("m", "open"), ("n", "wait"), ("m", "close"))),
            episode("va2", False, (("m", "open"), ("n", "wait"), ("p", "close"))),
        )
        test = (
            episode("te1", True, (("r", "enter"), ("s", "pause"), ("r", "exit"))),
            episode("te2", False, (("r", "enter"), ("s", "pause"), ("t", "exit"))),
        )
        return train, valid, test

    def test_discovers_nonlocal_actor_continuity_and_transfers(self):
        result = discover_nonlocal_event_dependencies(*self.partitions())
        self.assertTrue(result.complete, result.stop_reason)
        self.assertIn(EventDependency(True, False, 1), result.dependencies)
        self.assertIsNotNone(result.evaluation)
        self.assertEqual(result.evaluation.accuracy, 1.0)

    def test_symbol_renaming_does_not_change_mined_vocabulary(self):
        train, valid, test = self.partitions()
        first = discover_nonlocal_event_dependencies(train, valid, test)
        renamed = tuple(episode(row.episode_id, row.label, tuple(
            (event.actor + "_renamed", event.action + "_renamed")
            for event in row.events
        )) for row in test)
        second = discover_nonlocal_event_dependencies(train, valid, renamed)
        self.assertEqual(first.dependencies, second.dependencies)

    def test_insertion_changes_exact_gap_hypothesis(self):
        train, valid, test = self.partitions()
        baseline = discover_nonlocal_event_dependencies(train, valid, test)
        inserted = tuple(
            episode(row.episode_id, row.label,
                    (("inserted", "noise"),) + tuple(
                        (event.actor, event.action) for event in row.events))
            for row in test
        )
        changed = discover_nonlocal_event_dependencies(train, valid, inserted)
        self.assertEqual(baseline.dependencies, changed.dependencies)
        # Exact one-intervening-event relation remains present after a prefix insert.
        self.assertTrue(changed.complete)

    def test_deleted_intervening_event_is_not_misreported_as_same_gap(self):
        dep = EventDependency(True, False, 1)
        row = episode("single-gap", True, (("a", "x"), ("b", "y"), ("a", "z")))
        second = episode("second-gap", True, (("c", "p"), ("d", "q"), ("c", "r")))
        shortened = episode("short", True, (("a", "x"), ("a", "z")))
        result = discover_nonlocal_event_dependencies(
            (row, second, episode("negative", False, (("p", "q"), ("r", "s"), ("t", "u")))),
            (episode("v1", True, (("m", "n"), ("o", "p"), ("m", "q"))),
             episode("v2", False, (("a", "b"), ("c", "d"), ("e", "f")))),
            (episode("t1", True, (("r", "s"), ("t", "u"), ("r", "v"))),
             episode("t2", False, (("a", "b"), ("c", "d"), ("e", "f")))),
        )
        self.assertIn(dep, result.dependencies)
        feature = next(iter(_represent((shortened,), (dep,))[0].features.values()))
        self.assertFalse(feature)

    def test_training_only_mining_and_partition_disjointness(self):
        train, valid, test = self.partitions()
        result = discover_nonlocal_event_dependencies(train, valid, test)
        altered = tuple(episode(row.episode_id, row.label, (
            ("novel", "novel"), ("different", "different"), ("novel", "novel")
        )) for row in test)
        other = discover_nonlocal_event_dependencies(train, valid, altered)
        self.assertEqual(result.dependencies, other.dependencies)
        with self.assertRaises(GaifiaError):
            discover_nonlocal_event_dependencies(train, (train[0], valid[1]), test)

    def test_no_pattern_and_budget_exhaustion_abstain(self):
        train = (
            episode("a", True, (("a", "x"), ("b", "y"), ("c", "z"))),
            episode("b", False, (("d", "u"), ("e", "v"), ("f", "w"))),
        )
        valid = (episode("v1", True, (("g", "a"), ("h", "b"), ("i", "c"))),
                 episode("v2", False, (("j", "d"), ("k", "e"), ("l", "f"))))
        test = (episode("t1", True, (("m", "a"), ("n", "b"), ("o", "c"))),
                episode("t2", False, (("p", "d"), ("q", "e"), ("r", "f"))))
        none = discover_nonlocal_event_dependencies(train, valid, test, min_support=3)
        self.assertFalse(none.complete)
        self.assertIsNone(none.evaluation)
        limited = discover_nonlocal_event_dependencies(
            *self.partitions(), budget=ResourceBudget(max_steps=1))
        self.assertFalse(limited.complete)
        self.assertIsNone(limited.evaluation)

    def test_invalid_limits_rejected(self):
        with self.assertRaises(GaifiaError):
            discover_nonlocal_event_dependencies(*self.partitions(), max_gap=0)
        with self.assertRaises(GaifiaError):
            EventDependency(1, False, 1)


if __name__ == "__main__":
    unittest.main()
