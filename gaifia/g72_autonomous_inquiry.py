"""G72: autonomous, bounded typed-inquiry loop for registered safe operations.

The controller selects the minimum missing typed inputs, asks one question at
a time, validates returned evidence, and stops when a pure operation contract
is satisfiable. It never executes an operation or fabricates an answer.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Mapping

from .core import GaifiaError, stable_digest
from .g35_operation_runtime import CognitiveValue, OperationRegistry
from .native_inquiry import InquiryQuestion, generate_native_inquiry


@dataclass(frozen=True, slots=True)
class InquiryAnswer:
    question_id: str
    input_name: str
    expected_kind: str
    value: CognitiveValue


@dataclass(frozen=True, slots=True)
class AutonomousInquiryReport:
    status: str
    task_family: str
    questions_asked: tuple[InquiryQuestion, ...]
    answers_accepted: tuple[InquiryAnswer, ...]
    candidate_operations: tuple[str, ...]
    bindings: Mapping[str, tuple[CognitiveValue, ...]]
    stop_reason: str


def run_typed_inquiry_loop(
    registry: OperationRegistry,
    task_family: str,
    initial_bindings: Mapping[str, tuple[CognitiveValue, ...]],
    answer_provider: Callable[[InquiryQuestion], CognitiveValue | None],
    *,
    max_questions: int = 8,
) -> AutonomousInquiryReport:
    if not isinstance(registry, OperationRegistry) or not callable(answer_provider):
        raise GaifiaError("autonomous inquiry requires a registry and answer provider")
    if not isinstance(task_family, str) or not task_family.strip():
        raise GaifiaError("autonomous inquiry requires a task family")
    if not isinstance(initial_bindings, Mapping):
        raise GaifiaError("initial inquiry bindings must be a typed mapping")
    if isinstance(max_questions, bool) or not isinstance(max_questions, int) or not 0 <= max_questions <= 32:
        raise GaifiaError("max_questions must be in 0..32")
    bindings = {}
    for kind, values in initial_bindings.items():
        if not isinstance(kind, str) or not kind or not isinstance(values, (tuple, list)):
            raise GaifiaError("initial binding keys and collections must be typed")
        normalized = tuple(values)
        if any(not isinstance(value, CognitiveValue) or value.kind != kind
               or not value.provenance for value in normalized):
            raise GaifiaError("initial inquiry values require matching types and provenance")
        bindings[kind] = normalized
    asked: list[InquiryQuestion] = []
    accepted: list[InquiryAnswer] = []
    seen: set[tuple[str, str]] = set()

    while True:
        inquiry = generate_native_inquiry(
            registry, task_family, bindings, max_questions=32,
        )
        if inquiry.status == "ready":
            return AutonomousInquiryReport(
                "ready", task_family, tuple(asked), tuple(accepted),
                inquiry.candidate_operations, bindings,
                "minimum required typed inputs are now available",
            )
        if inquiry.status != "needs_information":
            return AutonomousInquiryReport(
                "unsupported", task_family, tuple(asked), tuple(accepted),
                inquiry.candidate_operations, bindings, inquiry.reason,
            )
        next_question = next((
            question for question in inquiry.questions
            if (question.input_name, question.expected_kind) not in seen
        ), None)
        if next_question is None:
            return AutonomousInquiryReport(
                "needs_information", task_family, tuple(asked), tuple(accepted),
                inquiry.candidate_operations, bindings,
                "no new minimum-missing input can be identified",
            )
        if len(asked) >= max_questions:
            return AutonomousInquiryReport(
                "budget_exhausted", task_family, tuple(asked), tuple(accepted),
                inquiry.candidate_operations, bindings,
                "question budget exhausted before a safe operation became ready",
            )
        seen.add((next_question.input_name, next_question.expected_kind))
        asked.append(next_question)
        value = answer_provider(next_question)
        if value is None:
            return AutonomousInquiryReport(
                "awaiting_user", task_family, tuple(asked), tuple(accepted),
                inquiry.candidate_operations, bindings,
                "user did not provide the requested typed evidence",
            )
        try:
            if isinstance(value, CognitiveValue):
                stable_digest(value.data)
        except (TypeError, ValueError, GaifiaError):
            value = None
        if (not isinstance(value, CognitiveValue)
                or value.kind != next_question.expected_kind or not value.provenance):
            return AutonomousInquiryReport(
                "invalid_answer", task_family, tuple(asked), tuple(accepted),
                inquiry.candidate_operations, bindings,
                "answer type did not match the requested evidence type",
            )
        bindings.setdefault(value.kind, tuple())
        bindings[value.kind] = bindings[value.kind] + (value,)
        accepted.append(InquiryAnswer(
            next_question.question_id, next_question.input_name,
            next_question.expected_kind, value,
        ))


__all__ = ["AutonomousInquiryReport", "InquiryAnswer", "run_typed_inquiry_loop"]
