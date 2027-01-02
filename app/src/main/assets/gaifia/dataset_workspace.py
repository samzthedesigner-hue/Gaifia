"""G94: universal dataset workspace intake and read-only CodeVault bridge.

Paste/import is format-neutral: JSONL/JSON preserve typed task records; CSV/TSV
preserve tabular rows; plain text/Markdown become document records. Media and
multimodal datasets are represented by JSON/JSONL manifests with asset URIs and
their source-provided annotations. Intake never invents labels or trains data.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Mapping

from .core import GaifiaError, stable_digest
from .provider_curriculum import _validate_task

MAX_PASTE_BYTES = 8 * 1024 * 1024
MAX_ROWS = 20_000
MAX_ROW_BYTES = 256 * 1024


@dataclass(frozen=True, slots=True)
class DatasetPasteBatch:
    dataset_name: str
    domain: str
    source_family_id: str
    format: str
    rows: tuple[dict[str, Any], ...]
    rejected: tuple[str, ...]
    digest: str
    bytes_received: int


def _safe_text(value: Any, field: str, limit: int = MAX_ROW_BYTES) -> str:
    if not isinstance(value, str) or not value.strip():
        raise GaifiaError(f"{field} must be non-empty text")
    if len(value.encode("utf-8")) > limit:
        raise GaifiaError(f"{field} exceeds size limit")
    return value.strip()


def _row_identity(row: dict[str, Any], source_family: str, index: int) -> dict[str, Any]:
    result = dict(row)
    result.setdefault("task_id", "paste:" + hashlib.sha256(
        (source_family + ":" + str(index) + ":" + json.dumps(
            result, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )).encode("utf-8")
    ).hexdigest())
    result.setdefault("source_family_id", source_family)
    if "source_reference" not in result:
        result["source_reference"] = f"user-paste:{source_family}#row-{index}"
    return result


def _decode_rows(text: str, fmt: str, language: str) -> tuple[dict[str, Any], ...]:
    if fmt == "auto":
        stripped = text.lstrip()
        if stripped.startswith("[") or stripped.startswith("{"):
            fmt = "json"
        elif "\t" in text and "," not in text:
            fmt = "tsv"
        elif "," in text.splitlines()[0]:
            fmt = "csv"
        else:
            fmt = "text"
    if fmt in {"jsonl", "ndjson"}:
        values = [json.loads(line) for line in text.splitlines() if line.strip()]
    elif fmt == "json":
        parsed = json.loads(text)
        values = parsed if isinstance(parsed, list) else [parsed]
    elif fmt in {"csv", "tsv"}:
        reader = csv.DictReader(io.StringIO(text), delimiter="," if fmt == "csv" else "\t")
        if not reader.fieldnames:
            raise GaifiaError("tabular paste requires a header row")
        values = [dict(row) for row in reader]
    elif fmt in {"text", "markdown", "md"}:
        chunks = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        values = [{"task_type": "document_text", "text": chunk,
                   "language": language, "source_reference": f"user-paste:paragraph-{i}"}
                  for i, chunk in enumerate(chunks, 1)]
    else:
        raise GaifiaError("unsupported paste format")
    if not isinstance(values, list) or not values or len(values) > MAX_ROWS:
        raise GaifiaError("dataset must contain 1..20000 records")
    if any(not isinstance(row, dict) for row in values):
        raise GaifiaError("structured datasets must contain JSON objects per record")
    return tuple(values)


def prepare_pasted_dataset(
    text: str, *, dataset_name: str, domain: str, source_family_id: str,
    format: str = "auto", language: str = "und",
) -> DatasetPasteBatch:
    text = _safe_text(text, "pasted dataset", MAX_PASTE_BYTES)
    name = _safe_text(dataset_name, "dataset_name", 300)
    domain = _safe_text(domain, "domain", 100).casefold()
    family = _safe_text(source_family_id, "source_family_id", 300)
    if format not in {"auto", "json", "jsonl", "ndjson", "csv", "tsv", "text", "markdown", "md"}:
        raise GaifiaError("unsupported paste format")
    raw_rows = _decode_rows(text, format, _safe_text(language, "language", 40))
    accepted: list[dict[str, Any]] = []
    rejected: list[str] = []
    for index, raw in enumerate(raw_rows, 1):
        try:
            row = _row_identity(raw, family, index)
            if len(json.dumps(row, ensure_ascii=False).encode("utf-8")) > MAX_ROW_BYTES:
                raise GaifiaError("record exceeds size limit")
            # Keep unknown but structurally valid provider records in the
            # review workspace; only recognized task types can be training-ready.
            if row.get("task_type") in {
                "arithmetic", "nary_integer_expression", "relational_chain",
                "relational_branching", "language_construction", "python_structure",
                "text_comprehension", "dialogue_response", "narrative_structure",
                "poetry_analysis", "audio_transcription", "video_understanding",
                "chromium_extraction_workflow", "translation_pair", "lexical_entry",
                "knowledge_relation", "research_abstract", "tabular_observation",
                "instruction_example", "code_review_task", "software_debug_task",
                "code_artifact", "fact_assertion", "scientific_claim", "temporal_event",
                "geospatial_observation", "mathematical_proof", "programming_task",
                "algorithmic_task", "document_text", "narrative_text", "poetry_text",
                "conversation_text",
            }:
                error = _validate_task(row)
                if error:
                    raise GaifiaError(error)
            accepted.append(row)
        except (GaifiaError, ValueError, TypeError) as exc:
            rejected.append(f"row-{index}:{str(exc)[:160]}")
    if not accepted:
        raise GaifiaError("no valid records; " + "; ".join(rejected[:5]))
    digest = stable_digest({"name": name, "domain": domain, "family": family, "rows": accepted})
    detected = format
    if format == "auto":
        stripped = text.lstrip()
        detected = ("json" if stripped.startswith(("[", "{")) else
                   "tsv" if "\t" in text and "," not in text else
                   "csv" if "," in text.splitlines()[0] else "text")
    return DatasetPasteBatch(name, domain, family, detected, tuple(accepted),
                             tuple(rejected), digest, len(text.encode("utf-8")))


@dataclass(frozen=True, slots=True)
class CodeVaultImportPage:
    records: tuple[dict[str, Any], ...]
    next_cursor: str | None
    source_revision: str


class CodeVaultReadOnlyClient:
    """Read-only bridge to a CodeVault server endpoint backed by Neon/D1.

    The server owns DB credentials and performs allowlisted SQL/API reads.
    Gaifia never receives DATABASE_URL, SYNC_SECRET or raw database access.
    Endpoint contract: GET ?cursor=...&limit=... -> {records, next_cursor, revision}.
    """
    def __init__(self, endpoint: str, *, bearer_token: str | None = None,
                 timeout_seconds: float = 15.0) -> None:
        parsed = urllib.parse.urlsplit(endpoint)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise GaifiaError("CodeVault bridge requires a credential-free HTTPS endpoint")
        if parsed.port not in (None, 443):
            raise GaifiaError("CodeVault bridge only accepts standard HTTPS")
        if timeout_seconds <= 0 or timeout_seconds > 30:
            raise GaifiaError("CodeVault request timeout must be in 0..30 seconds")
        self.endpoint = endpoint
        self.bearer_token = bearer_token
        self.timeout_seconds = timeout_seconds

    def fetch_page(self, *, cursor: str | None = None, limit: int = 200) -> CodeVaultImportPage:
        if isinstance(limit, bool) or not 1 <= limit <= 500:
            raise GaifiaError("CodeVault page limit must be in 1..500")
        query = urllib.parse.urlencode({"limit": limit, **({"cursor": cursor} if cursor else {})})
        url = self.endpoint + ("&" if "?" in self.endpoint else "?") + query
        headers = {"Accept": "application/json"}
        if self.bearer_token:
            headers["Authorization"] = "Bearer " + self.bearer_token
        request = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                if response.status != 200:
                    raise GaifiaError("CodeVault bridge returned a non-success status")
                payload = json.loads(response.read(4 * 1024 * 1024 + 1))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise GaifiaError("CodeVault dataset import request failed") from exc
        if not isinstance(payload, Mapping) or not isinstance(payload.get("records"), list):
            raise GaifiaError("CodeVault bridge response must contain records[]")
        if len(payload["records"]) > limit or any(not isinstance(row, dict) for row in payload["records"]):
            raise GaifiaError("CodeVault bridge returned an invalid or oversized page")
        revision = _safe_text(payload.get("revision"), "CodeVault source revision", 200)
        next_cursor = payload.get("next_cursor")
        if next_cursor is not None and (not isinstance(next_cursor, str) or len(next_cursor) > 2048):
            raise GaifiaError("CodeVault next_cursor is invalid")
        return CodeVaultImportPage(tuple(payload["records"]), next_cursor, revision)


def prepare_codevault_page(
    page: CodeVaultImportPage, *, dataset_name: str, domain: str,
    source_family_id: str = "codevault:source-code",
) -> DatasetPasteBatch:
    if not isinstance(page, CodeVaultImportPage):
        raise GaifiaError("validated CodeVault page is required")
    rows = []
    for index, record in enumerate(page.records, 1):
        # CodeVault source files are imported as inert code artifacts. They are
        # not executed and require the normal rights/review gates downstream.
        source = record.get("source")
        path = record.get("path")
        repository = record.get("repository")
        if not all(isinstance(v, str) and v.strip() for v in (source, path, repository)):
            continue
        rows.append({
            "task_type": "code_artifact", "task_id": f"codevault:{page.source_revision}:{index}",
            "provider": record.get("provider", "codevault"), "repository": repository,
            "revision": record.get("revision", page.source_revision), "license_id": record.get("license_id", ""),
            "path": path, "language": record.get("language", "unknown"),
            "source": source, "sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
            "source_reference": record.get("source_reference", f"codevault:{repository}/{path}"),
            "source_family_id": source_family_id,
        })
    if not rows:
        raise GaifiaError("CodeVault page contains no importable source-code records")
    payload = json.dumps(rows, ensure_ascii=False)
    return prepare_pasted_dataset(payload, dataset_name=dataset_name, domain=domain,
                                  source_family_id=source_family_id, format="json")


__all__ = ["CodeVaultImportPage", "CodeVaultReadOnlyClient", "DatasetPasteBatch",
           "prepare_codevault_page", "prepare_pasted_dataset"]
