"""G19 tests: repeated seeded worlds and leakage-separated comparison."""
import unittest

from gaifia.multiworld_inquiry import run_multiworld_comparison


class G19MultiWorldInquiryTests(unittest.TestCase):
    def test_runs_paired_strategies_on_independent_seeded_worlds(self):
        result = run_multiworld_comparison(seeds=(3, 7, 11, 19, 23))
        self.assertEqual(len(result.results), 10)
        self.assertEqual([s.worlds for s in result.summaries], [5, 5])
        self.assertEqual(
            {(r.seed, r.strategy) for r in result.results},
            {(seed, strategy) for seed in (3, 7, 11, 19, 23)
             for strategy in ("disagreement", "random")},
        )

    def test_results_are_reproducible_for_fixed_seeds(self):
        first = run_multiworld_comparison(seeds=(2, 5, 13))
        second = run_multiworld_comparison(seeds=(2, 5, 13))
        self.assertEqual(first, second)

    def test_audit_partition_is_not_part_of_query_pool(self):
        result = run_multiworld_comparison(
            seeds=(41,), query_count=9, audit_count=5, query_budget=9
        )
        self.assertTrue(all(row.query_count <= 9 for row in result.results))
        self.assertTrue(all(row.audit_accuracy is not None for row in result.results))

    def test_invalid_benchmark_configuration_is_rejected(self):
        with self.assertRaises(ValueError):
            run_multiworld_comparison(seeds=())
        with self.assertRaises(ValueError):
            run_multiworld_comparison(query_count=1)
        with self.assertRaises(ValueError):
            run_multiworld_comparison(query_budget=13)


if __name__ == "__main__":
    unittest.main()
