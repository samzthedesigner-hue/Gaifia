"""Integrity-checked, versioned portability for durable cognitive state.

Only the authoritative cognitive store is exported. Runtime caches, provider
credentials, downloaded corpora and resident DACS payloads are excluded.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
from typing import Any

from .core import GaifiaError, RecordStatus, canonical_json, stable_digest
from .persistent_store import PersistentCognitiveStore

PORTABLE_STATE_SCHEMA = 1
ENGINE_COMPATIBILITY = "gaifia-cognitive-state-v1"
DEFAULT_MAX_BYTES = 100 * 1024 * 1024
_SECRET_KEYS = frozenset({
    "token", "access_token", "refresh_token", "password", "secret",
    "api_key", "apikey", "authorization", "private_key",
})


def _reject_secret_fields(value: Any, path: str = "state") -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key).strip().lower() in _SECRET_KEYS:
                raise GaifiaError(f"portable state contains a prohibited credential field at {path}")
            _reject_secret_fields(item, f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _reject_secret_fields(item, f"{path}[{index}]")


def export_portable_state(
    store: PersistentCognitiveStore,
    destination: str | os.PathLike[str],
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> dict[str, Any]:
    """Write a deterministic, atomic portability package for the durable store."""
    target = Path(destination)
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 1:
        raise GaifiaError("max_bytes must be positive")
    if target.resolve() == store.path.resolve():
        raise GaifiaError("portable export destination cannot replace the live store")
    snapshot = json.loads(store.snapshot())
    _reject_secret_fields(snapshot)
    body = {
        "package_schema": PORTABLE_STATE_SCHEMA,
        "engine_compatibility": ENGINE_COMPATIBILITY,
        "state": snapshot,
        "state_digest": stable_digest(snapshot),
    }
    envelope = {"package": body, "package_digest": stable_digest(body)}
    encoded = (canonical_json(envelope) + "\n").encode("utf-8")
    if len(encoded) > max_bytes:
        raise GaifiaError("portable state exceeds configured byte limit")
    if target.is_symlink():
        raise GaifiaError("portable export destination cannot be a symbolic link")
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="." + target.name + ".",
                                     suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise
    return {
        "status": "exported", "package_schema": PORTABLE_STATE_SCHEMA,
        "engine_compatibility": ENGINE_COMPATIBILITY,
        "record_count": len(snapshot["records"]),
        "bytes_written": len(encoded),
        "package_digest": envelope["package_digest"],
        "includes_provider_credentials": False,
        "includes_dataset_corpora": False,
        "includes_runtime_resource_payloads": False,
    }


def import_portable_state(
    store: PersistentCognitiveStore,
    source: str | os.PathLike[str],
    *,
    allow_replace: bool = False,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> dict[str, Any]:
    """Validate compatibility and integrity before one atomic store replacement."""
    path = Path(source)
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 1:
        raise GaifiaError("max_bytes must be positive")
    if path.is_symlink():
        raise GaifiaError("portable import source cannot be a symbolic link")
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise GaifiaError("portable state package could not be read") from exc
    if len(raw) > max_bytes:
        raise GaifiaError("portable state exceeds configured byte limit")
    try:
        envelope = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise GaifiaError("portable state is not valid UTF-8 JSON") from exc
    if not isinstance(envelope, dict) or set(envelope) != {"package", "package_digest"}:
        raise GaifiaError("portable state envelope is malformed")
    body = envelope["package"]
    if not isinstance(body, dict):
        raise GaifiaError("portable state package body is malformed")
    if envelope["package_digest"] != stable_digest(body):
        raise GaifiaError("portable state package integrity check failed")
    if body.get("package_schema") != PORTABLE_STATE_SCHEMA:
        raise GaifiaError("unsupported portable state package schema")
    if body.get("engine_compatibility") != ENGINE_COMPATIBILITY:
        raise GaifiaError("portable state engine compatibility mismatch")
    snapshot = body.get("state")
    if not isinstance(snapshot, dict) or body.get("state_digest") != stable_digest(snapshot):
        raise GaifiaError("portable cognitive state integrity check failed")
    _reject_secret_fields(snapshot)
    snapshot_text = canonical_json(snapshot)
    count = store.restore_snapshot(snapshot_text, allow_replace=allow_replace)
    statuses = {status.value: 0 for status in RecordStatus}
    for record in store.records():
        statuses[record.status.value] += 1
    return {
        "status": "imported", "record_count": count,
        "status_counts": statuses,
        "engine_compatibility": ENGINE_COMPATIBILITY,
        "provider_credentials_imported": False,
        "dataset_corpora_imported": False,
    }


__all__ = [
    "DEFAULT_MAX_BYTES", "ENGINE_COMPATIBILITY", "PORTABLE_STATE_SCHEMA",
    "export_portable_state", "import_portable_state",
]
