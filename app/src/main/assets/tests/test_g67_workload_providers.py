"""Concrete G67 workload-provider snapshot tests."""
import tempfile
import unittest
from pathlib import Path
from types import MappingProxyType

from gaifia.core import CognitiveRecord, GaifiaError, Provenance, ResourceBudget, stable_digest
from gaifia.g55_training_contract import TrainingStage
from gaifia.g67_candidate_vault import StagedCandidateVault
from gaifia.g67_staged_training import StageContext, StagedTrainingManifest
from gaifia.g67_workload_providers import CandidateSnapshotWriter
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
