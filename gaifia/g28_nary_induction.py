"""G28: bounded n-ary compositional integer-function induction.

Unlike G14's fixed two-input grammar, G28 learns expressions over a declared
number of input variables and includes min/max primitives. It remains an
explicit symbolic grammar, not unrestricted program synthesis.
"""
from __future__ import annotations
from dataclasses import dataclass
from itertools import product
from typing import Iterable, Sequence
from .core import BudgetExceeded, GaifiaError, ResourceBudget

BINARY = ("+", "-", "*", "min", "max")

@dataclass(frozen=True, slots=True)
class NExpr:
    op: str
    value: int | None = None
    left: "NExpr | None" = None
    right: "NExpr | None" = None

    def __post_init__(self):
        if self.op == "var":
            if not isinstance(self.value, int) or self.value < 0 or self.left is not None or self.right is not None:
                raise GaifiaError("invalid n-ary variable")
        elif self.op == "const":
            if not isinstance(self.value, int) or self.left is not None or self.right is not None:
                raise GaifiaError("invalid integer constant")
        elif self.op in BINARY:
            if self.value is not None or self.left is None or self.right is None:
                raise GaifiaError("invalid n-ary binary expression")
        else:
            raise GaifiaError(f"unsupported n-ary operator: {self.op}")

@dataclass(frozen=True, slots=True)
class NaryExample:
    inputs: tuple[int, ...]
    output: int
    def __post_init__(self):
        if not isinstance(self.inputs, tuple) or not self.inputs:
            raise GaifiaError("examples require a non-empty input tuple")
        if any(not isinstance(x, int) or isinstance(x, bool) for x in self.inputs):
            raise GaifiaError("n-ary inputs must be integers")
        if not isinstance(self.output, int) or isinstance(self.output, bool):
            raise GaifiaError("n-ary output must be an integer")

@dataclass(frozen=True, slots=True)
class NaryScore:
    expression: NExpr
    matched: int
    missed: int
    operator_count: int
    @property
    def exact(self): return self.missed == 0

@dataclass(frozen=True, slots=True)
class NaryInductionResult:
    candidates: tuple[NaryScore, ...]
    complete: bool
    selected: NExpr | None
    ambiguous: bool
    stop_reason: str | None = None

def render_nary(expr: NExpr) -> str:
    if expr.op == "var": return f"x{expr.value}"
    if expr.op == "const": return str(expr.value)
    if expr.op in {"min", "max"}:
        return f"{expr.op}({render_nary(expr.left)}, {render_nary(expr.right)})"
    return f"({render_nary(expr.left)} {expr.op} {render_nary(expr.right)})"

def _count(expr):
    return 0 if expr.op in {"var", "const"} else 1 + _count(expr.left) + _count(expr.right)

def _canonical_key(expr):
    if expr.op in {"var", "const"}:
        return (expr.op, expr.value)
    left, right = _canonical_key(expr.left), _canonical_key(expr.right)
    if expr.op in {"+", "*", "min", "max"}:
        parts = []
        for child in (expr.left, expr.right):
            if child.op == expr.op:
                # Flatten associative/commutative operations so alternate
                # parenthesizations do not create false ambiguity.
                parts.extend(_flatten_keys(child, expr.op))
            else:
                parts.append(_canonical_key(child))
        return (expr.op, tuple(sorted(parts, key=repr)))
    return (expr.op, left, right)

def _flatten_keys(expr, operator):
    if expr.op == operator:
        return _flatten_keys(expr.left, operator) + _flatten_keys(expr.right, operator)
    return [_canonical_key(expr)]

