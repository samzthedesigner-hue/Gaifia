import unittest

from gaifia.core import GaifiaError
from gaifia.general_domain_adapters import (
    adapt_hf_translation_pair, adapt_hf_lexical_entry, adapt_hf_knowledge_relation,
    adapt_hf_research_abstract, adapt_hf_tabular_observation,
    adapt_hf_instruction_example, adapt_hf_code_review_task,
    adapt_hf_software_debug_task, adapt_hf_document_text,
    adapt_hf_narrative_text, adapt_hf_poetry_text, adapt_hf_conversation_text,
    adapt_hf_text_comprehension, adapt_hf_fact_assertion, adapt_hf_scientific_claim,
    adapt_hf_temporal_event, adapt_hf_mathematical_proof, adapt_hf_algorithmic_task,
    adapt_hf_chromium_workflow,
)
from gaifia.media_dataset_adapters import HFMediaDatasetPin
from gaifia.provider_curriculum import _validate_task


class GeneralDomainAdapterTests(unittest.TestCase):
    def setUp(self):
        self.pin = HFMediaDatasetPin("owner/corpus", "a" * 40, "default", "train")

    def check_valid(self, row):
        self.assertIsNone(_validate_task(row["content"]))
        self.assertTrue(row["experience_id"])
        self.assertTrue(row["group_id"])
        self.assertIn("@", row["source_locator"])

    def test_translation_requires_paired_source_text_and_target_text(self):
        row = adapt_hf_translation_pair({
            "id": "pair-1", "pair_id": "family-1", "source_text": "Hello",
            "source_language": "en", "target_text": "Hola", "target_language": "es",
        }, pin=self.pin)
        self.check_valid(row)
        with self.assertRaises(GaifiaError):
            adapt_hf_translation_pair({"source_text": "Hello"}, pin=self.pin)

    def test_lexical_entry_preserves_source_senses(self):
        row = adapt_hf_lexical_entry({
            "entry_id": "e1", "lemma": "bank", "language": "en",
            "part_of_speech": "noun", "definition": "A financial institution",
            "senses": [{"sense_id": "1", "definition": "financial institution"}],
        }, pin=self.pin)
        self.check_valid(row)

    def test_knowledge_relation_and_research_abstract(self):
        relation = adapt_hf_knowledge_relation({
            "entity_id": "e1", "subject": "Water", "predicate": "freezes_at",
            "object": "0 C",
        }, pin=self.pin)
        abstract = adapt_hf_research_abstract({
            "doi": "10.1234/example", "title": "A study", "abstract": "A source abstract.",
        }, pin=self.pin)
        self.check_valid(relation)
        self.check_valid(abstract)

    def test_tabular_observation_requires_explicit_schema(self):
        row = adapt_hf_tabular_observation(
            {"observation_id": "o1", "temperature": 22.5, "unit": "C"},
            pin=self.pin, fields={"temperature": "float", "unit": "string"},
        )
        self.check_valid(row)

    def test_instruction_and_code_tasks_require_source_targets(self):
        instruction = adapt_hf_instruction_example({
            "example_id": "i1", "instruction": "Explain recursion", "output": "A function calls itself.",
        }, pin=self.pin)
        review = adapt_hf_code_review_task({
            "review_id": "r1", "code": "def f(): pass", "findings": [{"line": 1, "issue": "empty"}],
        }, pin=self.pin)
        debug = adapt_hf_software_debug_task({
            "issue_id": "d1", "problem": "wrong result", "source": "def f(): return 1",
            "tests": ["assert f() == 2"], "expected_fix": "return 2",
        }, pin=self.pin)
        for row in (instruction, review, debug):
            self.check_valid(row)

    def test_missing_source_family_is_rejected(self):
        with self.assertRaises(GaifiaError):
            adapt_hf_knowledge_relation({
                "subject": "A", "predicate": "is", "object": "B",
            }, pin=self.pin)


if __name__ == "__main__":
    unittest.main()

    def test_story_poetry_document_and_conversation_rows_keep_source_content(self):
        rows = (
            adapt_hf_document_text({
                "document_id": "doc-1", "text": "A source document.", "language": "en",
            }, pin=self.pin),
            adapt_hf_narrative_text({
                "story_id": "story-1", "title": "A story", "genre": "folktale",
                "language": "ig", "story": "A source-provided story.",
            }, pin=self.pin),
            adapt_hf_poetry_text({
                "poem_id": "poem-1", "poet": "Author", "language": "es",
                "poem": "A source-provided poem.",
            }, pin=self.pin),
            adapt_hf_conversation_text({
                "conversation_id": "chat-1", "turns": [
                    {"speaker": "user", "text": "Hello"},
                    {"speaker": "assistant", "text": "Good day"},
                ],
            }, pin=self.pin),
        )
        for row in rows:
            self.check_valid(row)

    def test_comprehension_facts_science_events_proofs_and_algorithms_are_typed(self):
        rows = (
            adapt_hf_text_comprehension({
                "question_id": "q1", "context": "Water boils at a given pressure.",
                "question": "What does pressure affect?", "answer": "Boiling point",
            }, pin=self.pin),
            adapt_hf_fact_assertion({
                "fact_id": "f1", "subject": "Earth", "predicate": "orbits",
                "object": "Sun", "qualifiers": {"period": "one year"},
            }, pin=self.pin),
            adapt_hf_scientific_claim({
                "study_id": "s1", "claim": "Treatment improved outcome",
                "evidence": "Observed group difference", "method": "Randomized trial",
                "uncertainty": "Confidence interval reported",
            }, pin=self.pin),
            adapt_hf_temporal_event({
                "event_id": "e1", "event": "A treaty was signed",
                "start_time": "1919-06-28", "participants": ["delegates"],
            }, pin=self.pin),
            adapt_hf_mathematical_proof({
                "theorem_id": "m1", "problem": "Prove 1+1=2",
                "assumptions": ["Peano arithmetic"], "proof": "By successor definition",
                "conclusion": "1+1=2",
            }, pin=self.pin),
            adapt_hf_algorithmic_task({
                "problem_id": "a1", "problem": "Find a maximum",
                "algorithm": "Scan and retain the largest value",
                "complexity": "O(n)", "test_cases": [{"input": [1, 4], "expected": 4}],
            }, pin=self.pin),
        )
        for row in rows:
            self.check_valid(row)

    def test_chromium_workflow_adapter_requires_tool_outputs_and_error_handling(self):
        row = adapt_hf_chromium_workflow({
            "workflow_id": "video-workflow-1", "modality": "video",
            "requested_outputs": ["transcript_segments", "visible_text_segments"],
            "steps": [{
                "step_id": "extract", "tool": "extract_video_audio",
                "parameters": {"video_asset": "source://video-1"},
                "expected_output": {"audio_asset": "audio://track-1"},
                "depends_on": [],
            }],
            "constraints": ["user_consent_required"],
            "error_cases": [{"error": "missing_audio", "handling": "abstain"}],
            "result_handling": {"preserve_timestamps": True, "raw_media_persisted": False},
        }, pin=self.pin)
        self.check_valid(row)
        self.assertEqual(row["content"]["task_type"], "chromium_extraction_workflow")

