"""G10: controlled abstraction efficiency and semantic equivalence tests."""
import unittest

from gaifia.core import Atom, Term
from gaifia.reasoning import Rule
from gaifia.abstraction_evaluation import evaluate_abstraction_efficiency


def v(name, kind):
    from gaifia.core import TermKind
    return Term(name, kind=TermKind.VARIABLE, type_name=kind)


def c(name, kind):
    return Term(name, type_name=kind)


def build_workload(target_count=6, entity_count=18):
    context = "g10:shared-context"
    x, y, z, w = v("X", "person"), v("Y", "team"), v("Z", "unit"), None
    facts = []
    for i in range(entity_count):
        facts.append(Atom("member_of", (c(f"p{i}", "person"), c(f"t{i}", "team")), context))
        facts.append(Atom("routes_to", (c(f"t{i}", "team"), c(f"u{i}", "unit")), context))
        for target in range(target_count):
            facts.append(Atom(f"finishes_{target}", (
                c(f"u{i}", "unit"), c(f"o{target}_{i}", f"out{target}")
            ), context))
    rules = []
    for target in range(target_count):
        out = v("W", f"out{target}")
        rules.append(Rule(
            f"target-{target}",
            Atom(f"reached_{target}", (x, out), context),
            (
                Atom("member_of", (x, y), context),
                Atom("routes_to", (y, z), context),
                Atom(f"finishes_{target}", (z, out), context),
            ),
        ))
    return tuple(facts), tuple(rules)


class G10AbstractionEfficiencyTests(unittest.TestCase):
    def test_factoring_preserves_closure_and_reduces_join_attempts(self):
        facts, rules = build_workload(target_count=6, entity_count=18)
        result = evaluate_abstraction_efficiency(facts, rules)
        self.assertTrue(result.complete, result.stop_reason)
        self.assertTrue(result.equivalent)
        self.assertEqual(result.rewritten_rule_count, 6)
        self.assertEqual(result.shared_prefix_length, 2)
        self.assertGreater(result.baseline_derived, 0)
        self.assertEqual(result.baseline_derived, result.factored_derived)
        self.assertGreater(result.steps_saved, 0)
        self.assertGreater(result.savings_fraction, 0.05)

    def test_benefit_increases_with_more_reusing_procedures(self):
        small_facts, small_rules = build_workload(target_count=2, entity_count=12)
        large_facts, large_rules = build_workload(target_count=8, entity_count=12)
        small = evaluate_abstraction_efficiency(small_facts, small_rules)
        large = evaluate_abstraction_efficiency(large_facts, large_rules)
        self.assertTrue(small.complete and small.equivalent, small.stop_reason)
        self.assertTrue(large.complete and large.equivalent, large.stop_reason)
        self.assertGreater(large.steps_saved, small.steps_saved)

    def test_abstraction_overhead_is_not_hidden_when_no_sharing_exists(self):
        facts, rules = build_workload(target_count=1, entity_count=8)
        result = evaluate_abstraction_efficiency(facts, rules)
        self.assertFalse(result.complete)
        self.assertFalse(result.equivalent)
        self.assertIn("at least two", result.stop_reason)

    def test_budget_exhaustion_does_not_report_efficiency_win(self):
        facts, rules = build_workload(target_count=5, entity_count=12)
        result = evaluate_abstraction_efficiency(
            facts, rules, max_steps=0, max_candidates=0
        )
        self.assertFalse(result.complete)
        self.assertFalse(result.equivalent)


if __name__ == "__main__":
    unittest.main()
