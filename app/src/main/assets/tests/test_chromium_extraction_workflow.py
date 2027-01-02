import pytest

from gaifia.chromium_extraction_workflow import (
    ExtractionWorkflow, WorkflowStep, bind_learned_extraction_workflow,
    execute_extraction_workflow, learn_extraction_workflow, plan_extraction_workflow,
    select_learned_extraction_workflow,
)
from gaifia.core import GaifiaError
from gaifia.persistent_store import PersistentCognitiveStore


def test_video_plan_selects_and_sequences_existing_extraction_tools():
    workflow = plan_extraction_workflow("video", "content://media/video-1")
    tools = [step.tool_id for step in workflow.steps]
    assert tools == [
        "inspect_media_metadata", "extract_video_audio", "transcribe_audio",
        "extract_video_frames", "ocr_video_frames", "extract_video_subtitles",
        "merge_media_timeline",
    ]
    assert workflow.steps[2].parameters["audio_asset"]["$result"] == "audio_track"
    assert workflow.steps[-1].depends_on == ("speech", "ocr", "subtitles")


def test_media_execution_requires_explicit_user_consent_and_real_executor():
    workflow = plan_extraction_workflow("audio", "content://media/audio-1")
    with pytest.raises(GaifiaError, match="consent"):
        execute_extraction_workflow(workflow, lambda *_: {}, consent_granted=False)
    with pytest.raises(GaifiaError, match="executor"):
        execute_extraction_workflow(workflow, None, consent_granted=True)


def test_video_execution_resolves_tool_outputs_and_checks_timestamps():
    workflow = plan_extraction_workflow("video", "content://media/video-2")
    calls = []

    def executor(tool_id, parameters, prior_results):
        calls.append((tool_id, dict(parameters)))
        if tool_id == "inspect_media_metadata":
            return {"media_type": "video", "duration_ms": 3000, "metadata": {}}
        if tool_id == "extract_video_audio":
            return {"audio_asset": "content://cache/audio-track"}
        if tool_id == "transcribe_audio":
            assert parameters["audio_asset"] == "content://cache/audio-track"
            return {"transcript_segments": [
                {"start_ms": 100, "end_ms": 500, "text": "hello"},
            ]}
        if tool_id == "extract_video_frames":
            return {"frames": [
                {"timestamp_ms": 100, "image_asset": "content://cache/frame-1"},
            ]}
        if tool_id == "ocr_video_frames":
            assert parameters["frames"][0]["image_asset"].endswith("frame-1")
            return {"visible_text_segments": [
                {"start_ms": 100, "end_ms": 200, "text": "EXIT"},
            ]}
        if tool_id == "extract_video_subtitles":
            return {"subtitle_segments": [
                {"start_ms": 100, "end_ms": 500, "text": "Hello"},
            ]}
        if tool_id == "merge_media_timeline":
            assert "ocr" in prior_results and "subtitles" in prior_results
            return {"timeline": [
                {"start_ms": 100, "end_ms": 500, "text": "hello / EXIT"},
            ]}
        raise AssertionError(tool_id)

    result = execute_extraction_workflow(workflow, executor, consent_granted=True)
    assert result["status"] == "completed"
    assert result["raw_media_persisted"] is False
    assert len(calls) == 7
    assert result["outputs"]["visible_text_segments"][0]["text"] == "EXIT"
    assert result["outputs"]["subtitle_segments"][0]["text"] == "Hello"


def test_invalid_tool_timestamps_fail_closed():
    workflow = plan_extraction_workflow("audio", "content://media/audio-2")

    def executor(tool_id, parameters, prior_results):
        if tool_id == "inspect_media_metadata":
            return {"media_type": "audio", "duration_ms": 1000, "metadata": {}}
        if tool_id == "transcribe_audio":
            return {"transcript_segments": [
                {"start_ms": 500, "end_ms": 600, "text": "late"},
                {"start_ms": 100, "end_ms": 200, "text": "early"},
            ]}
        raise AssertionError(tool_id)

    with pytest.raises(GaifiaError, match="timestamps"):
        execute_extraction_workflow(workflow, executor, consent_granted=True)


def test_reviewed_extraction_workflow_is_learned_and_rebound_to_new_media(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "cognitive-state.json")
    learned = plan_extraction_workflow("audio", "content://media/original")
    record_id = learn_extraction_workflow(
        store, learned, reviewer_id="reviewer-1", review_id="review-001",
    )
    selected = select_learned_extraction_workflow(
        store, "audio", ("transcript_segments",),
    )
    assert selected is not None
    assert store.get(record_id).kind == "learned_chromium_extraction_workflow"
    rebound = bind_learned_extraction_workflow(selected, "content://media/new")
    assert rebound.asset_uri == "content://media/new"
    assert rebound.steps[0].parameters["media_asset"] == {"$input": "asset_uri"}
    assert rebound.steps[1].parameters["audio_asset"] == {"$input": "asset_uri"}

def test_reviewed_expected_output_contract_is_enforced():
    original = plan_extraction_workflow("audio", "content://media/audio-3")
    steps = (
        WorkflowStep("metadata", "inspect_media_metadata", {"media_asset": original.asset_uri},
                     expected_output={"media_type": "video"}),
        original.steps[1],
        original.steps[2],
    )
    workflow = ExtractionWorkflow(
        "expected-output-test", original.modality, original.asset_uri,
        original.requested_outputs, steps, original.provenance,
    )

    def executor(tool_id, parameters, prior_results):
        if tool_id == "inspect_media_metadata":
            return {"media_type": "audio", "duration_ms": 1000, "metadata": {}}
        if tool_id == "transcribe_audio":
            return {"transcript_segments": [{"start_ms": 0, "end_ms": 100, "text": "hi"}]}
        if tool_id == "merge_media_timeline":
            return {"timeline": [{"start_ms": 0, "end_ms": 100, "text": "hi"}]}
        raise AssertionError(tool_id)

    with pytest.raises(GaifiaError, match="expected value"):
        execute_extraction_workflow(workflow, executor, consent_granted=True)


def test_learned_workflow_template_tampering_is_detected(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "cognitive-state.json")
    workflow = plan_extraction_workflow("audio", "content://media/original")
    learn_extraction_workflow(store, workflow, reviewer_id="reviewer-1", review_id="review-2")
    selected = select_learned_extraction_workflow(store, "audio", ("transcript_segments",))
    selected["modality"] = "video"
    with pytest.raises(GaifiaError, match="integrity"):
        bind_learned_extraction_workflow(selected, "content://media/another")

