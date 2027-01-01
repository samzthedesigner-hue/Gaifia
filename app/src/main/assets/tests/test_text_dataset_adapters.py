import unittest

from gaifia.core import GaifiaError
from gaifia.media_dataset_adapters import HFMediaDatasetPin
from gaifia.text_dataset_adapters import (
    adapt_hf_conversation_row, adapt_hf_document_row,
    adapt_hf_narrative_row, adapt_hf_poetry_row,
)


class HFTextDatasetAdapterTests(unittest.TestCase):
    def setUp(self):
        self.pin = HFMediaDatasetPin("owner/text-data", "a" * 40, "default", "train")

    def test_document_adapter_preserves_language_and_revision_source(self):
        row = {"id": "doc-1", "document_id": "document-family-1",
               "text": "A factual educational passage.", "language": "en"}
        result = adapt_hf_document_row(row, pin=self.pin)
        self.assertEqual(result["content"]["task_type"], "document_text")
        self.assertEqual(result["group_id"], "document-family-1")
        self.assertIn("@" + "a" * 40, result["source_locator"])

    def test_story_adapter_preserves_narrative_and_genre_without_fabricating_annotations(self):
        row = {"story_id": "story-1", "story": "A story begins.", "genre": "adventure"}
        result = adapt_hf_narrative_row(row, pin=self.pin)
        self.assertEqual(result["content"]["narrative"], "A story begins.")
        self.assertEqual(result["content"]["genre"], "adventure")

    def test_poetry_adapter_preserves_poem_and_author(self):
        row = {"poem_id": "poem-1", "poem": "A line of verse.", "author": "Author"}
        result = adapt_hf_poetry_row(row, pin=self.pin)
        self.assertEqual(result["content"]["poem"], "A line of verse.")
        self.assertEqual(result["content"]["author"], "Author")

    def test_conversation_adapter_preserves_explicit_speaker_turns(self):
        row = {"conversation_id": "dialogue-1", "turns": [
            {"speaker": "A", "text": "Hello."},
            {"speaker": "B", "text": "Good morning."},
        ]}
        result = adapt_hf_conversation_row(row, pin=self.pin)
        self.assertEqual(result["content"]["turns"][1]["speaker"], "B")

    def test_conversation_adapter_rejects_unlabelled_transcript(self):
        with self.assertRaises(GaifiaError):
            adapt_hf_conversation_row(
                {"conversation_id": "dialogue-2", "turns": ["Hello", "Hi"]},
                pin=self.pin,
            )

    def test_missing_source_family_is_rejected(self):
        with self.assertRaises(GaifiaError):
            adapt_hf_narrative_row({"story": "No stable family id."}, pin=self.pin)


if __name__ == "__main__":
    unittest.main()
