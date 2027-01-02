import unittest

from gaifia.core import GaifiaError
from gaifia.media_dataset_adapters import (
    HFMediaDatasetPin, adapt_hf_audio_record, adapt_hf_video_record,
)


class MediaDatasetAdapterTests(unittest.TestCase):
    def setUp(self):
        self.pin = HFMediaDatasetPin("owner/media", "a" * 40, "default", "train")

    def test_audio_requires_real_asset_and_timestamped_alignment(self):
        row = {
            "audio": {"path": "audio/clip-1.wav"},
            "text": "hello world", "language": "en",
            "segments": [{"start_ms": 0, "end_ms": 900, "text": "hello world"}],
        }
        result = adapt_hf_audio_record(
            row, pin=self.pin, experience_id="a1", group_id="speaker-family-1",
        )
        self.assertTrue(result["content"]["audio_asset"].startswith("hf://datasets/"))
        self.assertEqual(result["content"]["segments"][0]["end_ms"], 900)

    def test_transcript_without_audio_asset_or_timestamps_is_rejected(self):
        with self.assertRaises(GaifiaError):
            adapt_hf_audio_record(
                {"text": "only a transcript", "language": "en", "segments":[]},
                pin=self.pin, experience_id="a2", group_id="speaker-family-2",
            )

    def test_video_requires_video_and_timestamped_frame_assets(self):
        row = {
            "video": {"path": "videos/clip-2.mp4"},
            "frames": [{"timestamp_ms": 1200, "image": {"path": "frames/clip-2/1.jpg"}}],
            "speech_segments": [{"start_ms": 1000, "end_ms": 1800, "text": "turn left"}],
        }
        result = adapt_hf_video_record(
            row, pin=self.pin, experience_id="v1", group_id="video-family-1",
        )
        self.assertTrue(result["content"]["video_asset"].startswith("hf://datasets/"))
        self.assertTrue(result["content"]["frames"][0]["image_asset"].startswith("hf://datasets/"))

    def test_video_rejects_missing_frame_timestamp(self):
        with self.assertRaises(GaifiaError):
            adapt_hf_video_record(
                {"video": "videos/clip.mp4", "frames": [{"image_asset":"frames/1.jpg"}]},
                pin=self.pin, experience_id="v2", group_id="video-family-2",
            )

    def test_media_urls_must_be_https_and_hugging_face_hosted(self):
        with self.assertRaises(GaifiaError):
            adapt_hf_audio_record(
                {"audio":"http://example.com/audio.wav","text":"hi","language":"en",
                 "segments":[{"start_ms":0,"end_ms":100,"text":"hi"}]},
                pin=self.pin, experience_id="a3", group_id="speaker-family-3",
            )


if __name__ == "__main__":
    unittest.main()

    def test_video_preserves_aligned_subtitles_captions_and_visible_text(self):
        from gaifia.provider_curriculum import _validate_task
        row = {
            "video": {"path": "videos/clip.mp4"},
            "frames": [{"timestamp_ms": 1000, "image": {"path": "frames/1.jpg"}}],
            "speech_segments": [{"start_ms": 1000, "end_ms": 1400, "text": "hello"}],
            "subtitle_segments": [{"start_ms": 1000, "end_ms": 1400, "text": "Hello."}],
            "caption_segments": [{"start_ms": 900, "end_ms": 1500, "text": "A person enters."}],
            "visible_text_segments": [{"start_ms": 1100, "end_ms": 1200, "text": "EXIT"}],
        }
        result = adapt_hf_video_record(
            row, pin=self.pin, experience_id="v3", group_id="video-family-3",
        )
        self.assertIsNone(_validate_task(result["content"]))
        self.assertEqual(result["content"]["subtitle_segments"][0]["text"], "Hello.")
        self.assertEqual(result["content"]["caption_segments"][0]["text"], "A person enters.")
        self.assertEqual(result["content"]["visible_text_segments"][0]["text"], "EXIT")

    def test_video_rejects_unordered_or_untimed_text_annotations(self):
        with self.assertRaises(GaifiaError):
            adapt_hf_video_record(
                {"video":"videos/clip.mp4",
                 "frames":[{"timestamp_ms":0,"image":"frames/0.jpg"}],
                 "subtitle_segments":[
                    {"start_ms":500,"end_ms":700,"text":"second"},
                    {"start_ms":100,"end_ms":300,"text":"first"},
                 ]},
                pin=self.pin, experience_id="v4", group_id="video-family-4",
            )

