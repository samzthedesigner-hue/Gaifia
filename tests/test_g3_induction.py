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


    def test_later_counterexample_invalidates_previously_acceptable_rule(self):
        from gaifia.induction import InductionSession
        session = InductionSession("grandparent")
        first = session.add_episode(
            [a("parent", "alice", "ben"), a("parent", "ben", "cara")],
            [a("grandparent", "alice", "cara")],
            [],
        )
        self.assertTrue(first.newly_acceptable_rule_ids)
        second = session.add_episode(
            [a("parent", "ben", "alice")],
            [],
            [a("grandparent", "alice", "alice")],
        )
        self.assertEqual(second.episode_number, 2)
        self.assertTrue(second.invalidated_rule_ids)
        self.assertFalse(any(item.acceptable for item in second.result.candidates))
        self.assertEqual(session.episode_count, 2)

    def test_session_rejects_contradictory_labels_across_episodes(self):
        from gaifia.induction import InductionSession
        session = InductionSession("grandparent")
        session.add_episode(
            [a("parent", "alice", "ben"), a("parent", "ben", "cara")],
            [a("grandparent", "alice", "cara")], [],
        )
        with self.assertRaises(ValueError):
            session.add_episode(
                [], [], [a("grandparent", "alice", "cara")]
            )

    def test_session_preserves_prior_examples_when_new_episode_arrives(self):
        from gaifia.induction import InductionSession
        session = InductionSession("grandparent")
        session.add_episode(
            [a("parent", "alice", "ben"), a("parent", "ben", "cara")],
            [a("grandparent", "alice", "cara")], [],
        )
        event = session.add_episode(
            [a("parent", "erin", "faye"), a("parent", "faye", "gina")],
            [a("grandparent", "erin", "gina")], [],
        )
        self.assertTrue(event.result.complete)
        self.assertTrue(any(item.acceptable for item in event.result.candidates))
        self.assertEqual(session.episode_count, 2)

    def test_session_does_not_commit_invalid_episode(self):
        from gaifia.induction import InductionSession
        session = InductionSession("grandparent")
        session.add_episode(
            [a("parent", "alice", "ben"), a("parent", "ben", "cara")],
            [a("grandparent", "alice", "cara")], [],
        )
        with self.assertRaises(ValueError):
            session.add_episode(
                [a("parent", "cara", "alice")],
                [a("grandparent", "alice", "alice")],
                [a("grandparent", "alice", "alice")],
            )
        self.assertEqual(session.episode_count, 1)


    def test_incomplete_episode_does_not_invalidate_or_commit(self):
        from gaifia.induction import InductionSession
        session = InductionSession("grandparent")
        first = session.add_episode(
            [a("parent", "alice", "ben"), a("parent", "ben", "cara")],
            [a("grandparent", "alice", "cara")], [],
        )
        self.assertTrue(first.newly_acceptable_rule_ids)
        incomplete = session.add_episode(
            [a("parent", "ben", "alice")], [],
            [a("grandparent", "alice", "alice")],
            ResourceBudget(max_candidates=0),
        )
        self.assertFalse(incomplete.committed)
        self.assertFalse(incomplete.result.complete)
        self.assertEqual(incomplete.retained_rule_ids,
                         first.newly_acceptable_rule_ids)
        self.assertEqual(incomplete.invalidated_rule_ids, ())
        self.assertEqual(session.episode_count, 1)


if __name__ == "__main__":
    unittest.main()
