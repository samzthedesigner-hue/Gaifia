"""G21 tests: anchor-only source reliability and calibrated aggregation."""
import unittest

from gaifia.g21_source_reliability import (
    aggregate_evidence, estimate_source_profiles, run_g21_source_reliability,
)


class G21SourceReliabilityTests(unittest.TestCase):
    def test_profiles_use_only_anchor_truth_and_ignore_missing(self):
        truth = {"a": True, "b": False, "c": True}
        observations = {
            "good": {"a": True, "b": False, "c": None},
            "bad": {"a": False, "b": True, "c": False},
        }
        profiles = {p.source: p for p in estimate_source_profiles(truth, observations)}
        self.assertEqual(profiles["good"].anchors_seen, 2)
        self.assertEqual(profiles["good"].correct, 2)
        self.assertEqual(profiles["good"].reliability, 0.75)
        self.assertEqual(profiles["bad"].reliability, 0.2)

    def test_weighted_vote_inverts_anchor_identified_adversarial_source(self):
        truth = {"a": True, "b": False, "c": True, "d": False}
        anchors = {
            "reliable": {"a": True, "b": False, "c": True, "d": False},
            "adversary": {"a": False, "b": True, "c": False, "d": True},
        }
        profiles = estimate_source_profiles(truth, anchors)
        task = {"x": {"reliable": True, "adversary": False}}
        result = aggregate_evidence(task, profiles, method="weighted")
        self.assertEqual(result[0].label, True)

    def test_missing_task_votes_can_produce_abstention(self):
        profiles = estimate_source_profiles(
            {"a": True, "b": False},
            {"s": {"a": True, "b": False}},
        )
        result = aggregate_evidence(
            {"x": {"s": None}}, profiles, method="weighted"
        )
        self.assertIsNone(result[0].label)
        self.assertIsNone(result[0].score)

    def test_benchmark_is_reproducible_and_reports_all_conditions(self):
        first = run_g21_source_reliability(seeds=(1, 2, 3))
        second = run_g21_source_reliability(seeds=(1, 2, 3))
        self.assertEqual(first, second)
        self.assertEqual(len(first.summaries), 6)
        self.assertTrue(all(0 <= m.coverage <= 1 for m in first.summaries))
        self.assertTrue(all(0 <= m.brier_score <= 1 for m in first.summaries))
        self.assertTrue(any(m.coverage > 0 for m in first.summaries))

    def test_invalid_method_and_prior_rejected(self):
        with self.assertRaises(ValueError):
            aggregate_evidence({}, (), method="oracle")
        with self.assertRaises(ValueError):
            estimate_source_profiles({}, {}, alpha=0)


if __name__ == "__main__":
    unittest.main()
