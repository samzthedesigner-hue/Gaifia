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


def typed_row(i, payload):
    return {"experience_id": f"typed-{i}", "group_id": f"typed-family-{i}",
            "content": {"task_id": f"typed-task-{i}", **payload}}


def test_provider_accepts_audio_only_when_aligned_to_real_audio_asset_and_timestamps():
    good = typed_row(1, {
        "task_type": "audio_transcription", "audio_asset": "hf://audio/clip-1",
        "language": "en", "transcript": "hello there",
        "segments": [{"start_ms": 0, "end_ms": 900, "text": "hello there"}],
    })
    transcript_only = typed_row(2, {
        "task_type": "audio_transcription", "language": "en",
        "transcript": "hello there",
        "segments": [{"start_ms": 0, "end_ms": 900, "text": "hello there"}],
    })
    result = normalize_provider_rows(
        [(good, Report(1)), (transcript_only, Report(2))], card=CARD, review=REVIEW,
    )
    assert result.rows_accepted == 1
    assert any("audio_task_requires_audio_asset" in item for item in result.rejected)


def test_provider_accepts_video_only_with_frame_assets_and_timestamped_speech():
    good = typed_row(3, {
        "task_type": "video_understanding", "video_asset": "hf://video/clip-3",
        "frames": [{"timestamp_ms": 1200, "image_asset": "hf://frames/clip-3/1"}],
        "speech_segments": [{"start_ms": 1000, "end_ms": 1800, "text": "turn left"}],
    })
    result = normalize_provider_rows([(good, Report(1))], card=CARD, review=REVIEW)
    assert result.rows_accepted == 1


def test_chromium_workflow_requires_tool_parameters_constraints_errors_and_result_handling():
    good = typed_row(4, {
        "task_type": "chromium_extraction_workflow", "modality": "video",
        "steps": [{"tool": "extract_audio", "parameters": {"track": "primary"},
                   "expected_output": {"kind": "audio_file"}}],
        "constraints": ["preserve timestamps"], "error_cases": ["missing audio track"],
        "result_handling": {"on_success": "transcribe", "on_error": "report"},
    })
    incomplete = typed_row(5, {
        "task_type": "chromium_extraction_workflow", "modality": "video",
        "steps": [{"tool": "extract_audio", "parameters": {}, "expected_output": {}}],
        "constraints": [], "error_cases": [],
    })
    result = normalize_provider_rows(
        [(good, Report(1)), (incomplete, Report(2))], card=CARD, review=REVIEW,
    )
    assert result.rows_accepted == 1
    assert any("chromium_workflow_requires_constraints" in item for item in result.rejected)


def test_provider_accepts_dialogue_narrative_poetry_and_factual_comprehension():
    payloads = [
        {"task_type": "text_comprehension", "context": "Water freezes at zero Celsius.",
         "question": "At what temperature does water freeze?", "answer": "0 Celsius"},
        {"task_type": "dialogue_response", "conversation": [
            {"speaker": "user", "text": "Good morning."}],
         "response": "Good morning!"},
        {"task_type": "narrative_structure", "narrative": "A short story.",
         "annotations": [{"label": "opening", "span": [0, 7]}]},
        {"task_type": "poetry_analysis", "poem": "A small poem.",
         "annotations": [{"label": "metaphor", "span": [0, 5]}]},
    ]
    rows = [(typed_row(i, payload), Report(i)) for i, payload in enumerate(payloads, 1)]
    result = normalize_provider_rows(rows, card=CARD, review=REVIEW)
    assert result.rows_accepted == 4


def test_provider_intake_rejects_unhashable_task_type_without_crashing():
    malformed = row(9)
    malformed["content"]["task_type"] = {"unexpected": "object"}
    result = normalize_provider_rows(
        [(malformed, Report(1))], card=CARD, review=REVIEW,
    )
    assert result.rows_accepted == 0
    assert "unsupported_task_type" in result.rejected[0]


