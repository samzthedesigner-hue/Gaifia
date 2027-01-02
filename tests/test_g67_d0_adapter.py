"""Tests for the real G85-to-G67 D0 adapter."""
import tempfile
import unittest
from pathlib import Path

from gaifia.core import GaifiaError, ResourceBudget, stable_digest
from gaifia.g55_training_contract import GateEvidence, GateStatus, TrainingStage
from gaifia.g67_d0_adapter import bind_d0_foundational_runner
from gaifia.g67_staged_training import StageContext, StagedTrainingManifest
from gaifia.g85_foundational_stage import D0FoundationalReport
from gaifia.persistent_store import PersistentCognitiveStore


def context():
    manifest = StagedTrainingManifest(
        "d0-adapter-test", "a" * 64, "learner-v1", "evaluator-v1",
        "b" * 64, {}, 1,
        {"max_steps": 100, "max_candidates": 10, "max_records": 100,
         "max_wall_seconds": 5, "max_depth": 10},
        "c" * 64,
    )
    stage_manifest = manifest.stage_manifest(TrainingStage.FOUNDATIONAL_ACQUISITION, "c" * 64)
    return StageContext(
        TrainingStage.FOUNDATIONAL_ACQUISITION, stage_manifest, {}, "c" * 64,
        ResourceBudget(max_steps=100, max_candidates=10, max_records=100,
                       max_wall_seconds=5, max_depth=10),
    )


def report(split_digest="b" * 64, promotion_ready=False):
    evidence = GateEvidence(
        "D0_FOUNDATION", GateStatus.BLOCKED,
        {"acquisition_task_success": 0.0, "sealed_test_accuracy": 0.0},
        0, split_digest, False, stable_digest({"blocked": True}),
    )
    return D0FoundationalReport(
        "dataset", "revision", split_digest, None, (), evidence,
        stable_digest({"candidate": "isolated"}), promotion_ready,
        ("independent calibration missing",),
    )


class G67D0AdapterTests(unittest.TestCase):
    def test_real_blocked_g85_report_is_passed_through_without_promotion(self):
        calls = []
        runner = bind_d0_foundational_runner(lambda: calls.append("run") or report())
        result = runner(context())
        self.assertEqual(calls, ["run"])
        self.assertEqual(result.gate_evidence.status, GateStatus.BLOCKED)
        self.assertTrue(result.complete)
        self.assertEqual(result.candidate_state_digest, report().candidate_state_digest)

    def test_rejects_split_mismatch(self):
        runner = bind_d0_foundational_runner(lambda: report("d" * 64))
        with self.assertRaisesRegex(GaifiaError, "split differs"):
            runner(context())

    def test_never_offers_isolated_candidate_for_promotion(self):
        runner = bind_d0_foundational_runner(lambda: report(promotion_ready=True))
        with self.assertRaisesRegex(GaifiaError, "durable snapshot"):
            runner(context())

    def test_validates_durable_candidate_snapshot_before_returning_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "candidate.json"
            candidate_store = PersistentCognitiveStore(path)
            snapshot = candidate_store.snapshot()
            candidate_store.restore_snapshot(snapshot, allow_replace=True)
            digest = stable_digest(path.read_text(encoding="utf-8"))
            original = report()
            durable = D0FoundationalReport(
                original.dataset_id, original.dataset_version,
                original.split_manifest_digest, original.acquisition,
                original.evaluations, original.gate_evidence, digest,
                False, original.blockers, str(path),
            )
            runner = bind_d0_foundational_runner(lambda: durable)
            result = runner(context())
            self.assertEqual(result.candidate_state_digest, digest)
            path.write_text("{}")
            with self.assertRaisesRegex(GaifiaError, "digest mismatch"):
                runner(context())

    def test_rejects_non_d0_context(self):
        runner = bind_d0_foundational_runner(lambda: report())
        ctx = context()
        wrong = StageContext(
            TrainingStage.GUIDED_COMPETENCE, ctx.manifest, {}, ctx.parent_state_digest,
            ctx.budget,
        )
        with self.assertRaisesRegex(GaifiaError, "only the D0"):
            runner(wrong)


if __name__ == "__main__":
    unittest.main()
