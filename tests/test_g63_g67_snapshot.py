"""G63 preference-ranker persistence into the G67 D2 candidate vault."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from gaifia.core import GaifiaError, ResourceBudget, stable_digest
from gaifia.g55_training_contract import TrainingStage
from gaifia.g67_candidate_vault import StagedCandidateVault
from gaifia.g67_d1_d2_adapters import build_g63_preference_snapshot_callback
from gaifia.g67_staged_training import StageContext, StagedTrainingManifest
from gaifia.g63_preference_learning import train_preference_ranker
from gaifia.persistent_store import PersistentCognitiveStore
from tests.test_g62_g63_preference_learning import fixture, prior_gates


class G63G67SnapshotTests(unittest.TestCase):
    def make_context(self, dataset, parent, run_id):
        manifest = StagedTrainingManifest(
            run_id, "b" * 64, "g63-v1", "g63-eval-v1",
            dataset.split_manifest.digest, {"rubric": dataset.rubric.digest}, 13,
            {"max_steps": 100000, "max_candidates": 10000,
             "max_records": 10000, "max_wall_seconds": 30, "max_depth": 64},
            parent,
        )
        stage_manifest = manifest.stage_manifest(TrainingStage.PREFERENCE_JUDGEMENT, parent)
        return StageContext(
            TrainingStage.PREFERENCE_JUDGEMENT, stage_manifest, prior_gates(), parent,
            ResourceBudget(max_steps=100000, max_candidates=10000,
                           max_records=10000, max_wall_seconds=30, max_depth=64),
        ), manifest

    def test_trained_ranker_is_bound_to_reviewed_data_and_durably_quarantined(self):
        dataset = fixture()
        ranker = train_preference_ranker(dataset, prior_gates(), epochs=50)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            live = PersistentCognitiveStore(root / "live.json")
            parent = stable_digest(live.snapshot())
            context, manifest = self.make_context(dataset, parent, "g63-snapshot")
            vault = StagedCandidateVault(root / "vault", manifest.run_id, live)
            callback = build_g63_preference_snapshot_callback(
                live_store=live, candidate_vault=vault,
            )
            digest = callback(context, ranker, dataset)
            snapshot_path = vault.root / "D2.snapshot.json"
            self.assertTrue(snapshot_path.is_file())
            self.assertEqual(digest, stable_digest(snapshot_path.read_text(encoding="utf-8")))
            candidate = PersistentCognitiveStore(snapshot_path)
            record_id = "preference-ranker:" + ranker.training_digest[:20]
            record = candidate.get(record_id)
            self.assertIsNotNone(record)
            self.assertEqual(record.kind, "preference_ranker")
            self.assertEqual(record.payload["preference_dataset_digest"], dataset.digest)
            self.assertEqual(record.payload["training_split_manifest_digest"], dataset.split_manifest.digest)
            self.assertEqual(record.provenance.source_kind, "human_preference_dataset")
            self.assertEqual(live.records(), ())
            self.assertEqual(stable_digest(live.snapshot()), parent)

    def test_rejects_ranker_with_validation_ids_before_vault_write(self):
        dataset = fixture()
        ranker = train_preference_ranker(dataset, prior_gates(), epochs=50)
        invalid = replace(
            ranker,
            training_experience_ids=(dataset.split_manifest.validation_ids[0],),
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            live = PersistentCognitiveStore(root / "live.json")
            parent = stable_digest(live.snapshot())
            context, manifest = self.make_context(dataset, parent, "g63-invalid")
            vault = StagedCandidateVault(root / "vault", manifest.run_id, live)
            callback = build_g63_preference_snapshot_callback(
                live_store=live, candidate_vault=vault,
            )
            with self.assertRaisesRegex(GaifiaError, "non-training or unpinned"):
                callback(context, invalid, dataset)
            self.assertFalse((vault.root / "D2.snapshot.json").exists())
            self.assertEqual(live.records(), ())


if __name__ == "__main__":
    unittest.main()
