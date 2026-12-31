"G42 cross-domain relational concept alignment tests."
import unittest
from gaifia.core import Atom, ResourceBudget, Term, TermKind
from gaifia.reasoning import Rule
from gaifia.concept_alignment import discover_shared_relational_concept

def rule(rule_id, head, body, types, context):
    variables = {name: Term(name, kind=TermKind.VARIABLE, type_name=types[i])
                 for i, name in enumerate(("X", "Y", "Z"))}
    return Rule(rule_id, Atom(head, (variables["X"], variables["Z"]), context),
        tuple(Atom(name, tuple(variables[v] for v in args), context)
              for name, args in body))

class G42ConceptAlignmentTests(unittest.TestCase):
    def test_aligns_different_domains(self):
        a = rule("a", "can_access_lab", (("member_of", ("X","Y")),
            ("assigned_to", ("Y","Z"))), ("person","team","facility"), "people")
        b = rule("b", "device_reaches_service", (("connected_to", ("X","Y")),
            ("routes_to", ("Y","Z"))), ("device","router","service"), "network")
        result = discover_shared_relational_concept((("people",a),("network",b)))
        self.assertTrue(result.discovered, result.stop_reason)
        self.assertEqual(len(result.concept.alignments), 2)
        self.assertEqual(result.concept.alignments[1].body_predicates,
                         ("connected_to","routes_to"))

    def test_preserves_variable_sharing(self):
        a = rule("a","target_a",(("left_a",("X","Y")),("right_a",("Y","Z"))),
                 ("a","b","c"),"a")
        b = rule("b","target_b",(("left_b",("X","Y")),("right_b",("X","Z"))),
                 ("p","q","r"),"b")
        self.assertFalse(discover_shared_relational_concept((("a",a),("b",b))).discovered)

    def test_preserves_type_equivalence(self):
        a = rule("a","target_a",(("left_a",("X","Y")),("right_a",("Y","Z"))),
                 ("same","same","other"),"a")
        b = rule("b","target_b",(("left_b",("X","Y")),("right_b",("Y","Z"))),
                 ("p","q","r"),"b")
        self.assertFalse(discover_shared_relational_concept((("a",a),("b",b))).discovered)

    def test_body_order_is_preserved(self):
        a = rule("a","target_a",(("left_a",("X","Y")),("right_a",("Y","Z"))),
                 ("a","b","c"),"a")
        b = rule("b","target_b",(("right_b",("Y","Z")),("left_b",("X","Y"))),
                 ("p","q","r"),"b")
        self.assertFalse(discover_shared_relational_concept((("a",a),("b",b))).discovered)

    def test_duplicate_domains_rejected(self):
        a = rule("a","target",(("left",("X","Y")),("right",("Y","Z"))),
                 ("a","b","c"),"ctx")
        with self.assertRaises(ValueError):
            discover_shared_relational_concept((("same",a),("same",a)))

    def test_budget_exhaustion_is_incomplete(self):
        a = rule("a","target_a",(("left_a",("X","Y")),("right_a",("Y","Z"))),
                 ("a","b","c"),"a")
        b = rule("b","target_b",(("left_b",("X","Y")),("right_b",("Y","Z"))),
                 ("p","q","r"),"b")
        result = discover_shared_relational_concept((("a",a),("b",b)),
                      budget=ResourceBudget(max_candidates=1))
        self.assertFalse(result.complete)
        self.assertFalse(result.discovered)

    def test_constants_rejected(self):
        x,y,z = (Term("X",kind=TermKind.VARIABLE,type_name="a"),
                 Term("Y",kind=TermKind.VARIABLE,type_name="b"),
                 Term("Z",kind=TermKind.VARIABLE,type_name="c"))
        bad = Rule("bad",Atom("target",(x,z),"a"),
                   (Atom("left",(x,y),"a"),Atom("right",(y,z),"a"),
                    Atom("fixed_fact",(Term("fixed",type_name="c"),),"a")))
        good = Rule("good",Atom("target2",(x,z),"b"),
                    (Atom("left2",(x,y),"b"),Atom("right2",(y,z),"b")))
        with self.assertRaises(ValueError):
            discover_shared_relational_concept((("a",bad),("b",good)))

if __name__ == "__main__":
    unittest.main()
