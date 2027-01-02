"""G94: read-only CodeVault public API adapter for Gaifia.

Imports indexed public source files from CodeVault's Neon-backed API and,
optionally, checks the bounded D1 mirror. This adapter never writes to
CodeVault, accesses database credentials, executes code, or promotes imported
files past pending provenance/licence review.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import re
from typing import Any, Iterator
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, quote, urlsplit
from urllib.request import Request, urlopen

from .core import GaifiaError
from .code_source_providers import _safe_path


DEFAULT_BASE_URL = "https://codevault-edge.samzthedesigner.workers.dev/api/public/v1"
CODEVAULT_PLATFORMS = frozenset({"github", "gitlab", "codeberg", "software_heritage"})
MAX_PAGE_SIZE = 100
MAX_CONTENT_BYTES = 250_000
MAX_RESPONSE_BYTES = 400_000
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True, slots=True)
class CodeVaultAPI:
    base_url: str = DEFAULT_BASE_URL
    timeout: float = 15.0
    max_response_bytes: int = MAX_RESPONSE_BYTES

    def __post_init__(self) -> None:
        parsed = urlsplit(self.base_url)
        if (parsed.scheme != "https" or parsed.hostname != "codevault-edge.samzthedesigner.workers.dev"
                or parsed.path.rstrip("/") != "/api/public/v1" or parsed.query or parsed.fragment):
            raise GaifiaError("CodeVault API base URL must be the verified public HTTPS endpoint")
        if not 0 < self.timeout <= 30:
            raise GaifiaError("CodeVault API timeout must be in 0..30 seconds")
        if not 1024 <= self.max_response_bytes <= 2_000_000:
            raise GaifiaError("CodeVault API response budget is outside safe bounds")

    def _get_json(self, route: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if not route.startswith("/") or ".." in route.split("/"):
            raise GaifiaError("invalid CodeVault API route")
        url = self.base_url.rstrip("/") + route
        if params:
            url += "?" + urlencode(params)
        request = Request(url, headers={
            "Accept": "application/json",
            "User-Agent": "Gaifia-CodeVault-ReadAdapter/1.0",
        }, method="GET")
        try:
            with urlopen(request, timeout=self.timeout) as response:
                final = urlsplit(response.geturl())
                if final.scheme != "https" or final.hostname != "codevault-edge.samzthedesigner.workers.dev":
                    raise GaifiaError("CodeVault API redirected outside its verified HTTPS host")
                if getattr(response, "status", 200) != 200:
                    raise GaifiaError("CodeVault API returned a non-success status")
                raw = response.read(self.max_response_bytes + 1)
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise GaifiaError(f"CodeVault public API request failed: {exc}") from exc
        if len(raw) > self.max_response_bytes:
            raise GaifiaError("CodeVault API response exceeded the configured byte budget")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise GaifiaError("CodeVault API returned invalid JSON") from exc
        if not isinstance(payload, dict):
            raise GaifiaError("CodeVault API response envelope must be an object")
        return payload

    def list_source_files(
        self, *, query: str = "", platform: str | None = None,
        language: str | None = None, limit: int = 100, offset: int = 0,
    ) -> "CodeVaultPage":
        if isinstance(limit, bool) or not 1 <= limit <= MAX_PAGE_SIZE:
            raise GaifiaError("CodeVault page limit must be in 1..100")
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise GaifiaError("CodeVault offset must be a non-negative integer")
        if not isinstance(query, str) or len(query) > 300:
            raise GaifiaError("CodeVault query must be text of at most 300 characters")
        if platform is not None and platform not in CODEVAULT_PLATFORMS:
            raise GaifiaError("unsupported CodeVault source platform")
        if language is not None and (not isinstance(language, str) or len(language) > 80):
            raise GaifiaError("invalid CodeVault language filter")
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if query.strip():
            params["q"] = query.strip()
        if platform:
            params["platform"] = platform
        if language:
            params["language"] = language
        payload = self._get_json("/source-files", params)
        data = payload.get("data")
        if isinstance(data, dict):
            rows = data.get("items", data.get("records", data.get("source_files")))
        else:
            rows = data
        if not isinstance(rows, list):
            raise GaifiaError("CodeVault source-files response has no data array")
        pagination = payload.get("pagination")
        if not isinstance(pagination, dict):
            meta = payload.get("meta")
            pagination = meta.get("pagination") if isinstance(meta, dict) else None
        if not isinstance(pagination, dict) or "next_offset" not in pagination:
            raise GaifiaError("CodeVault source-files response is missing documented pagination.next_offset")
        records = tuple(CodeVaultSourceMetadata.from_api(row) for row in rows)
        next_offset = pagination.get("next_offset") if isinstance(pagination, dict) else None
        if next_offset is not None and (
            isinstance(next_offset, bool) or not isinstance(next_offset, int) or next_offset <= offset
        ):
            raise GaifiaError("CodeVault pagination.next_offset is invalid")
        return CodeVaultPage(records, offset, next_offset)

    def fetch_source_file(self, source_file_id: str) -> "CodeVaultSourceContent":
        if not isinstance(source_file_id, str) or not source_file_id.strip() or len(source_file_id) > 256:
            raise GaifiaError("CodeVault source-file ID is invalid")
        payload = self._get_json("/source-files/" + quote(source_file_id, safe="") + "/content")
        data = payload.get("data")
        if not isinstance(data, dict):
            raise GaifiaError("CodeVault content response is missing its data object")
        record = CodeVaultSourceContent.from_api(data)
        if record.source_file_id != source_file_id:
            raise GaifiaError("CodeVault content response ID does not match the requested record")
        meta = payload.get("meta")
        if (not isinstance(meta, dict) or meta.get("read_only") is not True
                or meta.get("database") != "neon_postgresql"):
            raise GaifiaError("CodeVault primary content response did not confirm read-only Neon access")
        return record

    def fetch_mirror_content(self, source_file_id: str) -> "CodeVaultSourceContent":
        if not isinstance(source_file_id, str) or not source_file_id.strip() or len(source_file_id) > 256:
            raise GaifiaError("CodeVault source-file ID is invalid")
        payload = self._get_json(
            "/mirror/source-files/" + quote(source_file_id, safe="") + "/content"
        )
        data = payload.get("data")
        if not isinstance(data, dict):
            raise GaifiaError("CodeVault D1 mirror response is missing its data object")
        record = CodeVaultSourceContent.from_api(data, allow_truncated=True)
        if record.source_file_id != source_file_id:
            raise GaifiaError("CodeVault D1 mirror ID does not match the requested record")
        meta = payload.get("meta")
        if (record.database != "cloudflare_d1" or not isinstance(meta, dict)
                or meta.get("read_only") is not True or meta.get("database") != "cloudflare_d1"):
            raise GaifiaError("CodeVault mirror response did not confirm read-only D1 access")
        return record


@dataclass(frozen=True, slots=True)
class CodeVaultSourceMetadata:
    source_file_id: str
    platform: str
    repository_name: str
    path: str
    filename: str
    language: str
    size_bytes: int | None = None
    sha: str | None = None
    source_url: str | None = None
    raw_url: str | None = None
    revision: str | None = None
    license_id: str | None = None

    @classmethod
    def from_api(cls, row: Any) -> "CodeVaultSourceMetadata":
        if not isinstance(row, dict):
            raise GaifiaError("CodeVault source-file metadata row must be an object")
        source_id = row.get("id")
        platform = row.get("platform")
        repository = row.get("repository_name")
        path = row.get("path")
        filename = row.get("filename") or (path.rsplit("/", 1)[-1] if isinstance(path, str) else None)
        language = row.get("language")
        if any(not isinstance(v, str) or not v.strip()
               for v in (source_id, platform, repository, path, filename, language)):
            raise GaifiaError("CodeVault source-file metadata is missing a required identity field")
        if platform not in CODEVAULT_PLATFORMS:
            raise GaifiaError("CodeVault returned a platform outside its documented public-source scope")
        safe_path = _safe_path(path)
        size = row.get("size_bytes")
        if size is not None and (isinstance(size, bool) or not isinstance(size, int) or size < 0):
            raise GaifiaError("CodeVault source-file size_bytes is invalid")
        optional = {}
        for key in ("sha", "source_url", "raw_url", "revision", "license_id"):
            value = row.get(key)
            if value is not None and not isinstance(value, str):
                raise GaifiaError(f"CodeVault metadata field {key} must be text when present")
            optional[key] = value
        return cls(source_id, platform, repository, safe_path, filename, language,
                   size, optional["sha"], optional["source_url"], optional["raw_url"],
                   optional["revision"], optional["license_id"])


@dataclass(frozen=True, slots=True)
class CodeVaultPage:
    records: tuple[CodeVaultSourceMetadata, ...]
    offset: int
    next_offset: int | None


@dataclass(frozen=True, slots=True)
class CodeVaultSourceContent:
    source_file_id: str
    platform: str
    repository_name: str
    path: str
    filename: str
    language: str
    size_bytes: int
    sha: str
    source_url: str
    raw_url: str
    content: str
    content_encoding: str
    content_bytes: int
    returned_bytes: int
    content_truncated: bool
    database: str

    @classmethod
    def from_api(cls, row: Any, *, allow_truncated: bool = False) -> "CodeVaultSourceContent":
        required_text = ("id", "platform", "repository_name", "path", "filename",
                         "language", "sha", "source_url", "raw_url", "content",
                         "content_encoding", "database")
        if not isinstance(row, dict) or any(
            not isinstance(row.get(k), str) or not row[k].strip() for k in required_text
        ):
            raise GaifiaError("CodeVault content response is missing required text fields")
        if row["platform"] not in CODEVAULT_PLATFORMS:
            raise GaifiaError("CodeVault content platform is outside the supported code-source set")
        _safe_path(row["path"])
        if row["content_encoding"].casefold() != "utf-8":
            raise GaifiaError("CodeVault source content must be UTF-8")
        if row["database"] not in ("neon_postgresql", "cloudflare_d1"):
            raise GaifiaError("CodeVault content response identifies an unexpected database")
        if row["database"] == "cloudflare_d1" and not allow_truncated:
            raise GaifiaError("D1 content must be read through the explicit mirror-preview route")
        truncated = row.get("content_truncated")
        if not isinstance(truncated, bool) or (truncated and not allow_truncated):
            raise GaifiaError("truncated CodeVault source content cannot enter the training intake")
        content = row["content"]
        if "\x00" in content:
            raise GaifiaError("CodeVault source content contains binary data")
        actual_bytes = len(content.encode("utf-8"))
        content_bytes = row.get("content_bytes")
        returned_bytes = row.get("returned_bytes")
        size_bytes = row.get("size_bytes")
        for name, value in (("content_bytes", content_bytes), ("returned_bytes", returned_bytes),
                            ("size_bytes", size_bytes)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise GaifiaError(f"CodeVault {name} is invalid")
        if returned_bytes != actual_bytes or content_bytes < returned_bytes:
            raise GaifiaError("CodeVault content byte counts are inconsistent")
        if not allow_truncated and (truncated or actual_bytes > MAX_CONTENT_BYTES):
            raise GaifiaError("CodeVault source content exceeds the complete-content intake limit")
        if not allow_truncated and content_bytes != returned_bytes:
            raise GaifiaError("CodeVault primary content response is incomplete")
        return cls(row["id"], row["platform"], row["repository_name"], row["path"],
                   row["filename"], row["language"], size_bytes, row["sha"],
                   row["source_url"], row["raw_url"], content, row["content_encoding"],
                   content_bytes, returned_bytes, truncated, row["database"])


def to_codevault_candidate(
    metadata: CodeVaultSourceMetadata, content: CodeVaultSourceContent, *,
    allow_d1_preview: bool = False,
) -> dict[str, Any]:
    """Create a pending-review G77 row; never silently approve a licence or revision.

    D1 previews are optional review evidence only. Even a non-truncated mirror
    result is not treated as the canonical full-content Neon record.
    """
    if metadata.source_file_id != content.source_file_id:
        raise GaifiaError("CodeVault metadata/content identity mismatch")
    if (metadata.platform, metadata.repository_name, metadata.path, metadata.language) != (
        content.platform, content.repository_name, content.path, content.language
    ):
        raise GaifiaError("CodeVault metadata/content provenance mismatch")
    is_neon = content.database == "neon_postgresql"
    is_d1 = content.database == "cloudflare_d1"
    if not is_neon and not is_d1:
        raise GaifiaError("CodeVault source content must identify Neon or D1")
    if is_d1 and not allow_d1_preview:
        raise GaifiaError("D1 content is a review-only mirror; explicit preview permission is required")
    if content.content_truncated and not (is_d1 and allow_d1_preview):
        raise GaifiaError("truncated CodeVault content cannot enter complete source intake")
    digest = hashlib.sha256(content.content.encode("utf-8")).hexdigest()
    if _SHA256.fullmatch(content.sha) and not content.content_truncated and digest != content.sha:
        raise GaifiaError("CodeVault source SHA-256 does not match returned content")
    payload: dict[str, Any] = {
        "task_type": "code_artifact_candidate",
        "task_id": "codevault:" + metadata.source_file_id,
        "provider": "codevault",
        "platform": metadata.platform,
        "repository": metadata.repository_name,
        "path": metadata.path,
        "language": metadata.language,
        "source": content.content,
        "sha256": digest,
        "source_reference": "codevault:" + metadata.source_file_id,
        "source_url": content.source_url,
        "raw_url": content.raw_url,
        "review_status": "pending",
        "codevault_database": content.database,
        "content_truncated": content.content_truncated,
        "training_eligible": False,
        "review_only": True,
        "content_complete": not content.content_truncated,
    }
    if metadata.revision:
        payload["revision"] = metadata.revision
    if metadata.license_id:
        payload["license_id"] = metadata.license_id
    return {
        "experience_id": "codevault:" + metadata.source_file_id,
        "group_id": metadata.platform + ":" + metadata.repository_name,
        "source_locator": "codevault:" + metadata.source_file_id,
        "content": payload,
    }


def iter_codevault_candidates(
    api: CodeVaultAPI, *, query: str = "", platform: str | None = None,
    language: str | None = None, max_pages: int = 20, page_size: int = 100,
) -> Iterator[dict[str, Any]]:
    if isinstance(max_pages, bool) or not 1 <= max_pages <= 100:
        raise GaifiaError("CodeVault max_pages must be in 1..100")
    offset = 0
    for _ in range(max_pages):
        page = api.list_source_files(query=query, platform=platform, language=language,
                                     limit=page_size, offset=offset)
        for metadata in page.records:
            content = api.fetch_source_file(metadata.source_file_id)
            yield to_codevault_candidate(metadata, content)
        if page.next_offset is None:
            return
        offset = page.next_offset
    raise GaifiaError("CodeVault pagination cap reached; import is incomplete")
