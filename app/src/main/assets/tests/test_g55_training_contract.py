"""G55 training manifest and stage-gate contract tests."""
import unittest

from gaifia.g55_training_contract import (
    GateEvidence, GateStatus, TrainingRunManifest, TrainingStage,
    evaluate_gate, gate_by_id,
)
from gaifia.core import GaifiaError


D = "a" * 64


def manifest(**changes):
    values = dict(
        run_id="run-1", stage=TrainingStage.FOUNDATIONAL_ACQUISITION,
        curriculum_digest=D, learner_version="learner-1",
        evaluator_version="eval-1", split_manifest_digest="b" * 64,
        configuration={"shard_size": 32}, seed=7,
        budgets={"cpu_seconds": 120, "peak_rss_bytes": 512 * 1024 * 1024},
    )
    values.update(changes)
    return TrainingRunManifest(**values)


class G55TrainingContractTests(unittest.TestCase):
    def test_manifest_digest_is_deterministic(self):
        self.assertEqual(manifest().digest, manifest().digest)

    def test_resume_rejects_changed_curriculum_or_config(self):
        original = manifest()
        original.assert_resume_compatible(manifest())
        with self.assertRaisesRegex(GaifiaError, "changed"):
            original.assert_resume_compatible(
                manifest(configuration={"shard_size": 64}))

    def test_manifest_defensively_freezes_nested_configuration(self):
        config = {"nested": {"items": [1, 2]}}
        item = manifest(configuration=config)
        before = item.digest
        config["nested"]["items"].append(3)
        self.assertEqual(item.digest, before)
        with self.assertRaises(TypeError):
            item.configuration["new"] = "value"
        with self.assertRaises(TypeError):
            item.configuration["nested"]["new"] = "value"

    def test_gate_evidence_freezes_metrics_and_rejects_non_finite_values(self):
        gate = gate_by_id("D0_FOUNDATION")
        metrics = {name: 0.8 for name in gate.required_metrics}
        evidence = GateEvidence(gate.gate_id, GateStatus.PASSED, metrics, 10,
                                "c" * 64, True, "d" * 64)
        metrics["held_out_acquisition"] = 0.0
        self.assertEqual(evidence.metrics["held_out_acquisition"], 0.8)
        with self.assertRaises(TypeError):
            evidence.metrics["new"] = 1.0
        with self.assertRaises(GaifiaError):
            GateEvidence(gate.gate_id, GateStatus.PASSED,
                         {"bad": float("nan")}, 10, "c" * 64, True, "d" * 64)

    def test_manifest_rejects_bad_digest_and_negative_budget(self):
        with self.assertRaises(GaifiaError):
            manifest(curriculum_digest="not-a-digest")
        with self.assertRaises(GaifiaError):
            manifest(budgets={"cpu_seconds": -1})

    def test_gate_passes_only_with_complete_evidence(self):
        gate = gate_by_id("D0_FOUNDATION")
        evidence = GateEvidence(
            gate_id=gate.gate_id, status=GateStatus.PASSED,
            metrics={name: 0.8 for name in gate.required_metrics},
            examples_evaluated=100, held_out_split_digest="c" * 64,
            hard_constraints_passed=True, report_digest="d" * 64)
        self.assertTrue(evaluate_gate(gate, evidence))

    def test_gate_blocks_missing_metric_failed_status_and_hard_failure(self):
        gate = gate_by_id("D0_FOUNDATION")
        base = dict(gate_id=gate.gate_id, status=GateStatus.PASSED,
                    metrics={"held_out_acquisition": 0.9},
                    examples_evaluated=100, held_out_split_digest="c" * 64,
                    hard_constraints_passed=True, report_digest="d" * 64)
        self.assertFalse(evaluate_gate(gate, GateEvidence(**base)))
        base["status"] = GateStatus.FAILED
        self.assertFalse(evaluate_gate(gate, GateEvidence(**base)))
        base["status"] = GateStatus.PASSED
        base["metrics"] = {name: 0.9 for name in gate.required_metrics}
        base["hard_constraints_passed"] = False
        self.assertFalse(evaluate_gate(gate, GateEvidence(**base)))

    def test_wrong_gate_evidence_is_rejected(self):
        gate = gate_by_id("D0_FOUNDATION")
        evidence = GateEvidence("D1_GUIDED", GateStatus.PASSED,
            {name: 1.0 for name in gate.required_metrics}, 10,
            "c" * 64, True, "d" * 64)
        with self.assertRaisesRegex(GaifiaError, "different gate"):
            evaluate_gate(gate, evidence)


if __name__ == "__main__":
    unittest.main()
