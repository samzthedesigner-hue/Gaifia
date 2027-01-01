"""G73: authenticated evaluator attestations for sealed qualification reports.

A report digest proves integrity only. This module adds HMAC authentication
using a caller-managed secret, explicit evaluator identity/version, expiry,
and one-time verification. Secrets are never serialized into the attestation.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import math
import time
from typing import Mapping

from .core import GaifiaError, stable_digest


@dataclass(frozen=True, slots=True)
class EvaluatorAttestation:
    evaluator_id: str
    evaluator_version: str
    report_digest: str
    split_digest: str
    issued_at: int
    expires_at: int
    nonce: str
    signature: str


def _payload(*, evaluator_id: str, evaluator_version: str, report_digest: str,
             split_digest: str, issued_at: int, expires_at: int, nonce: str) -> dict:
    return {
        "evaluator_id": evaluator_id, "evaluator_version": evaluator_version,
        "report_digest": report_digest, "split_digest": split_digest,
        "issued_at": issued_at, "expires_at": expires_at, "nonce": nonce,
        "algorithm": "HMAC-SHA256",
    }


def create_evaluator_attestation(
    *, evaluator_id: str, evaluator_version: str, report_digest: str,
    split_digest: str, secret: bytes, nonce: str,
    issued_at: int | None = None, ttl_seconds: int = 86400,
) -> EvaluatorAttestation:
    for label, value in (("evaluator_id", evaluator_id),
                         ("evaluator_version", evaluator_version),
                         ("nonce", nonce)):
        if not isinstance(value, str) or not value.strip():
            raise GaifiaError(label + " must be non-empty")
    for label, digest in (("report_digest", report_digest), ("split_digest", split_digest)):
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise GaifiaError(label + " must be lowercase SHA-256")
    if not isinstance(secret, bytes) or len(secret) < 32:
        raise GaifiaError("attestation secret must contain at least 32 bytes")
    if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int) or not 1 <= ttl_seconds <= 30 * 86400:
        raise GaifiaError("attestation TTL must be within 1..2592000 seconds")
    now = int(time.time()) if issued_at is None else issued_at
    if isinstance(now, bool) or not isinstance(now, int) or now < 0:
        raise GaifiaError("issued_at must be a non-negative integer")
    body = _payload(evaluator_id=evaluator_id, evaluator_version=evaluator_version,
                    report_digest=report_digest, split_digest=split_digest,
                    issued_at=now, expires_at=now + ttl_seconds, nonce=nonce)
    signature = hmac.new(secret, stable_digest(body).encode("ascii"), hashlib.sha256).hexdigest()
    return EvaluatorAttestation(evaluator_id, evaluator_version, report_digest,
                                split_digest, now, now + ttl_seconds, nonce, signature)


def verify_evaluator_attestation(
    attestation: EvaluatorAttestation, *, secret: bytes,
    expected_report_digest: str, expected_split_digest: str,
    now: int | None = None, minimum_evaluator_version: str | None = None,
) -> bool:
    if not isinstance(attestation, EvaluatorAttestation):
        raise GaifiaError("typed evaluator attestation is required")
    if not isinstance(secret, bytes) or len(secret) < 32:
        raise GaifiaError("attestation secret must contain at least 32 bytes")
    current = int(time.time()) if now is None else now
    if isinstance(current, bool) or not isinstance(current, int) or current < 0:
        raise GaifiaError("verification time must be a non-negative integer")
    if attestation.report_digest != expected_report_digest or attestation.split_digest != expected_split_digest:
        return False
    if attestation.issued_at > current or attestation.expires_at < current:
        return False
    if minimum_evaluator_version is not None and attestation.evaluator_version != minimum_evaluator_version:
        return False
    body = _payload(evaluator_id=attestation.evaluator_id,
                    evaluator_version=attestation.evaluator_version,
                    report_digest=attestation.report_digest,
                    split_digest=attestation.split_digest,
                    issued_at=attestation.issued_at, expires_at=attestation.expires_at,
                    nonce=attestation.nonce)
    expected = hmac.new(secret, stable_digest(body).encode("ascii"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, attestation.signature)


__all__ = ["EvaluatorAttestation", "create_evaluator_attestation", "verify_evaluator_attestation"]
