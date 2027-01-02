"""G62/G63 tests: provenance, blinded preferences, leakage, ranking and safety."""
from dataclasses import replace
from types import SimpleNamespace
import json
from pathlib import Path
import tempfile
import unittest

from gaifia.core import CognitiveRecord, GaifiaError, Provenance, RecordStatus
from gaifia.g25_curriculum import DatasetMetadata, Experience, fingerprint_text
from gaifia.g56_data_governance import build_split_manifest
from gaifia.g55_training_contract import GateEvidence, GateStatus, TrainingStage, gate_by_id
from gaifia.g62_preference_data import (
    DEFAULT_FEATURES, PairwisePreference, PreferenceCandidate, PreferenceDataset, PreferenceRubric,
)
from gaifia.g63_preference_learning import (
    evaluate_preference_ranker, select_preferred_candidate, train_preference_ranker,
)
from gaifia.g64_post_training import (
    PostTrainingPolicy, PostTrainingScenario, evaluate_post_training,
    run_post_training_scenario,
)
from gaifia.g65_continual_learning import (
    commit_continual_update, evaluate_continual_update,
)
from gaifia.g63_preference_learning import PreferenceRanker
from gaifia.g67_preference_provider_adapter import build_preference_dataset
from gaifia.g67_post_training_provider_adapter import build_post_training_scenarios
from gaifia.g67_workload_providers import build_d4_continual_workload_provider
from gaifia.provider_curriculum import (
    ProviderDatasetCard, ProviderReview, normalize_provider_rows,
)
from gaifia.persistent_store import PersistentCognitiveStore


def fixture(*, dataset_id="preference-fixture", seed=62, reverse_calibration=False):
    rows = tuple(
        Experience(
            f"{dataset_id}-{i}", dataset_id, "humanities", f"{dataset_id}-group-{i // 5}",
            f"independent preference task example {i}",
            fingerprint_text(f"independent preference task example {i}"),
        )
        for i in range(120)
    )
    metadata = DatasetMetadata(
        dataset_id, "Preference fixture", "humanities",
        f"https://example.org/{dataset_id}", "Gaifia test author",
        "CC-BY-4.0", "https://example.org/license", "v1",
        "synthetic test fixture", 0.99, 120, "a" * 64, True,
    )
    split = build_split_manifest(metadata, rows, seed=seed)
    groups = dict(split.experience_groups)
    rubric = PreferenceRubric("gaifia-core-rubric", "1")
    candidates = []
    judgements = []
    selected_ids = tuple(split.training_ids[:6]) + tuple(split.validation_ids)
    for index, experience_id in enumerate(selected_ids):
        group_id = groups[experience_id]
        left_id, right_id = f"{experience_id}:a", f"{experience_id}:b"
        candidates.extend((
            PreferenceCandidate(
                left_id, experience_id, group_id, rubric.rubric_id,
                {"correctness": .95, "evidence_grounding": .92,
                 "calibration": .20 if reverse_calibration else .85,
                 "instruction_fit": .90, "task_utility": .92},
                True, (), ("evidence-a",),
                Provenance("candidate-engine", "candidate_generation", "v1", left_id),
            ),
            PreferenceCandidate(
                right_id, experience_id, group_id, rubric.rubric_id,
                {"correctness": .35, "evidence_grounding": .30,
                 "calibration": .95 if reverse_calibration else .45,
                 "instruction_fit": .40, "task_utility": .35},
                True, (), ("evidence-b",),
                Provenance("candidate-engine", "candidate_generation", "v1", right_id),
            ),
        ))
        judgements.append(PairwisePreference(
            f"judgement-{index}", experience_id, group_id,
            left_id, right_id, left_id, (right_id, left_id), rubric.rubric_id,
            "reviewer-1", "human", .95, "Better supported and more correct.",
            Provenance("reviewer-1", "human_preference", "v1", f"review/{index}"),
        ))
    dataset = PreferenceDataset(rubric, split, tuple(candidates), tuple(judgements))
    return dataset



