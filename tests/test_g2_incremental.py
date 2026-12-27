import itertools
import unittest

from gaifia.core import Atom, ResourceBudget, Term, TermKind
from gaifia.incremental import infer_semi_naive
from gaifia.reasoning import Rule, infer


def c(name):
    return Term(name, type_name="person")


def v(name):
    return Term(name, TermKind.VARIABLE, "person")


def atom(predicate, *names):
    return Atom(predicate, tuple(c(name) for name in names))


def transitive_rules():
    return [
        Rule("path-direct", Atom("path", (v("X"), v("Y"))),
             (Atom("edge", (v("X"), v("Y"))),)),
        Rule("path-step", Atom("path", (v("X"), v("Z"))),
             (Atom("path", (v("X"), v("Y"))),
              Atom("edge", (v("Y"), v("Z"))))),
    ]


class G2IncrementalTests(unittest.TestCase):
    def test_matches_naive_on_transitive_closure(self):
        facts = [atom("edge", "a", "b"), atom("edge", "b", "c"),
                 atom("edge", "c", "d"), atom("edge", "a", "e")]
        rules = transitive_rules()
        self.assertEqual(infer(facts, rules).facts,
                         infer_semi_naive(facts, rules).facts)

    def test_rule_and_fact_order_invariance(self):
        facts = [atom("edge", "a", "b"), atom("edge", "b", "c"),
                 atom("edge", "c", "d")]
        rules = transitive_rules()
        expected = infer_semi_naive(facts, rules).facts
        for permuted_facts in (facts[::-1], facts[1:] + facts[:1]):
            for permuted_rules in (rules[::-1],):
                self.assertEqual(expected,
                    infer_semi_naive(permuted_facts, permuted_rules).facts)

    def test_multi_rule_chain(self):
        facts = [atom("seed", "a")]
        rules = [
            Rule("r1", Atom("middle", (v("X"),)), (Atom("seed", (v("X"),)),)),
            Rule("r2", Atom("goal", (v("X"),)), (Atom("middle", (v("X"),)),)),
        ]
        result = infer_semi_naive(facts, rules)
        self.assertIn(atom("goal", "a"), result.facts)
        self.assertTrue(result.complete)

    def test_duplicate_derivations_do_not_duplicate_facts(self):
        facts = [atom("edge", "a", "b")]
        rules = [
            Rule("p1", Atom("reach", (v("X"), v("Y"))),
                 (Atom("edge", (v("X"), v("Y"))),)),
            Rule("p2", Atom("reach", (v("X"), v("Y"))),
                 (Atom("edge", (v("X"), v("Y"))),)),
        ]
        result = infer_semi_naive(facts, rules)
        self.assertEqual(sum(1 for x in result.facts if x == atom("reach", "a", "b")), 1)

    def test_delta_evaluation_reduces_join_work_on_chain(self):
        facts = [atom("edge", f"n{i}", f"n{i+1}") for i in range(9)]
        rules = transitive_rules()
        naive_budget = ResourceBudget(max_steps=500000, max_candidates=500000,
                                      max_wall_seconds=10)
        delta_budget = ResourceBudget(max_steps=500000, max_candidates=500000,
                                      max_wall_seconds=10)
        naive = infer(facts, rules, naive_budget)
        delta = infer_semi_naive(facts, rules, delta_budget)
        self.assertTrue(naive.complete)
        self.assertTrue(delta.complete)
        self.assertEqual(naive.facts, delta.facts)
        self.assertLess(delta_budget.steps_used, naive_budget.steps_used)

    def test_budget_exhaustion_is_explicit(self):
        result = infer_semi_naive(
            [atom("edge", "a", "b")], transitive_rules(),
            ResourceBudget(max_steps=0))
        self.assertFalse(result.complete)
        self.assertIsNotNone(result.stop_reason)

    def test_generated_small_graphs_match_naive_oracle(self):
        nodes = ("a", "b", "c", "d")
        all_edges = list(itertools.combinations(nodes, 2))
        rules = transitive_rules()
        for mask in range(1 << len(all_edges)):
            facts = [atom("edge", *edge) for i, edge in enumerate(all_edges)
                     if mask & (1 << i)]
            naive = infer(facts, rules, ResourceBudget(max_steps=200000,
                         max_candidates=200000, max_wall_seconds=5))
            semi = infer_semi_naive(facts, rules, ResourceBudget(max_steps=200000,
                         max_candidates=200000, max_wall_seconds=5))
            self.assertTrue(naive.complete)
            self.assertTrue(semi.complete)
            self.assertEqual(naive.facts, semi.facts, msg=f"edge mask {mask}")


if __name__ == "__main__":
    unittest.main()
