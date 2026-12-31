"""G9: common-substructure intermediate relation invention tests."""
import unittest

from gaifia.chain_induction import induce_chain_rules
from gaifia.core import Atom, ResourceBudget, Term
from gaifia.reasoning import infer
from gaifia.representation_invention import invent_shared_intermediate_relation


def atom(predicate, left, right, left_type, right_type, context):
    return Atom(predicate, (Term(left, type_name=left_type),
                            Term(right, type_name=right_type)), context)


def task_family(label, names, types):
    context = "g9:shared-semantics"
    first, second, suffix_a, suffix_b, target_a, target_b = names
    left_type, middle_type, bridge_type, out_a_type, out_b_type = types

    def make_split(split):
        facts = []
        positives_a, positives_b = [], []
        lefts = [f"{label}_{split}_x{i}" for i in range(4)]
        middles = [f"{label}_{split}_m{i}" for i in range(4)]
        bridges = [f"{label}_{split}_r{i}" for i in range(4)]
        outs_a = [f"{label}_{split}_a{i}" for i in range(4)]
        outs_b = [f"{label}_{split}_b{i}" for i in range(4)]
        for i in range(4):
            facts.extend((
                atom(first, lefts[i], middles[i], left_type, middle_type, context),
                atom(second, middles[i], bridges[i], middle_type, bridge_type, context),
                atom(suffix_a, bridges[i], outs_a[i], bridge_type, out_a_type, context),
                atom(suffix_b, bridges[i], outs_b[i], bridge_type, out_b_type, context),
            ))
            positives_a.append(atom(target_a, lefts[i], outs_a[i],
                                    left_type, out_a_type, context))
            positives_b.append(atom(target_b, lefts[i], outs_b[i],
                                    left_type, out_b_type, context))
        all_a = {atom(target_a, x, y, left_type, out_a_type, context)
                 for x in lefts for y in outs_a}
        all_b = {atom(target_b, x, y, left_type, out_b_type, context)
                 for x in lefts for y in outs_b}
        return (tuple(facts), tuple(positives_a), tuple(all_a - set(positives_a)),
                tuple(positives_b), tuple(all_b - set(positives_b)))

    return make_split("train"), make_split("heldout")


class G9IntermediateInventionTests(unittest.TestCase):
    def budget(self):
        return ResourceBudget(max_candidates=20_000,
                              max_steps=2_000_000,
                              max_wall_seconds=20.0)

    def learn_pair(self, training, names):
        facts, positives_a, negatives_a, positives_b, negatives_b = training
        target_a, target_b = names[4], names[5]
        learned = []
        for target, positives, negatives in (
            (target_a, positives_a, negatives_a),
            (target_b, positives_b, negatives_b),
        ):
            result = induce_chain_rules(
                target, facts, positives, negatives,
                min_body_length=2, max_body_length=3,
                budget=self.budget(),
            )
            self.assertTrue(result.complete, result.stop_reason)
            exact = [candidate for candidate in result.candidates
                     if candidate.acceptable]
            self.assertTrue(exact, f"no exact chain candidate for {target}")
            learned.append(exact[0].rule)
        return learned

    def test_invents_and_reuses_common_intermediate_relation(self):
        names = ("first_link", "second_link", "finish_a", "finish_b",
                 "target_a", "target_b")
        training, _ = task_family(
            "staff", names, ("person", "team", "unit", "role_a", "role_b")
        )
        learned = self.learn_pair(training, names)
        result = invent_shared_intermediate_relation(
            learned, budget=self.budget()
        )
        self.assertTrue(result.complete, result.stop_reason)
        self.assertTrue(result.invented)
        self.assertEqual(result.shared_prefix_length, 2)
        self.assertEqual(len(result.rewritten_rules), 2)
        self.assertTrue(result.definition_rule.head.predicate.startswith(
            "g9_intermediate_"
        ))
        self.assertEqual(
            result.rewritten_rules[0].body[0].predicate,
            result.rewritten_rules[1].body[0].predicate,
        )
        self.assertEqual(len(result.rewritten_rules[0].body), 2)
        self.assertEqual(len(result.rewritten_rules[1].body), 2)

    def test_invented_relation_transfers_to_heldout_entities(self):
        names = ("first_link", "second_link", "finish_a", "finish_b",
                 "target_a", "target_b")
        training, heldout = task_family(
            "staff", names, ("person", "team", "unit", "role_a", "role_b")
        )
        learned = self.learn_pair(training, names)
        invention = invent_shared_intermediate_relation(learned, budget=self.budget())
        self.assertTrue(invention.invented, invention.stop_reason)
        facts, positives_a, _, positives_b, _ = heldout
        evaluated = infer(
            facts, (invention.definition_rule, *invention.rewritten_rules),
            self.budget(),
        )
        self.assertTrue(evaluated.complete, evaluated.stop_reason)
        derived = set(evaluated.facts)
        self.assertTrue(set(positives_a).issubset(derived))
        self.assertTrue(set(positives_b).issubset(derived))
        self.assertEqual(
            {a for a in derived if a.predicate == names[4]}, set(positives_a)
        )
        self.assertEqual(
            {a for a in derived if a.predicate == names[5]}, set(positives_b)
        )

    def test_same_invention_mechanism_works_in_second_typed_domain(self):
        names = ("feeds_into", "routes_through", "reaches_lab", "reaches_store",
                 "lab_access", "store_access")
        training, heldout = task_family(
            "network", names, ("device", "router", "gateway", "lab", "store")
        )
        learned = self.learn_pair(training, names)
        invention = invent_shared_intermediate_relation(learned, budget=self.budget())
        self.assertTrue(invention.invented, invention.stop_reason)
        facts, pos_a, _, pos_b, _ = heldout
        result = infer(facts, (invention.definition_rule, *invention.rewritten_rules),
                       self.budget())
        self.assertTrue(result.complete, result.stop_reason)
        derived = set(result.facts)
        self.assertTrue(set(pos_a).issubset(derived))
        self.assertTrue(set(pos_b).issubset(derived))

    def test_unshared_rules_do_not_force_an_invention(self):
        from gaifia.reasoning import Rule
        x, y, z = (Term("X", type_name="node"),
                   Term("Y", type_name="node"),
                   Term("Z", type_name="node"))
        a = Rule("a", Atom("target_a", (x, z), "ctx"),
                 (Atom("left_a", (x, y), "ctx"),
                  Atom("right_a", (y, z), "ctx")))
        b = Rule("b", Atom("target_b", (x, z), "ctx"),
                 (Atom("left_b", (x, y), "ctx"),
                  Atom("right_b", (y, z), "ctx")))
        result = invent_shared_intermediate_relation((a, b), budget=self.budget())
        self.assertTrue(result.complete)
        self.assertFalse(result.invented)
        self.assertIsNone(result.definition_rule)

    def test_budget_exhaustion_is_explicit(self):
        names = ("first_link", "second_link", "finish_a", "finish_b",
                 "target_a", "target_b")
        training, _ = task_family(
            "staff", names, ("person", "team", "unit", "role_a", "role_b")
        )
        learned = self.learn_pair(training, names)
        result = invent_shared_intermediate_relation(
            learned, budget=ResourceBudget(max_candidates=0)
        )
        self.assertFalse(result.complete)
        self.assertFalse(result.invented)
        self.assertIsNone(result.definition_rule)


if __name__ == "__main__":
    unittest.main()
