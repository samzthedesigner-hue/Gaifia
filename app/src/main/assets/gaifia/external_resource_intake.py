"""Safe submission queue for external websites and dataset links.

Submission records are inert and never fetched or trained on automatically.
A later reviewed ingestion stage must verify rights, provenance, safety, format,
content digest and split policy before any content can enter a curriculum.
"""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit
import hashlib
import ipaddress
import json

from .core import CognitiveRecord, GaifiaError, Provenance
from .persistent_store import PersistentCognitiveStore


@dataclass(frozen=True, slots=True)
class ExternalResourceSubmission:
    submission_id: str
    url: str
    resource_kind: str
    title: str
    notes: str
    submitted_by: str
    status: str = "pending_review"


def _validate_public_https_url(value: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 2048:
        raise GaifiaError("URL must be non-empty and at most 2048 characters")
    try:
        parsed = urlsplit(value.strip())
        if parsed.scheme.lower() != "https" or not parsed.hostname:
            raise GaifiaError("only absolute HTTPS URLs are accepted")
        if parsed.username is not None or parsed.password is not None:
            raise GaifiaError("URLs containing credentials are not accepted")
        host = parsed.hostname.rstrip(".").lower()
        if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
            raise GaifiaError("local network destinations are not accepted")
        try:
            address = ipaddress.ip_address(host.strip("[]"))
        except ValueError:
            address = None
        if address is not None and (not address.is_global):
            raise GaifiaError("non-public IP destinations are not accepted")
        if parsed.port not in (None, 443):
            raise GaifiaError("only the standard HTTPS port is accepted")
        return parsed.geturl()
    except ValueError as exc:
        raise GaifiaError("malformed resource URL") from exc


def submit_external_resource(
    store: PersistentCognitiveStore,
    url: str,
    *,
    resource_kind: str = "unknown",
    title: str = "",
    notes: str = "",
    submitted_by: str = "owner",
) -> ExternalResourceSubmission:
    """Queue a link for human review without performing network access."""
    normalized = _validate_public_https_url(url)
    if resource_kind not in {"website", "dataset", "documentation", "paper", "repository", "unknown"}:
        raise GaifiaError("unsupported external resource kind")
    for name, value in (("title", title), ("notes", notes), ("submitted_by", submitted_by)):
        if not isinstance(value, str) or len(value) > (5000 if name == "notes" else 300):
            raise GaifiaError(f"invalid {name}")
    if not submitted_by.strip():
        raise GaifiaError("submitted_by must be non-empty")
    submission_id = "external-resource:" + hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    payload = {
        "schema": 1, "url": normalized, "resource_kind": resource_kind,
        "title": title.strip(), "notes": notes.strip(),
        "submitted_by": submitted_by.strip(), "status": "pending_review",
        "network_fetched": False, "training_eligible": False,
    }
    existing = store.get(submission_id)
    if existing is not None:
        if existing.kind != "external_resource_submission" or existing.payload != payload:
            raise GaifiaError("URL already submitted with different metadata; edit/review the existing record")
    else:
        store.add(CognitiveRecord(
            submission_id, "external_resource_submission", payload,
            Provenance("user-submitted-link", "manual_submission", revision="1", locator=normalized),
        ))
    return ExternalResourceSubmission(submission_id, normalized, resource_kind,
                                      title.strip(), notes.strip(), submitted_by.strip())


def list_external_resources(store: PersistentCognitiveStore) -> tuple[ExternalResourceSubmission, ...]:
    rows = []
    for record in store.records():
        if record.kind != "external_resource_submission":
            continue
        p = record.payload
        rows.append(ExternalResourceSubmission(
            record.record_id, p["url"], p["resource_kind"], p["title"],
            p["notes"], p["submitted_by"], p["status"],
        ))
    return tuple(sorted(rows, key=lambda x: x.submission_id))


__all__ = ["ExternalResourceSubmission", "submit_external_resource", "list_external_resources"]
