"""G11: observation-first relational motif discovery tests."""
import unittest

from gaifia.core import Atom, ResourceBudget, Term
from gaifia.reasoning import infer
from gaifia.motif_discovery import discover_recurrent_motifs


def a(pred, x, y, xt, yt, ctx="g11"):
    return Atom(pred, (Term(x, type_name=xt), Term(y, type_name=yt)), ctx)


class G11MotifDiscoveryTests(unittest.TestCase):
    def test_discovers_repeated_path_without_target_rules_or_task_names(self):
        facts = []
        for i in range(5):
            facts.extend((
                a("rel_alpha", f"source{i}", f"middle{i}", "source", "hub"),
                a("rel_beta", f"middle{i}", f"destination{i}", "hub", "destination"),
            ))
        result = discover_recurrent_motifs(facts, min_support=3)
        self.assertTrue(result.complete, result.stop_reason)
        self.assertTrue(result.proposals)
        best = result.proposals[0]
        self.assertEqual(best.support, 5)
        self.assertEqual(best.source_predicates, ("rel_alpha", "rel_beta"))
        self.assertTrue(best.definition.head.predicate.startswith("g11_motif_"))

    def test_discovered_abstraction_executes_on_new_observations(self):
        train = []
        heldout = []
        for i in range(4):
            train.extend((
                a("connects_a", f"s{i}", f"h{i}", "device", "relay"),
                a("connects_b", f"h{i}", f"d{i}", "relay", "site"),
            ))
        for i in range(3):
            heldout.extend((
                a("connects_a", f"new_s{i}", f"new_h{i}", "device", "relay"),
                a("connects_b", f"new_h{i}", f"new_d{i}", "relay", "site"),
            ))
        proposals = discover_recurrent_motifs(train, min_support=3)
        self.assertTrue(proposals.proposals)
        rule = proposals.proposals[0].definition
        evaluated = infer(heldout, (rule,), ResourceBudget(max_steps=10000))
        self.assertTrue(evaluated.complete, evaluated.stop_reason)
        derived = {f for f in evaluated.facts if f.predicate == rule.head.predicate}
        self.assertEqual(len(derived), 3)

    def test_does_not_propose_rare_patterns(self):
        facts = (
            a("one", "a", "b", "x", "m"),
            a("two", "b", "c", "m", "y"),
        )
        result = discover_recurrent_motifs(facts, min_support=2)
        self.assertTrue(result.complete)
        self.assertEqual(result.proposals, ())

    def test_budget_exhaustion_returns_no_partial_proposals(self):
        facts = []
        for i in range(4):
            facts.extend((
                a("first", f"x{i}", f"m{i}", "x", "m"),
                a("second", f"m{i}", f"z{i}", "m", "z"),
            ))
        result = discover_recurrent_motifs(
            facts, min_support=2,
            budget=ResourceBudget(max_steps=1000, max_candidates=0),
        )
        self.assertFalse(result.complete)
        self.assertEqual(result.proposals, ())


if __name__ == "__main__":
    unittest.main()
