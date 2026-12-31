"""G16: validated arithmetic procedures in persistent cognitive memory.

Only the restricted G14 expression data format is stored and interpreted.
No generated host-language code is executed.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .arithmetic_induction import (
    ArithmeticExample, Expr, evaluate, induce_arithmetic_procedures,
)
from .core import (
    CognitiveRecord, GaifiaError, Provenance, RecordStatus, ResourceBudget,
)
from .persistent_store import PersistentCognitiveStore


_GRAMMAR_VERSION = 1


@dataclass(frozen=True, slots=True)
class PromotionResult:
    promoted: bool
    record_id: str | None
    reason: str
    training_candidates: int = 0


def _encode(expr: Expr) -> dict:
    return {
        "op": expr.op,
        "value": expr.value,
        "left": _encode(expr.left) if expr.left is not None else None,
        "right": _encode(expr.right) if expr.right is not None else None,
    }


def _decode(data: object, depth: int = 0) -> Expr:
    if depth > 16 or not isinstance(data, dict):
        raise GaifiaError("invalid stored arithmetic expression")
    if set(data) != {"op", "value", "left", "right"}:
        raise GaifiaError("invalid stored arithmetic expression fields")
    op = data["op"]
    value = data["value"]
    left_data, right_data = data["left"], data["right"]
    if op == "var":
        if value not in {"x", "y"} or left_data is not None or right_data is not None:
            raise GaifiaError("invalid stored variable")
        return Expr("var", value)
    if op == "const":
        if not isinstance(value, int) or isinstance(value, bool):
            raise GaifiaError("invalid stored constant")
        if left_data is not None or right_data is not None:
            raise GaifiaError("invalid stored constant children")
        return Expr("const", value)
    if op not in {"+", "-", "*"} or value is not None:
        raise GaifiaError("unsupported stored arithmetic operation")
    return Expr(op, left=_decode(left_data, depth + 1),
                right=_decode(right_data, depth + 1))


def promote_arithmetic_procedure(
    store: PersistentCognitiveStore,
    record_id: str,
    training_examples: Iterable[ArithmeticExample],
    validation_examples: Iterable[ArithmeticExample],
    provenance: Provenance,
    *,
    max_operators: int = 2,
    constants: tuple[int, ...] = (-1, 0, 1, 2),
    max_abs_value: int = 1_000_000,
    budget: ResourceBudget | None = None,
) -> PromotionResult:
    """Induce from training data and persist only a unique exact validation fit."""
    training = tuple(training_examples)
    validation = tuple(validation_examples)
    if not training or not validation:
        raise GaifiaError("training and validation examples are both required")
    train_inputs = {(item.x, item.y) for item in training}
    validation_inputs = {(item.x, item.y) for item in validation}
    if len(train_inputs) != len(training) or len(validation_inputs) != len(validation):
        raise GaifiaError("duplicate input pairs are not allowed")
    if train_inputs & validation_inputs:
        raise GaifiaError("training and validation inputs must be disjoint")
    if store.get(record_id) is not None:
        raise GaifiaError(f"record already exists: {record_id}")

    budget = budget or ResourceBudget(max_candidates=10_000, max_steps=1_000_000)
    result = induce_arithmetic_procedures(
        training, max_operators=max_operators, constants=constants,
        max_abs_value=max_abs_value, budget=budget,
    )
    if not result.complete:
        return PromotionResult(False, None, result.stop_reason or "induction incomplete",
                               len(result.candidates))
    if result.selected is None:
        reason = "training evidence is ambiguous" if result.ambiguous else "no exact training candidate"
        return PromotionResult(False, None, reason, len(result.candidates))

    try:
        for example in validation:
            predicted = evaluate(result.selected, example.x, example.y,
                                 max_abs_value=max_abs_value)
            if predicted != example.output:
                return PromotionResult(False, None, "held-out validation failed",
                                       len(result.candidates))
    except GaifiaError:
        return PromotionResult(False, None, "held-out validation exceeded evaluator limits",
                               len(result.candidates))

    expression_data = _encode(result.selected)
    payload = {
        "domain": "arithmetic",
        "grammar_version": _GRAMMAR_VERSION,
        "expression": expression_data,
        "training_count": len(training),
        "validation_count": len(validation),
        "validation_passed": True,
        "max_abs_value": max_abs_value,
    }
    store.add(CognitiveRecord(
        record_id=record_id,
        kind="procedure",
        payload=payload,
        provenance=provenance,
    ))
    return PromotionResult(True, record_id, "validated and persisted",
                           len(result.candidates))


def apply_persistent_arithmetic_procedure(
    store: PersistentCognitiveStore,
    record_id: str,
    x: int,
    y: int,
) -> int:
    """Execute one active stored procedure using the restricted G14 evaluator."""
    record = store.get(record_id)
    if record is None:
        raise GaifiaError(f"unknown procedure: {record_id}")
    if record.kind != "procedure" or record.status is not RecordStatus.ACTIVE:
        raise GaifiaError("procedure is not active")
    payload = record.payload
    if (payload.get("domain") != "arithmetic"
            or payload.get("grammar_version") != _GRAMMAR_VERSION
            or payload.get("validation_passed") is not True):
        raise GaifiaError("unsupported or unvalidated stored procedure")
    expression = _decode(payload.get("expression"))
    return evaluate(expression, x, y,
                    max_abs_value=payload.get("max_abs_value", 1_000_000))


__all__ = [
    "PromotionResult", "apply_persistent_arithmetic_procedure",
    "promote_arithmetic_procedure",
]