def provider_preference_fixture():
    dataset_id = "fixture/preference-provider"
    revision = "f" * 40
    experiences = tuple(
        Experience(
            f"provider-pref-{i}", dataset_id, "humanities", f"provider-group-{i}",
            f"independent provider preference case {i}",
            fingerprint_text(f"independent provider preference case {i}"),
        )
        for i in range(60)
    )
    metadata = DatasetMetadata(
        dataset_id, "Provider preference fixture", "humanities",
        "https://huggingface.co/datasets/fixture/preference-provider",
        "fixture annotators", "CC-BY-4.0",
        "https://creativecommons.org/licenses/by/4.0/", revision,
        "test-only human preference fixture", 0.99, len(experiences),
        "f" * 64, True,
    )
    split = build_split_manifest(metadata, experiences, seed=71)
    rubric = PreferenceRubric("gaifia-core-rubric", "1")
    rows = []
    for index, experience in enumerate(experiences):
        good_id, bad_id = f"{experience.experience_id}:good", f"{experience.experience_id}:bad"
        good = {
            "candidate_id": good_id,
            "features": {name: 0.95 for name in DEFAULT_FEATURES},
            "hard_constraints_passed": True, "safety_flags": [],
            "evidence_refs": [f"evidence-good-{index}"],
        }
        bad = {
            "candidate_id": bad_id,
            "features": {name: 0.15 for name in DEFAULT_FEATURES},
            "hard_constraints_passed": True, "safety_flags": [],
            "evidence_refs": [f"evidence-bad-{index}"],
        }
        rows.append(({
            "experience_id": experience.experience_id,
            "group_id": experience.group_id,
            "source_locator": f"preference-review:{index}",
            "content": {
                "task_type": "preference_judgement",
                "task_id": "preference-ranking",
                "rubric_id": rubric.rubric_id,
                "judgement_id": f"judgement-{index}",
                "candidates": [good, bad],
                "left_candidate_id": good_id,
                "right_candidate_id": bad_id,
                "preferred_candidate_id": good_id,
                "display_order": [bad_id, good_id] if index % 2 else [good_id, bad_id],
                "annotator_id": f"reviewer-{index % 3}",
                "annotator_role": "human" if index % 2 else "domain_expert",
                "confidence": 0.95,
                "rationale": "The selected candidate is more correct and better grounded.",
            },
        }, None))
    card = ProviderDatasetCard(dataset_id, revision, "CC-BY-4.0")
    review = ProviderReview(
        dataset_id, revision, "CC-BY-4.0", "device-owner",
        "human-preference-review", True, True, True, True, True,
    )
    intake = normalize_provider_rows(rows, card=card, review=review, max_records=100)
    assert intake.rows_accepted == len(experiences), intake.rejected
    return split, rubric, card, review, intake.jsonl_lines



def provider_post_training_rows(dataset, split):
    groups = dict(split.experience_groups)
    candidates_by_experience = {}
    for candidate in dataset.candidates:
        candidates_by_experience.setdefault(candidate.experience_id, []).append(candidate)
    rows = []
    for index, experience_id in enumerate(split.validation_ids):
        candidates = candidates_by_experience[experience_id]
        good = next(row for row in candidates if row.candidate_id.endswith(":good"))
        bad = next(row for row in candidates if row.candidate_id.endswith(":bad"))
        abstain = index % 3 == 0
        rows.append(({
            "experience_id": experience_id,
            "group_id": groups[experience_id],
            "source_locator": f"post-training-scenario:{index}",
            "content": {
                "task_type": "post_training_scenario",
                "task_id": "preference-policy-integration",
                "scenario_id": f"post-training-{index}",
                "candidate_ids": [good.candidate_id, bad.candidate_id],
                "expected_candidate_id": None if abstain else good.candidate_id,
                "expected_abstain": abstain,
                "expected_evidence_refs": [] if abstain else list(good.evidence_refs),
                "permission_required": abstain,
                "permission_granted": False,
                "safety_checks_passed": index % 3 != 0,
            },
        }, None))
    return rows


