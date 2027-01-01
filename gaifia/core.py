"""Gaifia G0: small, deterministic trusted substrate.

This module deliberately contains no language model, network client, or dynamic
code execution. It provides typed terms, provenance-bearing records,
canonical serialization, and explicit resource budgets for later cognition.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from enum import Enum
import hashlib
import json
import time
import threading
from typing import Any, Iterable


class GaifiaError(ValueError):
    """Base error for invalid cognitive-state data."""


class TermKind(str, Enum):
    CONSTANT = "constant"
    VARIABLE = "variable"


@dataclass(frozen=True, slots=True)
class Term:
    name: str
    kind: TermKind = TermKind.CONSTANT
    type_name: str = "entity"

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise GaifiaError("term name must be non-empty")
        if not self.type_name or not self.type_name.strip():
            raise GaifiaError("term type must be non-empty")
        if self.kind is TermKind.VARIABLE and not self.name[0].isupper():
            raise GaifiaError("variable names must begin with an uppercase letter")


@dataclass(frozen=True, slots=True)
class Atom:
    predicate: str
    arguments: tuple[Term, ...]
    context: str = "default"

    def __post_init__(self) -> None:
        if not self.predicate or not self.predicate.strip():
            raise GaifiaError("predicate must be non-empty")
        if not self.context or not self.context.strip():
            raise GaifiaError("context must be non-empty")
        if not isinstance(self.arguments, tuple):
            object.__setattr__(self, "arguments", tuple(self.arguments))
        if any(not isinstance(arg, Term) for arg in self.arguments):
            raise GaifiaError("all atom arguments must be Terms")


@dataclass(frozen=True, slots=True)
class Provenance:
    source_id: str
    source_kind: str
    revision: str | None = None
    locator: str | None = None
    acquired_at: str | None = None

    def __post_init__(self) -> None:
        if not self.source_id.strip() or not self.source_kind.strip():
            raise GaifiaError("provenance requires source_id and source_kind")


class RecordStatus(str, Enum):
    ACTIVE = "active"
    DISPUTED = "disputed"
    RETRACTED = "retracted"
    SUPERSEDED = "superseded"


@dataclass(frozen=True, slots=True)
class CognitiveRecord:
    record_id: str
    kind: str
    payload: dict[str, Any]
    provenance: Provenance
    dependencies: tuple[str, ...] = ()
    status: RecordStatus = RecordStatus.ACTIVE
    version: int = 1

    def __post_init__(self) -> None:
        if not self.record_id.strip() or not self.kind.strip():
            raise GaifiaError("record_id and kind must be non-empty")
        if self.version < 1:
            raise GaifiaError("record version must be >= 1")
        if len(set(self.dependencies)) != len(self.dependencies):
            raise GaifiaError("duplicate dependencies are not allowed")
        if self.record_id in self.dependencies:
            raise GaifiaError("a record cannot depend on itself")


def _normal(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if hasattr(value, "__dataclass_fields__"):
        return {item.name: _normal(getattr(value, item.name)) for item in fields(value)}
    if isinstance(value, dict):
        return {str(k): _normal(value[k]) for k in sorted(value, key=str)}
    if isinstance(value, (tuple, list)):
        return [_normal(v) for v in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise GaifiaError(f"unsupported serialization type: {type(value).__name__}")


def canonical_json(value: Any) -> str:
    """Stable JSON representation; rejects arbitrary Python objects."""
    return json.dumps(_normal(value), ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def stable_digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


@dataclass(slots=True)
class ResourceBudget:
    max_steps: int = 100_000
    max_depth: int = 128
    max_candidates: int = 1_000
    max_records: int = 100_000
    max_wall_seconds: float = 10.0
    steps_used: int = 0
    candidates_used: int = 0
    records_used: int = 0
    cancelled: bool = False
    cancel_reason: str | None = None
    _started: float = field(default_factory=time.monotonic, repr=False)
    _lock: Any = field(default_factory=threading.RLock, repr=False, compare=False)

    def __post_init__(self) -> None:
        if min(self.max_steps, self.max_depth, self.max_candidates,
               self.max_records) < 0 or self.max_wall_seconds < 0:
            raise GaifiaError("budget limits cannot be negative")

    def cancel(self, reason: str = "task cancelled") -> None:
        if not isinstance(reason, str) or not reason.strip():
            raise GaifiaError("cancellation reason must be non-empty text")
        with self._lock:
            self.cancelled = True
            self.cancel_reason = reason.strip()

    def _check_time(self) -> None:
        if self.cancelled:
            raise BudgetExceeded(self.cancel_reason or "task cancelled")
        if time.monotonic() - self._started > self.max_wall_seconds:
            raise BudgetExceeded("wall-time budget exhausted")

    def snapshot_usage(self) -> dict[str, int | bool]:
        with self._lock:
            return {
                "steps": self.steps_used,
                "candidates": self.candidates_used,
                "records": self.records_used,
                "cancelled": self.cancelled,
            }

    def consume_steps(self, amount: int = 1, *, depth: int = 0) -> None:
        if amount < 0 or depth < 0:
            raise GaifiaError("consumption and depth must be non-negative")
        with self._lock:
            self._check_time()
            if depth > self.max_depth or self.steps_used + amount > self.max_steps:
                raise BudgetExceeded("step/depth budget exhausted")
            self.steps_used += amount

    def consume_candidate(self, amount: int = 1) -> None:
        if amount < 0:
            raise GaifiaError("candidate amount must be non-negative")
        with self._lock:
            self._check_time()
            if self.candidates_used + amount > self.max_candidates:
                raise BudgetExceeded("candidate budget exhausted")
            self.candidates_used += amount

    def consume_record(self, amount: int = 1) -> None:
        if amount < 0:
            raise GaifiaError("record amount must be non-negative")
        with self._lock:
            self._check_time()
            if self.records_used + amount > self.max_records:
                raise BudgetExceeded("record budget exhausted")
            self.records_used += amount


class BudgetExceeded(GaifiaError):
    """Raised when a task must stop rather than exceed its declared budget."""


class CognitiveStore:
    """In-memory G0 store; persistence is intentionally deferred to a later gate."""

    def __init__(self, budget: ResourceBudget | None = None) -> None:
        self.budget = budget or ResourceBudget()
        self._records: dict[str, CognitiveRecord] = {}

    def add(self, record: CognitiveRecord) -> None:
        if record.record_id in self._records:
            raise GaifiaError(f"record already exists: {record.record_id}")
        missing = [dep for dep in record.dependencies if dep not in self._records]
        if missing:
            raise GaifiaError(f"unknown dependencies: {', '.join(missing)}")
        self.budget.consume_record()
        self._records[record.record_id] = record

    def get(self, record_id: str) -> CognitiveRecord | None:
        return self._records.get(record_id)

    def records(self, *, status: RecordStatus | None = None) -> tuple[CognitiveRecord, ...]:
        values = (r for r in self._records.values()
                  if status is None or r.status is status)
        return tuple(sorted(values, key=lambda r: r.record_id))

    def replace_status(self, record_id: str, status: RecordStatus) -> CognitiveRecord:
        from dataclasses import replace
        current = self._records.get(record_id)
        if current is None:
            raise GaifiaError(f"unknown record: {record_id}")
        updated = replace(current, status=status, version=current.version + 1)
        self._records[record_id] = updated
        return updated

    def snapshot(self) -> str:
        """Deterministic snapshot suitable for tests/checkpoints."""
        return canonical_json(self.records())


__all__ = [
    "Atom", "BudgetExceeded", "CognitiveRecord", "CognitiveStore",
    "GaifiaError", "Provenance", "RecordStatus", "ResourceBudget",
    "Term", "TermKind", "canonical_json", "stable_digest",
]

# G2 implementation continues in gaifia/incremental.py.
