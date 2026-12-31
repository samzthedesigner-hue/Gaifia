"""G28: n-ary compositional induction and bounded-search tests."""
import unittest
from gaifia.core import GaifiaError, ResourceBudget
from gaifia.g28_nary_induction import (NaryExample, evaluate_nary,
    induce_nary_procedure, render_nary, NExpr)

class G28NaryInductionTests(unittest.TestCase):
    def test_three_input_sum_transfers_to_unseen_tuples(self):
        rows = tuple(NaryExample(x, sum(x)) for x in
            [(1,2,4),(3,5,8),(7,11,13),(2,17,19),(23,29,31)])
        result = induce_nary_procedure(rows, max_operators=2)
        self.assertTrue(result.complete)
        self.assertIsNotNone(result.selected)
        self.assertEqual(_operator_count(result.selected), 2)
        for x in [(101,203,307),(-5,12,44),(0,0,0)]:
            self.assertEqual(evaluate_nary(result.selected, x), sum(x))

    def test_minimum_and_maximum_are_learned_as_compositions(self):
        cases = [
            ([(8,3,11),(2,9,4),(17,6,12),(0,7,-3),(21,19,24)], min),
            ([(8,3,11),(4,9,2),(17,6,12),(0,-3,7),(21,19,24)], max),
        ]
        for values, fn in cases:
            result = induce_nary_procedure(
                tuple(NaryExample(x, fn(x)) for x in values), max_operators=2)
            self.assertTrue(result.complete)
            self.assertIsNotNone(result.selected)
            for x in [(101,-203,7),(-50,-20,-30),(1,2,3)]:
                self.assertEqual(evaluate_nary(result.selected, x), fn(x))

    def test_variable_arity_mismatch_and_out_of_range_are_rejected(self):
        with self.assertRaisesRegex(GaifiaError, "same input arity"):
            induce_nary_procedure((NaryExample((1,2),3),NaryExample((1,),1)))
        with self.assertRaisesRegex(GaifiaError, "outside input arity"):
            evaluate_nary(NExpr("var", 2), (1,2))
        with self.assertRaisesRegex(GaifiaError, "cannot exceed 8"):
            induce_nary_procedure((NaryExample(tuple(range(9)), 36),))

    def test_duplicate_inputs_are_rejected(self):
        with self.assertRaisesRegex(GaifiaError, "duplicate input"):
            induce_nary_procedure((NaryExample((1,2,3),6),NaryExample((1,2,3),6)))

    def test_budget_exhaustion_is_not_reported_as_learning(self):
        result = induce_nary_procedure(
            tuple(NaryExample(x, sum(x)) for x in [(1,2,4),(3,5,8),(7,11,13)]),
            max_operators=3,
            budget=ResourceBudget(max_candidates=0, max_steps=100,
                max_records=10, max_wall_seconds=5))
        self.assertFalse(result.complete)
        self.assertIsNone(result.selected)
        self.assertIsNotNone(result.stop_reason)

def _render(expr): return render_nary(expr)
def _operator_count(expr):
    return 0 if expr.op in {"var", "const"} else 1 + _operator_count(expr.left) + _operator_count(expr.right)

if __name__ == "__main__": unittest.main()