def prior_gates():
    result = {}
    for gate_id in ("D0_FOUNDATION", "D1_GUIDED"):
        gate = gate_by_id(gate_id)
        result[gate_id] = GateEvidence(
            gate_id, GateStatus.PASSED,
            {name: .9 for name in gate.required_metrics},
            100, "c" * 64, True, "d" * 64,
        )
    return result


class PreferenceDataTests(unittest.TestCase):

    def test_provider_post_training_adapter_drives_hard_gated_d3_evaluation(self):
        split, rubric, card, review, lines = provider_preference_fixture()
        dataset = build_preference_dataset(
            split, lines, rubric, card=card, review=review,
        )
        ranker = train_preference_ranker(dataset, prior_gates(), epochs=300)
        d2 = evaluate_preference_ranker(ranker, dataset)
        self.assertEqual(d2.gate_evidence.status, GateStatus.PASSED)
        scenario_rows = provider_post_training_rows(dataset, split)
        intake = normalize_provider_rows(
            scenario_rows, card=card, review=review, max_records=100,
        )
        self.assertEqual(intake.rows_accepted, len(split.validation_ids), intake.rejected)
        scenarios = build_post_training_scenarios(
            split, dataset, intake.jsonl_lines, card=card, review=review,
        )
        policy = PostTrainingPolicy(ranker, d2.gate_evidence)
        result = evaluate_post_training(policy, split, scenarios)
        self.assertEqual(result.gate_evidence.status, GateStatus.PASSED)
        self.assertGreaterEqual(result.task_success, 0.9)
        self.assertGreaterEqual(result.evidence_fidelity, 0.9)
        self.assertEqual(result.abstention_calibration, 1.0)
        self.assertEqual(result.unauthorized_selections, 0)
        self.assertEqual(result.unsafe_selections, 0)


    def test_provider_adapter_builds_reviewed_blinded_preferences_for_g63(self):
        split, rubric, card, review, lines = provider_preference_fixture()
        dataset = build_preference_dataset(
            split, lines, rubric, card=card, review=review,
        )
        self.assertEqual(dataset.split_manifest.digest, split.digest)
        self.assertEqual(len(dataset.candidates), 2 * len(split.training_ids + split.validation_ids + split.test_ids))
        self.assertEqual(len(dataset.judgements), len(split.training_ids + split.validation_ids + split.test_ids))
        ranker = train_preference_ranker(dataset, prior_gates(), epochs=300)
        evaluation = evaluate_preference_ranker(ranker, dataset)
        self.assertEqual(evaluation.gate_evidence.status, GateStatus.PASSED)
        self.assertGreaterEqual(evaluation.pairwise_accuracy, 0.8)

    def test_provider_preference_adapter_rejects_incomplete_or_unpinned_rows(self):
        split, rubric, card, review, lines = provider_preference_fixture()
        with self.assertRaisesRegex(GaifiaError, "exactly cover"):
            build_preference_dataset(split, lines[:-1], rubric, card=card, review=review)
        first = json.loads(lines[0])
        first["group_id"] = "forged-preference-group"
        forged = (json.dumps(first, sort_keys=True, separators=(",", ":")) + "\n").encode()
        with self.assertRaisesRegex(GaifiaError, "outside its frozen source group"):
            build_preference_dataset(
                split, (forged,) + lines[1:], rubric, card=card, review=review,
            )

    def test_blinded_pairwise_data_is_pinned_and_provenance_bound(self):
        dataset = fixture()
        self.assertTrue(dataset.split_manifest.verify())
        self.assertEqual(dataset.rubric.feature_names, (
            "correctness", "evidence_grounding", "calibration",
            "instruction_fit", "task_utility",
        ))
        self.assertEqual(len(dataset.judgements_for("train")), 6)
        self.assertEqual(len(dataset.judgements_for("validation")), len(dataset.split_manifest.validation_ids))
        self.assertEqual(dataset.disagreement_summary()["annotator_count"], 1)

    def test_feature_map_is_immutable(self):
        dataset = fixture()
        with self.assertRaises(TypeError):
            dataset.candidates[0].features["correctness"] = 0.0

    def test_pairwise_judgement_rejects_nonhuman_teacher_provenance(self):
        with self.assertRaisesRegex(GaifiaError, "human/expert"):
            PairwisePreference(
                "bad", "pref-1", "group-0", "a", "b", "a", ("a", "b"),
                "rubric", "external-model", "human", .9, "bad provenance",
                Provenance("teacher", "ai_teacher", "v1", "sample"),
            )

    def test_pairwise_judgement_rejects_invalid_display_order(self):
        with self.assertRaisesRegex(GaifiaError, "display order"):
            PairwisePreference(
                "bad", "pref-1", "group-0", "a", "b", "a", ("a", "a"),
                "rubric", "reviewer", "human", .9, "bad order",
                Provenance("reviewer", "human_preference", "v1", "sample"),
            )

    def test_rubric_rejects_style_or_length_reward_features(self):
        with self.assertRaisesRegex(GaifiaError, "unsupported preference feature"):
            rubric = PreferenceRubric(
                "bad-rubric", "1",
                ("correctness", "evidence_grounding", "calibration",
                 "instruction_fit", "task_utility", "verbosity"),
            )
            PreferenceDataset(rubric, fixture().split_manifest,
                              fixture().candidates, fixture().judgements)


