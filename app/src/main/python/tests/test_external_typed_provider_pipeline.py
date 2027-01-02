import unittest

from gaifia.core import GaifiaError
from gaifia.provider_curriculum import ProviderReview
from gaifia.provider_training_pipeline import prepare_external_typed_batch


class ExternalTypedProviderPipelineTests(unittest.TestCase):
    def test_wikidata_fact_rows_pass_through_shared_reviewed_intake(self):
        dataset_id = "wikidata/Q42"
        revision = "a" * 64
        review = ProviderReview(
            dataset_id, revision, "CC0-1.0", "reviewer", "wikidata-review",
            True, True, True, True, True,
        )
        rows = [{
            "experience_id": "Q42$statement-1", "group_id": "Q42",
            "source_locator": "https://www.wikidata.org/wiki/Q42#claim-Q42$statement-1",
            "content": {
                "task_type": "fact_assertion", "task_id": "wikidata-P19",
                "subject": "Douglas Adams", "predicate": "P19", "object": "Q350",
                "source_reference": "https://www.wikidata.org/wiki/Q42#claim-Q42$statement-1",
                "qualifiers": {"reference_count": 1},
            },
        }]
        batch = prepare_external_typed_batch(
            dataset_id=dataset_id, revision=revision, license_id="CC0-1.0",
            source_rows=rows, review=review,
        )
        self.assertEqual(batch.rows_accepted, 1)
        self.assertEqual(batch.source_format, "gaifia_typed_v1")

    def test_external_provider_requires_exact_revision_and_licence_review(self):
        review = ProviderReview(
            "wikidata/Q42", "b" * 64, "CC0-1.0", "reviewer", "review-2",
            True, True, True, True, True,
        )
        with self.assertRaises(GaifiaError):
            prepare_external_typed_batch(
                dataset_id="wikidata/Q42", revision="a" * 64,
                license_id="CC0-1.0", source_rows=[], review=review,
            )


if __name__ == "__main__":
    unittest.main()


    def test_humaneval_is_rejected_from_training_even_with_valid_review(self):
        from gaifia.provider_training_pipeline import prepare_provider_batch
        with self.assertRaisesRegex(GaifiaError, "sealed evaluation-only"):
            prepare_provider_batch(
                dataset_id="openai/openai_humaneval", revision="a" * 40,
                config="default", split="test",
                source_format="human_eval_programming_task",
                checkpoint_path="/tmp/never-created.json", review=object(),
            )

    def test_humaneval_external_typed_batch_is_also_rejected(self):
        review = ProviderReview(
            "openai/openai_humaneval", "a" * 64, "MIT",
            "reviewer", "sealed-review", True, True, True, True, True,
        )
        with self.assertRaisesRegex(GaifiaError, "sealed evaluation-only"):
            prepare_external_typed_batch(
                dataset_id="openai/openai_humaneval", revision="a" * 64,
                license_id="MIT", source_rows=[], review=review,
            )
