"""Bounded, revision-pinned Hugging Face dataset-server streaming.

This module never downloads or mirrors a corpus. It requests small row pages
from the provider, yields them immediately, and leaves HTTP caching to the
provider/CDN. No raw dataset bytes are written to disk.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import tempfile
import time
from typing import Any, Iterator
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from .core import GaifiaError, stable_digest
from .g25_curriculum import DatasetMetadata
from .g57_curriculum_adapters import (
    AdapterRequest, CurriculumAdapterRegistry, PreparedCurriculum,
    default_curriculum_registry,
)

_HF_DATASET_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*$")
_REVISION = re.compile(r"^[0-9a-f]{40}$")
_API = "https://datasets-server.huggingface.co"
_HUB = "https://huggingface.co"


@dataclass(frozen=True, slots=True)
class RemoteDatasetPin:
    dataset_id: str
    revision: str
    config: str
    split: str

    def __post_init__(self) -> None:
        if not _HF_DATASET_ID.fullmatch(self.dataset_id):
            raise GaifiaError("dataset_id must be an owner/name Hugging Face dataset")
        if not _REVISION.fullmatch(self.revision):
            raise GaifiaError("revision must be a full 40-character commit SHA")
        if not self.config or len(self.config) > 200:
            raise GaifiaError("config is required and must be <=200 characters")
        if not self.split or len(self.split) > 100:
            raise GaifiaError("split is required and must be <=100 characters")


@dataclass(frozen=True, slots=True)
class RemoteStreamReport:
    dataset_id: str
    revision: str
    config: str
    split: str
    rows_yielded: int
    pages_read: int
    bytes_received: int
    elapsed_seconds: float
    persisted_corpus: bool = False
    next_offset: int = 0



@dataclass(frozen=True, slots=True)
class RemoteStreamCheckpoint:
    """Small restart-safe cursor; never contains dataset rows or corpus bytes."""
    pin: RemoteDatasetPin
    next_offset: int = 0
    rows_acknowledged: int = 0

    def __post_init__(self) -> None:
        if (isinstance(self.next_offset, bool) or not isinstance(self.next_offset, int)
                or self.next_offset < 0):
            raise GaifiaError("checkpoint next_offset must be a non-negative integer")
        if (isinstance(self.rows_acknowledged, bool)
                or not isinstance(self.rows_acknowledged, int)
                or self.rows_acknowledged < 0):
            raise GaifiaError("checkpoint rows_acknowledged must be a non-negative integer")
        if self.rows_acknowledged > self.next_offset:
            raise GaifiaError("checkpoint acknowledged rows cannot exceed provider offset")

    def save(self, path: str | os.PathLike[str]) -> None:
        target = Path(path)
        body = {
            "schema": 1,
            "dataset_id": self.pin.dataset_id,
            "revision": self.pin.revision,
            "config": self.pin.config,
            "split": self.pin.split,
            "next_offset": self.next_offset,
            "rows_acknowledged": self.rows_acknowledged,
        }
        envelope = {**body, "digest": stable_digest(body)}
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix="." + target.name + ".", suffix=".tmp",
                                         dir=target.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(envelope, stream, sort_keys=True, separators=(",", ":"))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, target)
        except Exception:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
            raise

    @classmethod
    def load(cls, path: str | os.PathLike[str],
             pin: RemoteDatasetPin) -> "RemoteStreamCheckpoint":
        target = Path(path)
        if not target.exists():
            return cls(pin)
        try:
            envelope = json.loads(target.read_text(encoding="utf-8"))
            if not isinstance(envelope, dict) or envelope.get("schema") != 1:
                raise GaifiaError("unsupported remote stream checkpoint schema")
            body = {key: envelope[key] for key in (
                "schema", "dataset_id", "revision", "config", "split",
                "next_offset", "rows_acknowledged")}
            if envelope.get("digest") != stable_digest(body):
                raise GaifiaError("remote stream checkpoint integrity check failed")
            expected = (pin.dataset_id, pin.revision, pin.config, pin.split)
            actual = tuple(body[key] for key in ("dataset_id", "revision", "config", "split"))
            if actual != expected:
                raise GaifiaError("remote stream checkpoint belongs to a different dataset pin")
            return cls(pin, body["next_offset"], body["rows_acknowledged"])
        except GaifiaError:
            raise
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise GaifiaError("invalid remote stream checkpoint") from exc


def stream_huggingface_rows_resumable(
    pin: RemoteDatasetPin,
    checkpoint_path: str | os.PathLike[str],
    *,
    max_records: int = 500,
    page_size: int = 50,
    max_page_bytes: int = 2_000_000,
    timeout: float = 20.0,
    token: str | None = None,
) -> Iterator[tuple[dict[str, Any], RemoteStreamReport]]:
    """Resume from a durable cursor and acknowledge each row after consumer advance.

    The checkpoint advances only when the consumer requests the next item,
    giving at-least-once replay if a process stops between receiving and
    acknowledging a row. A crash therefore cannot silently skip an unconsumed
    row. Only cursor metadata is persisted.
    """
    checkpoint = RemoteStreamCheckpoint.load(checkpoint_path, pin)
    for row, report in stream_huggingface_rows(
        pin, max_records=max_records, page_size=page_size,
        max_page_bytes=max_page_bytes, timeout=timeout,
        start_offset=checkpoint.next_offset, token=token,
    ):
        yield row, report
        checkpoint = RemoteStreamCheckpoint(
            pin, report.next_offset, checkpoint.rows_acknowledged + 1)
        checkpoint.save(checkpoint_path)

@dataclass(frozen=True, slots=True)
class RemoteStreamDigest:
    dataset_id: str
    revision: str
    config: str
    split: str
    rows: int
    canonical_bytes: int
    stream_sha256: str
    provider_bytes_received: int


def _canonical_jsonl(row: dict[str, Any]) -> bytes:
    try:
        return (json.dumps(
            row, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ) + "\n").encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise GaifiaError("remote row is not canonical JSON data") from exc


def compute_huggingface_stream_digest(
    pin: RemoteDatasetPin,
    *,
    max_records: int = 500,
    page_size: int = 50,
    max_page_bytes: int = 2_000_000,
    max_total_bytes: int = 20_000_000,
    timeout: float = 20.0,
    token: str | None = None,
) -> RemoteStreamDigest:
    """Compute the canonical JSONL digest in memory without writing a corpus."""
    if isinstance(max_total_bytes, bool) or not isinstance(max_total_bytes, int) or max_total_bytes <= 0:
        raise GaifiaError("max_total_bytes must be positive")
    digest = hashlib.sha256()
    rows = canonical_bytes = provider_bytes = 0
    for row, report in stream_huggingface_rows(
        pin, max_records=max_records, page_size=page_size,
        max_page_bytes=max_page_bytes, timeout=timeout, token=token,
    ):
        encoded = _canonical_jsonl(row)
        canonical_bytes += len(encoded)
        if canonical_bytes > max_total_bytes:
            raise GaifiaError("remote canonical stream exceeded total byte budget")
        digest.update(encoded)
        rows += 1
        provider_bytes = report.bytes_received
    return RemoteStreamDigest(
        pin.dataset_id, pin.revision, pin.config, pin.split,
        rows, canonical_bytes, digest.hexdigest(), provider_bytes,
    )


def prepare_huggingface_curriculum(
    pin: RemoteDatasetPin,
    metadata: DatasetMetadata,
    *,
    registry: CurriculumAdapterRegistry | None = None,
    format_id: str = "jsonl",
    schema_version: int = 1,
    seed: int = 0,
    max_records: int = 500,
    page_size: int = 50,
    max_page_bytes: int = 2_000_000,
    max_total_bytes: int = 20_000_000,
    timeout: float = 20.0,
    token: str | None = None,
) -> PreparedCurriculum:
    """Stream a pinned provider split through G57 without saving corpus bytes.

    The metadata fingerprint must be the canonical JSONL digest returned by
    compute_huggingface_stream_digest for this exact dataset/config/split/revision.
    The adapter still enforces reviewed schema, licensing and group-level splits.
    """
    if not isinstance(pin, RemoteDatasetPin) or not isinstance(metadata, DatasetMetadata):
        raise GaifiaError("remote curriculum requires a typed pin and dataset metadata")
    if metadata.dataset_id != pin.dataset_id or metadata.version != pin.revision:
        raise GaifiaError("dataset metadata does not match the immutable remote pin")
    if isinstance(max_records, bool) or not isinstance(max_records, int) or max_records < 3:
        raise GaifiaError("max_records must be at least three")
    if metadata.record_count > max_records:
        raise GaifiaError("dataset exceeds the bounded in-memory curriculum record limit")
    if isinstance(max_total_bytes, bool) or not isinstance(max_total_bytes, int) or max_total_bytes <= 0:
        raise GaifiaError("max_total_bytes must be positive")

    def lines() -> Iterator[bytes]:
        total = 0
        for row, _ in stream_huggingface_rows(
            pin, max_records=max_records, page_size=page_size,
            max_page_bytes=max_page_bytes, timeout=timeout, token=token,
        ):
            encoded = _canonical_jsonl(row)
            total += len(encoded)
            if total > max_total_bytes:
                raise GaifiaError("remote curriculum exceeded total byte budget")
            yield encoded

    request = AdapterRequest(
        metadata, lines(), metadata.content_fingerprint,
        max_records=max_records, max_line_bytes=max_page_bytes,
        max_total_bytes=max_total_bytes,
    )
    selected_registry = registry or default_curriculum_registry()
    return selected_registry.prepare(
        request, format_id=format_id, schema_version=schema_version, seed=seed,
    )


def _get_json(url: str, *, timeout: float, max_response_bytes: int, token: str | None = None) -> tuple[dict[str, Any], int]:
    request = Request(url, headers={
        "Accept": "application/json",
        "User-Agent": "Gaifia-Remote-Curriculum/1.0",
    })
    if token and token.strip():
        request.add_header("Authorization", "Bearer " + token.strip())
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(max_response_bytes + 1)
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise GaifiaError(f"remote dataset provider request failed: {exc}") from exc
    if len(raw) > max_response_bytes:
        raise GaifiaError("remote provider response exceeded the configured page byte limit")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GaifiaError("remote provider returned invalid JSON") from exc
    if not isinstance(payload, dict):
        raise GaifiaError("remote provider response must be a JSON object")
    return payload, len(raw)



def inspect_huggingface_dataset(dataset_id: str, *, timeout: float = 15.0,
                                token: str | None = None) -> dict[str, Any]:
    """Read provider card metadata only; never fetch dataset payload files."""
    if not isinstance(dataset_id, str) or not re.fullmatch(
            r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", dataset_id):
        raise GaifiaError("dataset_id must be owner/name")
    url = "https://huggingface.co/api/datasets/" + quote(dataset_id, safe="/")
    payload, _ = _get_json(url, timeout=timeout, max_response_bytes=2_000_000,
                           token=token)
    card = payload.get("cardData")
    license_id = card.get("license") if isinstance(card, dict) else None
    return {
        "dataset_id": payload.get("id", dataset_id),
        "revision": payload.get("sha"),
        "license_id": license_id if isinstance(license_id, str) else None,
        "gated": payload.get("gated", False),
        "private": payload.get("private", False),
    }

def verify_remote_revision(pin: RemoteDatasetPin, *, timeout: float = 15.0, token: str | None = None) -> None:
    """Confirm the requested immutable commit exists before reading any rows."""
    url = f"{_HUB}/api/datasets/{pin.dataset_id}/revision/{pin.revision}"
    payload, _ = _get_json(url, timeout=timeout, max_response_bytes=1_000_000, token=token)
    sha = payload.get("sha")
    if sha != pin.revision:
        raise GaifiaError("Hugging Face revision response did not match the requested commit SHA")


def stream_huggingface_rows(
    pin: RemoteDatasetPin,
    *,
    max_records: int = 500,
    page_size: int = 50,
    max_page_bytes: int = 2_000_000,
    timeout: float = 20.0,
    verify_revision: bool = True,
    start_offset: int = 0,
    token: str | None = None,
) -> Iterator[tuple[dict[str, Any], RemoteStreamReport]]:
    """Yield (row, cumulative_report) without downloading the complete dataset.

    The caller controls the maximum number of records. Provider pagination is
    used with small pages (1..100). A revision is mandatory; no floating
    'main' or latest alias is accepted. The function does not persist pages.
    """
    for name, value in (("max_records", max_records), ("page_size", page_size),
                        ("max_page_bytes", max_page_bytes)):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise GaifiaError(f"{name} must be a positive integer")
    if page_size > 100:
        raise GaifiaError("page_size cannot exceed the provider's 100-row page limit")
    if max_records > 100_000:
        raise GaifiaError("max_records exceeds the hard remote-stream safety cap")
    if isinstance(start_offset, bool) or not isinstance(start_offset, int) or start_offset < 0:
        raise GaifiaError("start_offset must be a non-negative integer")
    if timeout <= 0 or timeout > 120:
        raise GaifiaError("timeout must be in (0, 120] seconds")

    if verify_revision:
        verify_remote_revision(pin, timeout=timeout, token=token)

    started = time.monotonic()
    offset = start_offset
    pages = 0
    received = 0
    yielded = 0
    while yielded < max_records:
        length = min(page_size, max_records - yielded)
        query = urlencode({
            "dataset": pin.dataset_id,
            "config": pin.config,
            "split": pin.split,
            "offset": offset,
            "length": length,
            "revision": pin.revision,
        })
        payload, byte_count = _get_json(
            f"{_API}/rows?{query}", timeout=timeout,
            max_response_bytes=max_page_bytes, token=token,
        )
        pages += 1
        received += byte_count
        rows = payload.get("rows")
        if not isinstance(rows, list):
            raise GaifiaError("provider response is missing its rows array")
        if not rows:
            break
        for row_index, wrapped in enumerate(rows):
            if not isinstance(wrapped, dict) or not isinstance(wrapped.get("row"), dict):
                raise GaifiaError("provider returned a malformed row envelope")
            yielded += 1
            report = RemoteStreamReport(
                pin.dataset_id, pin.revision, pin.config, pin.split,
                yielded, pages, received, time.monotonic() - started, False,
                offset + row_index + 1,
            )
            yield wrapped["row"], report
            if yielded >= max_records:
                break
        offset += len(rows)
        total = payload.get("num_rows_total")
        if isinstance(total, int) and offset >= total:
            break
        if len(rows) < length:
            break


__all__ = ["RemoteDatasetPin", "RemoteStreamCheckpoint", "RemoteStreamReport",
           "stream_huggingface_rows", "stream_huggingface_rows_resumable",
           "inspect_huggingface_dataset", "verify_remote_revision"]
