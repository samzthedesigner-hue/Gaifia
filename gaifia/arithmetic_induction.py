"""G14: bounded example-driven arithmetic procedure induction.

The learner searches a tiny, explicit expression grammar. It does not execute
host-language code, infer operators, or claim unrestricted mathematics.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from typing import Iterable

from .core import BudgetExceeded, GaifiaError, ResourceBudget


@dataclass(frozen=True, slots=True)
class Expr:
    op: str
    value: str | int | None = None
    left: "Expr | None" = None
    right: "Expr | None" = None

    def __post_init__(self) -> None:
        if self.op == "var":
            if self.value not in {"x", "y"} or self.left is not None or self.right is not None:
                raise GaifiaError("invalid variable expression")
        elif self.op == "const":
            if not isinstance(self.value, int) or self.left is not None or self.right is not None:
                raise GaifiaError("invalid constant expression")
        elif self.op in {"+", "-", "*"}:
            if self.value is not None or self.left is None or self.right is None:
                raise GaifiaError("invalid binary expression")
        else:
            raise GaifiaError(f"unsupported expression operator: {self.op}")


@dataclass(frozen=True, slots=True)
class ArithmeticExample:
    x: int
    y: int
    output: int

    def __post_init__(self) -> None:
        if any(not isinstance(v, int) or isinstance(v, bool)
               for v in (self.x, self.y, self.output)):
            raise GaifiaError("arithmetic examples require integer values")


@dataclass(frozen=True, slots=True)
class ExpressionScore:
    expression: Expr
    matched: int
    missed: int
    operator_count: int

    @property
    def exact(self) -> bool:
        return self.missed == 0


@dataclass(frozen=True, slots=True)
class ArithmeticInductionResult:
    candidates: tuple[ExpressionScore, ...]
    complete: bool
    selected: Expr | None
    ambiguous: bool
    stop_reason: str | None = None


def render(expr: Expr) -> str:
    if expr.op == "var":
        return str(expr.value)
    if expr.op == "const":
        return str(expr.value)
    return f"({render(expr.left)} {expr.op} {render(expr.right)})"


def _operator_count(expr: Expr) -> int:
    if expr.op in {"var", "const"}:
        return 0
    return 1 + _operator_count(expr.left) + _operator_count(expr.right)


def evaluate(expr: Expr, x: int, y: int, *, max_abs_value: int = 1_000_000,
             budget: ResourceBudget | None = None, depth: int = 0) -> int:
    budget = budget or ResourceBudget()
    budget.consume_steps(depth=depth)
    if expr.op == "var":
        value = x if expr.value == "x" else y
    elif expr.op == "const":
        value = expr.value
    else:
        left = evaluate(expr.left, x, y, max_abs_value=max_abs_value,
                        budget=budget, depth=depth + 1)
        right = evaluate(expr.right, x, y, max_abs_value=max_abs_value,
                         budget=budget, depth=depth + 1)
        if expr.op == "+":
            value = left + right
        elif expr.op == "-":
            value = left - right
        else:
            value = left * right
    if abs(value) > max_abs_value:
        raise GaifiaError("expression magnitude limit exceeded")
    return value


def _expressions(max_operators: int, constants: tuple[int, ...]) -> tuple[Expr, ...]:
    terminals = {Expr("var", "x"), Expr("var", "y")}
    terminals.update(Expr("const", value) for value in constants)
    by_count: dict[int, set[Expr]] = {0: terminals}
    for count in range(1, max_operators + 1):
        current: set[Expr] = set()
        for left_count in range(count):
            right_count = count - 1 - left_count
            for left, right, op in product(
                by_count[left_count], by_count[right_count], ("+", "-", "*")
            ):
                # Canonicalize commutative operands to avoid false ambiguity.
                if op in {"+", "*"} and render(left) > render(right):
                    continue
                current.add(Expr(op, left=left, right=right))
        by_count[count] = current
    return tuple(sorted(
        (expr for group in by_count.values() for expr in group),
        key=lambda expr: (_operator_count(expr), render(expr)),
    ))


def induce_arithmetic_procedures(
    examples: Iterable[ArithmeticExample],
    *,
    max_operators: int = 2,
    constants: tuple[int, ...] = (-1, 0, 1, 2),
    max_abs_value: int = 1_000_000,
    budget: ResourceBudget | None = None,
) -> ArithmeticInductionResult:
    """Find expressions consistent with examples under a bounded grammar.

    All exact fits are retained. A unique minimum-complexity fit is selected;
    multiple equally simple fits are explicitly marked ambiguous.
    """
    if max_operators < 0 or max_operators > 3:
        raise GaifiaError("max_operators must be between 0 and 3")
    if not constants or any(not isinstance(v, int) or isinstance(v, bool)
                            for v in constants):
        raise GaifiaError("constants must be a non-empty tuple of integers")
    if max_abs_value < 0:
        raise GaifiaError("max_abs_value cannot be negative")
    data = tuple(examples)
    if not data:
        raise GaifiaError("at least one training example is required")
    if len({(e.x, e.y) for e in data}) != len(data):
        raise GaifiaError("duplicate input pairs are not allowed")
    budget = budget or ResourceBudget()
    scores: list[ExpressionScore] = []
    try:
        expressions = _expressions(max_operators, tuple(sorted(set(constants))))
        for expr in expressions:
            budget.consume_candidate()
            matched = 0
            for example in data:
                predicted = evaluate(
                    expr, example.x, example.y, max_abs_value=max_abs_value,
                    budget=budget,
                )
                matched += predicted == example.output
            scores.append(ExpressionScore(
                expr, matched, len(data) - matched, _operator_count(expr)
            ))
        scores.sort(key=lambda item: (
            item.missed, item.operator_count, render(item.expression)
        ))
        exact = [item for item in scores if item.exact]
        if not exact:
            return ArithmeticInductionResult(tuple(scores), True, None, False)
        minimum = exact[0].operator_count
        simplest = [item for item in exact if item.operator_count == minimum]
        selected = simplest[0].expression if len(simplest) == 1 else None
        return ArithmeticInductionResult(
            tuple(scores), True, selected, len(simplest) > 1
        )
    except BudgetExceeded as exc:
        scores.sort(key=lambda item: (
            item.missed, item.operator_count, render(item.expression)
        ))
        return ArithmeticInductionResult(tuple(scores), False, None, False, str(exc))


__all__ = [
    "ArithmeticExample", "ArithmeticInductionResult", "Expr",
    "ExpressionScore", "evaluate", "induce_arithmetic_procedures", "render",
]
