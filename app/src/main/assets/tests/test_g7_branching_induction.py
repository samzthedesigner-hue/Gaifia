"""G7: branching relational induction and held-out transfer."""
import unittest

from gaifia.core import Atom, ResourceBudget, Term
from gaifia.chain_induction import induce_chain_rules
from gaifia.branching_induction import induce_branching_rules
from gaifia.reasoning import infer


FAMILIES = (
    ("staffing", ("has_skill", "skill_needed", "has_experience"),
     ("person", "skill", "role")),
    ("network", ("has_route", "relay_supports", "direct_link"),
     ("source", "relay", "destination")),
)


def make_atom(predicate, left, right, left_type, right_type, context):
    return Atom(predicate, (Term(left, type_name=left_type),
                            Term(right, type_name=right_type)), context)


def make_split(family, label):
    name, predicates, types = family
    first, second, third = predicates
    a_type, middle_type, b_type = types
    context = f"g7:{name}"
    lefts = [f"{name}_{label}_a{i}" for i in range(4)]
    middles = [f"{name}_{label}_m{i}" for i in range(4)]
    rights = [f"{name}_{label}_b{i}" for i in range(4)]
    facts = []
    positives = set()
    for i in range(4):
        # A positive target requires all three edges of a relational triangle.
        facts.extend((
            make_atom(first, lefts[i], middles[i], a_type, middle_type, context),
            make_atom(second, middles[i], rights[i], middle_type, b_type, context),
            make_atom(third, lefts[i], rights[i], a_type, b_type, context),
        ))
        positives.add(make_atom(f"qualified_{name}", lefts[i], rights[i],
                                a_type, b_type, context))
    # Add a chain-only decoy and a direct-relation-only decoy. Neither is
    # positive alone: the target requires the full three-edge conjunction.
    facts.append(make_atom(second, middles[0], rights[1],
                           middle_type, b_type, context))
    facts.append(make_atom(third, lefts[0], rights[3],
                           a_type, b_type, context))
    all_pairs = {
        make_atom(f"qualified_{name}", left, right, a_type, b_type, context)
        for left in lefts for right in rights
    }
    return tuple(facts), tuple(positives), tuple(all_pairs - positives), (lefts, rights)


class G7BranchingInductionTests(unittest.TestCase):
    def test_triangle_rule_discovered_and_transfers_to_disjoint_entities(self):
        for family in FAMILIES:
            training = make_split(family, "train")
            heldout = make_split(family, "heldout")
            self.assertFalse(set(training[3][0] + training[3][1]) &
                             set(heldout[3][0] + heldout[3][1]))
            target = f"qualified_{family[0]}"
            result = induce_branching_rules(
                target, training[0], training[1], training[2],
                body_length=3, max_variables=3,
                budget=ResourceBudget(max_candidates=20_000,
                                      max_steps=2_000_000),
            )
            self.assertTrue(result.complete, result.stop_reason)
            accepted = [candidate for candidate in result.candidates
                        if candidate.acceptable]
            self.assertTrue(accepted)
            self.assertEqual(len(accepted[0].rule.body), 3)
            # Triangle requires three variables; verify the learned body
            # contains exactly three distinct variables.
            body_vars = {term.name for atom in accepted[0].rule.body
                         for term in atom.arguments}
            self.assertEqual(len(body_vars), 3)
            applied = infer(heldout[0], (accepted[0].rule,))
            self.assertTrue(applied.complete)
            predicted = {atom for atom in applied.facts
                         if atom.predicate == target}
            self.assertEqual(predicted, set(heldout[1]))

    def test_linear_chain_learner_cannot_fit_triangle_condition(self):
        family = FAMILIES[0]
        training = make_split(family, "train")
        result = induce_chain_rules(
            f"qualified_{family[0]}", training[0], training[1], training[2],
            min_body_length=2, max_body_length=3,
            budget=ResourceBudget(max_candidates=20_000,
                                  max_steps=2_000_000),
        )
        self.assertTrue(result.complete, result.stop_reason)
        self.assertFalse(any(candidate.acceptable for candidate in result.candidates))

    def test_disconnected_patterns_are_not_proposed(self):
        family = FAMILIES[0]
        training = make_split(family, "train")
        result = induce_branching_rules(
            f"qualified_{family[0]}", training[0], training[1], training[2],
            body_length=3, max_variables=4,
            budget=ResourceBudget(max_candidates=20_000,
                                  max_steps=2_000_000),
        )
        self.assertTrue(result.complete, result.stop_reason)
        for candidate in result.candidates:
            atoms = candidate.rule.body
            parent = {}
            def find(x):
                parent.setdefault(x, x)
                if parent[x] != x:
                    parent[x] = find(parent[x])
                return parent[x]
            for atom in atoms:
                left, right = (term.name for term in atom.arguments)
                parent.setdefault(left, left)
                parent.setdefault(right, right)
                a, b = find(left), find(right)
                parent[a] = b
            self.assertEqual(len({find(x) for x in parent}), 1)

    def test_budget_exhaustion_is_explicit(self):
        family = FAMILIES[1]
        training = make_split(family, "train")
        result = induce_branching_rules(
            f"qualified_{family[0]}", training[0], training[1], training[2],
            body_length=3, max_variables=3,
            budget=ResourceBudget(max_candidates=0),
        )
        self.assertFalse(result.complete)
        self.assertIsNotNone(result.stop_reason)


if __name__ == "__main__":
    unittest.main()