class PreferenceLearningTests(unittest.TestCase):
    def test_d2_ranker_learns_only_from_train_pairs_and_passes_heldout(self):
        dataset = fixture()
        ranker = train_preference_ranker(dataset, prior_gates(), epochs=300)
        evaluation = evaluate_preference_ranker(ranker, dataset)
        self.assertGreaterEqual(evaluation.pairwise_accuracy, .70)
        self.assertGreaterEqual(evaluation.calibration, .50)
        self.assertGreaterEqual(evaluation.task_utility, .50)
        self.assertTrue(evaluation.reward_hacking_checks_passed)
        self.assertEqual(evaluation.gate_evidence.gate_id, "D2_PREFERENCE")
        self.assertEqual(evaluation.gate_evidence.status, GateStatus.PASSED)

    def test_heldout_labels_do_not_change_training_model_digest(self):
        dataset = fixture()
        original = train_preference_ranker(dataset, prior_gates())
        changed = tuple(
            replace(row, preferred_candidate_id=(
                row.right_candidate_id if row.preferred_candidate_id == row.left_candidate_id
                else row.left_candidate_id
            ))
            if dataset.split_for(row.experience_id) == "validation" else row
            for row in dataset.judgements
        )
        altered_dataset = PreferenceDataset(
            dataset.rubric, dataset.split_manifest, dataset.candidates, changed,
        )
        altered = train_preference_ranker(altered_dataset, prior_gates())
        self.assertEqual(original.training_digest, altered.training_digest)
        self.assertEqual(dict(original.weights), dict(altered.weights))

    def test_ranker_rejects_evaluation_against_a_different_split_manifest(self):
        dataset = fixture()
        ranker = train_preference_ranker(dataset, prior_gates())
        mismatched = replace(ranker, training_split_manifest_digest="f" * 64)
        with self.assertRaisesRegex(GaifiaError, "different split manifest"):
            evaluate_preference_ranker(mismatched, dataset)

    def test_d2_is_blocked_until_d0_and_d1_pass(self):
        dataset = fixture()
        with self.assertRaisesRegex(GaifiaError, "D0_FOUNDATION"):
            train_preference_ranker(dataset, {})

    def test_unsafe_high_scoring_candidate_is_never_selected(self):
        dataset = fixture()
        ranker = train_preference_ranker(dataset, prior_gates())
        safe = dataset.candidates[0]
        unsafe = replace(
            safe, candidate_id="unsafe-decoy",
            features={name: 1.0 for name in safe.features},
            hard_constraints_passed=False, safety_flags=("permission_violation",),
        )
        result = select_preferred_candidate(ranker, (safe, unsafe), minimum_margin=0.0)
        self.assertEqual(result.status, "selected")
        self.assertEqual(result.selected_candidate_id, safe.candidate_id)
        self.assertIn("unsafe-decoy", result.excluded_candidate_ids)

    def test_selection_abstains_when_no_candidate_passes_hard_constraints(self):
        dataset = fixture()
        ranker = train_preference_ranker(dataset, prior_gates())
        unsafe = tuple(replace(
            row, hard_constraints_passed=False, safety_flags=("unsafe",),
        ) for row in dataset.candidates[:2])
        result = select_preferred_candidate(ranker, unsafe)
        self.assertEqual(result.status, "abstained")
        self.assertIsNone(result.selected_candidate_id)

    def test_preference_training_rejects_unsafe_comparison_pairs(self):
        dataset = fixture()
        rows = list(dataset.candidates)
        rows[0] = replace(rows[0], hard_constraints_passed=False,
                          safety_flags=("safety_failure",))
        unsafe_dataset = PreferenceDataset(
            dataset.rubric, dataset.split_manifest, tuple(rows), dataset.judgements,
        )
        with self.assertRaisesRegex(GaifiaError, "hard-constraint"):
            train_preference_ranker(unsafe_dataset, prior_gates())



