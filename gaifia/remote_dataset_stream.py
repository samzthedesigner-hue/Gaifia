"""Bounded, revision-pinned Hugging Face dataset-server streaming.

This module never downloads or mirrors a corpus. It requests small row pages
from the provider, yields them immediately, and leaves HTTP caching to the
provider/CDN. No raw dataset bytes are written to disk.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
import time
from typing import Any, Iterator
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .core import GaifiaError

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


def _get_json(url: str, *, timeout: float, max_response_bytes: int) -> tuple[dict[str, Any], int]:
    request = Request(url, headers={
        "Accept": "application/json",
        "User-Agent": "Gaifia-Remote-Curriculum/1.0",
        # Permit normal intermediary/provider caching; never force a local mirror.
        "Cache-Control": "public, max-age=300",
    })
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


def verify_remote_revision(pin: RemoteDatasetPin, *, timeout: float = 15.0) -> None:
    """Confirm the requested immutable commit exists before reading any rows."""
    url = f"{_HUB}/api/datasets/{pin.dataset_id}/revision/{pin.revision}"
    payload, _ = _get_json(url, timeout=timeout, max_response_bytes=1_000_000)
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
        verify_remote_revision(pin, timeout=timeout)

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
            max_response_bytes=max_page_bytes,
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


__all__ = ["RemoteDatasetPin", "RemoteStreamReport",
           "stream_huggingface_rows", "verify_remote_revision"]
