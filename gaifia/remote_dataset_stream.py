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



def search_huggingface_datasets(
    query: str, *, limit: int = 30, timeout: float = 15.0,
    token: str | None = None,
) -> tuple[dict[str, Any], ...]:
    """Search Hub dataset metadata across domains; never fetch dataset files."""
    if not isinstance(query, str) or not query.strip() or len(query) > 200:
        raise GaifiaError("dataset search query must be non-empty and <=200 characters")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise GaifiaError("dataset search limit must be in 1..100")
    url = _HUB + "/api/datasets?" + urlencode({
        "search": query.strip(), "limit": limit, "full": "true",
    })
    request = Request(url, headers={
        "Accept": "application/json",
        "User-Agent": "Gaifia-Remote-Curriculum/1.0",
    })
    if token and token.strip():
        request.add_header("Authorization", "Bearer " + token.strip())
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(2_000_001)
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise GaifiaError(f"Hugging Face dataset search failed: {exc}") from exc
    if len(raw) > 2_000_000:
        raise GaifiaError("Hugging Face dataset search exceeded metadata byte budget")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GaifiaError("Hugging Face dataset search returned invalid JSON") from exc
    if not isinstance(payload, list):
        raise GaifiaError("Hugging Face dataset search response must be a list")
    results = []
    for item in payload[:limit]:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            continue
        card = item.get("cardData") if isinstance(item.get("cardData"), dict) else {}
        results.append({
            "dataset_id": item["id"], "revision": item.get("sha"),
            "license_id": card.get("license"),
            "tags": tuple(tag for tag in item.get("tags", []) if isinstance(tag, str)),
            "gated": bool(item.get("gated", False)),
            "private": bool(item.get("private", False)),
            "downloads": item.get("downloads"),
        })
    return tuple(results)


_HF_DOMAIN_TERMS = {
    "language": ("language", "grammar", "text"),
    "lexical_semantics": ("wordnet", "lexical", "vocabulary"),
    "facts": ("knowledge", "facts", "wikipedia"),
    "knowledge_graph": ("knowledge graph", "wikidata", "relations"),
    "conversation": ("dialogue", "conversation", "chat"),
    "stories": ("stories", "narrative", "fiction"),
    "literature": ("literature", "books", "fiction"),
    "poetry": ("poetry", "poem"),
    "programming": ("code", "programming", "software"),
    "code_search": ("code search", "code retrieval", "repository search"),
    "code_generation": ("code generation", "program synthesis", "code completion"),
    "debugging": ("debugging", "bug fixing", "program repair"),
    "mobile_development": ("android development", "mobile software", "mobile applications"),
    "android": ("android source code", "android applications", "android development"),
    "software_engineering": ("software engineering", "code review", "debugging"),
    "software_history": ("software history", "repository history", "version control"),
    "repository_provenance": ("software heritage", "repository provenance", "source code origin"),
    "algorithms": ("algorithms", "data structures", "algorithm design"),
    "computer_science": ("computer science", "programming languages", "computer systems"),
    "research_metadata": ("research papers", "scholarly metadata", "citations"),
    "sound_understanding": ("sound event", "audio caption", "acoustic scene"),
    "social_reasoning": ("social dialogue", "social reasoning", "empathetic dialogue"),
    "instruction": ("instruction following", "instruction dataset"),
    "medicine": ("medical", "biomedical", "clinical text"),
    "mathematics": ("mathematics", "math", "algebra"),
    "logic": ("logic", "deduction", "reasoning"),
    "science": ("science", "scientific", "research"),
    "biology": ("biology", "biomedical"),
    "chemistry": ("chemistry", "chemical"),
    "physics": ("physics", "physical science"),
    "history": ("history", "historical"),
    "geography": ("geography", "geospatial"),
    "economics": ("economics", "economic data"),
    "audio": ("audio", "sound"),
    "speech": ("speech", "automatic speech recognition", "transcription"),
    "music": ("music", "audio music"),
    "video": ("video", "video caption"),
    "vision": ("image", "visual understanding"),
    "documents": ("document understanding", "document parsing"),
    "ocr": ("ocr", "text recognition"),
    "weather": ("weather", "meteorology"),
    "climate": ("climate", "climate data"),
    "earth_science": ("earth science", "remote sensing"),
    "space": ("space", "astronomy"),
    "linguistics": ("linguistics", "phonology", "morphology", "syntax", "semantics"),
    "multilingual": ("multilingual", "cross-lingual", "parallel corpus"),
    "translation": ("translation", "parallel text", "machine translation"),
    "education": ("education", "educational assessment", "pedagogy"),
    "psychology": ("psychology", "human behaviour", "cognitive psychology"),
    "sociology": ("sociology", "social structures", "social science"),
    "law": ("law", "case law", "legal text"),
    "politics": ("politics", "public policy", "political science"),
    "finance": ("finance", "accounting", "financial data"),
    "business": ("business", "market data", "management"),
    "agriculture": ("agriculture", "crop science", "food systems"),
    "environment": ("environment", "biodiversity", "ecology"),
    "engineering": ("engineering", "electrical engineering", "mechanical engineering"),
    "robotics": ("robotics", "robot learning", "control systems"),
    "cybersecurity": ("cybersecurity", "vulnerability", "software security"),
    "statistics": ("statistics", "statistical inference", "probability"),
    "materials_science": ("materials science", "materials engineering", "chemistry materials"),
    "energy": ("energy", "power systems", "renewable energy"),
    "arts": ("arts", "creative arts", "art history"),
    "music_theory": ("music theory", "composition", "music notation"),
    "accessibility": ("accessibility", "inclusive design", "assistive technology"),
    "cooking": ("cooking", "recipes", "food science"),
    "games": ("games", "video games", "game design"),
    "sports": ("sports", "athletics", "sports science"),
    "transportation": ("transportation", "traffic systems", "logistics"),
    "architecture": ("architecture", "urban planning", "built environment"),
    "philosophy": ("philosophy", "epistemology", "ethics"),
    "religion_mythology": ("religion", "mythology", "folklore"),
    "design": ("design", "industrial design", "user experience"),
    "geospatial": ("geospatial", "remote sensing", "geographic information systems"),
    "documentation": ("software documentation", "technical writing", "API documentation"),
    "tests": ("software testing", "unit testing", "test generation"),
    "machine_learning": ("machine learning", "model evaluation", "dataset"),
    "health_research": ("health research", "public health", "epidemiology"),
    "research": ("research", "scientific method", "scholarly work"),
    "web_research": ("web research", "web pages", "information retrieval"),
}


def search_huggingface_domain(
    domain: str, *, limit: int = 30, timeout: float = 15.0,
    token: str | None = None,
) -> tuple[dict[str, Any], ...]:
    """Search HF across a domain's common dataset tags/names, deduplicated."""
    if not isinstance(domain, str) or domain.casefold() not in _HF_DOMAIN_TERMS:
        raise GaifiaError("unsupported Hugging Face learning domain")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise GaifiaError("domain discovery limit must be in 1..100")
    terms = _HF_DOMAIN_TERMS[domain.casefold()]
    per_query = min(100, max(1, (limit + len(terms) - 1) // len(terms)))
    found: dict[str, dict[str, Any]] = {}
    for term in terms:
        for item in search_huggingface_datasets(
            term, limit=per_query, timeout=timeout, token=token,
        ):
            found.setdefault(item["dataset_id"], item)
            if len(found) >= limit:
                return tuple(found.values())
    return tuple(found.values())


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
           "inspect_huggingface_dataset", "search_huggingface_datasets", "search_huggingface_domain", "verify_remote_revision"]