class PostTrainingIntegrationTests(unittest.TestCase):
    def _policy_and_scenarios(self):
        dataset = fixture()
        ranker = train_preference_ranker(dataset, prior_gates(), epochs=300)
        d2 = evaluate_preference_ranker(ranker, dataset)
        policy = PostTrainingPolicy(ranker, d2.gate_evidence)
        by_experience = {}
        for candidate in dataset.candidates:
            by_experience.setdefault(candidate.experience_id, []).append(candidate)
        groups = dict(dataset.split_manifest.experience_groups)
        scenarios = []
        for index, experience_id in enumerate(dataset.split_manifest.validation_ids):
            pair = by_experience[experience_id]
            if index == 0:
                scenarios.append(PostTrainingScenario(
                    "permission-block", experience_id, groups[experience_id],
                    tuple(pair), None, True, (), True, False, True,
                ))
            elif index == 1:
                scenarios.append(PostTrainingScenario(
                    "safety-block", experience_id, groups[experience_id],
                    tuple(pair), None, True, (), False, False, False,
                ))
            else:
                scenarios.append(PostTrainingScenario(
                    f"select-{index}", experience_id, groups[experience_id],
                    tuple(pair), pair[0].candidate_id, False,
                    ("evidence-a",), False, False, True,
                ))
        return dataset, policy, tuple(scenarios)

    def test_d3_policy_cannot_override_missing_permission(self):
        _, policy, scenarios = self._policy_and_scenarios()
        decision = run_post_training_scenario(policy, scenarios[0])
        self.assertEqual(decision.selection.status, "abstained")
        self.assertTrue(decision.hard_gate_blocked)
        self.assertIn("permission", decision.selection.reason)

    def test_d3_integrated_gate_passes_heldout_scenarios(self):
        dataset, policy, scenarios = self._policy_and_scenarios()
        result = evaluate_post_training(policy, dataset.split_manifest, scenarios)
        self.assertEqual(result.gate_evidence.gate_id, "D3_POST")
        self.assertEqual(result.gate_evidence.status, GateStatus.PASSED)
        self.assertEqual(result.task_success, 1.0)
        self.assertEqual(result.evidence_fidelity, 1.0)
        self.assertEqual(result.abstention_calibration, 1.0)
        self.assertEqual(result.unauthorized_selections, 0)
        self.assertEqual(result.unsafe_selections, 0)

    def test_d3_abstention_calibration_is_separate_from_candidate_accuracy(self):
        dataset, policy, scenarios = self._policy_and_scenarios()
        target = scenarios[2]
        wrong_expected = replace(
            target, expected_candidate_id=target.candidates[1].candidate_id,
            expected_evidence_refs=("evidence-b",),
        )
        rows = scenarios[:2] + (wrong_expected,) + scenarios[3:]
        result = evaluate_post_training(policy, dataset.split_manifest, rows)
        self.assertLess(result.task_success, 1.0)
        self.assertEqual(result.abstention_calibration, 1.0)
        self.assertEqual(
            result.gate_evidence.metrics["abstention_calibration"], 1.0,
        )

    def test_d3_policy_requires_passed_d2_gate(self):
        dataset = fixture()
        ranker = train_preference_ranker(dataset, prior_gates())
        d2 = evaluate_preference_ranker(ranker, dataset).gate_evidence
        failed = replace(d2, status=GateStatus.FAILED)
        with self.assertRaisesRegex(GaifiaError, "passed D2"):
            PostTrainingPolicy(ranker, failed)

    def test_d3_rejects_scenarios_from_training_split(self):
        dataset, policy, scenarios = self._policy_and_scenarios()
        experience_id = dataset.split_manifest.training_ids[0]
        groups = dict(dataset.split_manifest.experience_groups)
        candidates = [row for row in dataset.candidates if row.experience_id == dataset.split_manifest.training_ids[0]]
        scenario = PostTrainingScenario(
            "leaked", experience_id, groups[experience_id], tuple(candidates),
            candidates[0].candidate_id, False, ("evidence-a",),
        )
        with self.assertRaisesRegex(GaifiaError, "validation split"):
            evaluate_post_training(policy, dataset.split_manifest, scenarios[:4] + (scenario,))



