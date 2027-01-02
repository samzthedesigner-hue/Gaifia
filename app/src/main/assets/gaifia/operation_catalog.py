"""Trusted operation adapters for the shared cognitive runtime.

Only reviewed host functions are registered here. The catalog is deliberately
small: it connects the existing G1 and G2 relational inference engines.
"""
from __future__ import annotations
from dataclasses import asdict, dataclass
import hashlib
from typing import Iterable, Mapping

from .core import Atom, ResourceBudget, stable_digest
from .reasoning import InferenceResult, Proof, Rule, infer
from .incremental import infer_semi_naive
from .g35_operation_runtime import (
    CognitiveValue, OperationRegistry, OperationSpec,
)
from .programming_learner import RestrictedPythonEvaluator
from .defensive_security_review import review_source_artifact


@dataclass(frozen=True, slots=True)
class InferenceRequest:
    facts: tuple[Atom, ...]
    rules: tuple[Rule, ...]

    def __post_init__(self):
        object.__setattr__(self, "facts", tuple(self.facts))
        object.__setattr__(self, "rules", tuple(self.rules))


@dataclass(frozen=True, slots=True)
class InferenceSummary:
    facts: tuple[Atom, ...]
    proofs: tuple[Proof, ...]
    complete: bool
    stop_reason: str | None


def _summarize(result: InferenceResult) -> InferenceSummary:
    return InferenceSummary(
        tuple(sorted(result.facts, key=repr)),
        result.proofs,
        result.complete,
        result.stop_reason,
    )


def build_core_operation_registry() -> OperationRegistry:
    """Register G1/G2 inference with the shared executor and shared budget."""
    registry = OperationRegistry()

    def forward_chain(inputs, budget: ResourceBudget):
        request = inputs["request"].data
        if not isinstance(request, InferenceRequest):
            raise TypeError("request payload must be InferenceRequest")
        result = infer(request.facts, request.rules, budget)
        return CognitiveValue("inference_summary", _summarize(result))

    def semi_naive(inputs, budget: ResourceBudget):
        request = inputs["request"].data
        if not isinstance(request, InferenceRequest):
            raise TypeError("request payload must be InferenceRequest")
        result = infer_semi_naive(request.facts, request.rules, budget)
        return CognitiveValue("inference_summary", _summarize(result))

    registry.register(OperationSpec(
        "g1.forward_chain", "1", "relational_inference",
        {"request": "inference_request"}, "inference_summary",
        estimated_steps=1,
    ), forward_chain)
    registry.register(OperationSpec(
        "g2.semi_naive", "1", "incremental_relational_inference",
        {"request": "inference_request"}, "inference_summary",
        estimated_steps=1,
    ), semi_naive)

    def execute_programming_procedure(inputs, budget: ResourceBudget):
        procedure = inputs["procedure"].data
        arguments = inputs["arguments"].data
        if not isinstance(procedure, Mapping) or not isinstance(arguments, Mapping):
            raise TypeError("programming procedure and arguments must be typed mappings")
        source = procedure.get("source")
        source_digest = procedure.get("source_sha256")
        if (procedure.get("language") != "python" or not isinstance(source, str)
                or not isinstance(source_digest, str)
                or hashlib.sha256(source.encode("utf-8")).hexdigest() != source_digest):
            raise ValueError("programming procedure source or integrity digest is invalid")
        args = arguments.get("args")
        kwargs = arguments.get("kwargs", {})
        if not isinstance(args, list) or not isinstance(kwargs, dict):
            raise TypeError("programming arguments require an args array and kwargs object")
        engine = RestrictedPythonEvaluator(step_callback=budget.consume_steps)
        result = engine.execute(source, tuple(args), kwargs)
        return CognitiveValue("programming_result", {
            "result": result, "source_sha256": source_digest,
            "function_name": procedure.get("function_name"),
            "verified_tests": procedure.get("verified_tests", 0),
        })

    registry.register(OperationSpec(
        "g94.execute_verified_program", "1", "compute",
        {"procedure": "programming_procedure",
         "arguments": "programming_arguments"},
        "programming_result", estimated_steps=1,
    ), execute_programming_procedure)

    def static_security_review(inputs, budget: ResourceBudget):
        payload = inputs["source_artifact"].data
        if not isinstance(payload, Mapping):
            raise TypeError("source artifact must be a typed mapping")
        budget.consume_steps()
        report = review_source_artifact(
            payload.get("path"), payload.get("source"),
            language=payload.get("language"),
        )
        return CognitiveValue("security_review_report", asdict(report))

    registry.register(OperationSpec(
        "g94.defensive_static_review", "1", "defensive_security",
        {"source_artifact": "source_artifact"},
        "security_review_report", estimated_steps=1,
    ), static_security_review)
    return registry


__all__ = [
    "InferenceRequest", "InferenceSummary", "build_core_operation_registry",
]
