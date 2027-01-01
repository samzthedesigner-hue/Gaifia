"""G75: bounded validation for untrusted cognitive and provider payloads.

This is a parser-side resource gate, not an OS sandbox. It rejects cycles,
non-JSON objects, excessive nesting, oversized strings/collections, and
credential-like keys before payloads enter cognitive state.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any

from .core import GaifiaError, stable_digest


@dataclass(frozen=True, slots=True)
class PayloadValidation:
    accepted: bool
    canonical_bytes: int
    node_count: int
    maximum_depth: int
    digest: str


_SECRET_KEYS = frozenset({
    "token", "access_token", "refresh_token", "password", "secret",
    "api_key", "apikey", "authorization", "private_key",
})


def validate_untrusted_payload(
    value: Any, *, max_bytes: int = 1_048_576,
    max_depth: int = 32, max_nodes: int = 20_000,
    max_string_bytes: int = 65_536, reject_credentials: bool = True,
) -> PayloadValidation:
    limits = (("max_bytes", max_bytes, 1, 16 * 1024 * 1024),
              ("max_depth", max_depth, 1, 128),
              ("max_nodes", max_nodes, 1, 1_000_000),
              ("max_string_bytes", max_string_bytes, 1, 1_048_576))
    for name, number, low, high in limits:
        if isinstance(number, bool) or not isinstance(number, int) or not low <= number <= high:
            raise GaifiaError(f"{name} must be within {low}..{high}")
    if not isinstance(reject_credentials, bool):
        raise GaifiaError("reject_credentials must be boolean")

    active: set[int] = set()
    nodes = 0
    deepest = 0

    def walk(item: Any, depth: int) -> None:
        nonlocal nodes, deepest
        nodes += 1
        deepest = max(deepest, depth)
        if nodes > max_nodes:
            raise GaifiaError("untrusted payload exceeds node budget")
        if depth > max_depth:
            raise GaifiaError("untrusted payload exceeds nesting budget")
        if item is None or isinstance(item, (bool, int)):
            return
        if isinstance(item, float):
            import math
            if not math.isfinite(item):
                raise GaifiaError("untrusted payload contains a non-finite number")
            return
        if isinstance(item, str):
            if len(item.encode("utf-8")) > max_string_bytes:
                raise GaifiaError("untrusted payload string exceeds byte budget")
            return
        if isinstance(item, (list, tuple, dict)):
            identity = id(item)
            if identity in active:
                raise GaifiaError("untrusted payload contains a reference cycle")
            active.add(identity)
            try:
                if isinstance(item, dict):
                    for key, child in item.items():
                        if not isinstance(key, str) or not key:
                            raise GaifiaError("untrusted payload keys must be non-empty strings")
                        if len(key.encode("utf-8")) > 256:
                            raise GaifiaError("untrusted payload key exceeds byte budget")
                        if reject_credentials and key.strip().lower() in _SECRET_KEYS:
                            raise GaifiaError("untrusted payload contains a credential-like field")
                        walk(child, depth + 1)
                else:
                    for child in item:
                        walk(child, depth + 1)
            finally:
                active.remove(identity)
            return
        raise GaifiaError("untrusted payload contains unsupported type: " + type(item).__name__)

    walk(value, 0)
    try:
        encoded = json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise GaifiaError("untrusted payload cannot be canonically encoded") from exc
    if len(encoded) > max_bytes:
        raise GaifiaError("untrusted payload exceeds total byte budget")
    return PayloadValidation(True, len(encoded), nodes, deepest, stable_digest(value))


__all__ = ["PayloadValidation", "validate_untrusted_payload"]