def evaluate_nary(expr: NExpr, inputs: Sequence[int], *,
                  max_abs_value: int = 1_000_000,
                  budget: ResourceBudget | None = None, depth: int = 0) -> int:
    if not inputs or expr.op == "var" and expr.value >= len(inputs):
        raise GaifiaError("expression variable is outside input arity")
    budget = budget or ResourceBudget()
    budget.consume_steps(depth=depth)
    if expr.op == "var": value = inputs[expr.value]
    elif expr.op == "const": value = expr.value
    else:
        a = evaluate_nary(expr.left, inputs, max_abs_value=max_abs_value, budget=budget, depth=depth+1)
        b = evaluate_nary(expr.right, inputs, max_abs_value=max_abs_value, budget=budget, depth=depth+1)
        if expr.op == "+": value = a+b
        elif expr.op == "-": value = a-b
        elif expr.op == "*": value = a*b
        elif expr.op == "min": value = min(a,b)
        else: value = max(a,b)
    if abs(value) > max_abs_value:
        raise GaifiaError("expression magnitude limit exceeded")
    return value

def _build(arity: int, max_operators: int, constants: tuple[int, ...], budget: ResourceBudget):
    terminals = {NExpr("var", i) for i in range(arity)}
    terminals.update(NExpr("const", c) for c in constants)
    by_count = {0: terminals}
    for count in range(1, max_operators+1):
        current = {}
        for lc in range(count):
            rc = count-1-lc
            for left, right, op in product(by_count[lc], by_count[rc], BINARY):
                if op in {"+", "*", "min", "max"} and render_nary(left) > render_nary(right):
                    continue
                candidate = NExpr(op, left=left, right=right)
                key = _canonical_key(candidate)
                previous = current.get(key)
                if previous is None:
                    budget.consume_candidate()
                if previous is None or render_nary(candidate) < render_nary(previous):
                    current[key] = candidate
        by_count[count] = set(current.values())
    unique = {}
    for group in by_count.values():
        for expr in group:
            unique.setdefault(_canonical_key(expr), expr)
    return tuple(sorted(unique.values(),
                        key=lambda e: (_count(e), render_nary(e))))

def induce_nary_procedure(examples: Iterable[NaryExample], *,
                          max_operators: int = 2,
                          constants: tuple[int, ...] = (),
                          max_abs_value: int = 1_000_000,
                          budget: ResourceBudget | None = None) -> NaryInductionResult:
    rows = tuple(examples)
    if not rows: raise GaifiaError("at least one n-ary example is required")
    arity = len(rows[0].inputs)
    if arity > 8:
        raise GaifiaError("input arity cannot exceed 8 under the current bounded search")
    if any(len(x.inputs) != arity for x in rows):
        raise GaifiaError("all examples must have the same input arity")
    if len({x.inputs for x in rows}) != len(rows):
        raise GaifiaError("duplicate input tuples are not allowed")
    if not 0 <= max_operators <= 3:
        raise GaifiaError("max_operators must be between 0 and 3")
    if any(not isinstance(c, int) or isinstance(c, bool) for c in constants):
        raise GaifiaError("constants must be integers")
    if max_abs_value < 0: raise GaifiaError("max_abs_value cannot be negative")
    budget = budget or ResourceBudget(max_steps=1_000_000,
        max_candidates=100_000, max_records=10_000, max_wall_seconds=10)
    scores = []
    try:
        for expr in _build(arity, max_operators, tuple(sorted(set(constants))), budget):
            matched = 0
            for row in rows:
                try:
                    matched += evaluate_nary(expr, row.inputs,
                        max_abs_value=max_abs_value, budget=budget) == row.output
                except BudgetExceeded:
                    raise
                except GaifiaError:
                    pass
            scores.append(NaryScore(expr, matched, len(rows)-matched, _count(expr)))
        scores.sort(key=lambda x: (x.missed, x.operator_count, render_nary(x.expression)))
        exact = [x for x in scores if x.exact]
        if not exact: return NaryInductionResult(tuple(scores), True, None, False)
        simplest = [x for x in exact if x.operator_count == exact[0].operator_count]
        return NaryInductionResult(tuple(scores), True,
            simplest[0].expression if len(simplest) == 1 else None,
            len(simplest) > 1)
    except BudgetExceeded as exc:
        scores.sort(key=lambda x: (x.missed, x.operator_count, render_nary(x.expression)))
        return NaryInductionResult(tuple(scores), False, None, False, str(exc))

__all__ = ["NExpr", "NaryExample", "NaryInductionResult", "NaryScore",
           "evaluate_nary", "induce_nary_procedure", "render_nary"]
