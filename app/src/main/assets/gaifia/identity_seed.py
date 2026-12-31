"""Lossless lexical tokenization for the Gaifia identity bootstrap seed.

This prepares a provenance-hashed token stream only. It does not train the
cognitive system, assign a deployment trial number, or imply learned behavior.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any

from .core import GaifiaError

_TOKEN = re.compile(r"\w+|[^\w\s]", re.UNICODE)


def tokenize_text(text: str) -> tuple[dict[str, Any], ...]:
    if not isinstance(text, str) or not text.strip():
        raise GaifiaError("identity seed prompt must be non-empty text")
    rows = []
    covered: set[int] = set()
    for index, match in enumerate(_TOKEN.finditer(text)):
        start, end = match.span()
        token = match.group(0)
        covered.update(range(start, end))
        rows.append({
            "index": index,
            "text": token,
            "normalized": token.casefold(),
            "start": start,
            "end": end,
            "kind": "word" if token[0].isalnum() or token[0] == "_" else "punctuation",
        })
    for position, character in enumerate(text):
        if not character.isspace() and position not in covered:
            raise GaifiaError("tokenizer left non-whitespace source text uncovered")
    return tuple(rows)


def tokenize_identity_seed(seed_path: str | Path) -> dict[str, Any]:
    path = Path(seed_path)
    try:
        seed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GaifiaError(f"cannot read identity seed: {exc}") from exc
    if not isinstance(seed, dict) or seed.get("schema") != 1:
        raise GaifiaError("unsupported identity seed schema")
    identity = seed.get("identity")
    prompt = seed.get("prompt")
    if not isinstance(identity, dict) or not isinstance(prompt, str):
        raise GaifiaError("identity metadata and prompt are required")
    if identity.get("acronym") != "ADUSC":
        raise GaifiaError("unexpected identity acronym")
    if identity.get("successful_deployment_trial") is not None:
        raise GaifiaError("deployment trial number must remain unassigned until deployment succeeds")
    capacity = identity.get("capacity_equivalent", {})
    if capacity.get("is_neural_parameter_count") is not False:
        raise GaifiaError("CCU capacity must not be represented as neural-network parameters")
    tokens = tokenize_text(prompt)
    return {
        "schema": 1,
        "source_id": seed.get("seed_id"),
        "tokenizer": "gaifia.identity_lexical_v1",
        "source_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "source_text": prompt,
        "token_count": len(tokens),
        "tokens": list(tokens),
        "status": "tokenized_seed_not_trained",
        "training_started": False,
    }


def write_tokenized_seed(seed_path: str | Path, output_path: str | Path) -> dict[str, Any]:
    result = tokenize_identity_seed(seed_path)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{destination.name}.", dir=destination.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(result, stream, sort_keys=True, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        Path(temporary).replace(destination)
    except Exception:
        try:
            Path(temporary).unlink()
        except FileNotFoundError:
            pass
        raise
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="curriculum/identity_bootstrap.json")
    parser.add_argument("--output", default="curriculum/identity_bootstrap.tokens.json")
    args = parser.parse_args()
    result = write_tokenized_seed(args.input, args.output)
    print(json.dumps({
        "status": result["status"],
        "token_count": result["token_count"],
        "source_sha256": result["source_sha256"],
        "training_started": result["training_started"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["tokenize_identity_seed", "tokenize_text", "write_tokenized_seed"]
