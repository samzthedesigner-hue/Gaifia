"""Typed inquiry generation for missing cognitive inputs.

Questions are derived from registered operation contracts, not guessed from
unrestricted text. The engine never fabricates a value or grants permissions.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from .core import GaifiaError
from .g35_operation_runtime import CognitiveValue, OperationEffect, OperationRegistry


@dataclass(frozen=True, slots=True)
class InquiryQuestion:
    question_id: str
    input_name: str
    expected_kind: str
    candidate_operations: tuple[str, ...]
    text: str


@dataclass(frozen=True, slots=True)
class InquiryResult:
    status: str
    task_family: str
    questions: tuple[InquiryQuestion, ...]
    candidate_operations: tuple[str, ...]
    reason: str


def generate_native_inquiry(
    registry: OperationRegistry,
    task_family: str,
    bindings: Mapping[str, tuple[CognitiveValue, ...]],
    *,
    max_questions: int = 8,
) -> InquiryResult:
    """Ask only for the minimum missing typed inputs of safe candidate operations."""
    if not isinstance(task_family, str) or not task_family.strip():
        raise GaifiaError("task family is required for native inquiry")
    if isinstance(max_questions, bool) or not isinstance(max_questions, int) or not 1 <= max_questions <= 32:
        raise GaifiaError("max_questions must be within 1..32")
    specs = tuple(spec for spec in registry.specs()
                  if spec.family == task_family
                  and spec.effect is OperationEffect.PURE)
    if not specs:
        return InquiryResult("no_operation", task_family, (), (),
                             "No registered safe operation supports this task family.")
    ranked = []
    for spec in specs:
        # Each typed value can satisfy one required input slot. Merely having
        # one value of a kind must not satisfy two operands of the same kind.
        available_counts = {kind: len(tuple(values)) for kind, values in bindings.items()}
        missing_rows = []
        for name, kind in sorted(spec.input_kinds.items()):
            if available_counts.get(kind, 0) > 0:
                available_counts[kind] -= 1
            else:
                missing_rows.append((name, kind))
        missing = tuple(missing_rows)
        ranked.append((len(missing), spec.operation_id, missing))
    minimum = min(item[0] for item in ranked)
    best = tuple(item for item in ranked if item[0] == minimum)
    if minimum == 0:
        return InquiryResult("ready", task_family, (),
                             tuple(sorted(item[1] for item in best)),
                             "A safe operation has all required typed inputs.")
    questions_by_key = {}
    for _, operation_id, missing in best:
        for input_name, kind in missing:
            key = (input_name, kind)
            questions_by_key.setdefault(key, []).append(operation_id)
    questions = []
    for index, ((input_name, kind), operations) in enumerate(sorted(questions_by_key.items())):
        if index >= max_questions:
            break
        qid = f"inquiry:{task_family}:{index + 1}:{kind}"
        questions.append(InquiryQuestion(
            qid, input_name, kind, tuple(sorted(operations)),
            f"What value should Gaifia use for '{input_name}'? Expected type: {kind}.",
        ))
    return InquiryResult(
        "needs_information", task_family, tuple(questions),
        tuple(sorted(item[1] for item in best)),
        "Safe candidate operations exist, but required typed evidence is missing.",
    )


__all__ = ["InquiryQuestion", "InquiryResult", "generate_native_inquiry"]