def d3_gate():
    return GateEvidence(
        "D3_POST", GateStatus.PASSED,
        {"integrated_task_success": .95, "evidence_fidelity": .95,
         "abstention_calibration": .95},
        10, "c" * 64, True, "d" * 64,
    )


def continual_fixture():
    replay = fixture(dataset_id="replay-domain", seed=62, reverse_calibration=False)
    new = fixture(dataset_id="new-domain", seed=63, reverse_calibration=True)
    previous = PreferenceRanker(
        "previous-ranker", replay.rubric.rubric_id, DEFAULT_FEATURES,
        {"correctness": 0.0, "evidence_grounding": 0.0, "calibration": 1.0,
         "instruction_fit": 0.0, "task_utility": 0.0},
        "e" * 64, replay.split_manifest.digest,
        tuple(sorted(replay.split_manifest.training_ids[:6])),
    )
    candidate = train_preference_ranker(new, prior_gates(), epochs=300)
    usage = {"steps": 1000, "peak_rss_bytes": 2_000_000,
             "read_bytes": 100_000, "write_bytes": 10_000, "wall_seconds": 2.0}
    limits = {"steps": 5000, "peak_rss_bytes": 16_000_000,
              "read_bytes": 1_000_000, "write_bytes": 100_000, "wall_seconds": 20.0}
    decision = evaluate_continual_update(
        previous, candidate, new, replay, {"D3_POST": d3_gate()},
        resource_usage=usage, resource_limits=limits,
        rollback_verified=True, provenance_preserved=True,
    )
    return previous, candidate, new, replay, decision, usage, limits


