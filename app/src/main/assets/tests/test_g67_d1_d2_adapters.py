import unittest
from types import SimpleNamespace

from gaifia.core import GaifiaError, stable_digest
from gaifia.g55_training_contract import GateEvidence, GateStatus, TrainingStage, gate_by_id
from gaifia.g67_d1_d2_adapters import (
    build_d1_guided_runner, build_d2_preference_runner, build_d3_post_training_runner,
    build_d4_continual_runner, build_d5_qualification_runner, assemble_d0_d5_runner_registry,
)


def evidence():
    return GateEvidence(
        "D5_QUALIFICATION", GateStatus.BLOCKED,
        {"cross_domain_transfer": 0.0, "reasoning": 0.0, "robustness": 0.0},
        0, "a" * 64, False, stable_digest({"blocked": True}),
    )


def prior_evidence(gate_id, status=GateStatus.PASSED):
    gate = gate_by_id(gate_id)
    return GateEvidence(
        gate_id, status, {name: 0.95 for name in gate.required_metrics},
        20, "a" * 64, status is GateStatus.PASSED, stable_digest({"gate": gate_id}),
    )


class G67StageAdapterTests(unittest.TestCase):
    def test_d5_adapter_preserves_real_blocked_evidence(self):
        calls = []
        runner = build_d5_qualification_runner(
            qualification_evaluator=lambda ctx: calls.append("evaluate") or evidence(),
            candidate_snapshot=lambda ctx, ev: "b" * 64,
        )
        result = runner(SimpleNamespace(
            stage=TrainingStage.QUALIFICATION,
            prior_gate_evidence={"D4_CONTINUAL": prior_evidence("D4_CONTINUAL")},
        ))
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
            runner(SimpleNamespace(
                stage=TrainingStage.QUALIFICATION,
                prior_gate_evidence={"D4_CONTINUAL": prior_evidence("D4_CONTINUAL")},
            ))


    def test_d1_does_not_run_guided_training_when_d0_is_blocked(self):
        calls = []
        runner = build_d1_guided_runner(
            guided_training=lambda ctx: calls.append("train") or "b" * 64,
            dialogue_workload=lambda ctx: calls.append("evaluate"),
        )
        context = SimpleNamespace(
            stage=TrainingStage.GUIDED_COMPETENCE,
            prior_gate_evidence={"D0_FOUNDATION": prior_evidence(
                "D0_FOUNDATION", GateStatus.BLOCKED,
            )},
        )
        with self.assertRaisesRegex(GaifiaError, "D0 foundational evidence has passed"):
            runner(context)
        self.assertEqual(calls, [])

    def test_d1_passes_exact_candidate_digest_to_held_out_dialogue_runtime(self):
        calls = []
        runner = build_d1_guided_runner(
            guided_training=lambda ctx: "b" * 64,
            dialogue_workload=lambda ctx, digest: calls.append(digest)
                or (_ for _ in ()).throw(RuntimeError("dialogue workload invoked")),
        )
        context = SimpleNamespace(
            stage=TrainingStage.GUIDED_COMPETENCE,
            prior_gate_evidence={"D0_FOUNDATION": prior_evidence("D0_FOUNDATION")},
        )
        with self.assertRaisesRegex(RuntimeError, "dialogue workload invoked"):
            runner(context)
        self.assertEqual(calls, ["b" * 64])

    def test_d2_does_not_load_preference_data_when_d0_is_blocked(self):
        calls = []
        runner = build_d2_preference_runner(
            preference_workload=lambda ctx: calls.append("workload"),
            candidate_snapshot=lambda ctx, ranker, dataset: "b" * 64,
        )
        context = SimpleNamespace(
            stage=TrainingStage.PREFERENCE_JUDGEMENT,
            prior_gate_evidence={
                "D0_FOUNDATION": prior_evidence("D0_FOUNDATION", GateStatus.BLOCKED),
                "D1_GUIDED": prior_evidence("D1_GUIDED", GateStatus.PASSED),
            },
        )
        with self.assertRaisesRegex(GaifiaError, "D0_FOUNDATION evidence has passed"):
            runner(context)
        self.assertEqual(calls, [])

    def test_d4_does_not_load_continual_workload_when_d3_is_blocked(self):
        calls = []
        runner = build_d4_continual_runner(
            continual_workload=lambda ctx: calls.append("workload"),
            candidate_snapshot=lambda ctx, decision: "b" * 64,
        )
        context = SimpleNamespace(
            stage=TrainingStage.CONTINUAL_LEARNING,
            prior_gate_evidence={"D3_POST": prior_evidence("D3_POST", GateStatus.BLOCKED)},
        )
        with self.assertRaisesRegex(GaifiaError, "D3_POST evidence has passed"):
            runner(context)
        self.assertEqual(calls, [])

    def test_d3_does_not_prepare_workload_when_d2_is_blocked(self):
        calls = []
        runner = build_d3_post_training_runner(
            post_training_workload=lambda ctx: calls.append("workload"),
            candidate_snapshot=lambda ctx, policy: "b" * 64,
        )
        context = SimpleNamespace(
            stage=TrainingStage.POST_TRAINING,
            prior_gate_evidence={"D2_PREFERENCE": prior_evidence(
                "D2_PREFERENCE", GateStatus.BLOCKED,
            )},
        )
        with self.assertRaisesRegex(GaifiaError, "D2 preference evidence has passed"):
            runner(context)
        self.assertEqual(calls, [])

    def test_d5_does_not_run_qualification_when_d4_is_blocked(self):
        calls = []
        runner = build_d5_qualification_runner(
            qualification_evaluator=lambda ctx: calls.append("evaluate") or evidence(),
            candidate_snapshot=lambda ctx, ev: "b" * 64,
        )
        context = SimpleNamespace(
            stage=TrainingStage.QUALIFICATION,
            prior_gate_evidence={"D4_CONTINUAL": prior_evidence(
                "D4_CONTINUAL", GateStatus.BLOCKED,
            )},
        )
        with self.assertRaisesRegex(GaifiaError, "D4 continual-learning evidence has passed"):
            runner(context)
        self.assertEqual(calls, [])

    def test_registry_requires_all_six_real_callbacks(self):
        from gaifia.g67_staged_training import STAGE_ORDER
        callback = lambda context: None
        registry = assemble_d0_d5_runner_registry(
            d0_runner=callback, d1_runner=callback, d2_runner=callback,
            d3_runner=callback, d4_runner=callback, d5_runner=callback,
        )
        self.assertEqual(set(registry), set(STAGE_ORDER))
        with self.assertRaisesRegex(GaifiaError, "missing callbacks"):
            assemble_d0_d5_runner_registry(
                d0_runner=callback, d1_runner=None, d2_runner=callback,
                d3_runner=callback, d4_runner=callback, d5_runner=callback,
            )


if __name__ == "__main__":
    unittest.main()
