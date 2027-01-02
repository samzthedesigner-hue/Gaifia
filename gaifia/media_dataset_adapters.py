"""G90: modality-aligned Hugging Face audio/video row adapters.

These adapters preserve references to the actual source media and require
source-provided alignment annotations. They do not synthesize audio, invent
timestamps, download full corpora, or replace media inputs with transcripts.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlsplit
import re

from .core import GaifiaError


_DATASET = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_REVISION = re.compile(r"^[0-9a-f]{40}$")


@dataclass(frozen=True, slots=True)
class HFMediaDatasetPin:
    dataset_id: str
    revision: str
    config: str
    split: str

    def __post_init__(self) -> None:
        if not _DATASET.fullmatch(self.dataset_id):
            raise GaifiaError("media dataset must use owner/name identity")
        if not _REVISION.fullmatch(self.revision):
            raise GaifiaError("media dataset revision must be a full commit SHA")
        if not self.config or not self.split:
            raise GaifiaError("media dataset config and split are required")


def _asset_reference(value: Any, *, pin: HFMediaDatasetPin, field: str) -> str:
    if isinstance(value, str) and value.strip():
        candidate = value.strip()
    elif isinstance(value, dict):
        candidate = value.get("src") or value.get("url") or value.get("path")
        if not isinstance(candidate, str) or not candidate.strip():
            raise GaifiaError(f"{field} must contain an immutable asset path or URL")
        candidate = candidate.strip()
    else:
        raise GaifiaError(f"{field} must be a media asset reference")
    if candidate.startswith(("http://", "https://")):
        parsed = urlsplit(candidate)
        host = (parsed.hostname or "").casefold()
        if parsed.scheme != "https" or host not in {
            "huggingface.co", "cdn-lfs.huggingface.co", "hf.co",
            "cdn-lfs-us-1.huggingface.co",
        }:
            raise GaifiaError(f"{field} URL is not an approved Hugging Face asset host")
        return candidate
    normalized_path = candidate.replace("\\", "/")
    if normalized_path.startswith("/") or ".." in normalized_path.split("/") or "\x00" in normalized_path:
        raise GaifiaError(f"{field} path is unsafe")
    return (f"hf://datasets/{pin.dataset_id}@{pin.revision}/"
            + quote(normalized_path, safe="/._-"))


def _aligned_text_segments(values: Any, *, field: str) -> list[dict[str, Any]]:
    if not isinstance(values, list):
        raise GaifiaError(f"{field} must be a list")
    normalized = []
    previous_start = -1
    for segment in values:
        if not isinstance(segment, dict):
            raise GaifiaError(f"{field} entries must be objects")
        start, end, text = segment.get("start_ms"), segment.get("end_ms"), segment.get("text")
        if (isinstance(start, bool) or not isinstance(start, int)
                or isinstance(end, bool) or not isinstance(end, int)
                or start < 0 or end <= start or start < previous_start
                or not isinstance(text, str) or not text.strip()):
            raise GaifiaError(f"{field} entries require ordered timestamps and non-empty text")
        item = {"start_ms": start, "end_ms": end, "text": text.strip()}
        speaker = segment.get("speaker")
        if isinstance(speaker, str) and speaker.strip():
            item["speaker"] = speaker.strip()
        normalized.append(item)
        previous_start = start
    return normalized


def adapt_hf_audio_record(
    row: dict[str, Any], *, pin: HFMediaDatasetPin,
    experience_id: str, group_id: str,
) -> dict[str, Any]:
    """Create a G77 audio_transcription task only from paired media+annotations."""
    if not isinstance(row, dict):
        raise GaifiaError("audio dataset row must be an object")
    audio = row.get("audio_asset", row.get("audio"))
    audio_ref = _asset_reference(audio, pin=pin, field="audio")
    transcript = row.get("transcript") or row.get("text") or row.get("sentence")
    language = row.get("language") or row.get("locale")
    segments = row.get("segments")
    if not isinstance(transcript, str) or not transcript.strip():
        raise GaifiaError("audio row requires an aligned transcript")
    if not isinstance(language, str) or not language.strip():
        raise GaifiaError("audio row requires an explicit language label")
    if not isinstance(segments, list) or not segments:
        raise GaifiaError("audio row requires source-provided timestamped segments")
    normalized_segments = []
    previous_start = -1
    for segment in segments:
        if not isinstance(segment, dict):
            raise GaifiaError("audio segment must be an object")
        start, end = segment.get("start_ms"), segment.get("end_ms")
        text = segment.get("text")
        if (isinstance(start, bool) or not isinstance(start, int)
                or isinstance(end, bool) or not isinstance(end, int)
                or start < 0 or end <= start or start < previous_start
                or not isinstance(text, str) or not text.strip()):
            raise GaifiaError("audio segments require text and valid source timestamps")
        normalized_segments.append({"start_ms": start, "end_ms": end, "text": text.strip()})
        previous_start = start
    content = {
        "task_type": "audio_transcription", "task_id": "hf-audio-aligned-transcription",
        "audio_asset": audio_ref, "transcript": transcript.strip(),
        "language": language.strip(), "segments": normalized_segments,
    }
    return {
        "experience_id": experience_id, "group_id": group_id,
        "source_locator": f"hf://datasets/{pin.dataset_id}@{pin.revision}/{pin.config}/{pin.split}",
        "content": content,
    }


def adapt_hf_video_record(
    row: dict[str, Any], *, pin: HFMediaDatasetPin,
    experience_id: str, group_id: str,
) -> dict[str, Any]:
    """Create a G77 video_understanding task from video, timestamped frames and speech."""
    if not isinstance(row, dict):
        raise GaifiaError("video dataset row must be an object")
    video_ref = _asset_reference(row.get("video_asset", row.get("video")),
                                 pin=pin, field="video")
    frames = row.get("frames")
    speech = row.get("speech_segments", [])
    subtitles = row.get("subtitle_segments", [])
    captions = row.get("caption_segments", [])
    visible_text = row.get("visible_text_segments", row.get("ocr_segments", []))
    if not isinstance(frames, list) or not frames:
        raise GaifiaError("video row requires timestamped frame assets")
    if not isinstance(speech, list):
        raise GaifiaError("video speech_segments must be a list")
    normalized_frames = []
    previous_frame_time = -1
    for frame in frames:
        if not isinstance(frame, dict):
            raise GaifiaError("video frame must be an object")
        timestamp = frame.get("timestamp_ms")
        if (isinstance(timestamp, bool) or not isinstance(timestamp, int)
                or timestamp < 0 or timestamp < previous_frame_time):
            raise GaifiaError("video frame requires a non-negative source timestamp")
        image_ref = _asset_reference(frame.get("image_asset", frame.get("image")),
                                     pin=pin, field="video frame")
        normalized_frames.append({"timestamp_ms": timestamp, "image_asset": image_ref})
        previous_frame_time = timestamp
    normalized_speech = []
    previous_speech_start = -1
    for segment in speech:
        if not isinstance(segment, dict):
            raise GaifiaError("video speech segment must be an object")
        start, end, text = segment.get("start_ms"), segment.get("end_ms"), segment.get("text")
        if (isinstance(start, bool) or not isinstance(start, int)
                or isinstance(end, bool) or not isinstance(end, int)
                or start < 0 or end <= start or start < previous_speech_start
                or not isinstance(text, str)):
            raise GaifiaError("video speech segments require text and valid source timestamps")
        normalized_speech.append({"start_ms": start, "end_ms": end, "text": text})
        previous_speech_start = start
    normalized_subtitles = _aligned_text_segments(subtitles, field="subtitle_segments")
    normalized_captions = _aligned_text_segments(captions, field="caption_segments")
    normalized_visible_text = _aligned_text_segments(visible_text, field="visible_text_segments")
    content = {
        "task_type": "video_understanding", "task_id": "hf-video-aligned-understanding",
        "video_asset": video_ref, "frames": normalized_frames,
        "speech_segments": normalized_speech,
        "subtitle_segments": normalized_subtitles,
        "caption_segments": normalized_captions,
        "visible_text_segments": normalized_visible_text,
    }
    return {
        "experience_id": experience_id, "group_id": group_id,
        "source_locator": f"hf://datasets/{pin.dataset_id}@{pin.revision}/{pin.config}/{pin.split}",
        "content": content,
    }


__all__ = ["HFMediaDatasetPin", "adapt_hf_audio_record", "adapt_hf_video_record"]
