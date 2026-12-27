"""G20 tests for adverse evidence and paired experiments."""
import unittest

from gaifia.active_inquiry import select_inquiry
from gaifia.contrastive_discovery import ContrastivePair
from gaifia.g20_adversarial_inquiry import (
    DEFAULT_CONDITIONS, G20Condition, run_g20_experiments,
)


class G20AdversarialInquiryTests(unittest.TestCase):
    def test_selector_excludes_previously_asked_missing_queries(self):
        pool = tuple(ContrastivePair("g20", f"l{i}", f"r{i}") for i in range(4))
        hypotheses = {"a": frozenset((pool[0], pool[1])),
                      "b": frozenset((pool[2], pool[3]))}
        selected = select_inquiry(
            hypotheses, pool, {}, asked_queries=(pool[0], pool[1]),
            strategy="disagreement",
        )
        self.assertNotIn(selected, (pool[0], pool[1]))

    def test_repeated_noisy_observations_can_be_contradictory(self):
        condition = G20Condition("repeats", noise_rate=0.5, repeat_count=4)
        result = run_g20_experiments(
            seeds=(1, 2, 3), conditions=(condition,),
            train_items=8, audit_items=4, query_budget=20,
        )
        rows = [r for r in result.results if r.strategy == "disagreement"]
        self.assertTrue(any(r.contradictory_groups > 0 for r in rows))

    def test_missingness_is_recorded_not_converted_to_negative(self):
        condition = G20Condition("all_missing", missing_rate=1.0)
        result = run_g20_experiments(
            seeds=(4,), conditions=(condition,), train_items=4,
            audit_items=3, query_budget=4,
        )
        self.assertEqual(result.results[0].missing_count, 4)
        self.assertFalse(result.results[0].selected)

    def test_clean_in_set_world_can_pass_independent_audit(self):
        condition = G20Condition("clean_audit")
        result = run_g20_experiments(
            seeds=tuple(range(12)), conditions=(condition,),
            train_items=12, audit_items=8, query_budget=24,
        )
        self.assertTrue(any(r.adequate for r in result.results))

    def test_misspecified_candidates_do_not_force_a_winner(self):
        condition = G20Condition("misspecified", include_target=False)
        result = run_g20_experiments(
            seeds=tuple(range(8)), conditions=(condition,),
            train_items=8, audit_items=6, query_budget=16,
        )
        self.assertTrue(all(not r.selected for r in result.results))

    def test_paired_results_are_reproducible_and_cover_all_conditions(self):
        first = run_g20_experiments(seeds=(7, 9), conditions=DEFAULT_CONDITIONS[:2])
        second = run_g20_experiments(seeds=(7, 9), conditions=DEFAULT_CONDITIONS[:2])
        self.assertEqual(first, second)
        self.assertEqual(len(first.results), 8)
        self.assertEqual({r.strategy for r in first.results}, {"disagreement", "random"})

    def test_invalid_rates_are_rejected(self):
        with self.assertRaises(ValueError):
            run_g20_experiments(conditions=(G20Condition("bad", noise_rate=1.1),))


if __name__ == "__main__":
    unittest.main()
