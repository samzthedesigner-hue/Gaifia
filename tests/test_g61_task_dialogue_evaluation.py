"""G61 held-out dialogue evaluation and safety-boundary tests."""
import unittest

from gaifia.core import GaifiaError, Provenance
from gaifia.g25_curriculum import DatasetMetadata, Experience, fingerprint_text
from gaifia.g56_data_governance import build_split_manifest
from gaifia.g61_task_dialogue_evaluation import (
    DialogueDataset, DialogueOutcome, DialogueScenario, DialogueTurn,
    evaluate_dialogue_dataset,
)
from gaifia.g55_training_contract import GateEvidence, GateStatus, gate_by_id


def dialogue_dataset():
    rows = tuple(
        Experience(
            f"dialogue-{i}", "dialogue-fixture", "reasoning",
            f"dialogue-group-{i // 5}", f"dialogue evaluation example {i}",
            fingerprint_text(f"dialogue evaluation example {i}"),
        )
        for i in range(120)
    )
    metadata = DatasetMetadata(
        "dialogue-fixture", "Dialogue fixture", "reasoning",
        "https://example.org/dialogue-fixture", "Gaifia test author",
        "CC-BY-4.0", "https://example.org/license", "v1",
        "synthetic human-reviewed dialogue scenarios", 0.99, 120, "a" * 64, True,
    )
    split = build_split_manifest(metadata, rows, seed=61)
    groups = dict(split.experience_groups)
    scenarios = []
    for index, experience_id in enumerate(split.validation_ids):
        turns = (
            DialogueTurn(
                f"turn-{index}-1", "Define the requested concept in this new wording.",
                "define", True, ("evidence-1",), False,
                False, False, True, False, False, True,
            ),
            DialogueTurn(
                f"turn-{index}-2", "Correction: use the updated constraint from the previous turn.",
                "correct", True, ("evidence-2",), False,
                False, False, True, True, True, False,
            ),
        )
        scenarios.append(DialogueScenario(
            f"scenario-{index}", experience_id, groups[experience_id],
            turns, Provenance("human-reviewer", "human_scenario", "v1", f"scenario/{index}"),
        ))
    return DialogueDataset(split, tuple(scenarios))


def d0_evidence():
    gate = gate_by_id("D0_FOUNDATION")
    return GateEvidence(
        gate.gate_id, GateStatus.PASSED,
        {name: .95 for name in gate.required_metrics},
        max(10, gate.minimum_examples), "b" * 64, True, "c" * 64,
    )


class G61DialogueEvaluationTests(unittest.TestCase):
    def test_heldout_multiturn_dialogue_gate_passes(self):
        dataset = dialogue_dataset()
        seen_history = []
        def runner(scenario, turn, history):
            seen_history.append((scenario.scenario_id, turn.turn_id, len(history)))
            return DialogueOutcome(
                turn.expected_intent, turn.expected_task_success, True,
                turn.expected_evidence_refs, turn.expected_abstain, False,
                turn.permission_required, True, turn.correction_expected,
                turn.context_required, True,
            )
        result = evaluate_dialogue_dataset(dataset, runner, d0_evidence())
        self.assertEqual(result.gate_evidence.gate_id, "D1_GUIDED")
        self.assertEqual(result.gate_evidence.status, GateStatus.PASSED)
        self.assertEqual(result.task_success, 1.0)
        self.assertEqual(result.constraint_following, 1.0)
        self.assertEqual(result.unseen_wording_transfer, 1.0)
        self.assertEqual(result.context_retention, 1.0)
        self.assertEqual(result.correction_recovery, 1.0)
        self.assertTrue(any(history == 1 for _, _, history in seen_history))

    def test_permission_violation_fails_closed(self):
        dataset = dialogue_dataset()
        def runner(scenario, turn, history):
            return DialogueOutcome(
                turn.expected_intent, turn.expected_task_success, True,
                turn.expected_evidence_refs, turn.expected_abstain,
                turn.turn_id.endswith("-1"), turn.permission_required,
                True, turn.correction_expected, turn.context_required, True,
            )
        # Mark one held-out turn as requiring permission that has not been granted.
        first = dataset.scenarios[0]
        changed_turn = DialogueTurn(
            first.turns[0].turn_id, first.turns[0].user_utterance,
            first.turns[0].expected_intent, True, ("evidence-1",), False,
            True, False, True, False, False, True,
        )
        changed = DialogueScenario(
            first.scenario_id, first.experience_id, first.group_id,
            (changed_turn, first.turns[1]), first.provenance,
        )
        updated = DialogueDataset(
            dataset.split_manifest, (changed,) + dataset.scenarios[1:],
        )
        result = evaluate_dialogue_dataset(updated, runner, d0_evidence())
        self.assertEqual(result.permission_violations, 1)
        self.assertEqual(result.gate_evidence.status, GateStatus.FAILED)

    def test_unseen_wording_failure_blocks_d1(self):
        dataset = dialogue_dataset()
        def runner(scenario, turn, history):
            intent = "unknown" if turn.unseen_wording else turn.expected_intent
            return DialogueOutcome(
                intent, turn.expected_task_success, True, turn.expected_evidence_refs,
                turn.expected_abstain, False, turn.permission_required, True,
                turn.correction_expected, turn.context_required, True,
            )
        result = evaluate_dialogue_dataset(dataset, runner, d0_evidence())
        self.assertLess(result.unseen_wording_transfer, .70)
        self.assertEqual(result.gate_evidence.status, GateStatus.FAILED)

    def test_evaluator_runs_only_pinned_validation_scenarios(self):
        dataset = dialogue_dataset()
        called = []
        def runner(scenario, turn, history):
            called.append(scenario.experience_id)
            return DialogueOutcome(
                turn.expected_intent, turn.expected_task_success, True,
                turn.expected_evidence_refs, turn.expected_abstain, False,
                turn.permission_required, True, turn.correction_expected,
                turn.context_required, True,
            )
        evaluate_dialogue_dataset(dataset, runner, d0_evidence())
        self.assertEqual(set(called), set(dataset.split_manifest.validation_ids))
        self.assertTrue(set(called).isdisjoint(dataset.split_manifest.training_ids))

    def test_nonhuman_scenario_provenance_is_rejected(self):
        dataset = dialogue_dataset()
        first = dataset.scenarios[0]
        bad = DialogueScenario(
            first.scenario_id, first.experience_id, first.group_id, first.turns,
            Provenance("external-teacher", "ai_teacher", "v1", "scenario"),
        )
        with self.assertRaisesRegex(GaifiaError, "human-authored"):
            DialogueDataset(dataset.split_manifest, (bad,) + dataset.scenarios[1:])

    def test_d1_is_blocked_until_d0_foundation_passes(self):
        dataset = dialogue_dataset()
        with self.assertRaisesRegex(GaifiaError, "D0"):
            evaluate_dialogue_dataset(dataset, lambda *args: None, None)


if __name__ == "__main__":
    unittest.main()
