"""G74: protected operation-kernel boundary and tamper-evident audit chain.

Only explicitly registered host handlers can execute. Non-pure effects require
an exact, short-lived permission grant bound to the operation and task. Inputs
are size bounded before handler invocation; audit entries form a hash chain.
"""
from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Callable, Iterable, Mapping

from .core import GaifiaError, stable_digest
from .g35_operation_runtime import OperationEffect, OperationRegistry, OperationSpec


@dataclass(frozen=True, slots=True)
class PermissionGrant:
    task_id: str
    operation_id: str
    issued_at: int
    expires_at: int
    grant_id: str


@dataclass(frozen=True, slots=True)
class AuditEntry:
    sequence: int
    task_id: str
    operation_id: str
    effect: str
    input_digest: str
    outcome: str
    previous_digest: str
    digest: str


class ProtectedOperationKernel:
    """A policy-enforcing façade around the trusted operation registry."""

    def __init__(self, registry: OperationRegistry, *, max_input_bytes: int = 65536):
        if not isinstance(registry, OperationRegistry):
            raise GaifiaError("kernel requires an explicit trusted operation registry")
        if isinstance(max_input_bytes, bool) or not isinstance(max_input_bytes, int) or max_input_bytes < 128:
            raise GaifiaError("max_input_bytes must be at least 128")
        self._registry = registry
        self.max_input_bytes = max_input_bytes
        self._grants: dict[tuple[str, str], PermissionGrant] = {}
        self._audit: list[AuditEntry] = []

    def issue_grant(self, *, task_id: str, operation_id: str,
                    user_confirmed: bool, ttl_seconds: int = 60,
                    now: int | None = None) -> PermissionGrant:
        if not user_confirmed:
            raise GaifiaError("explicit user confirmation is required")
        if not task_id.strip() or self._registry.get(operation_id) is None:
            raise GaifiaError("grant must bind a known operation and task")
        spec, _ = self._registry.get(operation_id)
        if spec.effect is OperationEffect.PURE:
            raise GaifiaError("pure operations do not require permission grants")
        if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int) or not 1 <= ttl_seconds <= 300:
            raise GaifiaError("permission grant TTL must be within 1..300 seconds")
        issued = int(time.time()) if now is None else now
        grant = PermissionGrant(task_id, operation_id, issued, issued + ttl_seconds,
                                stable_digest([task_id, operation_id, issued, len(self._grants)]))
        self._grants[(task_id, operation_id)] = grant
        return grant

    def authorize(self, *, task_id: str, operation_id: str,
                  grant: PermissionGrant | None = None, now: int | None = None) -> bool:
        registered = self._registry.get(operation_id)
        if registered is None:
            return False
        spec, _ = registered
        if spec.effect is OperationEffect.PURE:
            return True
        current = int(time.time()) if now is None else now
        stored = self._grants.get((task_id, operation_id))
        return bool(grant and stored == grant and grant.issued_at <= current <= grant.expires_at)

    def validate_execution(self, *, task_id: str, operation_id: str,
                           input_payload: object,
                           grant: PermissionGrant | None = None,
                           now: int | None = None) -> str:
        registered = self._registry.get(operation_id)
        if registered is None:
            self._record(task_id, operation_id, "unknown", input_payload,
                         "blocked:unregistered", input_digest=stable_digest(input_payload))
            raise GaifiaError("operation is not registered in the protected kernel")
        spec, _ = registered
        digest = stable_digest(input_payload)
        size = len(digest.encode("ascii"))  # canonical digest is fixed-size; enforce actual serialized size below
        from .core import canonical_json
        size = len(canonical_json(input_payload).encode("utf-8"))
        if size > self.max_input_bytes:
            self._record(task_id, operation_id, spec.effect.value, input_payload,
                         "blocked:input-limit", input_digest=digest)
            raise GaifiaError("operation input exceeds protected kernel byte budget")
        if not self.authorize(task_id=task_id, operation_id=operation_id, grant=grant, now=now):
            self._record(task_id, operation_id, spec.effect.value, input_payload,
                         "blocked:permission", input_digest=digest)
            raise GaifiaError("operation permission is missing, expired or task-mismatched")
        self._record(task_id, operation_id, spec.effect.value, input_payload,
                     "authorized", input_digest=digest)
        return digest

    def record_outcome(self, *, task_id: str, operation_id: str,
                       input_payload: object, outcome: str) -> None:
        """Append the result of a previously authorized handler invocation."""
        if outcome not in {"complete", "failed", "deferred"}:
            raise GaifiaError("protected operation outcome is invalid")
        registered = self._registry.get(operation_id)
        if registered is None:
            raise GaifiaError("cannot record outcome for an unregistered operation")
        spec, _ = registered
        self._record(task_id, operation_id, spec.effect.value, input_payload,
                     outcome, input_digest=stable_digest(input_payload))

    def _record(self, task_id: str, operation_id: str, effect: str,
                payload: object, outcome: str, *, input_digest: str | None = None) -> None:
        from .core import canonical_json
        previous = self._audit[-1].digest if self._audit else "0" * 64
        entry_body = {
            "sequence": len(self._audit), "task_id": task_id,
            "operation_id": operation_id, "effect": effect,
            "input_digest": input_digest or stable_digest(payload), "outcome": outcome,
            "previous_digest": previous,
        }
        self._audit.append(AuditEntry(
            entry_body["sequence"], task_id, operation_id, effect,
            entry_body["input_digest"], outcome, previous, stable_digest(entry_body),
        ))

    @property
    def audit_entries(self) -> tuple[AuditEntry, ...]:
        return tuple(self._audit)

    def verify_audit_chain(self) -> bool:
        return verify_audit_entries(self._audit)


def verify_audit_entries(entries: Iterable[AuditEntry | Mapping[str, object]]) -> bool:
    """Verify an in-memory or persisted audit chain in sequence order."""
    previous = "0" * 64
    for index, row in enumerate(entries):
        if isinstance(row, AuditEntry):
            entry = row
        elif isinstance(row, Mapping):
            try:
                sequence = row["sequence"]
                fields = (
                    row["task_id"], row["operation_id"], row["effect"],
                    row["input_digest"], row["outcome"],
                    row["previous_digest"], row["digest"],
                )
                if (isinstance(sequence, bool) or not isinstance(sequence, int)
                        or any(not isinstance(value, str) for value in fields)):
                    return False
                entry = AuditEntry(sequence, *fields)
            except (KeyError, TypeError, ValueError):
                return False
        else:
            return False
        if (isinstance(entry.sequence, bool) or not isinstance(entry.sequence, int)
                or any(not isinstance(value, str) or not value for value in (
                    entry.task_id, entry.operation_id, entry.effect, entry.outcome,
                    entry.input_digest, entry.previous_digest, entry.digest,
                ))):
            return False
        if any(len(value) != 64 or any(ch not in "0123456789abcdef" for ch in value)
               for value in (entry.input_digest, entry.previous_digest, entry.digest)):
            return False
        body = {
            "sequence": entry.sequence, "task_id": entry.task_id,
            "operation_id": entry.operation_id, "effect": entry.effect,
            "input_digest": entry.input_digest, "outcome": entry.outcome,
            "previous_digest": entry.previous_digest,
        }
        if (entry.sequence != index or entry.previous_digest != previous
                or entry.digest != stable_digest(body)):
            return False
        previous = entry.digest
    return True


__all__ = [
    "AuditEntry", "PermissionGrant", "ProtectedOperationKernel",
    "verify_audit_entries",
]
