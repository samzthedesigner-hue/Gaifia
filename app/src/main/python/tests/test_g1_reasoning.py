import unittest

from gaifia.core import Atom, ResourceBudget, Term, TermKind
from gaifia.reasoning import Rule, infer, query, unify


def c(name, type_name="person"):
    return Term(name, type_name=type_name)


def v(name, type_name="person"):
    return Term(name, TermKind.VARIABLE, type_name)


class G1ReasoningTests(unittest.TestCase):
    def test_unification_binds_variables(self):
        pattern = Atom("parent", (v("X"), c("cara")))
        ground = Atom("parent", (c("alice"), c("cara")))
        self.assertEqual(unify(pattern, ground), {"X": c("alice")})

    def test_repeated_variable_enforces_identity(self):
        pattern = Atom("same", (v("X"), v("X")))
        self.assertIsNone(unify(pattern, Atom("same", (c("alice"), c("ben")))))
        self.assertIsNotNone(unify(pattern, Atom("same", (c("alice"), c("alice")))))

    def test_types_are_enforced(self):
        pattern = Atom("owns", (v("X", "person"), v("Y", "object")))
        ground = Atom("owns", (c("alice"), c("car", "vehicle")))
        self.assertIsNone(unify(pattern, ground))

    def test_unsafe_rule_rejected(self):
        with self.assertRaises(ValueError):
            Rule("unsafe", Atom("p", (v("X"),)), (Atom("q", (c("a"),)),))

    def test_parent_to_grandparent_inference_and_proof(self):
        parent = lambda x, y: Atom("parent", (c(x), c(y)))
        facts = [parent("alice", "ben"), parent("ben", "cara")]
        rule = Rule("grandparent-v1",
                    Atom("grandparent", (v("X"), v("Z"))),
                    (Atom("parent", (v("X"), v("Y"))),
                     Atom("parent", (v("Y"), v("Z")))))
        result = infer(facts, [rule])
        target = Atom("grandparent", (c("alice"), c("cara")))
        self.assertTrue(result.complete)
        self.assertIn(target, result.facts)
        proof = next(p for p in result.proofs if p.conclusion == target)
        self.assertEqual(proof.rule_id, "grandparent-v1")
        self.assertEqual(len(proof.premises), 2)

    def test_query_returns_only_matches(self):
        facts = [Atom("parent", (c("alice"), c("ben"))),
                 Atom("parent", (c("ben"), c("cara")))]
        self.assertEqual(len(query(Atom("parent", (v("X"), c("cara"))), facts)), 1)

    def test_budget_exhaustion_is_explicit(self):
        facts = [Atom("parent", (c("alice"), c("ben")))]
        rule = Rule("identity", Atom("known", (v("X"),)),
                    (Atom("parent", (v("X"), v("Y"))),))
        result = infer(facts, [rule], ResourceBudget(max_steps=0))
        self.assertFalse(result.complete)
        self.assertIsNotNone(result.stop_reason)


if __name__ == "__main__":
    unittest.main()
