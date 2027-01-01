import json
import pytest

from gaifia.core import GaifiaError
from gaifia.provider_curriculum import (
    ProviderDatasetCard, ProviderReview, normalize_provider_rows,
)


REV = "a" * 40
CARD = ProviderDatasetCard("owner/sample", REV, "cc0-1.0")
REVIEW = ProviderReview(
    "owner/sample", REV, "CC0-1.0", "device-owner", "review-001",
    True, True, True, True, True,
)


class Report:
    def __init__(self, offset):
        self.next_offset = offset


def row(i, group=None, task_type="arithmetic"):
    payload = {"task_type": task_type, "task_id": "addition",
               "x": i, "y": 2, "output": i + 2}
    return {"experience_id": f"exp-{i}", "group_id": group or f"family-{i // 2}",
            "content": payload, "source_locator": f"rows/{i}"}


def test_provider_intake_normalizes_only_registered_task_records():
    result = normalize_provider_rows(
        [(row(1), Report(1)), (row(2), Report(2))],
        card=CARD, review=REVIEW,
    )
    assert result.rows_seen == 2
    assert result.rows_accepted == 2
    assert result.rows_rejected == 0
    decoded = [json.loads(line) for line in result.jsonl_lines]
    assert decoded[0]["group_id"] == "family-0"
    assert decoded[0]["safety_reviewed"] is True
    assert result.next_offset == 2
    assert len(result.stream_sha256) == 64


def test_provider_review_is_bound_to_exact_revision_and_all_approvals():
    wrong = ProviderReview(
        "owner/sample", "b" * 40, "CC0-1.0", "reviewer", "r2",
        True, True, True, True, True,
    )
    with pytest.raises(GaifiaError, match="exact provider dataset revision"):
        normalize_provider_rows([], card=CARD, review=wrong)
    incomplete = ProviderReview(
        "owner/sample", REV, "CC0-1.0", "reviewer", "r3",
        True, True, False, True, True,
    )
    with pytest.raises(GaifiaError, match="all required"):
        normalize_provider_rows([], card=CARD, review=incomplete)


def test_provider_card_rejects_gated_private_or_unlicensed_sources():
    with pytest.raises(GaifiaError, match="gated or private"):
        ProviderDatasetCard("owner/sample", REV, "MIT", gated=True)
    with pytest.raises(GaifiaError, match="licence"):
        ProviderDatasetCard("owner/sample", REV, "unknown")


def test_provider_intake_rejects_missing_group_and_unknown_task_without_fabricating_group():
    bad = row(1)
    del bad["group_id"]
    unsupported = row(2, task_type="free_text")
    result = normalize_provider_rows(
        [(bad, Report(1)), (unsupported, Report(2))], card=CARD, review=REVIEW,
    )
    assert result.rows_accepted == 0
    assert any("source_family_group_id_required" in x for x in result.rejected)
    assert any("unsupported_task_type" in x for x in result.rejected)


def test_provider_intake_rejects_duplicates_and_row_level_risk_flags():
    first = row(1)
    duplicate = dict(first)
    flagged = row(3)
    flagged["contains_personal_data"] = True
    result = normalize_provider_rows(
        [(first, Report(1)), (duplicate, Report(2)), (flagged, Report(3))],
        card=CARD, review=REVIEW,
    )
    assert result.rows_accepted == 1
    assert any("duplicate_experience_or_content" in x for x in result.rejected)
    assert any("personal_data_flagged" in x for x in result.rejected)


def test_provider_intake_enforces_bounded_row_and_total_bytes():
    large = row(1)
    large["content"] = {"task_type": "python_structure", "task_id": "py",
                        "source": "x" * 5000, "expected": {}}
    result = normalize_provider_rows(
        [(large, Report(1))], card=CARD, review=REVIEW,
        max_row_bytes=1024,
    )
    assert result.rows_accepted == 0
    assert "row_byte_limit_exceeded" in result.rejected[0]
