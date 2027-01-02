"""G92: bounded Wikidata and Wikipedia knowledge-source adapters.

These adapters retrieve source metadata/content only. Structured facts preserve
statement references and qualifiers; Wikipedia rows preserve a fixed revision.
All outputs still require an explicit ProviderReview before G77 intake.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from .core import GaifiaError


_QID = re.compile(r"^Q[1-9][0-9]*$")


def _get_json(url: str, *, timeout: float = 15.0, max_bytes: int = 2_000_000) -> tuple[Any, bytes]:
    if not 0 < timeout <= 30 or not 1 <= max_bytes <= 4_000_000:
        raise GaifiaError("knowledge provider request exceeds safety limits")
    request = Request(url, headers={
        "Accept": "application/json",
        "User-Agent": "Gaifia-OpenKnowledge-Curriculum/1.0 (research; contact: dataset-review)",
    })
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(max_bytes + 1)
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise GaifiaError(f"knowledge provider request failed: {exc}") from exc
    if len(raw) > max_bytes:
        raise GaifiaError("knowledge provider response exceeded byte budget")
    try:
        return json.loads(raw.decode("utf-8")), raw
    except (UnicodeDecodeError, ValueError) as exc:
        raise GaifiaError("knowledge provider returned invalid JSON") from exc


def search_wikidata_entities(query: str, *, limit: int = 20,
                             timeout: float = 15.0) -> tuple[dict[str, Any], ...]:
    if not isinstance(query, str) or not query.strip() or len(query) > 200:
        raise GaifiaError("Wikidata search query must be non-empty and <=200 characters")
    if isinstance(limit, bool) or not 1 <= limit <= 50:
        raise GaifiaError("Wikidata search limit must be in 1..50")
    url = "https://www.wikidata.org/w/api.php?" + urlencode({
        "action": "wbsearchentities", "search": query.strip(),
        "language": "en", "format": "json", "limit": limit,
    })
    payload, _ = _get_json(url, timeout=timeout)
    results = payload.get("search") if isinstance(payload, dict) else None
    if not isinstance(results, list):
        raise GaifiaError("Wikidata search response is missing results")
    return tuple({
        "qid": item.get("id"), "label": item.get("label"),
        "description": item.get("description"),
        "url": item.get("url"),
    } for item in results[:limit] if isinstance(item, dict) and isinstance(item.get("id"), str))


def fetch_wikidata_entity(qid: str, *, timeout: float = 15.0) -> dict[str, Any]:
    if not isinstance(qid, str) or not _QID.fullmatch(qid):
        raise GaifiaError("Wikidata entity ID must be a valid QID")
    payload, raw = _get_json(
        f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json",
        timeout=timeout,
    )
    entities = payload.get("entities") if isinstance(payload, dict) else None
    entity = entities.get(qid) if isinstance(entities, dict) else None
    if not isinstance(entity, dict) or entity.get("id") != qid:
        raise GaifiaError("Wikidata entity response does not match requested QID")
    return {
        "provider": "wikidata", "qid": qid, "entity": entity,
        "revision": hashlib.sha256(raw).hexdigest(), "license_id": "CC0-1.0",
        "source_reference": f"https://www.wikidata.org/wiki/{qid}",
    }


def _value_text(value: Any) -> str:
    if isinstance(value, (str, int, float)) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, dict):
        if isinstance(value.get("id"), str):
            return value["id"]
        return json.dumps(value, sort_keys=True, ensure_ascii=False)
    raise GaifiaError("unsupported Wikidata statement value type")


def adapt_wikidata_entity(snapshot: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    if (not isinstance(snapshot, dict) or snapshot.get("provider") != "wikidata"
            or not isinstance(snapshot.get("entity"), dict)):
        raise GaifiaError("validated Wikidata entity snapshot required")
    entity = snapshot["entity"]
    qid = entity.get("id")
    if not isinstance(qid, str) or not _QID.fullmatch(qid):
        raise GaifiaError("Wikidata snapshot has invalid entity identity")
    labels = entity.get("labels") if isinstance(entity.get("labels"), dict) else {}
    english = labels.get("en") if isinstance(labels.get("en"), dict) else {}
    subject = english.get("value") if isinstance(english.get("value"), str) else qid
    claims = entity.get("claims") if isinstance(entity.get("claims"), dict) else {}
    rows = []
    for property_id, statements in claims.items():
        if not isinstance(property_id, str) or not isinstance(statements, list):
            continue
        for index, statement in enumerate(statements):
            if not isinstance(statement, dict) or not statement.get("references"):
                continue
            mainsnak = statement.get("mainsnak")
            if not isinstance(mainsnak, dict) or mainsnak.get("snaktype") != "value":
                continue
            datavalue = mainsnak.get("datavalue")
            if not isinstance(datavalue, dict) or "value" not in datavalue:
                continue
            try:
                object_value = _value_text(datavalue["value"])
            except GaifiaError:
                continue
            statement_id = statement.get("id") or f"{qid}-{property_id}-{index}"
            qualifiers = statement.get("qualifiers") if isinstance(statement.get("qualifiers"), dict) else {}
            refs = statement.get("references")
            payload = {
                "task_type": "fact_assertion", "task_id": f"wikidata-{property_id}",
                "subject": subject, "predicate": property_id, "object": object_value,
                "source_reference": f"https://www.wikidata.org/wiki/{qid}#claim-{statement_id}",
                "qualifiers": {
                    "wikidata_qualifiers": qualifiers,
                    "reference_count": len(refs),
                    "wikidata_references": refs[:20],
                    "references_truncated": len(refs) > 20,
                    "statement_rank": statement.get("rank", "normal"),
                },
            }
            rows.append({
                "experience_id": str(statement_id), "group_id": qid,
                "source_locator": payload["source_reference"], "content": payload,
            })
    return tuple(rows)


def search_wikipedia_articles(query: str, *, limit: int = 20,
                              timeout: float = 15.0) -> tuple[dict[str, Any], ...]:
    if not isinstance(query, str) or not query.strip() or len(query) > 200:
        raise GaifiaError("Wikipedia search query must be non-empty and <=200 characters")
    if isinstance(limit, bool) or not 1 <= limit <= 50:
        raise GaifiaError("Wikipedia search limit must be in 1..50")
    url = "https://en.wikipedia.org/w/api.php?" + urlencode({
        "action": "query", "list": "search", "srsearch": query.strip(),
        "format": "json", "srlimit": limit,
    })
    payload, _ = _get_json(url, timeout=timeout)
    search = payload.get("query", {}).get("search") if isinstance(payload, dict) else None
    if not isinstance(search, list):
        raise GaifiaError("Wikipedia search response is missing results")
    return tuple({
        "page_id": item.get("pageid"), "title": item.get("title"),
        "snippet": item.get("snippet"),
    } for item in search[:limit] if isinstance(item, dict) and isinstance(item.get("pageid"), int))


def fetch_wikipedia_page(page_id: int, *, timeout: float = 15.0) -> dict[str, Any]:
    if isinstance(page_id, bool) or not isinstance(page_id, int) or page_id <= 0:
        raise GaifiaError("Wikipedia page ID must be a positive integer")
    url = "https://en.wikipedia.org/w/api.php?" + urlencode({
        "action": "query", "prop": "extracts|revisions", "pageids": page_id,
        "explaintext": 1, "rvprop": "ids", "rvslots": "main",
        "format": "json", "formatversion": 2,
    })
    payload, raw = _get_json(url, timeout=timeout, max_bytes=4_000_000)
    pages = payload.get("query", {}).get("pages") if isinstance(payload, dict) else None
    page = pages[0] if isinstance(pages, list) and pages else None
    if not isinstance(page, dict) or page.get("pageid") != page_id:
        raise GaifiaError("Wikipedia page response does not match requested page ID")
    revisions = page.get("revisions")
    revision_id = revisions[0].get("revid") if isinstance(revisions, list) and revisions else None
    extract = page.get("extract")
    if not isinstance(revision_id, int) or not isinstance(extract, str) or not extract.strip():
        raise GaifiaError("Wikipedia page is missing revision-pinned text")
    revision = hashlib.sha256(raw).hexdigest()
    return {
        "provider": "wikipedia", "page_id": page_id,
        "title": str(page.get("title") or page_id), "text": extract,
        "revision_id": revision_id, "revision": revision,
        "license_id": "CC-BY-SA-4.0",
        "source_reference": f"https://en.wikipedia.org/w/index.php?oldid={revision_id}",
    }


def adapt_wikipedia_page(snapshot: dict[str, Any]) -> dict[str, Any]:
    if (not isinstance(snapshot, dict) or snapshot.get("provider") != "wikipedia"
            or not isinstance(snapshot.get("text"), str) or not snapshot["text"].strip()):
        raise GaifiaError("revision-pinned Wikipedia page snapshot required")
    page_id = snapshot.get("page_id")
    revision_id = snapshot.get("revision_id")
    if isinstance(page_id, bool) or not isinstance(page_id, int) or isinstance(revision_id, bool) or not isinstance(revision_id, int):
        raise GaifiaError("Wikipedia page and revision IDs must be integers")
    locator = snapshot.get("source_reference")
    return {
        "experience_id": f"wikipedia:{page_id}:{revision_id}",
        "group_id": f"wikipedia-page:{page_id}",
        "source_locator": locator,
        "content": {
            "task_type": "document_text", "task_id": "wikipedia-revision-text",
            "text": snapshot["text"], "language": "en",
            "source_reference": locator,
        },
    }


__all__ = [
    "adapt_wikidata_entity", "adapt_wikipedia_page", "fetch_wikidata_entity",
    "fetch_wikipedia_page", "search_wikidata_entities", "search_wikipedia_articles",
]
