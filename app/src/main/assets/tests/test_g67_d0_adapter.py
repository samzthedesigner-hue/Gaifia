"""Tests for the real G85-to-G67 D0 adapter."""
import tempfile
import unittest
from pathlib import Path

from gaifia.core import CognitiveRecord, GaifiaError, Provenance, ResourceBudget, stable_digest
from gaifia.g55_training_contract import GateEvidence, GateStatus, TrainingStage, gate_by_id
from gaifia.g67_d0_adapter import (
    bind_d0_foundational_campaign, bind_d0_foundational_runner,
    commit_d0_candidate_snapshot,
)
from gaifia.g58_foundational_acquisition import FoundationalAcquisitionResult, FoundationalTaskResult
from gaifia.g67_staged_training import StageContext, StagedTrainingManifest
from gaifia.g59_foundational_evaluation import (
    FoundationalCalibrationResult, FoundationalEvaluationResult,
)
from gaifia.g85_foundational_stage import (
    D0FoundationalReport, HeldOutAcquisitionResult, load_d0_report, persist_d0_report,
)
from gaifia.g85_compositional_transfer import CompositionalTransferResult
from gaifia.persistent_store import PersistentCognitiveStore


def context(parent_digest="c" * 64):
    manifest = StagedTrainingManifest(
        "d0-adapter-test", "a" * 64, "learner-v1", "evaluator-v1",
        "b" * 64, {}, 1,
        {"max_steps": 100, "max_candidates": 10, "max_records": 100,
         "max_wall_seconds": 5, "max_depth": 10},
        parent_digest,
    )
    stage_manifest = manifest.stage_manifest(TrainingStage.FOUNDATIONAL_ACQUISITION, parent_digest)
    return StageContext(
        TrainingStage.FOUNDATIONAL_ACQUISITION, stage_manifest, {}, parent_digest,
        ResourceBudget(max_steps=100, max_candidates=10, max_records=100,
                       max_wall_seconds=5, max_depth=10),
    )


