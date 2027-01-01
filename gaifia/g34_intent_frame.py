"""G34: typed task/intent frames and conservative interpretation resolution.

This is an internal contract, not a natural-language parser. Upstream
interpreters may propose candidates; this module validates evidence and
abstains when materially different interpretations remain plausible.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable
import hashlib

from .core import GaifiaError


class SpeechAct(str, Enum):
    QUESTION = "question"
    COMMAND = "command"
    REQUEST = "request"
    SUGGESTION = "suggestion"
    STATEMENT = "statement"
    QUOTED_CONTENT = "quoted_content"


class TaskFamily(str, Enum):
    EXPLAIN = "explain"
    COMPUTE = "compute"
    LEARN = "learn"
    INVESTIGATE = "investigate"
    CREATE = "create"
    TRANSFORM = "transform"
    RETRIEVE = "retrieve"
    ACT = "act"
    UNKNOWN = "unknown"


class PermissionScope(str, Enum):
    NONE = "none"
    READ_ONLY = "read_only"
    REVERSIBLE_LOCAL = "reversible_local"
    EXTERNAL_SIDE_EFFECT = "external_side_effect"


class ResolutionStatus(str, Enum):
    RESOLVED = "resolved"
    ABSTAINED = "abstained"
    NEEDS_CLARIFICATION = "needs_clarification"


@dataclass(frozen=True, slots=True)
class EvidenceSpan:
    start: int
    end: int

    def __post_init__(self) -> None:
        if self.start < 0 or self.end <= self.start:
            raise GaifiaError("evidence span must be a non-empty non-negative range")


@dataclass(frozen=True, slots=True)
class IntentCandidate:
    candidate_id: str
    speech_act: SpeechAct
    task_family: TaskFamily
    desired_outcome: str
    constraints: tuple[str, ...] = ()
    context_references: tuple[str, ...] = ()
    evidence: tuple[EvidenceSpan, ...] = ()
    confidence: float = 0.0
    confidence_basis: str = ""
    permission: PermissionScope = PermissionScope.NONE
    ambiguity_notes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.candidate_id.strip() or not self.desired_outcome.strip():
            raise GaifiaError("intent candidate requires an ID and desired outcome")
        if not 0.0 <= self.confidence <= 1.0:
            raise GaifiaError("intent confidence must be within [0, 1]")
        if not self.confidence_basis.strip():
            raise GaifiaError("confidence basis must be explicit")
        if len(set(self.constraints)) != len(self.constraints):
            raise GaifiaError("duplicate intent constraints are not allowed")
        if len(set(self.context_references)) != len(self.context_references):
            raise GaifiaError("duplicate context references are not allowed")


@dataclass(frozen=True, slots=True)
class TaskIntentFrame:
    source_text_digest: str
    selected: IntentCandidate
    alternatives: tuple[IntentCandidate, ...]
    permission_granted: PermissionScope
    requires_clarification: bool


@dataclass(frozen=True, slots=True)
class IntentResolution:
    status: ResolutionStatus
    frame: TaskIntentFrame | None
    reason: str


def _materially_differs(a: IntentCandidate, b: IntentCandidate) -> bool:
    return (a.speech_act != b.speech_act or a.task_family != b.task_family
            or a.desired_outcome != b.desired_outcome
            or a.permission != b.permission)


def resolve_intent(
    source_text: str,
    candidates: Iterable[IntentCandidate],
    *,
    minimum_confidence: float = 0.70,
    minimum_margin: float = 0.15,
) -> IntentResolution:
    """Resolve proposed interpretations without granting action authority.

    Evidence spans must point into source_text. Candidates are ranked by
    supplied confidence, but the resolver does not pretend that confidence is
    calibrated: the basis is retained for audit. A resolved frame always has
    permission_granted=NONE. A separate authorization layer must grant any
    execution scope; suggestions, statements and quoted content cannot
    authorize side effects.
    """
    if not 0.0 <= minimum_confidence <= 1.0:
        raise GaifiaError("minimum_confidence must be within [0, 1]")
    if not 0.0 <= minimum_margin <= 1.0:
        raise GaifiaError("minimum_margin must be within [0, 1]")
    rows = tuple(candidates)
    if not source_text.strip():
        return IntentResolution(ResolutionStatus.NEEDS_CLARIFICATION, None,
                                "source text is empty")
    if not rows:
        return IntentResolution(ResolutionStatus.ABSTAINED, None,
                                "no interpretation candidates were supplied")
    ids = [x.candidate_id for x in rows]
    if len(set(ids)) != len(ids):
        raise GaifiaError("intent candidate IDs must be unique")
    for candidate in rows:
        for span in candidate.evidence:
            if span.end > len(source_text):
                raise GaifiaError("evidence span exceeds source text")
    ranked = tuple(sorted(rows, key=lambda x: (-x.confidence, x.candidate_id)))
    best = ranked[0]
    if best.confidence < minimum_confidence:
        return IntentResolution(ResolutionStatus.ABSTAINED, None,
                                "best candidate is below confidence threshold")
    runner_up = ranked[1] if len(ranked) > 1 else None
    if runner_up is not None:
        margin = best.confidence - runner_up.confidence
        if margin < minimum_margin and _materially_differs(best, runner_up):
            return IntentResolution(
                ResolutionStatus.NEEDS_CLARIFICATION, None,
                "plausible candidates disagree on task meaning or permission",
            )
    if best.ambiguity_notes:
        return IntentResolution(ResolutionStatus.NEEDS_CLARIFICATION, None,
                                "selected candidate retains unresolved ambiguity")
    # Intent interpretation is not authorization. Even an explicit command
    # must pass a separate policy/confirmation boundary before acting.
    frame = TaskIntentFrame(
        source_text_digest=hashlib.sha256(
            source_text.encode("utf-8")).hexdigest(),
        selected=best, alternatives=ranked[1:],
        permission_granted=PermissionScope.NONE,
        requires_clarification=False,
    )
    return IntentResolution(ResolutionStatus.RESOLVED, frame,
                            "interpretation resolved; no execution permission granted")


__all__ = [
    "EvidenceSpan", "IntentCandidate", "IntentResolution", "PermissionScope",
    "ResolutionStatus", "SpeechAct", "TaskFamily", "TaskIntentFrame",
    "resolve_intent",
]
