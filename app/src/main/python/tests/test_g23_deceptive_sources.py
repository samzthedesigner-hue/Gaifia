import unittest

from gaifia.g23_deceptive_sources import run_g23_experiments


class G23DeceptiveSourcesTests(unittest.TestCase):
    def test_reproducible_and_reports_all_methods_and_conditions(self):
        a = run_g23_experiments(seeds=(2, 7), anchor_count=12, task_count=20)
        b = run_g23_experiments(seeds=(2, 7), anchor_count=12, task_count=20)
        self.assertEqual(a, b)
        self.assertEqual(len(a.summaries), 12)
        self.assertEqual({x.condition for x in a.summaries},
                         {"stable", "post_calibration_deception"})

    def test_anchor_only_group_detector_cannot_see_post_calibration_flip(self):
        result = run_g23_experiments(seeds=tuple(range(8)), anchor_count=20, task_count=30)
        # The benchmark deliberately creates no shared-error signal during calibration.
        self.assertEqual(result.anchor_group_links, 0)

    def test_known_group_oracle_is_explicitly_marked_as_upper_bound(self):
        result = run_g23_experiments(seeds=(1, 3), anchor_count=10, task_count=12)
        self.assertIn("oracle upper bound", result.caveat)
        self.assertEqual(result.known_group_count, 4)

    def test_sparse_anchor_case_runs_without_claiming_confidence(self):
        result = run_g23_experiments(seeds=(4, 9), anchor_count=2, task_count=10)
        self.assertEqual(len(result.summaries), 12)
        self.assertTrue(all(x.coverage <= 1.0 for x in result.summaries))

    def test_anchor_only_weighting_fails_after_invisible_calibration_flip(self):
        result = run_g23_experiments(seeds=tuple(range(12)), anchor_count=20, task_count=30)
        rows = {(x.condition, x.method): x for x in result.summaries}
        blind = rows[("post_calibration_deception", "anchor_weighted")]
        oracle = rows[("post_calibration_deception", "known_group_oracle")]
        oracle_abstain = rows[("post_calibration_deception", "known_group_oracle_abstain")]
        self.assertEqual(blind.accuracy_when_covered, 0.0)
        self.assertGreater(oracle.accuracy_when_covered, 0.75)
        self.assertGreater(oracle_abstain.accuracy_when_covered, oracle.accuracy_when_covered)
        self.assertLess(oracle_abstain.coverage, oracle.coverage)

    def test_invalid_dimensions_rejected(self):
        with self.assertRaises(ValueError):
            run_g23_experiments(seeds=(), anchor_count=4)


if __name__ == "__main__":
    unittest.main()
