"""Durable G67 candidate vault tests."""
import tempfile
import unittest
from pathlib import Path

from gaifia.core import CognitiveRecord, GaifiaError, Provenance, stable_digest
from gaifia.g55_training_contract import TrainingStage
from gaifia.g67_candidate_vault import StagedCandidateVault
from gaifia.persistent_store import PersistentCognitiveStore


class StagedCandidateVaultTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.live = PersistentCognitiveStore(self.root / "live.json")
        self.live.add(CognitiveRecord(
            "base", "semantic_fact", {"value": 1},
            Provenance("test", "unit", revision="1"),
        ))
        self.parent = stable_digest(self.live.snapshot())
        self.vault = StagedCandidateVault(self.root / "quarantine", "run-1", self.live)

    def candidate_snapshot(self):
        candidate = PersistentCognitiveStore(self.root / "candidate.json")
        candidate.restore_snapshot(self.live.snapshot(), allow_replace=True)
        candidate.add(CognitiveRecord(
            "learned", "semantic_fact", {"value": 2},
            Provenance("dataset", "reviewed", revision="r1"),
        ))
        return candidate.snapshot()

    def test_persists_and_commits_digest_bound_candidate(self):
        snapshot = self.candidate_snapshot()
        digest = self.vault.persist(
            TrainingStage.FOUNDATIONAL_ACQUISITION, snapshot,
            expected_parent_digest=self.parent,
        )
        self.assertEqual(digest, stable_digest(snapshot))
        committed = self.vault.commit(
            TrainingStage.FOUNDATIONAL_ACQUISITION, digest,
            expected_parent_digest=self.parent,
        )
        self.assertEqual(committed, digest)
        self.assertIsNotNone(self.live.get("learned"))

    def test_rejects_candidate_when_parent_changes_after_quarantine(self):
        digest = self.vault.persist(
            TrainingStage.FOUNDATIONAL_ACQUISITION, self.candidate_snapshot(),
            expected_parent_digest=self.parent,
        )
        self.live.add(CognitiveRecord(
            "concurrent", "semantic_fact", {"value": 3},
            Provenance("other", "unit", revision="1"),
        ))
        before = self.live.snapshot()
        with self.assertRaisesRegex(GaifiaError, "stale cognitive-memory revision"):
            self.vault.commit(
                TrainingStage.FOUNDATIONAL_ACQUISITION, digest,
                expected_parent_digest=self.parent,
            )
        self.assertEqual(self.live.snapshot(), before)
        self.assertIsNone(self.live.get("learned"))

    def test_rejects_duplicate_stage_candidate_without_overwrite(self):
        snapshot = self.candidate_snapshot()
        self.vault.persist(
            TrainingStage.FOUNDATIONAL_ACQUISITION, snapshot,
            expected_parent_digest=self.parent,
        )
        with self.assertRaisesRegex(GaifiaError, "already exists"):
            self.vault.persist(
                TrainingStage.FOUNDATIONAL_ACQUISITION, snapshot,
                expected_parent_digest=self.parent,
            )

    def test_rejects_candidate_from_wrong_stage(self):
        digest = self.vault.persist(
            TrainingStage.FOUNDATIONAL_ACQUISITION, self.candidate_snapshot(),
            expected_parent_digest=self.parent,
        )
        with self.assertRaisesRegex(GaifiaError, "metadata"):
            self.vault.commit(
                TrainingStage.GUIDED_COMPETENCE, digest,
                expected_parent_digest=self.parent,
            )


if __name__ == "__main__":
    unittest.main()
