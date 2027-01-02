"""Gaifia-side learning and orchestration for Chromium media-extraction tools.

This module does not modify Chromium or implement a second media engine. It
teaches Gaifia to select, sequence, invoke and evaluate existing Android
extraction workflows through an explicitly supplied, permission-aware executor.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from types import MappingProxyType
from typing import Any, Callable, Mapping

from .core import CognitiveRecord, GaifiaError, Provenance, RecordStatus, stable_digest
from .persistent_store import PersistentCognitiveStore


@dataclass(frozen=True, slots=True)
class ExtractionToolSpec:
    tool_id: str
    modalities: tuple[str, ...]
    required_parameters: tuple[str, ...]
    output_fields: tuple[str, ...]
    requires_user_consent: bool = True


TOOL_SPECS = {
    "inspect_media_metadata": ExtractionToolSpec(
        "inspect_media_metadata", ("audio", "video", "image", "document"),
        ("media_asset",), ("media_type", "duration_ms", "metadata"),
    ),
    "transcribe_audio": ExtractionToolSpec(
        "transcribe_audio", ("audio", "video"),
        ("audio_asset",), ("transcript_segments",),
    ),
    "extract_video_audio": ExtractionToolSpec(
        "extract_video_audio", ("video",),
        ("video_asset",), ("audio_asset",),
    ),
    "extract_video_frames": ExtractionToolSpec(
        "extract_video_frames", ("video",),
        ("video_asset", "interval_ms", "max_frames"), ("frames",),
    ),
    "extract_video_subtitles": ExtractionToolSpec(
        "extract_video_subtitles", ("video",),
        ("video_asset",), ("subtitle_segments",),
    ),
    "ocr_video_frames": ExtractionToolSpec(
        "ocr_video_frames", ("video",),
        ("frames",), ("visible_text_segments",),
    ),
    "merge_media_timeline": ExtractionToolSpec(
        "merge_media_timeline", ("audio", "video"),
        ("transcript_segments",), ("timeline",),
    ),
    "extract_document_text": ExtractionToolSpec(
        "extract_document_text", ("document",),
        ("document_asset",), ("text",),
    ),
    "ocr_image_text": ExtractionToolSpec(
        "ocr_image_text", ("image",),
        ("image_asset",), ("visible_text_segments",),
    ),
}


@dataclass(frozen=True, slots=True)
class WorkflowStep:
    step_id: str
    tool_id: str
    parameters: Mapping[str, Any]
    depends_on: tuple[str, ...] = ()
    expected_output: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not isinstance(self.step_id, str) or not self.step_id.strip():
            raise GaifiaError("extraction step ID is required")
        spec = TOOL_SPECS.get(self.tool_id)
        if spec is None:
            raise GaifiaError("extraction workflow references an unregistered tool")
        if not isinstance(self.parameters, Mapping):
            raise GaifiaError("extraction tool parameters must be a mapping")
        params = dict(self.parameters)
        allowed = set(spec.required_parameters) | {
            "language", "start_ms", "end_ms", "interval_ms", "max_frames",
        }
        if set(params) - allowed:
            raise GaifiaError("extraction workflow contains undeclared tool parameters")
        dependencies = tuple(self.depends_on)
        if any(not isinstance(value, str) or not value.strip() for value in dependencies):
            raise GaifiaError("extraction step dependencies must be named")
        expected = dict(self.expected_output)
        if not isinstance(self.expected_output, Mapping) or set(expected) - set(spec.output_fields):
            raise GaifiaError("extraction expected-output contract references undeclared fields")
        object.__setattr__(self, "parameters", MappingProxyType(params))
        object.__setattr__(self, "depends_on", dependencies)
        object.__setattr__(self, "expected_output", MappingProxyType(expected))


@dataclass(frozen=True, slots=True)
class ExtractionWorkflow:
    workflow_id: str
    modality: str
    asset_uri: str
    requested_outputs: tuple[str, ...]
    steps: tuple[WorkflowStep, ...]
    provenance: Provenance
    constraints: tuple[str, ...] = ("user_consent_required", "preserve_timestamps", "raw_media_not_persisted")
    error_cases: tuple[Mapping[str, Any], ...] = ()
    result_handling: Mapping[str, Any] = field(default_factory=lambda: {"preserve_timestamps": True, "raw_media_persisted": False})

    def __post_init__(self):
        if self.modality not in {"audio", "video", "image", "document"}:
            raise GaifiaError("unsupported extraction modality")
        if not isinstance(self.asset_uri, str) or not self.asset_uri.strip():
            raise GaifiaError("extraction workflow requires a media asset reference")
        steps = tuple(self.steps)
        if not 1 <= len(steps) <= 32 or any(not isinstance(step, WorkflowStep) for step in steps):
            raise GaifiaError("extraction workflow requires 1..32 typed steps")
        ids = [step.step_id for step in steps]
        if len(set(ids)) != len(ids):
            raise GaifiaError("extraction step IDs must be unique")
        seen = set()
        for step in steps:
            spec = TOOL_SPECS[step.tool_id]
            if self.modality not in spec.modalities:
                raise GaifiaError("extraction tool does not support the workflow modality")
            if any(dependency not in seen for dependency in step.depends_on):
                raise GaifiaError("extraction workflow dependencies must point to earlier steps")
            seen.add(step.step_id)
        outputs = tuple(self.requested_outputs)
        if not outputs or any(not isinstance(value, str) or not value.strip() for value in outputs):
            raise GaifiaError("extraction workflow requires requested output names")
        if not isinstance(self.provenance, Provenance):
            raise GaifiaError("learned extraction workflow requires source provenance")
        constraints = tuple(self.constraints)
        if (not constraints or any(value not in {
                "user_consent_required", "preserve_timestamps", "raw_media_not_persisted",
                "stop_on_tool_error",
            } for value in constraints)):
            raise GaifiaError("extraction workflow contains an unsupported safety constraint")
        errors = tuple(self.error_cases)
        if any(not isinstance(row, Mapping) or row.get("handling") != "abstain" for row in errors):
            raise GaifiaError("extraction workflow error cases must fail closed to abstention")
        handling = dict(self.result_handling)
        if (handling.get("preserve_timestamps") is not True
                or handling.get("raw_media_persisted") is not False):
            raise GaifiaError("extraction result handling must preserve timestamps and discard raw media")
        object.__setattr__(self, "steps", steps)
        object.__setattr__(self, "requested_outputs", outputs)
        object.__setattr__(self, "constraints", constraints)
        object.__setattr__(self, "error_cases", errors)
        object.__setattr__(self, "result_handling", MappingProxyType(handling))

    @property
    def digest(self) -> str:
        return stable_digest({
            "workflow_id": self.workflow_id, "modality": self.modality,
            "asset_uri": self.asset_uri, "requested_outputs": self.requested_outputs,
            "steps": [{
                "step_id": step.step_id, "tool_id": step.tool_id,
                "parameters": dict(step.parameters), "depends_on": step.depends_on,
                "expected_output": dict(step.expected_output),
            } for step in self.steps],
            "constraints": self.constraints,
            "error_cases": [dict(row) for row in self.error_cases],
            "result_handling": dict(self.result_handling),
            "provenance": {
                "source_id": self.provenance.source_id,
                "source_kind": self.provenance.source_kind,
                "revision": self.provenance.revision,
                "locator": self.provenance.locator,
            },
        })


def plan_extraction_workflow(
    modality: str, asset_uri: str, *, language: str | None = None,
    frame_interval_ms: int = 2000, max_frames: int = 120,
) -> ExtractionWorkflow:
    """Build a deterministic tool plan; execution remains behind the app executor."""
    if modality not in {"audio", "video", "image", "document"}:
        raise GaifiaError("unsupported extraction modality")
    if isinstance(frame_interval_ms, bool) or not isinstance(frame_interval_ms, int) or frame_interval_ms < 250:
        raise GaifiaError("frame interval must be at least 250 ms")
    if isinstance(max_frames, bool) or not isinstance(max_frames, int) or not 1 <= max_frames <= 1200:
        raise GaifiaError("frame limit must be in 1..1200")
    provenance = Provenance("runtime-user-request", "user_media_request", revision="1", locator=asset_uri)
    steps = [WorkflowStep("metadata", "inspect_media_metadata", {"media_asset": asset_uri})]
    outputs: tuple[str, ...]
    if modality == "audio":
        steps.append(WorkflowStep("transcription", "transcribe_audio", {
            "audio_asset": asset_uri, **({"language": language} if language else {}),
        }, ("metadata",)))
        steps.append(WorkflowStep("timeline", "merge_media_timeline", {
            "transcript_segments": {"$result": "transcription", "field": "transcript_segments"},
        }, ("transcription",)))
        outputs = ("transcript_segments", "timeline")
    elif modality == "video":
        steps.extend((
            WorkflowStep("audio_track", "extract_video_audio", {"video_asset": asset_uri}, ("metadata",)),
            WorkflowStep("speech", "transcribe_audio", {
                "audio_asset": {"$result": "audio_track", "field": "audio_asset"},
                **({"language": language} if language else {}),
            }, ("audio_track",)),
            WorkflowStep("frames", "extract_video_frames", {
                "video_asset": asset_uri, "interval_ms": frame_interval_ms, "max_frames": max_frames,
            }, ("metadata",)),
            WorkflowStep("ocr", "ocr_video_frames", {
                "frames": {"$result": "frames", "field": "frames"},
            }, ("frames",)),
            WorkflowStep("subtitles", "extract_video_subtitles", {"video_asset": asset_uri}, ("metadata",)),
            WorkflowStep("timeline", "merge_media_timeline", {
                "transcript_segments": {"$result": "speech", "field": "transcript_segments"},
            }, ("speech", "ocr", "subtitles")),
        ))
        outputs = ("transcript_segments", "frames", "visible_text_segments", "subtitle_segments", "timeline")
    elif modality == "image":
        steps.append(WorkflowStep("ocr", "ocr_image_text", {"image_asset": asset_uri}, ("metadata",)))
        outputs = ("visible_text_segments",)
    else:
        steps.append(WorkflowStep("document", "extract_document_text", {"document_asset": asset_uri}, ("metadata",)))
        outputs = ("text",)
    return ExtractionWorkflow(
        "runtime-" + stable_digest((modality, asset_uri, outputs))[:20],
        modality, asset_uri, outputs, tuple(steps), provenance,
    )


def learn_extraction_workflow(
    store: PersistentCognitiveStore, workflow: ExtractionWorkflow, *,
    reviewer_id: str, review_id: str,
) -> str:
    """Persist only a typed, reviewed workflow as a learned procedural resource."""
    if not isinstance(store, PersistentCognitiveStore) or not isinstance(workflow, ExtractionWorkflow):
        raise GaifiaError("workflow learning requires the persistent cognitive store and typed workflow")
    if not isinstance(reviewer_id, str) or not reviewer_id.strip() or not isinstance(review_id, str) or not review_id.strip():
        raise GaifiaError("workflow learning requires a human reviewer and review ID")
    payload = {
        "schema": 1, "workflow_id": workflow.workflow_id,
        "modality": workflow.modality, "requested_outputs": list(workflow.requested_outputs),
        "steps": [{
            "step_id": step.step_id, "tool_id": step.tool_id,
            "parameters": {
                key: ({"$input": "asset_uri"} if value == workflow.asset_uri else value)
                for key, value in step.parameters.items()
            },
            "depends_on": list(step.depends_on),
            "expected_output": dict(step.expected_output),
        } for step in workflow.steps],
        "constraints": list(workflow.constraints),
        "error_cases": [dict(row) for row in workflow.error_cases],
        "result_handling": dict(workflow.result_handling),
        "workflow_digest": workflow.digest, "review_id": review_id,
        "reviewer_id": reviewer_id,
    }
    payload["template_digest"] = stable_digest(payload)
    record_id = "chromium-workflow:" + workflow.digest
    record = CognitiveRecord(
        record_id, "learned_chromium_extraction_workflow", payload,
        Provenance(
            workflow.provenance.source_id, "human_reviewed_extraction_workflow",
            revision=workflow.provenance.revision,
            locator=workflow.provenance.locator + "#" + review_id,
        ),
    )
    existing = store.get(record_id)
    if existing is None:
        store.add(record)
    elif existing != record:
        raise GaifiaError("learned extraction workflow ID conflicts with stored memory")
    return record_id


def bind_learned_extraction_workflow(
    payload: Mapping[str, Any], asset_uri: str,
) -> ExtractionWorkflow:
    """Bind a reviewed learned workflow template to the current user's asset."""
    if not isinstance(payload, Mapping) or payload.get("schema") != 1:
        raise GaifiaError("learned extraction workflow payload is unsupported")
    frozen_payload = dict(payload)
    template_digest = frozen_payload.pop("template_digest", None)
    if not isinstance(template_digest, str) or stable_digest(frozen_payload) != template_digest:
        raise GaifiaError("learned extraction workflow template integrity check failed")
    if (not isinstance(payload.get("reviewer_id"), str) or not payload["reviewer_id"].strip()
            or not isinstance(payload.get("review_id"), str) or not payload["review_id"].strip()
            or not isinstance(payload.get("workflow_digest"), str)
            or len(payload["workflow_digest"]) != 64):
        raise GaifiaError("learned extraction workflow lacks review or source identity")
    steps_raw = payload.get("steps")
    if not isinstance(steps_raw, list) or not 1 <= len(steps_raw) <= 32:
        raise GaifiaError("learned extraction workflow has invalid steps")
    steps = []
    for row in steps_raw:
        if not isinstance(row, dict):
            raise GaifiaError("learned extraction workflow step is malformed")
        parameters = row.get("parameters")
        if not isinstance(parameters, dict):
            raise GaifiaError("learned extraction workflow parameters are malformed")
        steps.append(WorkflowStep(
            row.get("step_id"), row.get("tool_id"), parameters,
            tuple(row.get("depends_on", ())), row.get("expected_output", {}),
        ))
    provenance = Provenance(
        "learned:" + str(payload.get("workflow_id", "unknown")),
        "learned_chromium_extraction_workflow", revision="1",
        locator=str(payload.get("workflow_digest", "")),
    )
    return ExtractionWorkflow(
        str(payload.get("workflow_id", "learned-workflow")),
        str(payload.get("modality", "")), asset_uri,
        tuple(payload.get("requested_outputs", ())), tuple(steps), provenance,
        tuple(payload.get("constraints", ("user_consent_required", "preserve_timestamps", "raw_media_not_persisted"))),
        tuple(payload.get("error_cases", ())),
        payload.get("result_handling", {"preserve_timestamps": True, "raw_media_persisted": False}),
    )


