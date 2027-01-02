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


def test_code_source_adapter_preserves_forge_revision_license_and_file_digest():
    import hashlib
    source = "def add(left, right):\\n    return left + right\\n"
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    row = {
        "provider": "github", "repository": "owner/project",
        "revision": "a" * 40, "license_id": "MIT",
        "path": "src/add.py", "language": "python",
        "source": source, "sha256": digest, "group_id": "owner/project",
    }
    converted, rejected = adapt_source_rows(
        "owner/project", "code_source_v1", [row],
    )
    assert not rejected
    payload = converted[0]["content"]
    assert payload["task_type"] == "code_artifact"
    assert payload["revision"] == "a" * 40
    assert payload["sha256"] == digest


def test_code_source_adapter_rejects_unpinned_or_tampered_files():
    import hashlib
    source = "print('hello')\\n"
    row = {
        "provider": "gitlab", "repository": "group/project",
        "revision": "b" * 40, "license_id": "MIT",
        "path": "main.py", "language": "python", "source": source,
        "sha256": hashlib.sha256(b"not the source").hexdigest(),
        "group_id": "group/project",
    }
    converted, rejected = adapt_source_rows(
        "group/project", "code_source_v1", [row],
    )
    assert not converted
    assert "digest does not match" in rejected[0]


def test_hf_domain_adapters_route_document_story_poetry_and_conversation_rows():
    revision = "a" * 40
    cases = [
        ("hf_document_text", {"id":"d1","document_id":"doc-family","text":"A passage.","language":"en"}, "document_text"),
        ("hf_narrative_text", {"id":"s1","story_id":"story-family","story":"A story."}, "narrative_text"),
        ("hf_poetry_text", {"id":"p1","poem_id":"poem-family","poem":"A poem."}, "poetry_text"),
        ("hf_conversation_text", {"id":"c1","conversation_id":"dialogue-family",
          "turns":[{"speaker":"A","text":"Hello"},{"speaker":"B","text":"Hi"}]}, "conversation_text"),
    ]
    for source_format, row, expected_type in cases:
        converted, rejected = adapt_source_rows(
            "owner/domain-data", source_format, [row], revision=revision,
            config="default", split="train",
        )
        assert not rejected
        assert converted[0]["content"]["task_type"] == expected_type


def test_hf_audio_and_video_adapters_require_aligned_media_records():
    revision = "b" * 40
    audio = {
        "id":"audio-1","speaker_id":"speaker-family",
        "audio":{"path":"audio/clip.wav"},"text":"hello","language":"en",
        "segments":[{"start_ms":0,"end_ms":500,"text":"hello"}],
    }
    video = {
        "id":"video-1","video_id":"video-family","video":{"path":"video/clip.mp4"},
        "frames":[{"timestamp_ms":100,"image":{"path":"frames/1.jpg"}}],
        "speech_segments":[],
    }
    a, ar = adapt_source_rows(
        "owner/domain-data","hf_audio_aligned",[audio],revision=revision,
        config="default",split="train",
    )
    v, vr = adapt_source_rows(
        "owner/domain-data","hf_video_aligned",[video],revision=revision,
        config="default",split="train",
    )
    assert not ar and not vr
    assert a[0]["content"]["task_type"] == "audio_transcription"
    assert v[0]["content"]["task_type"] == "video_understanding"


def test_mbpp_and_humaneval_adapters_preserve_and_normalize_safe_reference_tests():
    mbpp = {
        "task_id": 17, "text": "Write a function that adds two values.",
        "code": "def add(a, b): return a + b",
        "test_list": ["assert add(2, 3) == 5", "assert add(-1, 1) == 0"],
    }
    human_eval = {
        "task_id": "HumanEval/0", "prompt": "def add(a, b):",
        "canonical_solution": "\n    return a + b",
        "test": "assert add(1, 2) == 3",
    }
    for source_format, row in [
        ("mbpp_programming_task", mbpp),
        ("human_eval_programming_task", human_eval),
    ]:
        converted, rejected = adapt_source_rows("owner/code-data", source_format, [row])
        assert not rejected
        payload = converted[0]["content"]
        assert payload["task_type"] == "programming_task"
        assert payload["language"] == "python"
        assert "def add" in payload["reference_solution"]
        assert payload["tests"][0]["args"] in ([2, 3], [1, 2])
        assert payload["tests"][0]["expected"] in (5, 3)


def test_programming_adapter_rejects_executable_or_non_literal_test_payloads():
    row = {
        "task_id": "unsafe-1", "text": "Compute a value.",
        "code": "def compute(value): return value",
        "test_list": ["assert __import__('os').system('true') == 0"],
    }
    converted, rejected = adapt_source_rows("owner/code-data", "mbpp_programming_task", [row])
    assert not converted
    assert rejected and "direct function call" in rejected[0]


def test_algorithmic_task_adapter_requires_source_annotated_algorithm_and_complexity():
    row = {
        "task_id": "sort-1", "problem": "Sort a list.",
        "algorithm": "Merge sort", "complexity": "O(n log n)",
        "test_cases": [{"input": [2, 1], "expected": [1, 2]}],
    }
    converted, rejected = adapt_source_rows("owner/algorithm-data", "algorithmic_task_v1", [row])
    assert not rejected
    assert converted[0]["content"]["task_type"] == "algorithmic_task"


