import unittest

from gaifia.core import Atom, ResourceBudget, Term, TermKind
from gaifia.induction import induce_two_link_rules


def c(name, kind="person"):
    return Term(name, type_name=kind)


def v(name, kind="person"):
    return Term(name, TermKind.VARIABLE, kind)


def a(predicate, left, right):
    return Atom(predicate, (c(left), c(right)))


class G3InductionTests(unittest.TestCase):
    def curriculum(self):
        facts = [
            a("parent", "alice", "ben"),
            a("parent", "ben", "cara"),
            a("parent", "ben", "dan"),
            a("parent", "erin", "faye"),
            a("parent", "faye", "gina"),
            a("colleague", "alice", "erin"),
            a("colleague", "ben", "faye"),
        ]
        positives = [a("grandparent", "alice", "cara"),
                     a("grandparent", "alice", "dan"),
                     a("grandparent", "erin", "gina")]
        negatives = [a("grandparent", "ben", "cara"),
                     a("grandparent", "alice", "gina"),
                     a("grandparent", "cara", "alice")]
        return facts, positives, negatives

    def test_induces_composition_from_examples(self):
        facts, positives, negatives = self.curriculum()
        result = induce_two_link_rules("grandparent", facts, positives, negatives)
        self.assertTrue(result.complete)
        acceptable = [x for x in result.candidates if x.acceptable]
        self.assertTrue(acceptable)
        self.assertEqual(acceptable[0].rule.body[0].predicate, "parent")
        self.assertEqual(acceptable[0].rule.body[1].predicate, "parent")

    def test_held_out_entities_transfer_without_target_labels(self):
        facts, positives, negatives = self.curriculum()
        result = induce_two_link_rules("grandparent", facts, positives, negatives)
        candidate = next(x for x in result.candidates if x.acceptable)
        from gaifia.reasoning import infer
        new_facts = facts + [a("parent", "harry", "ian"),
                             a("parent", "ian", "jane")]
        applied = infer(new_facts, (candidate.rule,))
        self.assertIn(a("grandparent", "harry", "jane"), applied.facts)

    def test_counterexample_rejects_overgeneral_candidate(self):
        facts, positives, negatives = self.curriculum()
        result = induce_two_link_rules("grandparent", facts, positives, negatives)
        self.assertTrue(any(x.covered_negative > 0 for x in result.candidates))
        self.assertTrue(any(x.acceptable for x in result.candidates))

    def test_target_label_leakage_is_rejected(self):
        facts, positives, negatives = self.curriculum()
        with self.assertRaises(ValueError):
            induce_two_link_rules("grandparent", facts + positives, positives, negatives)

    def test_candidate_budget_exhaustion_is_explicit(self):
        facts, positives, negatives = self.curriculum()
        result = induce_two_link_rules(
            "grandparent", facts, positives, negatives,
            ResourceBudget(max_candidates=0))
        self.assertFalse(result.complete)
        self.assertIsNotNone(result.stop_reason)

    def test_requires_positive_examples(self):
        facts, _, negatives = self.curriculum()
        with self.assertRaises(ValueError):
            induce_two_link_rules("grandparent", facts, [], negatives)


if __name__ == "__main__":
    unittest.main()
