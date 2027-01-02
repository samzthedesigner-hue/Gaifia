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

from .core import CognitiveRecord, GaifiaError, Provenance, stable_digest
from .persistent_store import PersistentCognitiveStore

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


def install_identity_self_model(
    store: PersistentCognitiveStore,
    seed_path: str | Path,
) -> dict[str, Any]:
    """Persist the founder-authored identity seed in shared memory, without training it."""
    if not isinstance(store, PersistentCognitiveStore):
        raise GaifiaError("identity installation requires the authoritative cognitive store")
    path = Path(seed_path)
    try:
        seed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GaifiaError(f"cannot read identity seed: {exc}") from exc
    tokenized = tokenize_identity_seed(path)
    identity = seed["identity"]
    training = seed.get("training")
    if (tokenized["token_count"] != 271
            or not isinstance(training, dict) or training.get("started") is not False):
        raise GaifiaError("ADUSC v1 seed must remain the 271-token, not-trained bootstrap")
    payload = {
        "schema": 1,
        "identity": identity,
        "source_id": tokenized["source_id"],
        "source_sha256": tokenized["source_sha256"],
        "tokenizer": tokenized["tokenizer"],
        "token_count": tokenized["token_count"],
        "tokens": tokenized["tokens"],
        "source_text": tokenized["source_text"],
        "status": "persistent_seed_not_trained",
        "training_started": False,
    }
    record_id = "identity-self-model:ADUSC:v1"
    provenance = Provenance(
        tokenized["source_id"], "founder_identity_seed", revision="1",
        locator=tokenized["source_sha256"],
    )
    existing = store.get(record_id)
    if existing is not None:
        if (existing.kind != "identity_self_model"
                or existing.payload != payload or existing.provenance != provenance):
            raise GaifiaError("existing ADUSC self-model differs from the approved identity seed")
        return {
            "status": "already_installed", "record_id": record_id,
            "token_count": tokenized["token_count"],
            "source_sha256": tokenized["source_sha256"],
            "training_started": False,
            "record_digest": stable_digest(payload),
        }
    store.add(CognitiveRecord(record_id, "identity_self_model", payload, provenance))
    return {
        "status": "installed", "record_id": record_id,
        "token_count": tokenized["token_count"],
        "source_sha256": tokenized["source_sha256"],
        "training_started": False,
        "record_digest": stable_digest(payload),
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


__all__ = ["install_identity_self_model", "tokenize_identity_seed", "tokenize_text", "write_tokenized_seed"]
