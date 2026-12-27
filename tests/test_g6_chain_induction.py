"""G6: variable-length chain discovery and out-of-split transfer."""
import unittest

from gaifia.core import Atom, ResourceBudget, Term
from gaifia.induction import induce_two_link_rules
from gaifia.chain_induction import induce_chain_rules
from gaifia.reasoning import infer


FAMILIES = (
    ("supply", "precedes", "stage"),
    ("network", "routes_to", "node"),
)


def atom(predicate, left, right, kind, context):
    return Atom(predicate, (Term(left, type_name=kind),
                            Term(right, type_name=kind)), context)


def split(family, label):
    name, relation, kind = family
    context = f"g6:{name}"
    nodes = [f"{name}_{label}_{i}" for i in range(7)]
    facts = tuple(atom(relation, nodes[i], nodes[i + +1], kind, context)
                  for i in range(6))
    positives = {
        atom(f"result_{name}", nodes[i], nodes[i + 3], kind, context)
        for i in range(4)
    }
    all_pairs = {
        atom(f"result_{name}", left, right, kind, context)
        for left in nodes for right in nodes
    }
    return facts, tuple(sorted(positives, key=repr)), tuple(
        sorted(all_pairs - positives, key=repr)), nodes


class G6ChainInductionTests(unittest.TestCase):
    def test_three_link_rule_discovered_and_transfers_to_disjoint_entities(self):
        for family in FAMILIES:
            train = split(family, "train")
            heldout = split(family, "heldout")
            self.assertFalse(set(train[3]) & set(heldout[3]))
            target = f"result_{family[0]}"
            budget = ResourceBudget(max_candidates=20_000,
                                    max_steps=2_000_000)
            result = induce_chain_rules(target, train[0], train[1], train[2],
                                        max_body_length=3, budget=budget)
            self.assertTrue(result.complete, result.stop_reason)
            accepted = [item for item in result.candidates if item.acceptable]
            self.assertTrue(accepted)
            self.assertEqual(len(accepted[0].rule.body), 3)
            applied = infer(heldout[0], (accepted[0].rule,))
            self.assertTrue(applied.complete)
            predicted = {a for a in applied.facts if a.predicate == target}
            self.assertEqual(predicted, set(heldout[1]))

    def test_two_link_g3_cannot_fit_three_link_training_labels(self):
        family = FAMILIES[0]
        facts, positives, negatives, _ = split(family, "train")
        old = induce_two_link_rules(f"result_{family[0]}", facts,
                                    positives, negatives,
                                    ResourceBudget(max_candidates=20_000,
                                                   max_steps=2_000_000))
        self.assertTrue(old.complete, old.stop_reason)
        self.assertFalse(any(item.acceptable for item in old.candidates))

    def test_shortest_exact_rule_is_preferred_when_available(self):
        family = FAMILIES[0]
        facts, positives, negatives, _ = split(family, "train")
        # Add a direct two-link relation family that exactly encodes the same
        # target; the learner must prefer it over longer fitting hypotheses.
        augmented = list(facts)
        nodes = [f"{family[0]}_train_{i}" for i in range(7)]
        for i in range(5):
            augmented.append(atom("shortcut", nodes[i], nodes[i + 2],
                                  family[2], f"g6:{family[0]}"))
        result = induce_chain_rules(
            f"result_{family[0]}", augmented, positives, negatives,
            max_body_length=3,
            budget=ResourceBudget(max_candidates=20_000,
                                  max_steps=2_000_000),
        )
        self.assertTrue(result.complete, result.stop_reason)
        accepted = [item for item in result.candidates if item.acceptable]
        self.assertTrue(accepted)
        self.assertEqual(len(accepted[0].rule.body), 2)

    def test_budget_exhaustion_is_explicit_and_not_a_complete_result(self):
        family = FAMILIES[1]
        facts, positives, negatives, _ = split(family, "train")
        result = induce_chain_rules(
            f"result_{family[0]}", facts, positives, negatives,
            max_body_length=3,
            budget=ResourceBudget(max_candidates=0),
        )
        self.assertFalse(result.complete)
        self.assertIsNotNone(result.stop_reason)


if __name__ == "__main__":
    unittest.main()