def select_learned_extraction_workflow(
    store: PersistentCognitiveStore, modality: str, requested_outputs: tuple[str, ...],
) -> dict[str, Any] | None:
    if modality not in {"audio", "video", "image", "document"}:
        raise GaifiaError("unsupported extraction modality")
    requested = set(requested_outputs)
    candidates = []
    for record in store.records(status=RecordStatus.ACTIVE):
        if record.kind != "learned_chromium_extraction_workflow":
            continue
        payload = record.payload
        if not isinstance(payload, dict) or payload.get("schema") != 1 or payload.get("modality") != modality:
            continue
        frozen_payload = dict(payload)
        template_digest = frozen_payload.pop("template_digest", None)
        if not isinstance(template_digest, str) or stable_digest(frozen_payload) != template_digest:
            continue
        outputs = payload.get("requested_outputs")
        steps = payload.get("steps")
        if not isinstance(outputs, list) or not requested.issubset(set(outputs)) or not isinstance(steps, list):
            continue
        candidates.append((len(outputs), record.record_id, payload))
    if not candidates:
        return None
    return min(candidates, key=lambda item: (item[0], item[1]))[2]


def _resolve_parameters(parameters: Mapping[str, Any], results: Mapping[str, Mapping[str, Any]],
                        asset_uri: str) -> dict[str, Any]:
    resolved = {}
    for key, value in parameters.items():
        if isinstance(value, dict) and value.get("$input") == "asset_uri":
            resolved[key] = asset_uri
        elif isinstance(value, dict) and isinstance(value.get("$result"), str):
            step = value["$result"]
            field = value.get("field")
            if step not in results or not isinstance(field, str) or field not in results[step]:
                raise GaifiaError("extraction workflow references a missing prior tool result")
            resolved[key] = results[step][field]
        else:
            resolved[key] = value
    return resolved


