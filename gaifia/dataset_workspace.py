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
                "code_artifact", "code_artifact_candidate", "fact_assertion", "scientific_claim", "temporal_event",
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
    """Client for CodeVault's deployed public, read-only source-file API.

    Reads only indexed public source files from GitHub, GitLab, Codeberg and
    Software Heritage. It cannot read snippets, private/user records, write
    data, or issue SQL. Neon credentials remain inside CodeVault.
    """
    DEFAULT_ENDPOINT = "https://codevault-edge.samzthedesigner.workers.dev/api/public/v1"

    def __init__(self, endpoint: str = DEFAULT_ENDPOINT, *,
                 bearer_token: str | None = None,
                 timeout_seconds: float = 15.0) -> None:
        parsed = urllib.parse.urlsplit(endpoint)
        if (parsed.scheme != "https" or parsed.hostname != "codevault-edge.samzthedesigner.workers.dev"
                or parsed.username or parsed.password or parsed.port not in (None, 443)
                or parsed.query or parsed.fragment):
            raise GaifiaError("CodeVault bridge must use the verified HTTPS public API host")
        if not parsed.path.rstrip("/").endswith("/api/public/v1"):
            raise GaifiaError("CodeVault bridge requires the /api/public/v1 base path")
        if timeout_seconds <= 0 or timeout_seconds > 30:
            raise GaifiaError("CodeVault request timeout must be in 0..30 seconds")
        self.endpoint = endpoint.rstrip("/")
        self.timeout_seconds = timeout_seconds
        # The documented public API is unauthenticated and read-only. Never
        # forward device, database, or app credentials to it.
        self.bearer_token = None

    def _get_json(self, url: str, max_bytes: int) -> dict[str, Any]:
        request = urllib.request.Request(url, headers={
            "Accept": "application/json", "User-Agent": "Gaifia-CodeVault-ReadOnly/1.0",
        }, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                if response.status != 200:
                    raise GaifiaError("CodeVault public API returned a non-success status")
                raw = response.read(max_bytes + 1)
            if len(raw) > max_bytes:
                raise GaifiaError("CodeVault public API response exceeded its byte budget")
            payload = json.loads(raw.decode("utf-8"))
        except GaifiaError:
            raise
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError,
                UnicodeDecodeError, OSError) as exc:
            raise GaifiaError("CodeVault public source import request failed") from exc
        if not isinstance(payload, dict):
            raise GaifiaError("CodeVault public API returned a non-object response")
        return payload

    def fetch_page(self, *, cursor: str | None = None, limit: int = 10,
                   query: str = "", platform: str = "", language: str = "",
                   database: str = "neon") -> CodeVaultImportPage:
        if database not in {"neon", "d1"}:
            raise GaifiaError("CodeVault source database must be neon or d1")
        if isinstance(limit, bool) or not 1 <= limit <= 10:
            raise GaifiaError("CodeVault page limit must be in 1..10 to bound full-content reads")
        if cursor is None or cursor == "":
            offset = 0
        elif isinstance(cursor, str) and cursor.isdigit() and len(cursor) <= 10:
            offset = int(cursor)
        else:
            raise GaifiaError("CodeVault cursor must be a numeric offset from its public API")
        params = urllib.parse.urlencode({
            "limit": limit, "offset": offset, "q": query[:120],
            "platform": platform, "language": language[:40],
        })
        listing = self._get_json(self.endpoint + "/source-files?" + params, 2_000_000)
        items = listing.get("data")
        pagination = listing.get("pagination")
        if not isinstance(items, list) or not isinstance(pagination, dict):
            raise GaifiaError("CodeVault source-file list lacks data[] or pagination")
        if len(items) > limit:
            raise GaifiaError("CodeVault public API exceeded the requested page limit")
        records: list[dict[str, Any]] = []
        api_version = "1.1.0"
        for item in items:
            if not isinstance(item, dict):
                continue
            file_id = item.get("id")
            provider = item.get("platform")
            repository = item.get("repository_name")
            path = item.get("path")
            language_name = item.get("language")
            if (not isinstance(file_id, str) or not re.fullmatch(r"[a-f0-9-]{8,64}", file_id, re.I)
                    or provider not in {"github", "gitlab", "codeberg", "software_heritage"}
                    or not all(isinstance(v, str) and v.strip()
                               for v in (repository, path, language_name))):
                continue
            content_path = ("/source-files/" if database == "neon" else "/mirror/source-files/")
            content_url = self.endpoint + content_path + urllib.parse.quote(file_id, safe="") + "/content"
            payload = self._get_json(content_url, 400_000)
            data = payload.get("data")
            meta = payload.get("meta")
            if not isinstance(data, dict) or not isinstance(meta, dict) or meta.get("read_only") is not True:
                continue
            api_version = str(meta.get("api_version", api_version))
            source = data.get("content")
            if (not isinstance(source, str) or data.get("content_truncated") is True
                    or len(source.encode("utf-8")) > 250_000 or "\x00" in source):
                continue
            records.append({
                "provider": provider, "repository": repository, "path": path,
                "language": language_name, "source": source,
                "source_blob_sha": item.get("sha"),
                "source_database": database,
                "source_file_id": file_id,
                "source_reference": content_url,
            })
        next_offset = pagination.get("next_offset")
        if next_offset is not None and (isinstance(next_offset, bool)
                or not isinstance(next_offset, int) or next_offset < offset):
            raise GaifiaError("CodeVault pagination returned an invalid next offset")
        next_cursor = str(next_offset) if next_offset is not None else None
        return CodeVaultImportPage(tuple(records), next_cursor,
                                   "codevault-public-api:" + api_version)


def prepare_codevault_page(
    page: CodeVaultImportPage, *, dataset_name: str, domain: str,
    source_family_id: str = "codevault:public-source-files",
) -> DatasetPasteBatch:
    if not isinstance(page, CodeVaultImportPage):
        raise GaifiaError("validated CodeVault page is required")
    rows = []
    for index, record in enumerate(page.records, 1):
        source = record.get("source")
        path = record.get("path")
        repository = record.get("repository")
        provider = record.get("provider")
        language = record.get("language")
        source_reference = record.get("source_reference")
        if not all(isinstance(v, str) and v.strip()
                   for v in (source, path, repository, provider, language, source_reference)):
            continue
        rows.append({
            "task_type": "code_artifact_candidate",
            "task_id": f"codevault-candidate:{record.get('source_file_id', index)}",
            "provider": provider, "repository": repository, "path": path,
            "language": language, "source": source,
            "sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
            "source_blob_sha": record.get("source_blob_sha"),
            "source_database": record.get("source_database", "neon"),
            "source_reference": source_reference,
            "review_status": "pending",
        })
    if not rows:
        raise GaifiaError("CodeVault page contains no importable public source files")
    payload = json.dumps(rows, ensure_ascii=False)
    return prepare_pasted_dataset(payload, dataset_name=dataset_name, domain=domain,
                                  source_family_id=source_family_id, format="json")


__all__ = ["CodeVaultImportPage", "CodeVaultReadOnlyClient", "DatasetPasteBatch",
           "prepare_codevault_page", "prepare_pasted_dataset"]
