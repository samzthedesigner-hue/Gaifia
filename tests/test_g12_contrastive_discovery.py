"""G12: contrastive abstraction usefulness tests."""
import unittest

from gaifia.core import Atom, ResourceBudget, Term
from gaifia.contrastive_discovery import (
    ContrastivePair, evaluate_contrastive_motifs,
)


def a(pred, x, y, xt="source", yt="hub", ctx="g12"):
    return Atom(pred, (Term(x, type_name=xt), Term(y, type_name=yt)), ctx)


class G12ContrastiveDiscoveryTests(unittest.TestCase):
    def _observations(self):
        facts = []
        positives = []
        negatives = []
        # A lower-frequency motif predicts every labelled positive.
        for i in range(3):
            s, m, d = f"good_s{i}", f"good_m{i}", f"good_d{i}"
            facts.extend((
                a("opaque_a", s, m),
                a("opaque_b", m, d, "hub", "destination"),
            ))
            positives.append(ContrastivePair("g12", s, d))
        # A more frequent but irrelevant motif predicts only labelled negatives.
        for i in range(5):
            s, m, d = f"noise_s{i}", f"noise_m{i}", f"noise_d{i}"
            facts.extend((
                a("opaque_c", s, m),
                a("opaque_d", m, d, "hub", "destination"),
            ))
            negatives.append(ContrastivePair("g12", s, d))
        return facts, positives, negatives

    def test_contrastive_evidence_beats_frequency_only_ranking(self):
        facts, positives, negatives = self._observations()
        result = evaluate_contrastive_motifs(
            facts, positives, negatives, min_support=2,
            min_precision=1.0, min_recall=1.0,
        )
        self.assertTrue(result.complete, result.stop_reason)
        self.assertIsNotNone(result.selected)
        self.assertEqual(result.selected.proposal.source_predicates,
                         ("opaque_a", "opaque_b"))
        self.assertEqual(result.selected.f1, 1.0)
        frequency_winner = max(result.scores, key=lambda s: s.proposal.support)
        self.assertEqual(frequency_winner.proposal.source_predicates,
                         ("opaque_c", "opaque_d"))
        self.assertFalse(frequency_winner.eligible)

    def test_counterexample_revises_candidate_score(self):
        facts, positives, negatives = self._observations()
        initial = evaluate_contrastive_motifs(
            facts, positives, negatives, min_support=2,
            min_precision=1.0, min_recall=1.0,
        )
        self.assertIsNotNone(initial.selected)
        # A later episode adds a new observed path and labels its endpoints negative.
        revised_facts = facts + [
            a("opaque_a", "good_s3", "good_m3"),
            a("opaque_b", "good_m3", "good_d3", "hub", "destination"),
        ]
        revised_negatives = negatives + [ContrastivePair("g12", "good_s3", "good_d3")]
        revised = evaluate_contrastive_motifs(
            revised_facts, positives, revised_negatives, min_support=2,
            min_precision=1.0, min_recall=1.0,
        )
        self.assertTrue(revised.complete)
        self.assertIsNone(revised.selected)
        revised_score = next(
            s for s in revised.scores
            if s.proposal.source_predicates == ("opaque_a", "opaque_b")
        )
        self.assertEqual(revised_score.false_positives, 1)
        self.assertFalse(revised_score.eligible)

    def test_overlapping_positive_and_negative_labels_rejected(self):
        pair = ContrastivePair("g12", "s", "d")
        with self.assertRaises(ValueError):
            evaluate_contrastive_motifs((), (pair,), (pair,))

    def test_budget_exhaustion_returns_no_partial_scores_or_winner(self):
        facts, positives, negatives = self._observations()
        result = evaluate_contrastive_motifs(
            facts, positives, negatives, min_support=2,
            budget=ResourceBudget(max_steps=1000, max_candidates=0),
        )
        self.assertFalse(result.complete)
        self.assertEqual(result.scores, ())
        self.assertIsNone(result.selected)

    def test_no_positive_evidence_never_promotes_a_frequent_pattern(self):
        facts, _, negatives = self._observations()
        result = evaluate_contrastive_motifs(
            facts, (), negatives, min_support=2,
        )
        self.assertTrue(result.complete)
        self.assertIsNone(result.selected)
        self.assertTrue(all(not score.eligible for score in result.scores))


if __name__ == "__main__":
    unittest.main()
