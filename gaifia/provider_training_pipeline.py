"""G82: connect pinned provider streams, source adapters and G77 intake.

The pipeline is bounded and cursor-resumable. Raw pages are processed in
memory and never written as a corpus. Only the small provider cursor checkpoint
is persisted. Unsupported records are rejected, never promoted to competence.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from .core import GaifiaError
from .provider_curriculum import (
    ProviderDatasetCard, ProviderReview, normalize_provider_rows,
)
from .remote_dataset_stream import (
    RemoteDatasetPin, stream_huggingface_rows_resumable, verify_remote_revision,
)
from .source_dataset_adapters import adapt_source_rows


@dataclass(frozen=True, slots=True)
class ProviderBatch:
    dataset_id: str
    revision: str
    source_format: str
    normalized_rows: tuple[dict[str, Any], ...]
    rejected: tuple[str, ...]
    intake_sha256: str
    rows_seen: int
    rows_accepted: int
    rows_rejected: int
    next_offset: int
    checkpoint_path: str


def prepare_provider_batch(
    *, dataset_id: str, revision: str, config: str, split: str,
    source_format: str, checkpoint_path: str | os.PathLike[str],
    review: ProviderReview, token: str | None = None,
    max_records: int = 500, page_size: int = 50,
    max_page_bytes: int = 2_000_000, max_total_bytes: int = 16 * 1024 * 1024,
) -> ProviderBatch:
    """Inspect and stream a pinned HF dataset through source and policy gates."""
    if source_format == "human_eval_programming_task":
        raise GaifiaError("HumanEval is sealed evaluation-only and cannot enter a training batch")
    pin = RemoteDatasetPin(dataset_id, revision, config, split)
    # Provider metadata is inspected by the caller and bound again here.
    from .remote_dataset_stream import inspect_huggingface_dataset
    card_data = inspect_huggingface_dataset(dataset_id, token=token)
    verify_remote_revision(pin, token=token)
    card = ProviderDatasetCard(
        dataset_id, revision, str(card_data.get("license_id") or ""),
        bool(card_data.get("gated")), bool(card_data.get("private")),
    )
    review.validate(card)
    raw_rows = []
    reports = []
    received_bytes = 0
    for row, report in stream_huggingface_rows_resumable(
        pin, checkpoint_path, max_records=max_records, page_size=page_size,
        max_page_bytes=max_page_bytes, token=token,
    ):
        encoded = json.dumps(row, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf-8")
        received_bytes += len(encoded)
        if received_bytes > max_total_bytes:
            raise GaifiaError("provider batch total byte budget exceeded")
        source_row = row.get("row", row) if isinstance(row, dict) else None
        if isinstance(source_row, dict) and not source_row.get("source_locator"):
            source_row["source_locator"] = f"rows/{max(0, report.next_offset - 1)}"
        raw_rows.append(row)
        reports.append(report)
    converted, adapter_rejected = adapt_source_rows(
        dataset_id, source_format, raw_rows, max_records=max_records,
        revision=revision, config=config, split=split,
    )
    # Re-wrap source-specific records into the exact G77 input shape.
    stream_pairs = []
    class _Report:
        def __init__(self, offset: int): self.next_offset = offset
    provider_offset = reports[-1].next_offset if reports else 0
    for row in converted:
        stream_pairs.append((row, _Report(provider_offset)))
    intake = normalize_provider_rows(
        stream_pairs, card=card, review=review,
        max_records=max_records, max_total_bytes=max_total_bytes,
    )
    normalized = tuple(json.loads(line.decode("utf-8")) for line in intake.jsonl_lines)
    return ProviderBatch(
        dataset_id, revision, source_format, normalized,
        tuple(adapter_rejected) + intake.rejected, intake.stream_sha256,
        len(raw_rows), len(normalized),
        len(raw_rows) - len(normalized), intake.next_offset,
        str(Path(checkpoint_path)),
    )


def prepare_external_typed_batch(
    *, dataset_id: str, revision: str, license_id: str,
    source_rows: Iterable[dict[str, Any]], review: ProviderReview,
    source_format: str = "gaifia_typed_v1", max_records: int = 200,
    max_total_bytes: int = 8 * 1024 * 1024,
) -> ProviderBatch:
    """Normalize a bounded non-HF provider batch through the shared G77 gate."""
    if source_format != "gaifia_typed_v1":
        raise GaifiaError("external knowledge providers must emit typed G77 records")
    if "humaneval" in dataset_id.casefold() or "human-eval" in dataset_id.casefold():
        raise GaifiaError("HumanEval is sealed evaluation-only and cannot enter a training batch")
    card = ProviderDatasetCard(dataset_id, revision, license_id)
    review.validate(card)
    rows = tuple(source_rows)
    if isinstance(max_records, bool) or not 1 <= max_records <= 5000 or len(rows) > max_records:
        raise GaifiaError("external provider batch exceeds record budget")
    converted, adapter_rejected = adapt_source_rows(
        dataset_id, source_format, rows, max_records=max_records,
    )
    class _Report:
        next_offset = len(rows)
    intake = normalize_provider_rows(
        ((row, _Report()) for row in converted),
        card=card, review=review, max_records=max_records,
        max_total_bytes=max_total_bytes,
    )
    normalized = tuple(json.loads(line.decode("utf-8")) for line in intake.jsonl_lines)
    return ProviderBatch(
        dataset_id, revision, source_format, normalized,
        tuple(adapter_rejected) + intake.rejected, intake.stream_sha256,
        len(rows), len(normalized), len(rows) - len(normalized),
        intake.next_offset, f"external:{dataset_id}@{revision}",
    )


def prepare_code_source_batch(
    *, pin: Any, source_rows: Iterable[dict[str, Any]], review: ProviderReview,
    max_records: int = 200, max_total_bytes: int = 8 * 1024 * 1024,
) -> ProviderBatch:
    """Feed explicitly fetched GitHub/GitLab/SWH files through the same G77 gate.

    The caller performs bounded discovery and selected-file retrieval with
    code_source_providers. This function binds the human review to the exact
    project/revision/licence pin, applies code_source_v1 normalization, then
    invokes the common duplicate, privacy, provenance and byte-budget intake.
    """
    from .code_source_providers import CodeSourcePin
    if not isinstance(pin, CodeSourcePin):
        raise GaifiaError("a validated immutable CodeSourcePin is required")
    if isinstance(max_records, bool) or not 1 <= max_records <= 5000:
        raise GaifiaError("max_records must be in 1..5000")
    if isinstance(max_total_bytes, bool) or not 1 <= max_total_bytes <= 16 * 1024 * 1024:
        raise GaifiaError("max_total_bytes exceeds provider intake safety limits")
    card = ProviderDatasetCard(pin.project, pin.revision, pin.license_id)
    review.validate(card)
    rows = tuple(source_rows)
    if len(rows) > max_records:
        raise GaifiaError("code source batch exceeds record budget")
    for index, row in enumerate(rows, 1):
        if (not isinstance(row, dict)
                or row.get("provider") != pin.provider
                or row.get("repository") != pin.project
                or row.get("revision") != pin.revision
                or row.get("license_id") != pin.license_id):
            raise GaifiaError(
                f"code source row {index} is not bound to the reviewed provider/project/revision/licence pin"
            )
    converted, adapter_rejected = adapt_source_rows(
        pin.project, "code_source_v1", rows, max_records=max_records,
    )
    class _Report:
        next_offset = len(rows)
    intake = normalize_provider_rows(
        ((row, _Report()) for row in converted),
        card=card, review=review, max_records=max_records,
        max_total_bytes=max_total_bytes,
    )
    normalized = tuple(json.loads(line.decode("utf-8")) for line in intake.jsonl_lines)
    return ProviderBatch(
        pin.project, pin.revision, "code_source_v1", normalized,
        tuple(adapter_rejected) + intake.rejected, intake.stream_sha256,
        len(rows), len(normalized), len(rows) - len(normalized),
        intake.next_offset,
        f"in-memory:{pin.provider}:{pin.project}@{pin.revision}",
    )


def run_developmental_curriculum(
    *, stage_runners: Mapping[Any, Callable[..., Any]],
    orchestrator: Any, manifest: Any, commit_candidate: Callable[..., str],
    max_stages: int = 6, resume: bool = False,
) -> Any:
    """Run the actual registered D0-D5 stage callbacks; missing stages block."""
    from .g67_staged_training import STAGE_ORDER
    if set(stage_runners) != set(STAGE_ORDER):
        missing = sorted(stage.value for stage in set(STAGE_ORDER) - set(stage_runners))
        extra = sorted(str(getattr(stage, "value", stage))
                       for stage in set(stage_runners) - set(STAGE_ORDER))
        raise GaifiaError(f"D0-D5 curriculum is incomplete; missing={missing}; extra={extra}")
    if not callable(commit_candidate):
        raise GaifiaError("transactional candidate commit callback is required")
    return orchestrator.run(
        manifest, stage_runners, commit_candidate,
        max_stages=max_stages, resume=resume,
    )


__all__ = ["ProviderBatch", "prepare_external_typed_batch", "prepare_code_source_batch", "prepare_provider_batch", "run_developmental_curriculum"]
