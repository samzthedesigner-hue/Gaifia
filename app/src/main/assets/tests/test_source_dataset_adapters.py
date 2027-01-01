import ast
import unittest

from gaifia.core import GaifiaError
from gaifia.source_dataset_adapters import adapt_source_rows


class SourceAdapterTests(unittest.TestCase):
    def test_gsm8k_only_accepts_explicit_consistent_final_equation(self):
        rows, rejected = adapt_source_rows("owner/gsm8k", "gsm8k", [
            {"id": "1", "group_id": "gsm8k-family-1", "question": "There are 4 and 5.", "answer": "4 + 5 = 9"}
        ])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["content"]["output"], 9)
        self.assertFalse(rejected)

    def test_gsm8k_supports_standard_final_answer_marker_when_equation_matches(self):
        rows, rejected = adapt_source_rows("owner/gsm8k", "gsm8k", [
            {"question": "There are 4 and 5.", "answer": "We add them.\n4 + 5 = 9\n#### 9"}
        ])
        self.assertEqual(len(rows), 1)
        self.assertFalse(rejected)

    def test_gsm8k_does_not_guess_from_natural_language(self):
        rows, rejected = adapt_source_rows("owner/gsm8k", "gsm8k", [
            {"group_id": "family-2", "question": "How many remain?", "answer": "The answer is 9"}
        ])
        self.assertFalse(rows)
        self.assertIn("explicit supported binary equation", rejected[0])

    def test_gsm8k_rejects_wrong_equation(self):
        rows, rejected = adapt_source_rows("owner/gsm8k", "gsm8k", [
            {"group_id": "family-3", "question": "4 plus 5", "answer": "4 + 5 = 10"}
        ])
        self.assertFalse(rows)
        self.assertIn("inconsistent", rejected[0])

    def test_mbpp_emits_static_ast_task_without_executing_code(self):
        code = "def add(a, b):\n    return a + b\n"
        rows, rejected = adapt_source_rows("owner/mbpp", "mbpp", [
            {"task_id": 12, "group_id": "mbpp-family-12", "text": "Write add", "code": code}
        ])
        self.assertEqual(len(rows), 1)
        payload = rows[0]["content"]
        self.assertEqual(payload["task_type"], "python_structure")
        self.assertEqual(payload["expected"]["function_count"], 1)
        self.assertEqual(ast.parse(payload["source"]).body[0].name, "add")
        self.assertFalse(rejected)

    def test_missing_source_family_group_is_rejected(self):
        rows, rejected = adapt_source_rows("owner/mbpp", "mbpp", [
            {"text": "Write add", "code": "def add(a,b): return a+b"}
        ])
        self.assertFalse(rows)
        self.assertIn("source-family group_id is required", rejected[0])

    def test_unknown_adapter_and_budgets_fail_closed(self):
        with self.assertRaises(GaifiaError):
            adapt_source_rows("owner/data", "free_text", [])
        with self.assertRaises(GaifiaError):
            adapt_source_rows("owner/data", "mbpp", [], max_records=0)


if __name__ == "__main__":
    unittest.main()


def test_typed_multidomain_adapter_preserves_only_explicit_source_labels():
    row = {
        "experience_id": "audio-1", "group_id": "recording-family-1",
        "source_locator": "clips/audio-1",
        "content": {
            "task_type": "audio_transcription", "task_id": "aligned-audio-1",
            "audio_asset": "hf://audio/clip-1", "language": "en",
            "transcript": "hello",
            "segments": [{"start_ms": 0, "end_ms": 500, "text": "hello"}],
        },
    }
    converted, rejected = adapt_source_rows(
        "owner/dataset", "gaifia_typed_v1", [row],
    )
    assert not rejected
    assert converted[0]["content"]["audio_asset"] == "hf://audio/clip-1"
    assert converted[0]["group_id"] == "recording-family-1"


def test_typed_multidomain_adapter_rejects_missing_ids_and_unstructured_labels():
    rows = [
        {"group_id": "family", "content": {"task_type": "text_comprehension"}},
        {"experience_id": "x", "group_id": "family", "content": "answer"},
    ]
    converted, rejected = adapt_source_rows("owner/dataset", "gaifia_typed_v1", rows)
    assert not converted
    assert len(rejected) == 2