def test_provider_accepts_fact_science_event_geo_proof_and_programming_task_schemas():
    payloads = [
        {"task_type": "fact_assertion", "task_id": "fact-1",
         "subject": "water", "predicate": "freezes_at", "object": "0 C",
         "source_reference": "source:water", "qualifiers": {"pressure": "1 atm"}},
        {"task_type": "scientific_claim", "task_id": "science-1",
         "claim": "Claim text", "evidence": "Observed evidence",
         "method": "controlled measurement", "source_reference": "paper:1",
         "uncertainty": "measurement uncertainty reported"},
        {"task_type": "temporal_event", "task_id": "event-1",
         "event": "event name", "start_time": "1900-01-01",
         "end_time": None, "source_reference": "archive:1", "participants": ["A"]},
        {"task_type": "geospatial_observation", "task_id": "geo-1",
         "location": "station-1", "variable": "temperature", "value": 24.5,
         "unit": "C", "observed_at": "2026-01-01", "source_reference": "sensor:1"},
        {"task_type": "mathematical_proof", "task_id": "proof-1",
         "problem": "prove statement", "assumptions": ["axiom A"],
         "proof": "proof steps", "conclusion": "statement holds",
         "source_reference": "text:1"},
        {"task_type": "programming_task", "task_id": "code-task-1",
         "prompt": "Implement a queue", "language": "python",
         "reference_solution": "class Queue: pass",
         "tests": [{"input": [], "expected": []}]},
        {"task_type": "algorithmic_task", "task_id": "algorithm-1",
         "problem": "sort values", "algorithm": "merge sort",
         "complexity": "O(n log n)", "test_cases": [{"input": [2,1], "expected": [1,2]}],
         "source_reference": "text:algorithm"},
    ]
    rows = []
    for i, payload in enumerate(payloads, 1):
        rows.append(({"experience_id": f"domain-{i}", "group_id": f"family-{i}",
                      "content": payload}, Report(i)))
    result = normalize_provider_rows(rows, card=CARD, review=REVIEW)
    assert result.rows_accepted == len(payloads)
    assert result.rows_rejected == 0


def test_provider_rejects_facts_without_source_and_programming_without_tests():
    payloads = [
        {"task_type": "fact_assertion", "task_id": "fact-2",
         "subject": "earth", "predicate": "orbits", "object": "sun"},
        {"task_type": "programming_task", "task_id": "code-task-2",
         "prompt": "Implement sort", "language": "python",
         "reference_solution": "def sort(x): return x", "tests": []},
    ]
    rows = [({"experience_id": f"bad-{i}", "group_id": f"family-bad-{i}",
              "content": payload}, Report(i)) for i, payload in enumerate(payloads, 1)]
    result = normalize_provider_rows(rows, card=CARD, review=REVIEW)
    assert result.rows_accepted == 0
    assert any("fact_assertion_requires" in item for item in result.rejected)
    assert any("programming_task_requires" in item for item in result.rejected)


def test_provider_accepts_raw_document_narrative_poetry_and_conversation_records():
    payloads = [
        {"task_type": "document_text", "task_id": "doc-1", "text": "Facts and explanations.",
         "language": "en", "source_reference": "source:doc-1"},
        {"task_type": "narrative_text", "task_id": "story-1",
         "narrative": "A story begins.", "source_reference": "source:story-1"},
        {"task_type": "poetry_text", "task_id": "poem-1",
         "poem": "A line of verse.", "source_reference": "source:poem-1"},
        {"task_type": "conversation_text", "task_id": "dialogue-1",
         "turns": [{"speaker": "A", "text": "Hello."},
                   {"speaker": "B", "text": "Hi."}],
         "source_reference": "source:dialogue-1"},
    ]
    rows = [({"experience_id": f"text-{i}", "group_id": f"text-family-{i}",
              "content": payload}, Report(i)) for i, payload in enumerate(payloads, 1)]
    result = normalize_provider_rows(rows, card=CARD, review=REVIEW)
    assert result.rows_accepted == 4
    assert result.rows_rejected == 0