def test_sourceforge_codevault_imports_require_immutable_revision_and_valid_digest():
    import hashlib
    source = "package main\\nfunc main() {}\\n"
    row = {
        "provider": "sourceforge", "repository": "demo/project",
        "revision": "c" * 40, "license_id": "MIT",
        "path": "src/main.go", "language": "go", "source": source,
        "sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
        "group_id": "demo/project",
    }
    converted, rejected = adapt_source_rows("demo/project", "code_source_v1", [row])
    assert not rejected
    assert converted[0]["content"]["provider"] == "sourceforge"
    row["revision"] = "main"
    converted, rejected = adapt_source_rows("demo/project", "code_source_v1", [row])
    assert not converted
    assert "immutable full commit SHA" in rejected[0]


def test_codevault_adapter_accepts_only_complete_pending_review_candidates():
    import hashlib
    source = "print('hello')"
    row = {
        "experience_id": "codevault:cv-1",
        "group_id": "github:owner/repo",
        "source_locator": "codevault:cv-1",
        "content": {
            "task_type": "code_artifact_candidate", "task_id": "codevault:cv-1",
            "provider": "codevault", "platform": "github", "repository": "owner/repo",
            "path": "main.py", "language": "Python", "source": source,
            "sha256": hashlib.sha256(source.encode()).hexdigest(),
            "source_reference": "codevault:cv-1", "review_status": "pending",
        },
    }
    converted, rejected = adapt_source_rows("codevault/public-source-files", "codevault_v1", [row])
    assert not rejected
    assert converted[0]["content"]["review_status"] == "pending"
    row["content"]["review_status"] = "approved"
    converted, rejected = adapt_source_rows("codevault/public-source-files", "codevault_v1", [row])
    assert not converted
    assert rejected

def test_hf_general_domain_formats_route_through_the_revision_pinned_pipeline():
    revision = "c" * 40
    cases = [
        ("hf_translation_pair", {"id":"t1","pair_id":"pair-family","source_text":"hello",
          "source_language":"en","target_text":"hola","target_language":"es"}, "translation_pair"),
        ("hf_lexical_entry", {"id":"l1","entry_id":"lexeme-family","lemma":"house","language":"en",
          "part_of_speech":"noun","definition":"A building","senses":[{"id":"1","definition":"building"}]}, "lexical_entry"),
        ("hf_knowledge_relation", {"id":"k1","entity_id":"entity-family","subject":"Earth",
          "predicate":"orbits","object":"Sun"}, "knowledge_relation"),
        ("hf_research_abstract", {"id":"r1","paper_id":"paper-family","title":"Study",
          "abstract":"A source abstract."}, "research_abstract"),
        ("hf_instruction_example", {"id":"i1","example_id":"instruction-family",
          "instruction":"Explain gravity","output":"A source-provided explanation."}, "instruction_example"),
        ("hf_text_comprehension", {"id":"q1","document_id":"document-family","context":"A passage.",
          "question":"What is described?","answer":"A result."}, "text_comprehension"),
        ("hf_fact_assertion", {"id":"f1","fact_id":"fact-family","subject":"Earth",
          "predicate":"orbits","object":"Sun"}, "fact_assertion"),
        ("hf_scientific_claim", {"id":"s1","study_id":"study-family","claim":"Claim",
          "evidence":"Measured result","method":"Experiment","uncertainty":"Confidence interval"}, "scientific_claim"),
        ("hf_temporal_event", {"id":"e1","event_id":"event-family","event":"Treaty signed",
          "start_time":"1919-06-28","participants":["delegates"]}, "temporal_event"),
        ("hf_mathematical_proof", {"id":"m1","theorem_id":"theorem-family","problem":"Prove P",
          "assumptions":["A"],"proof":"By definition","conclusion":"P"}, "mathematical_proof"),
        ("hf_algorithmic_task", {"id":"a1","problem_id":"algorithm-family","problem":"Find max",
          "algorithm":"Linear scan","complexity":"O(n)","test_cases":[{"input":[1,2],"expected":2}]},
          "algorithmic_task"),
    ]
    for source_format, row, expected in cases:
        converted, rejected = adapt_source_rows(
            "owner/domain-data", source_format, [row], revision=revision,
            config="default", split="train",
        )
        assert not rejected, (source_format, rejected)
        assert converted[0]["content"]["task_type"] == expected

def test_hf_chromium_workflow_records_preserve_tool_sequence_constraints_and_expected_outputs():
    row = {
        "id": "workflow-1", "workflow_id": "video-family-1", "modality": "video",
        "requested_outputs": ["transcript_segments", "visible_text_segments"],
        "steps": [{
            "step_id": "audio", "tool": "extract_video_audio",
            "parameters": {"video_asset": "source://video-1"},
            "expected_output": {"audio_asset": "audio://track"},
            "depends_on": [],
        }],
        "constraints": ["user_consent_required", "preserve_timestamps", "raw_media_not_persisted"],
        "error_cases": [{"error": "missing_audio", "handling": "abstain"}],
        "result_handling": {"preserve_timestamps": True, "raw_media_persisted": False},
    }
    converted, rejected = adapt_source_rows(
        "owner/chromium-workflows", "hf_chromium_workflow", [row],
        revision="d" * 40, config="default", split="train",
    )
    assert not rejected
    payload = converted[0]["content"]
    assert payload["task_type"] == "chromium_extraction_workflow"
    assert payload["steps"][0]["tool"] == "extract_video_audio"
    assert payload["constraints"] == ["explicit_user_consent"]

