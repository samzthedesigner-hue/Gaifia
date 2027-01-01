"""G91: typed text, narrative, poetry and conversation adapters for HF rows.

Adapters preserve source family IDs and immutable dataset revisions. They do
not invent facts, speaker identities, literary annotations or answers.
"""
from __future__ import annotations

from typing import Any
import hashlib
import json

from .core import GaifiaError
from .media_dataset_adapters import HFMediaDatasetPin


def _identity(row: dict[str, Any], pin: HFMediaDatasetPin,
              experience_id: str | None, group_id: str | None,
              family_keys: tuple[str, ...]) -> tuple[str, str, str]:
    eid = experience_id or row.get("experience_id") or row.get("id") or row.get("task_id")
    group = group_id or row.get("group_id") or row.get("source_family")
    if not group:
        group = next((row.get(key) for key in family_keys
                      if isinstance(row.get(key), (str, int)) and str(row[key]).strip()), None)
    if not group:
        raise GaifiaError("source-family/document/conversation group ID is required")
    if not eid:
        digest = hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()
        eid = f"{pin.dataset_id}:{digest[:24]}"
    locator = (f"hf://datasets/{pin.dataset_id}@{pin.revision}/"
               f"{pin.config}/{pin.split}/{eid}")
    return str(eid), str(group), locator


def adapt_hf_document_row(
    row: dict[str, Any], *, pin: HFMediaDatasetPin,
    language: str | None = None, experience_id: str | None = None,
    group_id: str | None = None,
) -> dict[str, Any]:
    if not isinstance(row, dict):
        raise GaifiaError("document dataset row must be an object")
    text = row.get("text") or row.get("content") or row.get("document")
    lang = language or row.get("language") or row.get("lang")
    if not isinstance(text, str) or not text.strip():
        raise GaifiaError("document row requires non-empty source text")
    if not isinstance(lang, str) or not lang.strip():
        raise GaifiaError("document row requires an explicit language")
    eid, group, locator = _identity(
        row, pin, experience_id, group_id, ("document_id", "article_id", "source_id"),
    )
    return {
        "experience_id": eid, "group_id": group, "source_locator": locator,
        "content": {
            "task_type": "document_text", "task_id": "hf-document-text",
            "text": text.strip(), "language": lang.strip(),
            "source_reference": locator,
        },
    }


def adapt_hf_narrative_row(
    row: dict[str, Any], *, pin: HFMediaDatasetPin,
    experience_id: str | None = None, group_id: str | None = None,
) -> dict[str, Any]:
    if not isinstance(row, dict):
        raise GaifiaError("narrative dataset row must be an object")
    narrative = row.get("narrative") or row.get("story") or row.get("text")
    if not isinstance(narrative, str) or not narrative.strip():
        raise GaifiaError("narrative row requires source story text")
    eid, group, locator = _identity(
        row, pin, experience_id, group_id, ("story_id", "document_id", "book_id"),
    )
    payload = {
        "task_type": "narrative_text", "task_id": "hf-narrative-text",
        "narrative": narrative.strip(), "source_reference": locator,
    }
    if isinstance(row.get("genre"), str) and row["genre"].strip():
        payload["genre"] = row["genre"].strip()
    return {"experience_id": eid, "group_id": group,
            "source_locator": locator, "content": payload}


def adapt_hf_poetry_row(
    row: dict[str, Any], *, pin: HFMediaDatasetPin,
    experience_id: str | None = None, group_id: str | None = None,
) -> dict[str, Any]:
    if not isinstance(row, dict):
        raise GaifiaError("poetry dataset row must be an object")
    poem = row.get("poem") or row.get("text") or row.get("content")
    if not isinstance(poem, str) or not poem.strip():
        raise GaifiaError("poetry row requires source poem text")
    eid, group, locator = _identity(
        row, pin, experience_id, group_id, ("poem_id", "work_id", "document_id"),
    )
    payload = {
        "task_type": "poetry_text", "task_id": "hf-poetry-text",
        "poem": poem.strip(), "source_reference": locator,
    }
    if isinstance(row.get("author"), str) and row["author"].strip():
        payload["author"] = row["author"].strip()
    return {"experience_id": eid, "group_id": group,
            "source_locator": locator, "content": payload}


def adapt_hf_conversation_row(
    row: dict[str, Any], *, pin: HFMediaDatasetPin,
    experience_id: str | None = None, group_id: str | None = None,
) -> dict[str, Any]:
    if not isinstance(row, dict):
        raise GaifiaError("conversation dataset row must be an object")
    turns = row.get("turns") or row.get("conversation")
    if not isinstance(turns, list) or not 2 <= len(turns) <= 500:
        raise GaifiaError("conversation row requires 2..500 ordered speaker turns")
    normalized = []
    for turn in turns:
        if (not isinstance(turn, dict)
                or not isinstance(turn.get("speaker"), str) or not turn["speaker"].strip()
                or not isinstance(turn.get("text"), str) or not turn["text"].strip()):
            raise GaifiaError("conversation turn requires explicit speaker and text")
        normalized.append({"speaker": turn["speaker"].strip(), "text": turn["text"].strip()})
    eid, group, locator = _identity(
        row, pin, experience_id, group_id, ("conversation_id", "dialogue_id", "thread_id"),
    )
    return {
        "experience_id": eid, "group_id": group, "source_locator": locator,
        "content": {
            "task_type": "conversation_text", "task_id": "hf-conversation-text",
            "turns": normalized, "source_reference": locator,
        },
    }


__all__ = [
    "adapt_hf_conversation_row", "adapt_hf_document_row",
    "adapt_hf_narrative_row", "adapt_hf_poetry_row",
]
