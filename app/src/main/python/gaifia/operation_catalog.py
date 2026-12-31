"""Trusted operation adapters for the shared cognitive runtime.

Only reviewed host functions are registered here. The catalog is deliberately
small: it connects the existing G1 and G2 relational inference engines.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Iterable

from .core import Atom, ResourceBudget, stable_digest
from .reasoning import InferenceResult, Proof, Rule, infer
from .incremental import infer_semi_naive
from .g35_operation_runtime import (
    CognitiveValue, OperationRegistry, OperationSpec,
)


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
    return registry


__all__ = [
    "InferenceRequest", "InferenceSummary", "build_core_operation_registry",
]