def report(split_digest="b" * 64, promotion_ready=False, parent_digest="c" * 64):
    evidence = GateEvidence(
        "D0_FOUNDATION", GateStatus.BLOCKED,
        {"acquisition_task_success": 0.0, "sealed_test_accuracy": 0.0},
        0, split_digest, False, stable_digest({"blocked": True}),
    )
    return D0FoundationalReport(
        "dataset", "revision", split_digest, parent_digest, (), (), (), None, None, evidence,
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

    def test_d0_campaign_binding_pairs_runner_with_report_bound_commit(self):
        with tempfile.TemporaryDirectory() as directory:
            live = PersistentCognitiveStore(Path(directory) / "live.json")
            parent = stable_digest(live.snapshot())
            binding = bind_d0_foundational_campaign(lambda: report(parent_digest=parent), live)
            result = binding.runner(context(parent))
            self.assertEqual(result.gate_evidence.status, GateStatus.BLOCKED)
            with self.assertRaisesRegex(GaifiaError, "not qualified"):
                binding.commit(result.candidate_state_digest, parent)
            with self.assertRaisesRegex(GaifiaError, "does not match"):
                binding.commit("f" * 64, parent)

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
                original.split_manifest_digest, original.parent_state_digest,
                original.acquisition, original.evaluations, original.calibration_evaluations,
                original.held_out_acquisition, original.compositional_transfer,
                original.gate_evidence, digest, False, original.blockers, str(path),
            )
            runner = bind_d0_foundational_runner(lambda: durable)
            result = runner(context())
            self.assertEqual(result.candidate_state_digest, digest)
            path.write_text("{}")
            with self.assertRaisesRegex(GaifiaError, "digest mismatch"):
                runner(context())

    def _add_d0_provenance(self, candidate):
        provenance = Provenance("dataset", "reviewed_dataset_annotation", revision="revision")
        candidate.add(CognitiveRecord(
            "foundation-source:procedure", "foundation_source_manifest",
            {"dataset_id": "dataset", "dataset_version": "revision",
             "split_manifest_digest": "b" * 64},
            provenance,
        ))
        candidate.add(CognitiveRecord(
            "procedure", "procedure", {"procedure_id": "procedure"},
            provenance, dependencies=("foundation-source:procedure",),
        ))

    def _qualified_d0_report(self, candidate_path, candidate_digest, parent_digest):
        gate = gate_by_id("D0_FOUNDATION")
        evidence = GateEvidence(
            "D0_FOUNDATION", GateStatus.PASSED,
            {
                "acquisition_task_success": 1.0,
                "sealed_test_accuracy": 1.0,
                "calibration": 1.0,
                "held_out_acquisition": 1.0,
                "compositional_transfer": 1.0,
            },
            gate.minimum_examples, "b" * 64, True, stable_digest({"passed": True}),
        )
        original = report()
        acquisition = FoundationalAcquisitionResult(
            original.dataset_id, original.dataset_version, original.split_manifest_digest,
            (FoundationalTaskResult(
                "task", "social_sciences", "chain", "learned",
                "procedure", 1, ("acquisition",), "learned",
            ),),
        )
        evaluation = FoundationalEvaluationResult(
            "procedure", original.dataset_id, original.split_manifest_digest,
            2, 2, 1, 0, 1, 0, 1.0, 1.0, 1.0, 1.0, 0.0, 0.5,
            True, (), "not_estimable_deterministic_binary_adapter",
            stable_digest("sealed-evaluation"),
        )
        calibration = FoundationalCalibrationResult(
            "procedure", original.dataset_id, original.split_manifest_digest,
            2, 2, 0.0, 0.0, 1.0, True, (), stable_digest("calibration"),
        )
        held_out = HeldOutAcquisitionResult(
            "dataset-heldout", "revision-2", "d" * 64,
            1, 1, 1.0, 1.0, 1.0, True, (), stable_digest("heldout"),
        )
        transfer = CompositionalTransferResult(
            "dataset-transfer", "revision-3", "e" * 64,
            1, 2, 2, 2, 1.0, True, (), stable_digest("transfer"),
        )
        return D0FoundationalReport(
            original.dataset_id, original.dataset_version, original.split_manifest_digest,
            parent_digest, acquisition, (evaluation,), (calibration,), held_out, transfer,
            evidence, candidate_digest, True, (), str(candidate_path),
        )

    def test_promotes_qualified_d0_candidate_with_parent_digest_cas(self):
        with tempfile.TemporaryDirectory() as directory:
            live = PersistentCognitiveStore(Path(directory) / "live.json")
            live.add(CognitiveRecord("parent", "concept", {"value": "base"}, Provenance("base", "test")))
            before = live.snapshot()
            expected_parent = stable_digest(before)
            candidate_path = Path(directory) / "candidate.json"
            candidate = PersistentCognitiveStore(candidate_path)
            candidate.restore_snapshot(live.snapshot(), allow_replace=True)
            self._add_d0_provenance(candidate)
            candidate.add(CognitiveRecord("learned", "concept", {"value": "new"},
                                          Provenance("dataset", "reviewed_dataset_annotation"),
                                          dependencies=("parent",)))
            digest = stable_digest(candidate.snapshot())
            report_value = self._qualified_d0_report(candidate_path, digest, expected_parent)
            promoted = commit_d0_candidate_snapshot(
                live, report_value, expected_parent_state_digest=expected_parent,
            )
            self.assertEqual(promoted, digest)
            retried = commit_d0_candidate_snapshot(
                live, report_value, expected_parent_state_digest=expected_parent,
            )
            self.assertEqual(retried, digest)
            self.assertIsNotNone(live.get("learned"))

    def test_d0_campaign_report_survives_binding_recreation(self):
        with tempfile.TemporaryDirectory() as directory:
            live = PersistentCognitiveStore(Path(directory) / "live.json")
            live.add(CognitiveRecord(
                "parent", "semantic_fact", {"value": "base"},
                Provenance("base", "test"),
            ))
            parent = stable_digest(live.snapshot())
            candidate_path = Path(directory) / "candidate.json"
            candidate = PersistentCognitiveStore(candidate_path)
            candidate.restore_snapshot(live.snapshot(), allow_replace=True)
            self._add_d0_provenance(candidate)
            candidate.add(CognitiveRecord(
                "learned", "concept", {"value": "new"},
                Provenance("dataset", "reviewed_dataset_annotation", revision="revision"),
                dependencies=("parent",),
            ))
            digest = stable_digest(candidate.snapshot())
            report_value = self._qualified_d0_report(candidate_path, digest, parent)
            report_path = Path(directory) / "d0-report.json"

            first_binding = bind_d0_foundational_campaign(
                lambda: report_value, live, report_path=report_path,
            )
            result = first_binding.runner(context(parent))
            self.assertTrue(report_path.is_file())
            self.assertEqual(load_d0_report(report_path), report_value)
            self.assertEqual(persist_d0_report(report_value, report_path),
                             stable_digest(__import__("gaifia.g85_foundational_stage",
                                                      fromlist=["_d0_jsonable"])._d0_jsonable(report_value)))
            self.assertEqual(first_binding.commit(result.candidate_state_digest, parent), digest)

            restarted_binding = bind_d0_foundational_campaign(
                lambda: (_ for _ in ()).throw(AssertionError("G85 must not rerun after restart")),
                live, report_path=report_path,
            )
            self.assertEqual(restarted_binding.commit(digest, parent), digest)

            tampered = Path(directory) / "tampered-report.json"
            tampered.write_text(report_path.read_text().replace('"promotion_ready":true',
                                                                '"promotion_ready":false'))
            with self.assertRaisesRegex(GaifiaError, "integrity check"):
                load_d0_report(tampered)

    def test_rejects_candidate_report_bound_to_a_different_parent(self):
        with tempfile.TemporaryDirectory() as directory:
            live = PersistentCognitiveStore(Path(directory) / "live.json")
            before = live.snapshot()
            expected_parent = stable_digest(before)
            candidate_path = Path(directory) / "candidate.json"
            candidate = PersistentCognitiveStore(candidate_path)
            candidate.restore_snapshot(live.snapshot(), allow_replace=True)
            self._add_d0_provenance(candidate)
            digest = stable_digest(candidate.snapshot())
            report_value = self._qualified_d0_report(
                candidate_path, digest, "f" * 64,
            )
            with self.assertRaisesRegex(GaifiaError, "parent state"):
                commit_d0_candidate_snapshot(
                    live, report_value,
                    expected_parent_state_digest=expected_parent,
                )
            self.assertEqual(live.snapshot(), before)

    def test_d0_candidate_promotion_rejects_concurrent_parent_change(self):
        with tempfile.TemporaryDirectory() as directory:
            live = PersistentCognitiveStore(Path(directory) / "live.json")
            live.add(CognitiveRecord("parent", "concept", {"value": "base"}, Provenance("base", "test")))
            stale_parent = stable_digest(live.snapshot())
            candidate_path = Path(directory) / "candidate.json"
            candidate = PersistentCognitiveStore(candidate_path)
            candidate.restore_snapshot(live.snapshot(), allow_replace=True)
            self._add_d0_provenance(candidate)
            candidate.add(CognitiveRecord("learned", "concept", {"value": "new"},
                                          Provenance("dataset", "reviewed_dataset_annotation"),
                                          dependencies=("parent",)))
            digest = stable_digest(candidate.snapshot())
            report_value = self._qualified_d0_report(candidate_path, digest, stale_parent)
            live.add(CognitiveRecord("concurrent", "concept", {"value": "newer"},
                                     Provenance("other", "test")))
            before = live.snapshot()
            with self.assertRaisesRegex(GaifiaError, "parent state changed"):
                commit_d0_candidate_snapshot(
                    live, report_value, expected_parent_state_digest=stale_parent,
                )
            self.assertEqual(live.snapshot(), before)
            self.assertIsNone(live.get("learned"))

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
