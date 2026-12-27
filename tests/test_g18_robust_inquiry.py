"""G18 tests: missing evidence, held-out adequacy and bounded uncertainty."""
import unittest

from gaifia.contrastive_discovery import ContrastivePair
from gaifia.core import ResourceBudget
from gaifia.robust_inquiry import run_robust_inquiry


def q(i):
    return ContrastivePair("g18", f"l{i}", f"r{i}")


class G18RobustInquiryTests(unittest.TestCase):
    def setUp(self):
        self.pool = tuple(q(i) for i in range(6))
        self.hypotheses = {
            "target": frozenset((self.pool[0], self.pool[1])),
            "alternative": frozenset((self.pool[2], self.pool[3])),
        }
        self.responses = {item: item in self.hypotheses["target"] for item in self.pool}

    def test_missing_answer_is_not_treated_as_negative(self):
        responses = dict(self.responses)
        responses[self.pool[0]] = None
        result = run_robust_inquiry(
            self.hypotheses, self.pool, responses, query_budget=1
        )
        self.assertEqual(result.missing_responses, 1)
        self.assertEqual(result.steps[0][1], None)
        self.assertEqual(result.surviving_hypotheses, ("alternative", "target"))

    def test_audit_set_is_separate_and_can_reject_shifted_candidate(self):
        audit = {q(20): True, q(21): True}
        result = run_robust_inquiry(
            self.hypotheses, self.pool, self.responses,
            audit_labels=audit, query_budget=4, min_audit_accuracy=1.0
        )
        self.assertEqual(result.selected_hypothesis, "target")
        self.assertEqual(result.audit_accuracy, 0.0)
        self.assertFalse(result.adequate)

    def test_misspecified_hypothesis_set_stays_unresolved_after_audit(self):
        wrong = {"wrong": frozenset((self.pool[4],))}
        result = run_robust_inquiry(
            wrong, self.pool, self.responses,
            audit_labels={q(30): True, q(31): True},
            query_budget=4, min_audit_accuracy=1.0
        )
        self.assertIsNone(result.selected_hypothesis)
        self.assertFalse(result.adequate)

    def test_budget_exhaustion_never_selects_a_winner(self):
        result = run_robust_inquiry(
            self.hypotheses, self.pool, self.responses, query_budget=4,
            budget=ResourceBudget(max_candidates=0),
        )
        self.assertFalse(result.complete)
        self.assertIsNone(result.selected_hypothesis)

    def test_invalid_or_incomplete_response_map_rejected(self):
        with self.assertRaises(ValueError):
            run_robust_inquiry(self.hypotheses, self.pool, {}, query_budget=2)
        with self.assertRaises(ValueError):
            run_robust_inquiry(self.hypotheses, self.pool, self.responses,
                               min_audit_accuracy=2.0)


if __name__ == "__main__":
    unittest.main()