def _validate_result(tool_id: str, result: Any) -> dict[str, Any]:
    spec = TOOL_SPECS[tool_id]
    if not isinstance(result, dict) or any(field not in result for field in spec.output_fields):
        raise GaifiaError("extraction tool returned an incomplete or untyped result")
    encoded = json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False).encode("utf-8")
    if len(encoded) > 2_000_000:
        raise GaifiaError("extraction tool result exceeds the 2 MB result budget")
    timestamped = {"transcript_segments", "subtitle_segments", "timeline"}
    if tool_id == "ocr_video_frames":
        timestamped.add("visible_text_segments")
    for field in timestamped:
        segments = result.get(field)
        if segments is None:
            continue
        if not isinstance(segments, list):
            raise GaifiaError("timestamped extraction result must be a list")
        previous = -1
        for segment in segments:
            if (not isinstance(segment, dict)
                    or isinstance(segment.get("start_ms"), bool)
                    or not isinstance(segment.get("start_ms"), int)
                    or isinstance(segment.get("end_ms"), bool)
                    or not isinstance(segment.get("end_ms"), int)
                    or segment["start_ms"] < previous
                    or segment["start_ms"] < 0
                    or segment["end_ms"] <= segment["start_ms"]):
                raise GaifiaError("extraction tool returned invalid or unordered timestamps")
            previous = segment["start_ms"]
    if tool_id == "extract_video_frames":
        frames = result["frames"]
        if not isinstance(frames, list) or not frames or len(frames) > 1200:
            raise GaifiaError("frame extractor returned an invalid frame list")
        previous = -1
        for frame in frames:
            if (not isinstance(frame, dict) or not isinstance(frame.get("image_asset"), str)
                    or not frame["image_asset"].strip()
                    or isinstance(frame.get("timestamp_ms"), bool)
                    or not isinstance(frame.get("timestamp_ms"), int)
                    or frame["timestamp_ms"] < previous):
                raise GaifiaError("frame extractor returned invalid or unordered frame references")
            previous = frame["timestamp_ms"]
    return result


