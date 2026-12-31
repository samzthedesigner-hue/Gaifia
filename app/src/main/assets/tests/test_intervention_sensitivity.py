"""G53 tests: randomized intervention-pair sensitivity and sealed evaluation."""
import unittest

from gaifia.core import GaifiaError, ResourceBudget
from gaifia.experience_representation import ExperienceEpisode, ExperienceEvent
from gaifia.intervention_sensitivity import (
    InterventionPair, evaluate_intervention_sensitivity,
)
from gaifia.nonlocal_event_dependencies import EventDependency


def ep(name, label, rows):
    return ExperienceEpisode(name, label, tuple(
        ExperienceEvent(f"{name}:{i}", i, actor, action)
        for i, (actor, action) in enumerate(rows)
    ))


def pair(name, changed):
    control = ep(name + "-c", False, (("a","start"),("b","middle"),("c","end")))
    treated = ep(name + "-t", changed, (
        ("x","start"), ("y","middle"), ("x" if changed else "z","end")
    ))
    return InterventionPair(name, "treatment-A", control, treated, True)


class G53InterventionSensitivityTests(unittest.TestCase):
    def partitions(self):
        train = tuple(pair("tr"+str(i), i % 2 == 0) for i in range(8))
        valid = tuple(pair("va"+str(i), i % 2 == 0) for i in range(4))
        test = tuple(pair("te"+str(i), i % 2 == 0) for i in range(4))
        return train, valid, test

    def test_detects_intervention_sensitive_relation(self):
        result = evaluate_intervention_sensitivity(*self.partitions())
        self.assertTrue(result.complete, result.stop_reason)
        self.assertIsNotNone(result.selected_dependency)
        self.assertIsNotNone(result.evaluation)
        self.assertEqual(result.evaluation.accuracy, 1.0)
        self.assertTrue(any(row.true_positive_pair_ids for row in result.evidence))

    def test_symbol_renaming_does_not_change_candidate_vocabulary(self):
        train, valid, test = self.partitions()
        first = evaluate_intervention_sensitivity(train, valid, test)
        renamed = tuple(InterventionPair(
            p.pair_id, p.intervention_id,
            ep(p.control.episode_id, p.control.label, tuple(
                (e.actor+"R", e.action+"R") for e in p.control.events)),
            ep(p.treated.episode_id, p.treated.label, tuple(
                (e.actor+"R", e.action+"R") for e in p.treated.events)),
            p.randomized,
        ) for p in test)
        second = evaluate_intervention_sensitivity(train, valid, renamed)
        self.assertEqual(first.selected_dependency, second.selected_dependency)

    def test_nonrandomized_pairs_rejected(self):
        train, valid, test = self.partitions()
        bad = (InterventionPair("bad", "treatment-A", train[0].control,
                                train[0].treated, False),)
        with self.assertRaises(GaifiaError):
            evaluate_intervention_sensitivity(bad, valid, test)

    def test_intervention_mismatch_rejected(self):
        train, valid, test = self.partitions()
        bad = tuple(InterventionPair(p.pair_id, "other", p.control, p.treated, True)
                    for p in test)
        with self.assertRaises(GaifiaError):
            evaluate_intervention_sensitivity(train, valid, bad)

    def test_partition_overlap_rejected(self):
        train, valid, test = self.partitions()
        with self.assertRaises(GaifiaError):
            evaluate_intervention_sensitivity(train, (train[0], *valid[1:]), test)

    def test_final_test_changes_do_not_change_training_evidence(self):
        train, valid, test = self.partitions()
        first = evaluate_intervention_sensitivity(train, valid, test)
        altered = tuple(pair(p.pair_id, not p.control.label == p.treated.label)
                        for p in test)
        second = evaluate_intervention_sensitivity(train, valid, altered)
        self.assertEqual(first.selected_dependency, second.selected_dependency)
        self.assertEqual(
            tuple(x.dependency for x in first.evidence),
            tuple(x.dependency for x in second.evidence),
        )

    def test_budget_exhaustion_abstains(self):
        result = evaluate_intervention_sensitivity(
            *self.partitions(), budget=ResourceBudget(max_steps=1),
        )
        self.assertFalse(result.complete)
        self.assertIsNone(result.selected_dependency)

    def test_invalid_limits_rejected(self):
        with self.assertRaises(GaifiaError):
            evaluate_intervention_sensitivity(*self.partitions(), max_gap=0)


if __name__ == "__main__":
    unittest.main()
