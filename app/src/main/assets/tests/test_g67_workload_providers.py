"""Concrete G67 workload-provider snapshot tests."""
import tempfile
import unittest
from pathlib import Path
from types import MappingProxyType

from gaifia.core import CognitiveRecord, GaifiaError, Provenance, ResourceBudget, stable_digest
from gaifia.g55_training_contract import TrainingStage
from gaifia.g67_candidate_vault import StagedCandidateVault
from gaifia.g67_staged_training import StageContext, StagedTrainingManifest, STAGE_ORDER
from gaifia.g63_preference_learning import DEFAULT_FEATURES, PreferenceRanker
from gaifia.g67_workload_providers import (
    CandidateSnapshotWriter, assemble_provider_stage_registry,
    build_d0_foundational_stage_binding, build_d4_continual_workload_provider,
    D0FoundationalWorkload, run_reviewed_d0_d5_campaign,
    validate_provider_review_pin,
)
from gaifia.g56_data_governance import DatasetSourcePin
from gaifia.provider_curriculum import ProviderDatasetCard, ProviderReview
from gaifia.g67_d0_adapter import D0CampaignBinding
from gaifia.persistent_store import PersistentCognitiveStore


def make_context(run_id, stage, parent_digest):
    manifest = StagedTrainingManifest(
        run_id, "a" * 64, "learner-v1", "evaluator-v1", "b" * 64,
        {"source": "reviewed"}, 11,
        {"max_steps": 1000, "max_candidates": 100, "max_records": 1000,
         "max_wall_seconds": 30, "max_depth": 32},
        parent_digest,
    )
    stage_manifest = manifest.stage_manifest(stage, parent_digest)
    return StageContext(
        stage, stage_manifest, {}, parent_digest,
        ResourceBudget(max_steps=1000, max_candidates=100, max_records=1000,
                       max_wall_seconds=30, max_depth=32),
    )


class CandidateSnapshotWriterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.live = PersistentCognitiveStore(self.root / "live.json")
        self.live.add(CognitiveRecord(
            "base", "semantic_fact", {"value": 1},
            Provenance("seed", "test", revision="1"),
        ))
        self.parent = stable_digest(self.live.snapshot())
        self.vault = StagedCandidateVault(self.root / "vault", "writer-run", self.live)
        self.writer = CandidateSnapshotWriter(self.live, self.vault)
        self.context = make_context(
            "writer-run", TrainingStage.PREFERENCE_JUDGEMENT, self.parent,
        )

    def test_persists_typed_candidate_record_and_commits_it(self):
        payload = {"weights": MappingProxyType({"accuracy": 0.7, "safety": 0.3})}
        digest = self.writer.persist_record(
            self.context, "ranker:model-1", "preference_ranker", payload,
            Provenance("preferences", "human_preference_ranker",
                       revision="v1", locator="dataset-pin"),
        )
        self.assertEqual(
            self.vault.commit(
                TrainingStage.PREFERENCE_JUDGEMENT, digest,
                expected_parent_digest=self.parent,
            ),
            digest,
        )
        self.assertEqual(
            self.live.get("ranker:model-1").payload["weights"],
            {"accuracy": 0.7, "safety": 0.3},
        )

    def test_serializes_the_real_preference_ranker_dataclass(self):
        weights = {name: 1.0 / len(DEFAULT_FEATURES) for name in DEFAULT_FEATURES}
        ranker = PreferenceRanker(
            "model-1", "rubric-1", DEFAULT_FEATURES, weights,
            "a" * 64, "b" * 64, ("preference-exp-1",), "v1",
        )
        digest = self.writer.persist_record(
            self.context, "preference-ranker:model-1", "preference_ranker",
            ranker, Provenance("preferences", "human_preference_ranker", revision="v1"),
        )
        self.vault.commit(
            TrainingStage.PREFERENCE_JUDGEMENT, digest,
            expected_parent_digest=self.parent,
        )
        saved = self.live.get("preference-ranker:model-1")
        self.assertEqual(saved.payload["model_id"], "model-1")
        self.assertEqual(set(saved.payload["weights"]), set(DEFAULT_FEATURES))

    def test_rejects_stale_parent_before_writing_candidate(self):
        self.live.add(CognitiveRecord(
            "concurrent", "semantic_fact", {"value": 2},
            Provenance("other", "test", revision="1"),
        ))
        with self.assertRaisesRegex(GaifiaError, "stale parent"):
            self.writer.persist_record(
                self.context, "ranker:model-2", "preference_ranker", {"weights": {}},
                Provenance("preferences", "human_preference_ranker", revision="v1"),
            )

    def test_rejects_non_finite_or_non_json_candidate_payloads(self):
        with self.assertRaisesRegex(GaifiaError, "non-finite"):
            self.writer.persist_record(
                self.context, "ranker:bad", "preference_ranker", {"weight": float("nan")},
                Provenance("preferences", "human_preference_ranker", revision="v1"),
            )
        with self.assertRaisesRegex(GaifiaError, "unsupported"):
            self.writer.persist_record(
                self.context, "ranker:bad-type", "preference_ranker", {"value": object()},
                Provenance("preferences", "human_preference_ranker", revision="v1"),
            )


if __name__ == "__main__":
    unittest.main()


