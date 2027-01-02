"""Durable G67 candidate vault tests."""
import tempfile
import unittest
from pathlib import Path

from gaifia.core import CognitiveRecord, GaifiaError, Provenance, stable_digest
from gaifia.g55_training_contract import TrainingStage
from gaifia.g67_candidate_vault import StagedCandidateVault, run_staged_campaign
from gaifia.g67_staged_training import STAGE_ORDER, StageRunResult, StagedTrainingManifest, StagedTrainingOrchestrator
from gaifia.g55_training_contract import GateEvidence, GateStatus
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
        # A retry after a crash between promotion and journal persistence is idempotent.
        retried = self.vault.commit(
            TrainingStage.FOUNDATIONAL_ACQUISITION, digest,
            expected_parent_digest=self.parent,
        )
        self.assertEqual(retried, digest)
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

    def test_identical_candidate_persistence_is_idempotent_but_changed_state_is_not(self):
        snapshot = self.candidate_snapshot()
        first = self.vault.persist(
            TrainingStage.FOUNDATIONAL_ACQUISITION, snapshot,
            expected_parent_digest=self.parent,
        )
        second = self.vault.persist(
            TrainingStage.FOUNDATIONAL_ACQUISITION, snapshot,
            expected_parent_digest=self.parent,
        )
        self.assertEqual(first, second)
        changed = PersistentCognitiveStore(self.root / "changed.json")
        changed.restore_snapshot(snapshot, allow_replace=True)
        changed.add(CognitiveRecord(
            "different", "semantic_fact", {"value": 4},
            Provenance("dataset", "reviewed", revision="r2"),
        ))
        with self.assertRaisesRegex(GaifiaError, "different state"):
            self.vault.persist(
                TrainingStage.FOUNDATIONAL_ACQUISITION, changed.snapshot(),
                expected_parent_digest=self.parent,
            )

    def test_rejects_different_candidate_state_without_overwrite(self):
        snapshot = self.candidate_snapshot()
        self.vault.persist(
            TrainingStage.FOUNDATIONAL_ACQUISITION, snapshot,
            expected_parent_digest=self.parent,
        )
        changed = PersistentCognitiveStore(self.root / "changed-stage.json")
        changed.restore_snapshot(snapshot, allow_replace=True)
        changed.add(CognitiveRecord(
            "different", "semantic_fact", {"value": 9},
            Provenance("dataset", "reviewed", revision="r2"),
        ))
        with self.assertRaisesRegex(GaifiaError, "different state"):
            self.vault.persist(
                TrainingStage.FOUNDATIONAL_ACQUISITION, changed.snapshot(),
                expected_parent_digest=self.parent,
            )

    def test_g67_orchestrator_uses_vault_for_gate_qualified_promotion(self):
        from gaifia.core import stable_digest
        manifest = StagedTrainingManifest(
            "run-1", "a" * 64, "learner-v1", "evaluator-v1",
            "b" * 64, {"curriculum": "reviewed"}, 7,
            {"max_steps": 1000, "max_candidates": 100, "max_records": 1000,
             "max_wall_seconds": 30}, self.parent,
        )
        calls = []
        def d0(context):
            candidate = PersistentCognitiveStore(self.root / "d0-candidate.json")
            candidate.restore_snapshot(self.live.snapshot(), allow_replace=True)
            candidate.add(CognitiveRecord(
                "d0-learned", "procedure", {"rule": "reviewed"},
                Provenance("dataset", "reviewed", revision="r1"),
            ))
            digest = self.vault.persist_context(context, candidate.snapshot())
            evidence = GateEvidence(
                "D0_FOUNDATION", GateStatus.PASSED,
                {"held_out_acquisition": 1.0, "compositional_transfer": 1.0,
                 "calibration": 1.0},
                3, "b" * 64, True, stable_digest("sealed-d0-report"),
            )
            calls.append("D0")
            return StageRunResult(digest, evidence)
        runners = {stage: (d0 if stage is TrainingStage.FOUNDATIONAL_ACQUISITION
                           else lambda context: (_ for _ in ()).throw(AssertionError("later stage ran")))
                   for stage in STAGE_ORDER}
        report = run_staged_campaign(
            StagedTrainingOrchestrator(self.root / "journal"),
            manifest, runners, self.vault,
            d0_commit=lambda digest, parent: self.vault.commit(
                TrainingStage.FOUNDATIONAL_ACQUISITION, digest,
                expected_parent_digest=parent,
            ),
            max_stages=1,
        )
        self.assertEqual(calls, ["D0"])
        self.assertEqual(report.completed_stages, (TrainingStage.FOUNDATIONAL_ACQUISITION,))
        self.assertEqual(report.next_stage, TrainingStage.GUIDED_COMPETENCE)
        self.assertEqual(self.live.get("d0-learned").kind, "procedure")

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
