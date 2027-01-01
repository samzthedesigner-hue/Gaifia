"""G68: fail-closed independent human qualification for a D0-D5 release."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import base64
import binascii
from types import MappingProxyType
from typing import Callable, Mapping

from .core import GaifiaError, stable_digest
from .g55_training_contract import (
    DEFAULT_GATES, GateEvidence, evaluate_gate,
)


RELEASE_SCOPE = "gaifia-d0-d5-release"
SIGNATURE_ALGORITHM = "ed25519"


def _digest(value: str) -> bool:
    return (isinstance(value, str) and len(value) == 64
            and all(ch in "0123456789abcdef" for ch in value))


def _utc(value: str, field: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError) as exc:
        raise GaifiaError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise GaifiaError(f"{field} must include a UTC offset")
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class QualificationReport:
    run_id: str
    blueprint_digest: str
    source_revision: str
    stage_evidence: Mapping[str, GateEvidence]
    held_out_groups: Mapping[str, tuple[str, ...]]
    resource_profile_digest: str
    device_profile_digest: str
    test_report_digest: str
    known_limitations: tuple[str, ...]
    generated_at: str

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or not self.run_id.strip():
            raise GaifiaError("qualification run ID is required")
        if not _digest(self.blueprint_digest):
            raise GaifiaError("qualification blueprint digest is invalid")
        if (not isinstance(self.source_revision, str)
                or len(self.source_revision) not in {40, 64}
                or any(ch not in "0123456789abcdef" for ch in self.source_revision)):
            raise GaifiaError("qualification source revision must be a full commit SHA")
        expected = {gate.gate_id: gate for gate in DEFAULT_GATES}
        evidence = dict(self.stage_evidence)
        if set(evidence) != set(expected):
            raise GaifiaError("qualification requires evidence for every D0-D5 gate")
        for gate_id, gate in expected.items():
            row = evidence[gate_id]
            if not isinstance(row, GateEvidence) or row.gate_id != gate_id:
                raise GaifiaError(f"invalid evidence for {gate_id}")
            if not evaluate_gate(gate, row):
                raise GaifiaError(f"qualification blocked: {gate_id} has not passed")
        groups = {key: tuple(value) for key, value in self.held_out_groups.items()}
        if set(groups) != set(expected):
            raise GaifiaError("qualification requires held-out group IDs for every stage")
        seen = set()
        for gate_id, values in groups.items():
            if not values or any(not isinstance(x, str) or not x.strip() for x in values):
                raise GaifiaError(f"{gate_id} has no valid held-out group IDs")
            if len(set(values)) != len(values) or seen.intersection(values):
                raise GaifiaError("D0-D5 held-out group IDs must be unique and disjoint")
            seen.update(values)
        for name in ("resource_profile_digest", "device_profile_digest", "test_report_digest"):
            if not _digest(getattr(self, name)):
                raise GaifiaError(f"{name} must be a SHA-256 digest")
        limitations = tuple(self.known_limitations)
        if not limitations or any(not isinstance(x, str) or not x.strip() for x in limitations):
            raise GaifiaError("qualification report must disclose known limitations")
        _utc(self.generated_at, "generated_at")
        object.__setattr__(self, "stage_evidence", MappingProxyType(evidence))
        object.__setattr__(self, "held_out_groups", MappingProxyType(groups))
        object.__setattr__(self, "known_limitations", limitations)

    @property
    def digest(self) -> str:
        return stable_digest({
            "run_id": self.run_id,
            "blueprint_digest": self.blueprint_digest,
            "source_revision": self.source_revision,
            "stage_evidence": {
                key: {
                    "status": value.status.value,
                    "metrics": dict(value.metrics),
                    "examples_evaluated": value.examples_evaluated,
                    "held_out_split_digest": value.held_out_split_digest,
                    "hard_constraints_passed": value.hard_constraints_passed,
                    "report_digest": value.report_digest,
                } for key, value in sorted(self.stage_evidence.items())
            },
            "held_out_groups": {
                key: values for key, values in sorted(self.held_out_groups.items())
            },
            "resource_profile_digest": self.resource_profile_digest,
            "device_profile_digest": self.device_profile_digest,
            "test_report_digest": self.test_report_digest,
            "known_limitations": self.known_limitations,
            "generated_at": self.generated_at,
        })


@dataclass(frozen=True, slots=True)
class QualificationAttestation:
    reviewer_id: str
    reviewer_role: str
    key_id: str
    algorithm: str
    scope: str
    report_digest: str
    source_revision: str
    issued_at: str
    expires_at: str
    signature: str

    def __post_init__(self) -> None:
        for name in ("reviewer_id", "reviewer_role", "key_id", "algorithm",
                     "scope", "source_revision", "signature"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise GaifiaError(f"attestation {name} is required")
        if not _digest(self.report_digest):
            raise GaifiaError("attestation report digest is invalid")
        if self.algorithm != SIGNATURE_ALGORITHM:
            raise GaifiaError("qualification requires Ed25519 reviewer signatures")
        _utc(self.issued_at, "issued_at")
        _utc(self.expires_at, "expires_at")

    def signed_message(self) -> bytes:
        return stable_digest({
            "reviewer_id": self.reviewer_id,
            "reviewer_role": self.reviewer_role,
            "key_id": self.key_id,
            "algorithm": self.algorithm,
            "scope": self.scope,
            "report_digest": self.report_digest,
            "source_revision": self.source_revision,
            "issued_at": self.issued_at,
            "expires_at": self.expires_at,
        }).encode("ascii")


def build_ed25519_verifier(public_keys: Mapping[str, str | bytes]) -> Callable[[str, str, bytes, str], bool]:
    """Build a verifier from trusted reviewer public keys; private keys never enter Gaifia."""
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError as exc:
        raise GaifiaError("cryptography is required for Ed25519 qualification verification") from exc
    trusted = {}
    for key_id, encoded in public_keys.items():
        if not isinstance(key_id, str) or not key_id.strip():
            raise GaifiaError("trusted reviewer key ID is required")
        try:
            raw = (bytes.fromhex(encoded) if isinstance(encoded, str) and len(encoded) == 64
                   else base64.b64decode(encoded, validate=True) if isinstance(encoded, str)
                   else bytes(encoded))
            if len(raw) != 32:
                raise ValueError("Ed25519 public key must be 32 bytes")
            trusted[key_id] = Ed25519PublicKey.from_public_bytes(raw)
        except (ValueError, TypeError, binascii.Error) as exc:
            raise GaifiaError(f"invalid Ed25519 public key: {key_id}") from exc

    def verify(key_id: str, algorithm: str, message: bytes, signature: str) -> bool:
        key = trusted.get(key_id)
        if key is None or algorithm != SIGNATURE_ALGORITHM:
            return False
        try:
            raw_signature = (
                bytes.fromhex(signature) if len(signature) == 128
                else base64.b64decode(signature, validate=True)
            )
            key.verify(raw_signature, message)
            return True
        except (InvalidSignature, ValueError, TypeError, binascii.Error):
            return False

    return verify


@dataclass(frozen=True, slots=True)
class QualificationDecision:
    qualified: bool
    report_digest: str
    reviewer_id: str | None
    reason: str


def qualify_release(
    report: QualificationReport,
    attestation: QualificationAttestation,
    signature_verifier: Callable[[str, str, bytes, str], bool] | None,
    *,
    now: datetime | None = None,
) -> QualificationDecision:
    """Verify an independent review signature; no self-attestation fallback exists."""
    if not isinstance(report, QualificationReport) or not isinstance(attestation, QualificationAttestation):
        raise GaifiaError("qualification requires typed report and attestation")
    if signature_verifier is None or not callable(signature_verifier):
        return QualificationDecision(False, report.digest, attestation.reviewer_id,
                                     "no trusted signature verifier is configured")
    if attestation.reviewer_role != "independent_human_evaluator":
        return QualificationDecision(False, report.digest, attestation.reviewer_id,
                                     "reviewer is not an independent human evaluator")
    if attestation.scope != RELEASE_SCOPE:
        return QualificationDecision(False, report.digest, attestation.reviewer_id,
                                     "attestation scope does not cover D0-D5 release")
    if attestation.report_digest != report.digest:
        return QualificationDecision(False, report.digest, attestation.reviewer_id,
                                     "attestation report digest does not match")
    if attestation.source_revision != report.source_revision:
        return QualificationDecision(False, report.digest, attestation.reviewer_id,
                                     "attestation source revision does not match")
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise GaifiaError("qualification verification time must be timezone-aware")
    current = current.astimezone(timezone.utc)
    issued = _utc(attestation.issued_at, "issued_at")
    expires = _utc(attestation.expires_at, "expires_at")
    if issued > current + timedelta(minutes=5) or expires <= current:
        return QualificationDecision(False, report.digest, attestation.reviewer_id,
                                     "attestation is expired or not yet valid")
    if expires <= issued or expires - issued > timedelta(days=30):
        return QualificationDecision(False, report.digest, attestation.reviewer_id,
                                     "attestation validity window is invalid")
    try:
        verified = signature_verifier(
            attestation.key_id, attestation.algorithm,
            attestation.signed_message(), attestation.signature,
        )
    except Exception:
        verified = False
    if not verified:
        return QualificationDecision(False, report.digest, attestation.reviewer_id,
                                     "independent reviewer signature verification failed")
    return QualificationDecision(
        True, report.digest, attestation.reviewer_id,
        "all D0-D5 gates and independent reviewer attestation passed",
    )


__all__ = [
    "QualificationAttestation", "QualificationDecision", "QualificationReport",
    "RELEASE_SCOPE", "SIGNATURE_ALGORITHM", "build_ed25519_verifier", "qualify_release",
]
