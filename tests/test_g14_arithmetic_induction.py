"""G14: example-driven arithmetic procedure learning and transfer."""
import unittest

from gaifia.arithmetic_induction import (
    ArithmeticExample, induce_arithmetic_procedures, render,
)
from gaifia.core import ResourceBudget


class G14ArithmeticInductionTests(unittest.TestCase):
    def test_learns_addition_and_transfers_outside_training_range(self):
        train = (
            ArithmeticExample(1, 2, 3),
            ArithmeticExample(2, 4, 6),
            ArithmeticExample(3, 1, 4),
            ArithmeticExample(4, 3, 7),
        )
        result = induce_arithmetic_procedures(
            train, max_operators=2,
            budget=ResourceBudget(max_candidates=10_000, max_steps=1_000_000),
        )
        self.assertTrue(result.complete, result.stop_reason)
        self.assertIsNotNone(result.selected)
        self.assertEqual(render(result.selected), "(x + y)")
        from gaifia.arithmetic_induction import evaluate
        self.assertEqual(evaluate(result.selected, 17, 29), 46)

    def test_generated_arithmetic_families_transfer_to_disjoint_inputs(self):
        from gaifia.arithmetic_induction import evaluate
        targets = {
            "addition": lambda x, y: x + y,
            "subtraction": lambda x, y: x - y,
            "multiplication": lambda x, y: x * y,
            "square_plus": lambda x, y: x * x + y,
        }
        train_pairs = [(x, y) for x in range(-2, 3) for y in range(-2, 3)]
        heldout_pairs = [(x, y) for x in range(3, 6) for y in range(6, 9)]
        self.assertFalse(set(train_pairs) & set(heldout_pairs))
        for name, target in targets.items():
            train = tuple(ArithmeticExample(x, y, target(x, y))
                          for x, y in train_pairs)
            budget = ResourceBudget(max_candidates=10_000, max_steps=1_000_000)
            result = induce_arithmetic_procedures(
                train, max_operators=2, budget=budget,
            )
            self.assertTrue(result.complete, f"{name}: {result.stop_reason}")
            self.assertIsNotNone(result.selected, name)
            predictions = [evaluate(result.selected, x, y)
                           for x, y in heldout_pairs]
            expected = [target(x, y) for x, y in heldout_pairs]
            self.assertEqual(predictions, expected, name)
            # Exact-pair memorization has no overlap with this held-out split.
            memorizer_predictions = {
                (example.x, example.y): example.output for example in train
            }
            self.assertEqual(
                sum((x, y) in memorizer_predictions for x, y in heldout_pairs), 0
            )
            self.assertLessEqual(budget.candidates_used, 10_000)
            self.assertLessEqual(budget.steps_used, 1_000_000)

    def test_underspecified_examples_are_reported_as_ambiguous(self):
        result = induce_arithmetic_procedures(
            (ArithmeticExample(2, 2, 4),),
            max_operators=1, constants=(-1, 0, 1),
            budget=ResourceBudget(max_candidates=1_000, max_steps=100_000),
        )
        self.assertTrue(result.complete)
        self.assertTrue(result.ambiguous)
        self.assertIsNone(result.selected)

    def test_counterexample_filters_previous_candidates(self):
        initial = induce_arithmetic_procedures(
            (ArithmeticExample(2, 2, 4),),
            max_operators=1, constants=(-1, 0, 1),
            budget=ResourceBudget(max_candidates=1_000, max_steps=100_000),
        )
        initial_exact = {render(item.expression) for item in initial.candidates if item.exact}
        self.assertIn("(x + y)", initial_exact)
        self.assertIn("(x * y)", initial_exact)

        revised = induce_arithmetic_procedures(
            (ArithmeticExample(2, 2, 4), ArithmeticExample(2, 3, 5)),
            max_operators=1, constants=(-1, 0, 1),
            budget=ResourceBudget(max_candidates=1_000, max_steps=100_000),
        )
        revised_exact = {render(item.expression) for item in revised.candidates if item.exact}
        self.assertIn("(x + y)", revised_exact)
        self.assertNotIn("(x * y)", revised_exact)
        self.assertEqual(render(revised.selected), "(x + y)")

    def test_out_of_grammar_target_has_no_exact_candidate(self):
        result = induce_arithmetic_procedures(
            (ArithmeticExample(1, 2, 8), ArithmeticExample(2, 3, 27),
             ArithmeticExample(3, 4, 64)),
            max_operators=1, constants=(-1, 0, 1),
            budget=ResourceBudget(max_candidates=1_000, max_steps=100_000),
        )
        self.assertTrue(result.complete)
        self.assertIsNone(result.selected)
        self.assertFalse(result.ambiguous)

    def test_candidate_budget_exhaustion_never_selects_partial_winner(self):
        result = induce_arithmetic_procedures(
            (ArithmeticExample(1, 2, 3),),
            max_operators=2,
            budget=ResourceBudget(max_candidates=2, max_steps=100_000),
        )
        self.assertFalse(result.complete)
        self.assertIsNone(result.selected)
        self.assertIn("candidate budget", result.stop_reason)

    def test_input_magnitude_guard_is_enforced(self):
        from gaifia.arithmetic_induction import evaluate, Expr
        with self.assertRaises(ValueError):
            evaluate(Expr("+", left=Expr("var", "x"), right=Expr("var", "y")),
                     100, 100, max_abs_value=10)


if __name__ == "__main__":
    unittest.main()
