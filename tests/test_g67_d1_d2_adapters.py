import unittest
from types import SimpleNamespace

from gaifia.core import GaifiaError, stable_digest
from gaifia.g55_training_contract import GateEvidence, GateStatus, TrainingStage
from gaifia.g67_d1_d2_adapters import build_d5_qualification_runner


def evidence():
    return GateEvidence(
        "D5_QUALIFICATION", GateStatus.BLOCKED,
        {"cross_domain_transfer": 0.0, "reasoning": 0.0, "robustness": 0.0},
        0, "a" * 64, False, stable_digest({"blocked": True}),
    )


class G67StageAdapterTests(unittest.TestCase):
    def test_d5_adapter_preserves_real_blocked_evidence(self):
        calls = []
        runner = build_d5_qualification_runner(
            qualification_evaluator=lambda ctx: calls.append("evaluate") or evidence(),
            candidate_snapshot=lambda ctx, ev: "b" * 64,
        )
        result = runner(SimpleNamespace(stage=TrainingStage.QUALIFICATION))
        self.assertEqual(calls, ["evaluate"])
        self.assertEqual(result.gate_evidence.status, GateStatus.BLOCKED)
        self.assertEqual(result.candidate_state_digest, "b" * 64)

    def test_d5_rejects_wrong_stage(self):
        runner = build_d5_qualification_runner(
            qualification_evaluator=lambda ctx: evidence(),
            candidate_snapshot=lambda ctx, ev: "b" * 64,
        )
        with self.assertRaisesRegex(GaifiaError, "non-D5"):
            runner(SimpleNamespace(stage=TrainingStage.POST_TRAINING))

    def test_d5_rejects_untyped_evidence(self):
        runner = build_d5_qualification_runner(
            qualification_evaluator=lambda ctx: {"status": "passed"},
            candidate_snapshot=lambda ctx, ev: "b" * 64,
        )
        with self.assertRaisesRegex(GaifiaError, "typed D5"):
            runner(SimpleNamespace(stage=TrainingStage.QUALIFICATION))


if __name__ == "__main__":
    unittest.main()
