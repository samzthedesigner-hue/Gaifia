"""G33: bounded streaming intake for reviewed JSONL curriculum records.

This adapter validates and normalizes experiences; it does not parse meaning,
train a learner, or treat imported text as acquired competence.
"""
from __future__ import annotations
from dataclasses import dataclass
import hashlib
import json
from typing import Iterable

from .g25_curriculum import (
    DatasetMetadata, Experience, IntakeStatus, assess_dataset, fingerprint_text,
)
from .core import GaifiaError

@dataclass(frozen=True, slots=True)
class StreamIntakeResult:
    experiences: tuple[Experience, ...]
    rejected: tuple[str, ...]
    stream_sha256: str
    bytes_read: int
    lines_read: int

def read_jsonl_experiences(
    metadata: DatasetMetadata,
    lines: Iterable[bytes | str],
    *,
    expected_stream_sha256: str,
    max_records: int = 100_000,
    max_line_bytes: int = 1_000_000,
    max_total_bytes: int = 100_000_000,
) -> StreamIntakeResult:
    """Read a reviewed JSONL stream under strict byte/record limits.

    Each nonblank row requires experience_id, group_id, content,
    safety_reviewed=true, and contains_personal_data=false. Optional
    source_locator preserves a source position. The raw byte stream hash must
    match the caller's independently obtained manifest hash before any
    accepted experiences are returned.
    """
    decision = assess_dataset(metadata)
    if decision.status is not IntakeStatus.ELIGIBLE:
        raise GaifiaError("dataset is not eligible for streaming intake: " +
                          "; ".join(decision.reasons))
    if expected_stream_sha256 != metadata.content_fingerprint:
        raise GaifiaError("expected stream hash must match the approved dataset fingerprint")
    if min(max_records, max_line_bytes, max_total_bytes) <= 0:
        raise GaifiaError("stream limits must be positive")
    if len(expected_stream_sha256) != 64:
        raise GaifiaError("expected stream hash must be SHA-256")
    digest = hashlib.sha256()
    accepted: list[Experience] = []
    rejected: list[str] = []
    total_bytes = 0
    lines_read = 0
    seen_ids: set[str] = set()
    seen_content: set[str] = set()
    for line_no, item in enumerate(lines, 1):
        if isinstance(item, str):
            raw = item.encode("utf-8")
        elif isinstance(item, bytes):
            raw = item
        else:
            raise GaifiaError(f"line {line_no}: stream item must be bytes or str")
        total_bytes += len(raw)
        lines_read += 1
        if len(raw) > max_line_bytes:
            raise GaifiaError(f"line {line_no}: line byte limit exceeded")
        if total_bytes > max_total_bytes:
            raise GaifiaError("stream total byte limit exceeded")
        digest.update(raw)
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            rejected.append(f"{line_no}:invalid_utf8")
            continue
        if not text.strip():
            rejected.append(f"{line_no}:blank_record")
            continue
        if len(accepted) >= max_records:
            rejected.append(f"{line_no}:record_budget_exhausted")
            continue
        try:
            row = json.loads(text)
        except (json.JSONDecodeError, RecursionError):
            rejected.append(f"{line_no}:invalid_json")
            continue
        if not isinstance(row, dict):
            rejected.append(f"{line_no}:record_must_be_object")
            continue
        required = {"experience_id", "group_id", "content",
                    "safety_reviewed", "contains_personal_data"}
        allowed = required | {"source_locator"}
        if not required.issubset(row) or not set(row).issubset(allowed):
            rejected.append(f"{line_no}:invalid_record_fields")
            continue
        eid, group, content = row["experience_id"], row["group_id"], row["content"]
        if not all(isinstance(x, str) and x.strip() for x in (eid, group, content)):
            rejected.append(f"{line_no}:missing_or_invalid_text_field")
            continue
        if not isinstance(row["safety_reviewed"], bool) or row["safety_reviewed"] is not True:
            rejected.append(f"{line_no}:safety_review_not_confirmed")
            continue
        if not isinstance(row["contains_personal_data"], bool) or row["contains_personal_data"] is not False:
            rejected.append(f"{line_no}:personal_data_not_cleared")
            continue
        locator = row.get("source_locator")
        if locator is not None and (not isinstance(locator, str) or not locator.strip()):
            rejected.append(f"{line_no}:invalid_source_locator")
            continue
        content_hash = fingerprint_text(content)
        if eid in seen_ids:
            rejected.append(f"{line_no}:duplicate_experience_id")
            continue
        if content_hash in seen_content:
            rejected.append(f"{line_no}:duplicate_content")
            continue
        seen_ids.add(eid)
        seen_content.add(content_hash)
        accepted.append(Experience(eid, metadata.dataset_id, metadata.domain,
                                   group, content, content_hash, locator))
    actual = digest.hexdigest()
    if actual != expected_stream_sha256:
        raise GaifiaError("stream SHA-256 does not match approved dataset fingerprint")
    if not accepted:
        rejected.append("no_eligible_experiences")
    return StreamIntakeResult(tuple(accepted), tuple(rejected), actual,
                              total_bytes, lines_read)

__all__ = ["StreamIntakeResult", "read_jsonl_experiences"]