class CompleteCampaignEntryPointTests(unittest.TestCase):
    def test_campaign_entry_point_rejects_missing_real_stage_callbacks(self):
        with tempfile.TemporaryDirectory() as directory:
            live = PersistentCognitiveStore(Path(directory) / "live.json")
            parent = stable_digest(live.snapshot())
            manifest = StagedTrainingManifest(
                "complete-run", "a" * 64, "learner-v1", "evaluator-v1",
                "b" * 64, {"source": "reviewed"}, 7,
                {"max_steps": 1000, "max_candidates": 100, "max_records": 1000,
                 "max_wall_seconds": 30, "max_depth": 32}, parent,
            )
            with self.assertRaisesRegex(GaifiaError, "real D1-D5 stage runners"):
                run_reviewed_d0_d5_campaign(
                    live_store=live, state_dir=Path(directory) / "campaign",
                    manifest=manifest, d0_workload_provider=lambda _context: None,
                    d1_runner=None, d2_runner=lambda _context: None,
                    d3_runner=lambda _context: None, d4_runner=lambda _context: None,
                    d5_runner=lambda _context: None,
                )
            self.assertFalse((Path(directory) / "campaign").exists())


class D4ContinualProviderTests(unittest.TestCase):
    def test_d4_provider_requires_a_real_previous_ranker_before_workload_creation(self):
        with self.assertRaisesRegex(GaifiaError, "previous ranker"):
            build_d4_continual_workload_provider(
                previous_ranker=None, new_data=None, replay_data=None,
                resource_usage={}, resource_limits={},
                rollback_verifier=lambda *_args: True,
                provenance_verifier=lambda *_args: True,
            )


class D0ProviderBindingTests(unittest.TestCase):
    def test_d0_review_is_bound_to_exact_immutable_provider_pin(self):
        revision = "a" * 40
        pin = DatasetSourcePin(
            "org/foundations", "social_sciences",
            "https://huggingface.co/datasets/org/foundations",
            "Dataset author", revision, "CC-BY-4.0",
            "https://creativecommons.org/licenses/by/4.0/",
            "Reviewed source", "b" * 64,
        )
        card = ProviderDatasetCard("org/foundations", revision, "CC-BY-4.0")
        review = ProviderReview(
            "org/foundations", revision, "CC-BY-4.0",
            "device-owner", "review-001", True, True, True, True, True,
        )
        validate_provider_review_pin(pin, card, review)

        wrong_revision = ProviderDatasetCard("org/foundations", "c" * 40, "CC-BY-4.0")
        with self.assertRaisesRegex(GaifiaError, "immutable dataset pin"):
            validate_provider_review_pin(pin, wrong_revision, review)

    def test_d0_review_must_approve_every_governance_dimension(self):
        revision = "d" * 40
        pin = DatasetSourcePin(
            "org/foundations", "social_sciences",
            "https://huggingface.co/datasets/org/foundations",
            "Dataset author", revision, "CC-BY-4.0",
            "https://creativecommons.org/licenses/by/4.0/",
            "Reviewed source", "e" * 64,
        )
        card = ProviderDatasetCard("org/foundations", revision, "CC-BY-4.0")
        review = ProviderReview(
            "org/foundations", revision, "CC-BY-4.0",
            "device-owner", "review-002", True, True, False, True, True,
        )
        with self.assertRaisesRegex(GaifiaError, "all required"):
            validate_provider_review_pin(pin, card, review)

    def test_full_stage_registry_requires_six_real_callbacks_and_d0_commit(self):
        binding = D0CampaignBinding(
            lambda context: None,
            lambda candidate, parent: candidate,
        )
        runners, commit = assemble_provider_stage_registry(
            binding,
            d1_runner=lambda context: None,
            d2_runner=lambda context: None,
            d3_runner=lambda context: None,
            d4_runner=lambda context: None,
            d5_runner=lambda context: None,
        )
        self.assertEqual(set(runners), set(STAGE_ORDER))
        self.assertIs(runners[STAGE_ORDER[0]], binding.runner)
        self.assertEqual(commit("a" * 64, "b" * 64), "a" * 64)
        with self.assertRaisesRegex(GaifiaError, "missing callbacks"):
            assemble_provider_stage_registry(
                binding,
                d1_runner=lambda context: None,
                d2_runner=None,
                d3_runner=lambda context: None,
                d4_runner=lambda context: None,
                d5_runner=lambda context: None,
            )
    def test_d0_builder_rejects_missing_independent_reviewed_challenges(self):
        with tempfile.TemporaryDirectory() as directory:
            live = PersistentCognitiveStore(Path(directory) / "live.json")
            parent = stable_digest(live.snapshot())
            manifest = StagedTrainingManifest(
                "d0-provider-run", "a" * 64, "learner-v1", "evaluator-v1",
                "b" * 64, {}, 11,
                {"max_steps": 100, "max_candidates": 10, "max_records": 100,
                 "max_wall_seconds": 5, "max_depth": 16},
                parent,
            )
            stage_manifest = manifest.stage_manifest(TrainingStage.FOUNDATIONAL_ACQUISITION, parent)
            context = StageContext(
                TrainingStage.FOUNDATIONAL_ACQUISITION, stage_manifest, {}, parent,
                ResourceBudget(max_steps=100, max_candidates=10, max_records=100,
                               max_wall_seconds=5, max_depth=16),
            )
            incomplete = D0FoundationalWorkload(
                None, (), {}, {}, None, None, None, None, None, None, None, None,
                "0" * 64, "1" * 64, "2" * 64,
            )
            binding = build_d0_foundational_stage_binding(
                live_store=live, candidate_root=Path(directory) / "candidates",
                run_id="d0-provider-run",
                workload_provider=lambda _context: incomplete,
            )
            with self.assertRaisesRegex(GaifiaError, "typed held-out acquisition"):
                binding.runner(context)
            self.assertEqual(live.records(), ())