def _validate_expected_output(result: Mapping[str, Any], expected: Mapping[str, Any]) -> None:
    for field_name, contract in expected.items():
        if field_name not in result:
            raise GaifiaError("extraction tool omitted an expected output field")
        value = result[field_name]
        if not isinstance(contract, Mapping):
            if value != contract:
                raise GaifiaError("extraction output did not match its reviewed expected value")
            continue
        expected_type = contract.get("type")
        type_checks = {
            "str": lambda item: isinstance(item, str),
            "list": lambda item: isinstance(item, list),
            "dict": lambda item: isinstance(item, dict),
            "int": lambda item: isinstance(item, int) and not isinstance(item, bool),
            "bool": lambda item: isinstance(item, bool),
        }
        if expected_type is not None and (
                expected_type not in type_checks or not type_checks[expected_type](value)):
            raise GaifiaError("extraction output violated its reviewed type contract")
        if contract.get("non_empty") is True and not value:
            raise GaifiaError("extraction output violated its non-empty contract")
        if isinstance(value, list):
            if "min_items" in contract and len(value) < int(contract["min_items"]):
                raise GaifiaError("extraction output contains too few items")
            if "max_items" in contract and len(value) > int(contract["max_items"]):
                raise GaifiaError("extraction output exceeds its item limit")


