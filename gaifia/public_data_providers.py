"""G94: bounded World Bank open-data observations.

World Bank API pages are pinned by a SHA-256 snapshot digest. The returned
records preserve country, indicator, year and source-reported units; no missing
values or units are fabricated. Each batch still needs a CC-BY-4.0 review.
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


_COUNTRY = re.compile(r"^[A-Za-z0-9]{2,10}$")
_INDICATOR = re.compile(r"^[A-Za-z0-9_.-]{2,100}$")


def fetch_world_bank_indicator(
    country: str, indicator: str, *, start_year: int, end_year: int,
    per_page: int = 100, max_pages: int = 5, timeout: float = 15.0,
) -> dict[str, Any]:
    if not isinstance(country, str) or not _COUNTRY.fullmatch(country):
        raise GaifiaError("World Bank country code must be 2..10 alphanumeric characters")
    if not isinstance(indicator, str) or not _INDICATOR.fullmatch(indicator):
        raise GaifiaError("World Bank indicator ID is invalid")
    if (isinstance(start_year, bool) or not isinstance(start_year, int)
            or isinstance(end_year, bool) or not isinstance(end_year, int)
            or not 1800 <= start_year <= end_year <= 2200):
        raise GaifiaError("World Bank year range is invalid")
    if not 1 <= per_page <= 1000 or not 1 <= max_pages <= 20 or not 0 < timeout <= 30:
        raise GaifiaError("World Bank request limits exceed safety caps")
    base = (f"https://api.worldbank.org/v2/country/{country}/indicator/"
            f"{indicator}")
    pages = []
    all_rows = []
    page_count = 0
    for page in range(1, max_pages + 1):
        url = base + "?" + urlencode({
            "format": "json", "date": f"{start_year}:{end_year}",
            "per_page": per_page, "page": page,
        })
        request = Request(url, headers={
            "Accept": "application/json",
            "User-Agent": "Gaifia-OpenData-Curriculum/1.0",
        })
        try:
            with urlopen(request, timeout=timeout) as response:
                raw = response.read(2_000_001)
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise GaifiaError(f"World Bank API request failed: {exc}") from exc
        if len(raw) > 2_000_000:
            raise GaifiaError("World Bank response exceeded page byte budget")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise GaifiaError("World Bank response is invalid JSON") from exc
        if not isinstance(payload, list) or len(payload) < 2 or not isinstance(payload[0], dict):
            raise GaifiaError("World Bank response has unexpected envelope")
        metadata, rows = payload[0], payload[1]
        if not isinstance(rows, list):
            raise GaifiaError("World Bank observation page is malformed")
        pages.append(metadata)
        all_rows.extend(row for row in rows if isinstance(row, dict))
        page_count = page
        total_pages = metadata.get("pages", 1)
        if not isinstance(total_pages, int) or total_pages <= page:
            break
        if page == max_pages:
            raise GaifiaError("World Bank page cap reached; refusing an incomplete indicator series")
    snapshot_body = json.dumps(
        {"pages": pages, "rows": all_rows}, sort_keys=True,
        ensure_ascii=False, default=str,
    ).encode("utf-8")
    return {
        "provider": "world_bank", "country": country.upper(),
        "indicator": indicator, "start_year": start_year, "end_year": end_year,
        "rows": all_rows, "pages_fetched": page_count,
        "revision": hashlib.sha256(snapshot_body).hexdigest(),
        "license_id": "CC-BY-4.0",
        "source_reference": base + "?" + urlencode({
            "date": f"{start_year}:{end_year}", "format": "json",
        }),
    }


def adapt_world_bank_observations(snapshot: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    if not isinstance(snapshot, dict) or snapshot.get("provider") != "world_bank":
        raise GaifiaError("World Bank snapshot required")
    country, indicator, rows = snapshot.get("country"), snapshot.get("indicator"), snapshot.get("rows")
    if not isinstance(country, str) or not isinstance(indicator, str) or not isinstance(rows, list):
        raise GaifiaError("World Bank snapshot identity or rows are malformed")
    source_reference = snapshot.get("source_reference")
    if not isinstance(source_reference, str) or not source_reference.startswith("https://api.worldbank.org/"):
        raise GaifiaError("World Bank source reference is missing")
    result = []
    for row in rows:
        if not isinstance(row, dict) or row.get("value") is None:
            continue
        date = row.get("date")
        if not isinstance(date, str) or not re.fullmatch(r"\d{4}", date):
            continue
        raw_value = row["value"]
        if isinstance(raw_value, bool) or not isinstance(raw_value, (str, int, float)):
            continue
        value: str | int | float
        if isinstance(raw_value, str):
            try:
                value = float(raw_value)
            except ValueError:
                value = raw_value
        else:
            value = raw_value
        unit = row.get("unit") or "unit_not_specified_by_source"
        if not isinstance(unit, str):
            unit = "unit_not_specified_by_source"
        experience_id = f"{country}:{indicator}:{date}"
        payload = {
            "task_type": "geospatial_observation", "task_id": f"worldbank-{indicator}",
            "location": country, "variable": indicator, "value": value,
            "unit": unit, "observed_at": date, "source_reference": source_reference,
        }
        result.append({
            "experience_id": experience_id,
            "group_id": f"world_bank:{country}:{indicator}",
            "source_locator": source_reference + "&observation_year=" + date,
            "content": payload,
        })
    return tuple(result)


__all__ = ["adapt_world_bank_observations", "fetch_world_bank_indicator"]
