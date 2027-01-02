"""G89: bounded, revision-pinned code-source access for Gaifia.

Supports GitHub, GitLab and Software Heritage identifiers. This module only
retrieves selected source text; it never executes code, clones repositories,
downloads archives or treats public visibility as a licence.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from .core import GaifiaError


_OWNER_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_COMMIT = re.compile(r"^[0-9a-f]{40,64}$")
_SWHID = re.compile(r"^swh:1:(cnt|dir|rev|snp):[0-9a-f]{40}(?:;.*)?$")
_PATH_PART = re.compile(r"^[^/\\\x00]+$")
_SECRET = re.compile(r"(?i)(api[_-]?key|secret|password|token)\s*[:=]\s*['\"][^'\"]{8,}['\"]")
_EXCLUDED_PARTS = {".git", "node_modules", "vendor", "dist", "build", "__pycache__", ".venv"}
_EXCLUDED_NAMES = {".env", ".npmrc", ".pypirc", "id_rsa", "id_ed25519", "credentials.json"}
_ALLOWED_EXTENSIONS = {
    ".py",".kt",".java",".js",".jsx",".ts",".tsx",".go",".rs",".c",".h",".cpp",
    ".hpp",".cs",".rb",".php",".swift",".dart",".scala",".sh",".sql",".html",
    ".m",".mm",".pl",".lua",".ex",".exs",".erl",".hrl",".hs",".lhs",".clj",".cljs",
    ".cljc",".fs",".fsx",".vb",".sol",".move",".proto",".graphql",".gql",".tf",".hcl",
    ".gradle",".properties",".ini",".cfg",".mk",".make",".vue",".svelte",".r",".jl",
    ".css",".json",".yaml",".yml",".toml",".md",".rst",".xml",
}


@dataclass(frozen=True, slots=True)
class CodeSourcePin:
    provider: str
    project: str
    revision: str
    license_id: str
    canonical_url: str

    def __post_init__(self) -> None:
        if self.provider not in {"github", "gitlab", "codeberg", "software_heritage"}:
            raise GaifiaError("unsupported code source provider")
        if not self.project or not self.revision or not self.license_id:
            raise GaifiaError("code source pin requires project, immutable revision and reviewed licence")
        if self.provider == "github" and (not _OWNER_REPO.fullmatch(self.project) or not _COMMIT.fullmatch(self.revision)):
            raise GaifiaError("GitHub pin requires owner/repo and full commit SHA")
        if self.provider == "codeberg" and (not _OWNER_REPO.fullmatch(self.project) or not _COMMIT.fullmatch(self.revision)):
            raise GaifiaError("Codeberg pin requires owner/repo and full commit SHA")
        if self.provider == "gitlab" and not _COMMIT.fullmatch(self.revision):
            raise GaifiaError("GitLab pin requires a full commit SHA")
        if self.provider == "software_heritage" and not _SWHID.fullmatch(self.revision):
            raise GaifiaError("Software Heritage pin requires a valid SWHID")


@dataclass(frozen=True, slots=True)
class CodeSourceFile:
    pin: CodeSourcePin
    path: str
    content: str
    sha256: str
    bytes_received: int


def _request(url: str, *, token: str | None, timeout: float, max_bytes: int) -> bytes:
    if timeout <= 0 or timeout > 30 or max_bytes <= 0 or max_bytes > 2_000_000:
        raise GaifiaError("code source request exceeds safe timeout/byte limits")
    headers = {"Accept": "application/json", "User-Agent": "Gaifia-Code-Curriculum/1.0"}
    if token and token.strip():
        headers["Authorization"] = "Bearer " + token.strip()
    try:
        with urlopen(Request(url, headers=headers), timeout=timeout) as response:
            raw = response.read(max_bytes + 1)
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise GaifiaError(f"code source request failed: {exc}") from exc
    if len(raw) > max_bytes:
        raise GaifiaError("code source response exceeded byte budget")
    return raw


def _json(url: str, *, token: str | None, timeout: float, max_bytes: int = 1_000_000) -> Any:
    try:
        return json.loads(_request(url, token=token, timeout=timeout, max_bytes=max_bytes))
    except (ValueError, UnicodeDecodeError) as exc:
        raise GaifiaError("code source returned invalid JSON") from exc


def _license_ok(license_id: str, approved_licenses: set[str]) -> None:
    if not isinstance(license_id, str) or not license_id.strip():
        raise GaifiaError("source licence is missing; manual review required")
    if license_id not in approved_licenses:
        raise GaifiaError("source licence is not in the caller's explicitly approved set")


def _safe_path(path: str) -> str:
    if not isinstance(path, str) or not path or len(path) > 512 or path.startswith("/"):
        raise GaifiaError("invalid source file path")
    parts = path.replace("\\", "/").split("/")
    if any(part in {"", ".", ".."} or not _PATH_PART.fullmatch(part) for part in parts):
        raise GaifiaError("unsafe source file path")
    if any(part.casefold() in _EXCLUDED_PARTS for part in parts):
        raise GaifiaError("generated/vendor/dependency paths are excluded")
    if parts[-1].casefold() in _EXCLUDED_NAMES or parts[-1].startswith(".env"):
        raise GaifiaError("secret-bearing file names are excluded")
    suffix = "." + parts[-1].rsplit(".", 1)[-1].casefold() if "." in parts[-1] else ""
    if suffix not in _ALLOWED_EXTENSIONS:
        raise GaifiaError("file extension is outside the source curriculum allowlist")
    return "/".join(parts)


def _make_file(pin: CodeSourcePin, path: str, raw: bytes, max_file_bytes: int) -> CodeSourceFile:
    import hashlib
    if len(raw) > max_file_bytes:
        raise GaifiaError("source file exceeds per-file byte budget")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise GaifiaError("source file is not valid UTF-8 text") from exc
    if "\x00" in text or _SECRET.search(text):
        raise GaifiaError("source file contains binary data or a credential-like secret")
    return CodeSourceFile(pin, path, text, hashlib.sha256(raw).hexdigest(), len(raw))



_SOURCEFORGE_PROJECT = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9-]{1,62}$")
_FDROID_PACKAGE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(?:\\.[A-Za-z][A-Za-z0-9_]*)+$")


def discover_sourceforge_project(project: str, *, timeout: float = 15.0) -> dict[str, Any]:
    """Read SourceForge project and code-tool metadata; does not fetch source files."""
    if not isinstance(project, str) or not _SOURCEFORGE_PROJECT.fullmatch(project):
        raise GaifiaError("SourceForge project must be a valid project short name")
    metadata = _json("https://sourceforge.net/rest/p/" + quote(project, safe=""),
                     token=None, timeout=timeout)
    if not isinstance(metadata, dict) or metadata.get("private") is True:
        raise GaifiaError("SourceForge project metadata is unavailable or private")
    code = _json("https://sourceforge.net/rest/p/" + quote(project, safe="") + "/code",
                 token=None, timeout=timeout)
    mounts = []
    candidates = code.get("tools", []) if isinstance(code, dict) else []
    if isinstance(code, dict) and code.get("clone_url_https_anon"):
        candidates = [code]
    if isinstance(candidates, list):
        for item in candidates:
            if not isinstance(item, dict):
                continue
            clone = item.get("clone_url_https_anon")
            if isinstance(clone, str) and clone.startswith("https://"):
                mounts.append({
                    "name": item.get("name"), "mount_point": item.get("mount_point"),
                    "clone_url": clone, "api_url": item.get("api_url"),
                    "commit_count": item.get("commit_count"),
                })
    return {
        "provider": "sourceforge", "project": project,
        "canonical_url": "https://sourceforge.net/projects/" + project + "/",
        "license_labels": metadata.get("trove_licenses", []),
        "code_mounts": mounts,
        "source_files_supported": False,
        "review_required": True,
    }


def parse_fdroid_index_packages(index: dict[str, Any], *, max_packages: int = 5000) -> tuple[dict[str, Any], ...]:
    """Extract source-repository metadata from an already obtained F-Droid index-v1 object.

    The index can be large and release-specific; callers control acquisition and
    verify repository signatures before passing it here. No APKs are read.
    """
    if not isinstance(index, dict) or not isinstance(index.get("packages"), dict):
        raise GaifiaError("F-Droid index must contain a packages object")
    if isinstance(max_packages, bool) or not 1 <= max_packages <= 20000:
        raise GaifiaError("F-Droid package cap must be in 1..20000")
    rows = []
    for package_id, versions in index["packages"].items():
        if len(rows) >= max_packages:
            break
        if not isinstance(package_id, str) or not _FDROID_PACKAGE.fullmatch(package_id):
            continue
        if not isinstance(versions, list) or not versions:
            continue
        version = next((v for v in reversed(versions) if isinstance(v, dict)), None)
        if not version:
            continue
        source_url = version.get("source")
        license_id = version.get("license")
        if not isinstance(source_url, str) or not source_url.startswith("https://"):
            continue
        rows.append({
            "provider": "fdroid", "package_id": package_id,
            "source_url": source_url, "license_id": license_id,
            "version_code": version.get("versionCode"),
            "version_name": version.get("versionName"),
            "source_revision": version.get("commit"),
            "review_required": True,
        })
    return tuple(rows)



def resolve_fdroid_source_reference(package_record: dict[str, Any]) -> dict[str, str]:
    """Map an F-Droid source URL to a supported forge identity without fetching it."""
    if not isinstance(package_record, dict) or package_record.get("provider") != "fdroid":
        raise GaifiaError("a validated F-Droid package record is required")
    source_url = package_record.get("source_url")
    parsed = urlsplit(source_url) if isinstance(source_url, str) else None
    if parsed is None or parsed.scheme != "https" or not parsed.hostname:
        raise GaifiaError("F-Droid source URL must be absolute HTTPS")
    host = parsed.hostname.casefold()
    parts = [part for part in parsed.path.split("/") if part]
    if host in {"github.com", "www.github.com"} and len(parts) >= 2:
        provider, project = "github", "/".join(parts[:2])
    elif host in {"gitlab.com", "www.gitlab.com"} and len(parts) >= 2:
        # GitLab namespaces may be nested; strip known repository suffixes.
        project_parts = parts
        for marker in ("-/tree/", "-/blob/", "-/commits/", "-/"):
            if marker in parsed.path:
                project_parts = [p for p in parsed.path.split(marker, 1)[0].split("/") if p]
                break
        if len(project_parts) < 2:
            raise GaifiaError("F-Droid GitLab source URL has no project path")
        provider, project = "gitlab", "/".join(project_parts)
    elif host == "codeberg.org" and len(parts) >= 2:
        provider, project = "codeberg", "/".join(parts[:2])
    elif host == "sourceforge.net" and len(parts) >= 2 and parts[0] == "p":
        provider, project = "sourceforge", parts[1]
    else:
        raise GaifiaError("F-Droid source host has no supported source adapter")
    return {
        "provider": provider, "project": project,
        "source_url": source_url, "package_id": str(package_record.get("package_id", "")),
        "license_id": str(package_record.get("license_id") or ""),
        "revision": str(package_record.get("source_revision") or ""),
        "revision_verified": "false",
    }

def code_file_to_curriculum_row(file: CodeSourceFile, *, language: str,
                                group_id: str | None = None) -> dict[str, Any]:
    """Convert one fetched file to the exact row accepted by G81/G82."""
    if not isinstance(file, CodeSourceFile):
        raise GaifiaError("a validated CodeSourceFile is required")
    if not isinstance(language, str) or not language.strip():
        raise GaifiaError("source language must be explicit")
    return {
        "provider": file.pin.provider, "repository": file.pin.project,
        "revision": file.pin.revision, "license_id": file.pin.license_id,
        "path": file.path, "language": language.strip(),
        "source": file.content, "sha256": file.sha256,
        "group_id": group_id or file.pin.project,
    }


def discover_github_repositories(query: str, *, token: str | None = None,
                                 max_results: int = 20, timeout: float = 15.0) -> tuple[dict[str, Any], ...]:
    if not isinstance(query, str) or not query.strip() or not 1 <= max_results <= 50:
        raise GaifiaError("GitHub search requires query and max_results in 1..50")
    url = "https://api.github.com/search/repositories?" + urlencode({"q": query, "per_page": max_results})
    payload = _json(url, token=token, timeout=timeout)
    items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        raise GaifiaError("GitHub search response is missing items")
    return tuple({
        "provider": "github", "project": item.get("full_name"),
        "canonical_url": item.get("html_url"), "default_branch": item.get("default_branch"),
        "license_id": (item.get("license") or {}).get("spdx_id") if isinstance(item.get("license"), dict) else None,
        "stars": item.get("stargazers_count"),
    } for item in items if isinstance(item, dict))


def pin_github_repository(project: str, *, token: str | None = None,
                          approved_licenses: set[str], timeout: float = 15.0) -> CodeSourcePin:
    if not isinstance(project, str) or not _OWNER_REPO.fullmatch(project):
        raise GaifiaError("GitHub project must be owner/repo")
    meta = _json("https://api.github.com/repos/" + quote(project, safe="/"),
                 token=token, timeout=timeout)
    license_obj = meta.get("license") if isinstance(meta, dict) else None
    license_id = license_obj.get("spdx_id") if isinstance(license_obj, dict) else None
    _license_ok(license_id, approved_licenses)
    branch = meta.get("default_branch")
    if not isinstance(branch, str) or not branch:
        raise GaifiaError("GitHub default branch unavailable")
    commit = _json("https://api.github.com/repos/" + quote(project, safe="/")
                   + "/commits/" + quote(branch, safe=""),
                   token=token, timeout=timeout)
    sha = commit.get("sha") if isinstance(commit, dict) else None
    if not isinstance(sha, str) or not _COMMIT.fullmatch(sha):
        raise GaifiaError("GitHub did not return a full immutable commit SHA")
    return CodeSourcePin("github", project, sha, license_id, str(meta.get("html_url") or ""))


def list_github_source_files(
    pin: CodeSourcePin, *, token: str | None = None,
    max_files: int = 1000, max_directories: int = 200,
    timeout: float = 15.0,
) -> tuple[str, ...]:
    """List eligible source paths; fall back to directory traversal if tree is truncated."""
    if pin.provider != "github":
        raise GaifiaError("GitHub file listing requires a GitHub pin")
    if not 1 <= max_files <= 5000 or not 1 <= max_directories <= 1000:
        raise GaifiaError("GitHub listing limits exceed bounded traversal caps")
    base = "https://api.github.com/repos/" + quote(pin.project, safe="/")
    tree = _json(base + "/git/trees/" + pin.revision + "?recursive=1",
                 token=token, timeout=timeout)
    entries = tree.get("tree") if isinstance(tree, dict) else None
    if not isinstance(entries, list):
        raise GaifiaError("GitHub tree response is malformed")
    paths = []
    if not tree.get("truncated", False):
        candidates = ((item.get("path") for item in entries
                       if isinstance(item, dict) and item.get("type") == "blob"))
        for path in candidates:
            try:
                paths.append(_safe_path(path))
            except GaifiaError:
                continue
            if len(paths) >= max_files:
                break
        return tuple(paths)

    # GitHub's recursive tree can truncate on large repositories. Traverse
    # directories through the Contents API with explicit file/directory caps.
    queue = [""]
    visited = 0
    while queue and visited < max_directories and len(paths) < max_files:
        directory = queue.pop(0)
        suffix = ("/" + quote(directory, safe="/")) if directory else ""
        url = base + "/contents" + suffix + "?" + urlencode({"ref": pin.revision})
        children = _json_list(url, token=token, timeout=timeout)
        if not isinstance(children, list):
            raise GaifiaError("GitHub large-repository fallback returned malformed directory")
        visited += 1
        for child in children:
            if not isinstance(child, dict) or not isinstance(child.get("path"), str):
                continue
            if child.get("type") == "dir":
                queue.append(child["path"])
            elif child.get("type") == "file":
                try:
                    paths.append(_safe_path(child["path"]))
                except GaifiaError:
                    continue
                if len(paths) >= max_files:
                    break
    if queue and len(paths) < max_files:
        raise GaifiaError("GitHub directory fallback reached its traversal cap before completing")
    return tuple(paths)


def fetch_github_file(pin: CodeSourcePin, path: str, *, token: str | None = None,
                      max_file_bytes: int = 250_000, timeout: float = 15.0) -> CodeSourceFile:
    if pin.provider != "github":
        raise GaifiaError("GitHub file fetch requires a GitHub pin")
    safe = _safe_path(path)
    _license_ok(pin.license_id, {pin.license_id})
    url = "https://raw.githubusercontent.com/" + pin.project + "/" + pin.revision + "/" + quote(safe, safe="/")
    raw = _request(url, token=token, timeout=timeout, max_bytes=max_file_bytes)
    return _make_file(pin, safe, raw, max_file_bytes)


def discover_codeberg_repositories(query: str, *, max_results: int = 20,
                                       timeout: float = 15.0) -> tuple[dict[str, Any], ...]:
    if not isinstance(query, str) or not query.strip() or not 1 <= max_results <= 50:
        raise GaifiaError("Codeberg search requires query and max_results in 1..50")
    url = "https://codeberg.org/api/v1/repos/search?" + urlencode({
        "q": query.strip(), "limit": max_results,
    })
    payload = _json(url, token=None, timeout=timeout)
    items = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        raise GaifiaError("Codeberg search response is missing data")
    return tuple({
        "provider": "codeberg", "project": item.get("full_name"),
        "canonical_url": item.get("html_url"), "default_branch": item.get("default_branch"),
        "license_id": item.get("license"),
    } for item in items if isinstance(item, dict))


def pin_codeberg_repository(
    project: str, *, reviewed_license_id: str, approved_licenses: set[str],
    timeout: float = 15.0,
) -> CodeSourcePin:
    if not isinstance(project, str) or not _OWNER_REPO.fullmatch(project):
        raise GaifiaError("Codeberg project must be owner/repo")
    _license_ok(reviewed_license_id, approved_licenses)
    meta = _json("https://codeberg.org/api/v1/repos/" + quote(project, safe="/"),
                 token=None, timeout=timeout)
    branch = meta.get("default_branch") if isinstance(meta, dict) else None
    if not isinstance(branch, str) or not branch:
        raise GaifiaError("Codeberg repository default branch unavailable")
    commits = _json_list("https://codeberg.org/api/v1/repos/" + quote(project, safe="/")
                    + "/commits?" + urlencode({"sha": branch, "limit": 1}),
                    token=None, timeout=timeout)
    sha = commits[0].get("sha") if isinstance(commits, list) and commits else None
    if not isinstance(sha, str) or not _COMMIT.fullmatch(sha):
        raise GaifiaError("Codeberg did not return a full immutable commit SHA")
    return CodeSourcePin("codeberg", project, sha, reviewed_license_id,
                         str(meta.get("html_url") or ""))


def fetch_codeberg_file(pin: CodeSourcePin, path: str, *,
                        max_file_bytes: int = 250_000,
                        timeout: float = 15.0) -> CodeSourceFile:
    if pin.provider != "codeberg":
        raise GaifiaError("Codeberg file fetch requires a Codeberg pin")
    safe = _safe_path(path)
    _license_ok(pin.license_id, {pin.license_id})
    url = ("https://codeberg.org/api/v1/repos/" + quote(pin.project, safe="/")
           + "/contents/" + quote(safe, safe="/") + "?" + urlencode({"ref": pin.revision}))
    payload = _json(url, token=None, timeout=timeout, max_bytes=max_file_bytes * 2)
    if not isinstance(payload, dict) or payload.get("encoding") != "base64":
        raise GaifiaError("Codeberg file response is not a base64 content object")
    import base64
    try:
        encoded_content = payload.get("content", "")
        if not isinstance(encoded_content, str):
            raise ValueError("missing base64 content")
        raw = base64.b64decode("".join(encoded_content.split()), validate=True)
    except (ValueError, TypeError) as exc:
        raise GaifiaError("Codeberg file content is invalid base64") from exc
    return _make_file(pin, safe, raw, max_file_bytes)


def discover_gitlab_projects(query: str, *, token: str | None = None,
                             max_results: int = 20, timeout: float = 15.0) -> tuple[dict[str, Any], ...]:
    if not isinstance(query, str) or not query.strip() or not 1 <= max_results <= 50:
        raise GaifiaError("GitLab search requires query and max_results in 1..50")
    url = "https://gitlab.com/api/v4/projects?" + urlencode({
        "search": query, "simple": "true", "per_page": max_results,
    })
    payload = _json_list(url, token=token, timeout=timeout)
    return tuple({
        "provider": "gitlab", "project": item.get("path_with_namespace"),
        "project_id": item.get("id"), "canonical_url": item.get("web_url"),
        "default_branch": item.get("default_branch"),
        "license_id": (item.get("license") or {}).get("key") if isinstance(item.get("license"), dict) else None,
    } for item in payload if isinstance(item, dict))


def _json_list(url: str, *, token: str | None, timeout: float,
               max_bytes: int = 1_000_000) -> list[Any]:
    try:
        payload = json.loads(_request(url, token=token, timeout=timeout, max_bytes=max_bytes).decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise GaifiaError("code source returned invalid JSON list") from exc
    if not isinstance(payload, list):
        raise GaifiaError("code source response must be a JSON list")
    return payload


def pin_gitlab_project(project_id: int, *, token: str | None = None,
                       approved_licenses: set[str], timeout: float = 15.0) -> CodeSourcePin:
    if isinstance(project_id, bool) or not isinstance(project_id, int) or project_id <= 0:
        raise GaifiaError("GitLab project ID must be a positive integer")
    meta = _json(f"https://gitlab.com/api/v4/projects/{project_id}",
                 token=token, timeout=timeout)
    license_obj = meta.get("license") if isinstance(meta, dict) else None
    license_id = license_obj.get("key") if isinstance(license_obj, dict) else None
    _license_ok(license_id, approved_licenses)
    branch = meta.get("default_branch")
    project = meta.get("path_with_namespace")
    if not isinstance(branch, str) or not branch or not isinstance(project, str):
        raise GaifiaError("GitLab project metadata is incomplete")
    commits = _json_list("https://gitlab.com/api/v4/projects/" + str(project_id)
                    + "/repository/commits?" + urlencode({"ref_name": branch, "per_page": 1}),
                    token=token, timeout=timeout)
    sha = commits[0].get("id") if isinstance(commits, list) and commits else None
    if not isinstance(sha, str) or not _COMMIT.fullmatch(sha):
        raise GaifiaError("GitLab did not return a full immutable commit SHA")
    return CodeSourcePin("gitlab", project, sha, license_id, str(meta.get("web_url") or ""))


def list_gitlab_source_files(
    pin: CodeSourcePin, *, project_id: int, token: str | None = None,
    per_page: int = 100, max_pages: int = 10, max_files: int = 1000,
    timeout: float = 15.0,
) -> tuple[str, ...]:
    """Enumerate GitLab repository paths using bounded API pagination."""
    if pin.provider != "gitlab" or isinstance(project_id, bool) or not isinstance(project_id, int) or project_id <= 0:
        raise GaifiaError("GitLab listing requires a GitLab pin and positive project ID")
    if not 1 <= per_page <= 100 or not 1 <= max_pages <= 50 or not 1 <= max_files <= 5000:
        raise GaifiaError("GitLab pagination limits exceed safety caps")
    paths = []
    for page in range(1, max_pages + 1):
        url = (f"https://gitlab.com/api/v4/projects/{project_id}/repository/tree?"
               + urlencode({"ref": pin.revision, "recursive": "true",
                            "per_page": per_page, "page": page}))
        items = _json_list(url, token=token, timeout=timeout)
        for item in items:
            if not isinstance(item, dict) or item.get("type") != "blob":
                continue
            try:
                paths.append(_safe_path(item.get("path")))
            except GaifiaError:
                continue
            if len(paths) >= max_files:
                return tuple(paths)
        if len(items) < per_page:
            break
        if page == max_pages and len(paths) < max_files:
            raise GaifiaError("GitLab pagination cap reached; repository listing is incomplete")
    return tuple(paths)


def fetch_gitlab_file(pin: CodeSourcePin, path: str, *, project_id: int,
                      token: str | None = None, max_file_bytes: int = 250_000,
                      timeout: float = 15.0) -> CodeSourceFile:
    if pin.provider != "gitlab" or isinstance(project_id, bool) or not isinstance(project_id, int) or project_id <= 0:
        raise GaifiaError("GitLab file fetch requires a GitLab pin and project ID")
    safe = _safe_path(path)
    _license_ok(pin.license_id, {pin.license_id})
    url = (f"https://gitlab.com/api/v4/projects/{project_id}/repository/files/"
           + quote(safe, safe="") + "/raw?" + urlencode({"ref": pin.revision}))
    raw = _request(url, token=token, timeout=timeout, max_bytes=max_file_bytes)
    return _make_file(pin, safe, raw, max_file_bytes)


def list_codeberg_source_files(pin: CodeSourcePin, *, max_files: int = 1000,
                               timeout: float = 15.0) -> tuple[str, ...]:
    if pin.provider != "codeberg":
        raise GaifiaError("Codeberg listing requires a Codeberg pin")
    if not 1 <= max_files <= 5000:
        raise GaifiaError("Codeberg file limit must be in 1..5000")
    url = ("https://codeberg.org/api/v1/repos/" + quote(pin.project, safe="/")
           + "/git/trees/" + pin.revision + "?recursive=1")
    payload = _json(url, token=None, timeout=timeout)
    entries = payload.get("tree") if isinstance(payload, dict) else None
    if not isinstance(entries, list):
        raise GaifiaError("Codeberg tree response is malformed")
    if payload.get("truncated", False):
        raise GaifiaError("Codeberg tree is truncated; refusing to claim a complete listing")
    paths = []
    for item in entries:
        if not isinstance(item, dict) or item.get("type") != "blob":
            continue
        try:
            paths.append(_safe_path(item.get("path")))
        except GaifiaError:
            continue
        if len(paths) >= max_files:
            break
    return tuple(paths)


def resolve_software_heritage_origin(origin_url: str, *, timeout: float = 15.0) -> dict[str, str]:
    """Resolve an HTTPS origin through latest visit -> snapshot -> revision -> directory."""
    parsed = urlsplit(origin_url) if isinstance(origin_url, str) else None
    if parsed is None or parsed.scheme != "https" or not parsed.hostname:
        raise GaifiaError("Software Heritage origin must be an absolute HTTPS URL")
    visits_url = ("https://archive.softwareheritage.org/api/1/origin/"
                  + quote(origin_url, safe="") + "/visits/")
    visits_raw = _request(visits_url, token=None, timeout=timeout, max_bytes=1_000_000)
    try:
        visits = json.loads(visits_raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise GaifiaError("Software Heritage visits response is invalid") from exc
    if not isinstance(visits, list):
        raise GaifiaError("Software Heritage visits response must be a list")
    snapshot = next((v.get("snapshot") for v in reversed(visits)
                     if isinstance(v, dict) and v.get("snapshot")
                     and v.get("status") == "full"), None)
    if not isinstance(snapshot, str) or not re.fullmatch(r"[0-9a-f]{40}", snapshot):
        raise GaifiaError("Software Heritage origin has no complete snapshot visit")
    snapshot_data = _json(
        "https://archive.softwareheritage.org/api/1/snapshot/" + snapshot + "/",
        token=None, timeout=timeout, max_bytes=2_000_000,
    )
    branches = snapshot_data.get("branches") if isinstance(snapshot_data, dict) else None
    if not isinstance(branches, dict):
        raise GaifiaError("Software Heritage snapshot has no branch map")
    revision = None
    head = branches.get("HEAD")
    if isinstance(head, dict) and head.get("target_type") == "revision":
        revision = head.get("target")
    if revision is None:
        revision = next((branch.get("target") for branch in branches.values()
                         if isinstance(branch, dict) and branch.get("target_type") == "revision"
                         and isinstance(branch.get("target"), str)), None)
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise GaifiaError("Software Heritage snapshot has no directly addressable revision")
    revision_swhid = "swh:1:rev:" + revision
    revision_data = _json(
        "https://archive.softwareheritage.org/api/1/revision/" + revision + "/",
        token=None, timeout=timeout, max_bytes=1_000_000,
    )
    directory = revision_data.get("directory") if isinstance(revision_data, dict) else None
    if not isinstance(directory, str) or not re.fullmatch(r"[0-9a-f]{40}", directory):
        raise GaifiaError("Software Heritage revision has no directory target")
    return {
        "origin_url": origin_url, "snapshot": "swh:1:snp:" + snapshot,
        "revision": revision_swhid, "directory": "swh:1:dir:" + directory,
    }


def list_software_heritage_directory(directory_swhid: str, *, limit: int = 1000,
                                     timeout: float = 15.0) -> tuple[dict[str, Any], ...]:
    if not isinstance(directory_swhid, str) or not re.fullmatch(
            r"swh:1:dir:[0-9a-f]{40}(?:;.*)?", directory_swhid):
        raise GaifiaError("Software Heritage directory listing requires a directory SWHID")
    if isinstance(limit, bool) or not 1 <= limit <= 5000:
        raise GaifiaError("Software Heritage directory limit must be in 1..5000")
    url = ("https://archive.softwareheritage.org/api/1/directory/"
           + quote(directory_swhid, safe=":;=") + "/")
    raw = _request(url, token=None, timeout=timeout, max_bytes=2_000_000)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise GaifiaError("Software Heritage directory response is invalid") from exc
    if not isinstance(payload, list):
        raise GaifiaError("Software Heritage directory response must be a list")
    result = []
    for item in payload[:limit]:
        if not isinstance(item, dict) or not isinstance(item.get("target"), str):
            continue
        result.append({
            "name": item.get("name"), "type": item.get("type"),
            "target": item["target"], "perms": item.get("perms"),
        })
    return tuple(result)


def discover_software_heritage_origins(query: str, *, limit: int = 20,
                                         timeout: float = 15.0) -> tuple[dict[str, Any], ...]:
    """Search Software Heritage origin metadata without downloading source."""
    if not isinstance(query, str) or not query.strip() or len(query) > 300:
        raise GaifiaError("Software Heritage origin query must be non-empty and <=300 characters")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise GaifiaError("Software Heritage origin limit must be in 1..100")
    url = ("https://archive.softwareheritage.org/api/1/origin/search/"
           + quote(query.strip(), safe="") + "/?" + urlencode({"limit": limit}))
    raw = _request(url, token=None, timeout=timeout, max_bytes=1_000_000)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise GaifiaError("Software Heritage returned invalid origin metadata") from exc
    if not isinstance(payload, list):
        raise GaifiaError("Software Heritage origin search response must be a list")
    return tuple({
        "provider": "software_heritage", "origin_url": item.get("url"),
        "origin_type": item.get("type"),
    } for item in payload[:limit] if isinstance(item, dict) and isinstance(item.get("url"), str))


def fetch_software_heritage_content(pin: CodeSourcePin, *, max_file_bytes: int = 250_000,
                                    timeout: float = 15.0) -> CodeSourceFile:
    if pin.provider != "software_heritage" or not pin.revision.startswith("swh:1:cnt:"):
        raise GaifiaError("Software Heritage fetch requires a content SWHID")
    _license_ok(pin.license_id, {pin.license_id})
    raw = _request("https://archive.softwareheritage.org/api/1/content/"
                   + quote(pin.revision, safe=":;=") + "/raw/",
                   token=None, timeout=timeout, max_bytes=max_file_bytes)
    return _make_file(pin, pin.revision, raw, max_file_bytes)


__all__ = [
    "CodeSourceFile", "CodeSourcePin", "code_file_to_curriculum_row", "discover_github_repositories",
    "discover_codeberg_repositories", "pin_codeberg_repository", "fetch_codeberg_file", "list_codeberg_source_files",
    "discover_gitlab_projects", "list_github_source_files", "list_gitlab_source_files", "fetch_github_file", "fetch_gitlab_file",
    "discover_software_heritage_origins", "resolve_software_heritage_origin", "list_software_heritage_directory", "fetch_software_heritage_content", "pin_github_repository",
    "pin_gitlab_project", "discover_sourceforge_project", "parse_fdroid_index_packages", "resolve_fdroid_source_reference",
]