def execute_extraction_workflow(
    workflow: ExtractionWorkflow, executor: Callable[[str, Mapping[str, Any], Mapping[str, Any]], Any],
    *, max_steps: int = 32, consent_granted: bool = False,
) -> dict[str, Any]:
    """Execute through the injected Android/Chromium executor; never emulate tools."""
    if not isinstance(workflow, ExtractionWorkflow) or not callable(executor):
        raise GaifiaError("an explicit Chromium extraction executor is required")
    if isinstance(max_steps, bool) or not isinstance(max_steps, int) or not 1 <= max_steps <= 32:
        raise GaifiaError("extraction execution step budget must be in 1..32")
    if type(consent_granted) is not bool or not consent_granted:
        raise GaifiaError("user consent is required before invoking media extraction tools")
    if len(workflow.steps) > max_steps:
        raise GaifiaError("extraction workflow exceeds its execution step budget")
    results: dict[str, dict[str, Any]] = {}
    for step in workflow.steps:
        parameters = _resolve_parameters(step.parameters, results, workflow.asset_uri)
        for key in TOOL_SPECS[step.tool_id].required_parameters:
            if key not in parameters:
                raise GaifiaError("resolved extraction parameters are incomplete")
        try:
            raw = executor(step.tool_id, parameters, MappingProxyType(dict(results)))
        except Exception as exc:
            raise GaifiaError("media extraction tool failed; workflow aborted without fallback") from exc
        validated = _validate_result(step.tool_id, raw)
        _validate_expected_output(validated, step.expected_output)
        results[step.step_id] = validated
    outputs = {}
    for result in results.values():
        outputs.update(result)
    missing = set(workflow.requested_outputs) - set(outputs)
    if missing:
        raise GaifiaError("extraction workflow did not produce all requested outputs")
    digest = stable_digest({"workflow": workflow.digest, "results": results})
    return {
        "status": "completed", "modality": workflow.modality,
        "workflow_digest": workflow.digest, "result_digest": digest,
        "tools_executed": [step.tool_id for step in workflow.steps],
        "outputs": {key: outputs[key] for key in workflow.requested_outputs},
        "raw_media_persisted": False,
    }


__all__ = [
    "ExtractionToolSpec", "ExtractionWorkflow", "TOOL_SPECS", "WorkflowStep",
    "bind_learned_extraction_workflow", "execute_extraction_workflow", "learn_extraction_workflow",
    "plan_extraction_workflow", "select_learned_extraction_workflow",
]
