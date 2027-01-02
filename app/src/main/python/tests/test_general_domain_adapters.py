import unittest

from gaifia.core import GaifiaError
from gaifia.general_domain_adapters import (
    adapt_hf_translation_pair, adapt_hf_lexical_entry, adapt_hf_knowledge_relation,
    adapt_hf_research_abstract, adapt_hf_tabular_observation,
    adapt_hf_instruction_example, adapt_hf_code_review_task,
    adapt_hf_software_debug_task,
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
