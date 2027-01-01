import unittest
from unittest.mock import patch

from gaifia.core import GaifiaError
from gaifia.g67_staged_training import STAGE_ORDER
from gaifia.provider_training_pipeline import ProviderBatch
from gaifia.provider_developmental_training import (
    DevelopmentalRunInputs, run_code_source_developmental_training,
)


class FakeManifest:
    curriculum_digest = "intake-sha"
    digest = "manifest-sha"


class FakeOrchestrator:
    def __init__(self):
        self.called = False
    def run(self, manifest, stage_runners, commit_candidate, *, max_stages, resume):
        self.called = True
        assert set(stage_runners) == set(STAGE_ORDER)
        assert callable(commit_candidate)
        return {"stages": len(stage_runners), "resume": resume}


class CodeSourceDevelopmentalTrainingTests(unittest.TestCase):
    def setUp(self):
        self.batch = ProviderBatch(
            "owner/repo", "a" * 40, "code_source_v1",
            ({"experience_id": "code-1"},), (), "intake-sha",
            1, 1, 0, 1, "in-memory:github",
        )

    def test_code_source_batches_use_same_complete_d0_d5_orchestrator(self):
        runners = {stage: (lambda *args, **kwargs: None) for stage in STAGE_ORDER}
        inputs = DevelopmentalRunInputs(
            FakeManifest(), runners, lambda *args, **kwargs: "candidate-digest",
        )
        orchestrator = FakeOrchestrator()
        with patch("gaifia.provider_developmental_training.prepare_code_source_batch",
                   return_value=self.batch):
            result = run_code_source_developmental_training(
                pin=object(), source_rows=[], review=object(),
                curriculum_builder=lambda batch: inputs,
                orchestrator=orchestrator, resume=True,
            )
        self.assertTrue(orchestrator.called)
        self.assertEqual(result.provider_batch.source_format, "code_source_v1")
        self.assertEqual(result.staged_report["stages"], 6)
        self.assertTrue(result.staged_report["resume"])

    def test_code_source_training_refuses_missing_stage_learners(self):
        inputs = DevelopmentalRunInputs(
            FakeManifest(), {}, lambda *args, **kwargs: "candidate-digest",
        )
        with patch("gaifia.provider_developmental_training.prepare_code_source_batch",
                   return_value=self.batch):
            with self.assertRaisesRegex(GaifiaError, "incomplete D0-D5"):
                run_code_source_developmental_training(
                    pin=object(), source_rows=[], review=object(),
                    curriculum_builder=lambda batch: inputs,
                    orchestrator=FakeOrchestrator(),
                )


if __name__ == "__main__":
    unittest.main()
