"""G13: active inquiry must acquire useful evidence without label leakage."""
import unittest

from gaifia.core import ResourceBudget
from gaifia.contrastive_discovery import ContrastivePair
from gaifia.active_inquiry import run_active_inquiry, select_inquiry


def q(i):
    return ContrastivePair("g13", f"left_{i}", f"right_{i}")


class G13ActiveInquiryTests(unittest.TestCase):
    def _problem(self):
        pool = tuple(q(i) for i in range(20))
        hypotheses = {
            "h0": frozenset((pool[0], pool[1])),
            "h1": frozenset((pool[0], pool[2])),
            "h2": frozenset((pool[1], pool[2])),
            "h3": frozenset((pool[0], pool[1], pool[2])),
        }
        oracle = {item: item in hypotheses["h0"] for item in pool}
        return pool, hypotheses, oracle

    def test_disagreement_selects_a_query_that_splits_hypotheses(self):
        pool, hypotheses, _ = self._problem()
        chosen = select_inquiry(hypotheses, pool, strategy="disagreement")
        self.assertIn(chosen, pool[:3])
        votes = sum(chosen in positives for positives in hypotheses.values())
        self.assertGreater(votes, 0)
        self.assertLess(votes, len(hypotheses))

    def test_disagreement_uses_only_revealed_labels(self):
        pool, hypotheses, oracle = self._problem()
        revealed = {pool[0]: oracle[pool[0]]}
        chosen = select_inquiry(hypotheses, pool, revealed, strategy="disagreement")
        self.assertNotEqual(chosen, pool[0])
        self.assertIn(chosen, pool[1:3])

    def test_disagreement_identifies_target_with_fewer_queries_than_seeded_random(self):
        pool, hypotheses, oracle = self._problem()
        active = run_active_inquiry(hypotheses, pool, oracle, strategy="disagreement", query_budget=5)
        random_runs = [
            run_active_inquiry(hypotheses, pool, oracle, strategy="random", query_budget=5, seed=seed)
            for seed in range(30)
        ]
        self.assertTrue(active.complete)
        self.assertEqual(active.surviving_hypotheses, ("h0",))
        self.assertLess(len(active.steps), sum(len(run.steps) for run in random_runs) / len(random_runs))

    def test_inconsistent_revealed_evidence_is_rejected(self):
        pool, hypotheses, _ = self._problem()
        with self.assertRaises(ValueError):
            select_inquiry(hypotheses, pool, {pool[0]: True, pool[1]: False, pool[2]: False})

    def test_budget_exhaustion_is_explicit(self):
        pool, hypotheses, oracle = self._problem()
        result = run_active_inquiry(
            hypotheses, pool, oracle, strategy="disagreement", query_budget=5,
            budget=ResourceBudget(max_candidates=0),
        )
        self.assertFalse(result.complete)
        self.assertEqual(result.steps, ())
        self.assertIn("candidate budget", result.stop_reason)

    def test_invalid_strategy_and_missing_oracle_labels_are_rejected(self):
        pool, hypotheses, oracle = self._problem()
        with self.assertRaises(ValueError):
            select_inquiry(hypotheses, pool, strategy="guess")
        with self.assertRaises(ValueError):
            run_active_inquiry(hypotheses, pool, {pool[0]: oracle[pool[0]]})


if __name__ == "__main__":
    unittest.main()