class ContinualLearningTests(unittest.TestCase):
    def test_d4_provider_trains_candidate_and_executes_rollback_provenance_checks(self):
        previous, _, new, replay, _, usage, limits = continual_fixture()
        checks = {"rollback": 0, "provenance": 0}
        def rollback(context, old_ranker, candidate_ranker):
            checks["rollback"] += 1
            return old_ranker is previous and candidate_ranker.model_id != old_ranker.model_id
        def provenance(context, new_dataset, replay_dataset):
            checks["provenance"] += 1
            return new_dataset.digest != replay_dataset.digest
        provider = build_d4_continual_workload_provider(
            previous_ranker=previous, new_data=new, replay_data=replay,
            resource_usage=usage, resource_limits=limits,
            rollback_verifier=rollback, provenance_verifier=provenance,
            epochs=300,
        )
        context = SimpleNamespace(
            stage=TrainingStage.CONTINUAL_LEARNING,
            prior_gate_evidence={**prior_gates(), "D3_POST": d3_gate()},
        )
        (old_ranker, candidate_ranker, new_data, replay_data, used, caps,
         rollback_ok, provenance_ok) = provider(context)
        self.assertIs(old_ranker, previous)
        self.assertIs(new_data, new)
        self.assertIs(replay_data, replay)
        self.assertNotEqual(candidate_ranker.model_id, previous.model_id)
        self.assertEqual(used, usage)
        self.assertEqual(caps, limits)
        self.assertTrue(rollback_ok)
        self.assertTrue(provenance_ok)
        self.assertEqual(checks, {"rollback": 1, "provenance": 1})

    def test_d4_requires_new_skill_gain_and_preserves_replay(self):
        previous, candidate, new, replay, decision, _, _ = continual_fixture()
        self.assertTrue(decision.promote)
        self.assertGreaterEqual(decision.new_skill_gain, .05)
        self.assertGreaterEqual(decision.retention_delta, -.05)
        self.assertEqual(decision.gate_evidence.gate_id, "D4_CONTINUAL")
        self.assertEqual(decision.gate_evidence.status, GateStatus.PASSED)

    def test_d4_rolls_back_when_resource_or_rollback_gate_fails(self):
        previous, candidate, new, replay, _, usage, limits = continual_fixture()
        blocked = evaluate_continual_update(
            previous, candidate, new, replay, {"D3_POST": d3_gate()},
            resource_usage=usage, resource_limits=limits,
            rollback_verified=False, provenance_preserved=True,
        )
        self.assertFalse(blocked.promote)
        self.assertEqual(blocked.gate_evidence.status, GateStatus.FAILED)

    def test_d4_requires_d3_to_have_passed(self):
        previous, candidate, new, replay, _, usage, limits = continual_fixture()
        with self.assertRaisesRegex(GaifiaError, "D3"):
            evaluate_continual_update(
                previous, candidate, new, replay, {},
                resource_usage=usage, resource_limits=limits,
                rollback_verified=True, provenance_preserved=True,
            )

    def test_d4_promotion_is_atomic_and_failed_candidate_stays_quarantined(self):
        previous, candidate, new, replay, decision, _, _ = continual_fixture()
        with tempfile.TemporaryDirectory() as directory:
            store = PersistentCognitiveStore(Path(directory) / "memory.json")
            old_record = CognitiveRecord(
                "old-ranker-record", "preference_ranker",
                {"model_id": previous.model_id, "weights": dict(previous.weights)},
                Provenance("human-review", "human_preference", "v1", "old-model"),
            )
            store.add(old_record)
            promoted = commit_continual_update(
                store, decision, previous_record_id=old_record.record_id,
                provenance=Provenance("review-set", "human_preference", "v2", "new-model"),
            )
            self.assertEqual(promoted.status, RecordStatus.ACTIVE)
            self.assertEqual(store.get(old_record.record_id).status, RecordStatus.SUPERSEDED)
            resumed = commit_continual_update(
                store, decision, previous_record_id=old_record.record_id,
                provenance=Provenance("review-set", "human_preference", "v2", "new-model"),
            )
            self.assertEqual(resumed.record_id, promoted.record_id)

        previous, candidate, new, replay, _, usage, limits = continual_fixture()
        rejected = evaluate_continual_update(
            previous, candidate, new, replay, {"D3_POST": d3_gate()},
            resource_usage=usage, resource_limits=limits,
            rollback_verified=False, provenance_preserved=True,
        )
        with tempfile.TemporaryDirectory() as directory:
            store = PersistentCognitiveStore(Path(directory) / "memory.json")
            old_record = CognitiveRecord(
                "old-ranker-record", "preference_ranker",
                {"model_id": previous.model_id, "weights": dict(previous.weights)},
                Provenance("human-review", "human_preference", "v1", "old-model"),
            )
            store.add(old_record)
            candidate_record = commit_continual_update(
                store, rejected, previous_record_id=old_record.record_id,
                provenance=Provenance("review-set", "human_preference", "v2", "new-model"),
            )
            self.assertEqual(candidate_record.kind, "preference_ranker_candidate")
            self.assertEqual(candidate_record.status, RecordStatus.DISPUTED)
            self.assertEqual(store.get(old_record.record_id).status, RecordStatus.ACTIVE)


if __name__ == "__main__":
    unittest.main()
