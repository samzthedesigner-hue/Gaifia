import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from gaifia.g25_curriculum import DatasetMetadata, Experience, fingerprint_text
from gaifia.g56_data_governance import build_split_manifest
from gaifia.g85_provider_adapter import (
    build_foundational_provider_parts, build_held_out_acquisition_challenge,
    build_compositional_transfer_challenge,
)
from gaifia.g85_foundational_stage import run_d0_foundational_stage
from gaifia.g67_workload_providers import build_reviewed_d0_workload, d0_workload_manifest_pins
from gaifia.g67_developmental_provider_adapter import (
    build_guided_competence_tasks, build_dialogue_dataset,
)
from gaifia.g67_preference_provider_adapter import build_preference_dataset
from gaifia.g62_preference_data import PreferenceRubric
from gaifia.g67_d0_adapter import commit_d0_candidate_snapshot
from gaifia.core import stable_digest
from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.provider_curriculum import (
    ProviderDatasetCard, ProviderReview, normalize_provider_rows,
)


def _atom(predicate, left, right):
    return {"predicate": predicate, "arguments": [left, right], "context": "kinship"}


def _dataset_fixture(
    dataset_id="fixture/kinship",
    domain="social_sciences",
    seed=17,
    prefix="kinship",
    version="1" * 40,
    procedure_id="kinship:grandparent",
):
    rows = tuple(
        Experience(
            f"{prefix}-{i}", dataset_id, domain, f"{prefix}-group-{i // 2}",
            f"unique {prefix} source statement {i}",
            fingerprint_text(f"unique {prefix} source statement {i}"),
        )
        for i in range(60)
    )
    metadata = DatasetMetadata(
        dataset_id=dataset_id, title="Reviewed relational fixture",
        domain=domain, source_url=f"https://huggingface.co/datasets/{dataset_id}",
        creator="fixture authors", license_id="CC-BY-4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        version=version, provenance_note="test-only structured fixture",
        quality_score=0.95, record_count=len(rows),
        content_fingerprint=(version[0] * 64), safety_reviewed=True,
    )
    split = build_split_manifest(metadata, rows, seed=seed)
    payload_rows = []
    for i, experience in enumerate(rows):
        entity_prefix = f"{prefix}{i}"
        payload_rows.append(({
            "experience_id": experience.experience_id,
            "group_id": experience.group_id,
            "source_locator": f"{prefix}:{i}",
            "content": {
                "task_type": "foundational_relational_example",
                "task_id": f"{prefix}-grandparent-rule",
                "procedure_id": procedure_id,
                "domain": domain,
                "target_predicate": "grandparent",
                "family": "chain",
                "facts": [
                    _atom("parent", entity_prefix + "a", entity_prefix + "b"),
                    _atom("parent", entity_prefix + "b", entity_prefix + "c"),
                ],
                "positive": [_atom("grandparent", entity_prefix + "a", entity_prefix + "c")],
                "negative": [_atom("grandparent", entity_prefix + "a", entity_prefix + "b")],
            },
        }, None))
    card = ProviderDatasetCard(dataset_id, version, "CC-BY-4.0")
    review = ProviderReview(
        dataset_id, version, "CC-BY-4.0", "test-owner",
        "review:" + prefix, True, True, True, True, True,
    )
    intake = normalize_provider_rows(
        payload_rows, card=card, review=review, max_records=100,
    )
    assert intake.rows_accepted == len(rows), intake.rejected
    return split, intake.jsonl_lines, card, review


def _fixture(dataset_id="fixture/kinship", revision="1" * 40,
             task_id="grandparent-rule", procedure_id="kinship:grandparent",
             seed=17, prefix="family"):
    split, lines, _, _ = _dataset_fixture()
    return split, lines


def _transfer_fixture(source_parts):
    dataset_id = "fixture/transfer"
    version = "2" * 40
    rows = tuple(
        Experience(
            f"transfer-{i}", dataset_id, "natural_sciences", f"target-family-{i}",
            f"unique transfer family statement {i}",
            fingerprint_text(f"unique transfer family statement {i}"),
        )
        for i in range(60)
    )
    metadata = DatasetMetadata(
        dataset_id=dataset_id, title="Reviewed transfer fixture",
        domain="natural_sciences", source_url=f"https://huggingface.co/datasets/{dataset_id}",
        creator="fixture authors", license_id="CC-BY-4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        version=version, provenance_note="test-only transfer fixture",
        quality_score=0.95, record_count=len(rows),
        content_fingerprint="b" * 64, safety_reviewed=True,
    )
    split = build_split_manifest(metadata, rows, seed=29)
    groups = dict(split.experience_groups)
    rule = {
        "rule_id": "ecology:upstream",
        "head": {"predicate": "upstream", "arguments": [
            {"name": "X", "type_name": "entity"},
            {"name": "Z", "type_name": "entity"},
        ]},
        "body": [
            {"predicate": "flows_to", "arguments": [
                {"name": "X", "type_name": "entity"},
                {"name": "Y", "type_name": "entity"},
            ]},
            {"predicate": "flows_to", "arguments": [
                {"name": "Y", "type_name": "entity"},
                {"name": "Z", "type_name": "entity"},
            ]},
        ],
    }
    provider_rows = []
    source_domain = source_parts.tasks[0].domain
    for index, case_id in enumerate(split.test_ids):
        prefix = f"target{index}"
        facts = [{
            "predicate": "flows_to", "arguments": [
                {"name": prefix + "a", "type_name": "entity"},
                {"name": prefix + "b", "type_name": "entity"},
            ],
        }]
        expected = False
        if index % 2 == 0:
            facts.append({
                "predicate": "flows_to", "arguments": [
                    {"name": prefix + "b", "type_name": "entity"},
                    {"name": prefix + "c", "type_name": "entity"},
                ],
            })
            expected = True
        provider_rows.append(({
            "experience_id": case_id, "group_id": groups[case_id],
            "source_locator": f"transfer:{index}",
            "content": {
                "task_type": "compositional_transfer_case",
                "task_id": "kinship-to-ecology",
                "source_procedure_id": source_parts.tasks[0].procedure_id,
                "source_domain_id": source_domain,
                "target_domain_id": "natural_sciences",
                "target_context": "natural_sciences",
                "target_rule": rule, "expected": expected, "facts": facts,
            },
        }, None))
    card = ProviderDatasetCard(dataset_id, version, "CC-BY-4.0")
    review = ProviderReview(
        dataset_id, version, "CC-BY-4.0", "test-owner",
        "review:transfer", True, True, True, True, True,
    )
    intake = normalize_provider_rows(provider_rows, card=card, review=review)
    assert intake.rows_accepted == len(provider_rows), intake.rejected
    return split, intake.jsonl_lines, card, review, rule


class G85ProviderAdapterTests(unittest.TestCase):
    def test_builds_group_disjoint_train_validation_calibration_and_sealed_test(self):
        split, lines = _fixture()
        parts = build_foundational_provider_parts(split, lines)
        self.assertEqual(len(parts.tasks), 1)
        task = parts.tasks[0]
        self.assertTrue(task.training)
        self.assertTrue(task.validation)
        self.assertTrue(parts.test_evidence[task.procedure_id])
        calibration = parts.calibration_evidence[task.procedure_id]
        self.assertGreaterEqual(len({row.group_id for row in calibration}), 2)
        train_groups = {row.group_id for row in task.training}
        validation_groups = {row.group_id for row in task.validation}
        calibration_groups = {row.group_id for row in calibration}
        test_groups = {row.group_id for row in parts.test_evidence[task.procedure_id]}
        self.assertFalse(train_groups & validation_groups)
        self.assertFalse(train_groups & calibration_groups)
        self.assertFalse(validation_groups & calibration_groups)
        self.assertFalse(test_groups & (train_groups | validation_groups | calibration_groups))
        self.assertEqual(train_groups, {
            group for group, label in split.group_assignments if label == "train"
        })

    def test_provider_parts_drive_real_g58_acquisition_and_g59_calibration(self):
        split, lines = _fixture()
        parts = build_foundational_provider_parts(split, lines)
        with tempfile.TemporaryDirectory() as directory:
            report = run_d0_foundational_stage(
                PersistentCognitiveStore(Path(directory) / "memory.json"),
                split, parts.tasks, parts.test_evidence,
                calibration_evidence=parts.calibration_evidence,
            )
        self.assertEqual(report.acquisition.learned, ("kinship-grandparent-rule",))
        self.assertEqual(len(report.evaluations), 1)
        self.assertTrue(report.evaluations[0].passed)
        self.assertEqual(len(report.calibration_evaluations), 1)
        self.assertTrue(report.calibration_evaluations[0].passed)
        self.assertFalse(report.promotion_ready)
        self.assertTrue(any("held-out acquisition" in reason for reason in report.blockers))
        self.assertTrue(any("compositional transfer" in reason for reason in report.blockers))

    def test_builds_held_out_acquisition_challenge(self):
        split, lines = _fixture()
        challenge = build_held_out_acquisition_challenge(split, lines)
        self.assertEqual(challenge.split_manifest.digest, split.digest)
        self.assertEqual(len(challenge.tasks), 1)
        self.assertTrue(challenge.test_evidence[challenge.tasks[0].procedure_id])

    def test_builds_transfer_challenge_from_sealed_provider_rows(self):
        source_split, source_lines = _fixture()
        source_parts = build_foundational_provider_parts(source_split, source_lines)
        split, lines, _, _, rule = _transfer_fixture(source_parts)
        challenge = build_compositional_transfer_challenge(
            split, lines, source_parts.tasks,
        )
        request = challenge.requests[source_parts.tasks[0].procedure_id]
        self.assertEqual(request["source_domain_id"], "social_sciences")
        self.assertEqual(request["target_domain_id"], "natural_sciences")
        self.assertEqual(len(request["examples"]), len(split.test_ids))
        self.assertEqual(request["target_rule"], rule)

    def test_builds_human_guided_d1_workloads_and_binds_corrections(self):
        split, _, card, review = _dataset_fixture()
        source_lines = _dataset_fixture()[1]
        source_parts = build_foundational_provider_parts(split, source_lines)
        task = source_parts.tasks[0]
        group_to_ids = {}
        for experience_id in split.training_ids:
            group_to_ids.setdefault(dict(split.experience_groups)[experience_id], []).append(experience_id)
        group, pair = next((group, ids[:2]) for group, ids in group_to_ids.items()
                           if len(ids) >= 2)
        demo_id, correction_id = pair
        demo = {
            "task_type": "guided_demonstration", "demonstration_id": "demo-001",
            "task_id": task.task_id, "intent_label": "derive-grandparent",
            "facts": [_atom("parent", "A", "B"), _atom("parent", "B", "C")],
            "positive": [_atom("grandparent", "A", "C")],
            "negative": [_atom("grandparent", "A", "B")],
            "steps": ["identify first parent", "follow second parent"],
            "explanation": "A two-edge parent chain defines grandparent.",
        }
        correction = {
            "task_type": "guided_correction", "task_id": task.task_id,
            "correction_id": "correction-001",
            "demonstration_id": "demo-001",
            "corrected_positive": [_atom("grandparent", "A", "C")],
            "corrected_negative": [_atom("grandparent", "A", "B")],
            "rationale": "The target relation requires two parent edges.",
            "reviewer_id": "human-reviewer",
        }
        rows = [
            ({"experience_id": demo_id, "group_id": group,
              "source_locator": "guided-fixture:demo", "content": demo}, None),
            ({"experience_id": correction_id, "group_id": group,
              "source_locator": "guided-fixture:correction", "content": correction}, None),
        ]
        intake = normalize_provider_rows(rows, card=card, review=review)
        self.assertEqual(intake.rows_accepted, 2, intake.rejected)
        guided = build_guided_competence_tasks(
            split, source_parts.tasks, intake.jsonl_lines, card=card, review=review,
        )
        self.assertEqual(len(guided), 1)
        self.assertEqual(len(guided[0].demonstrations), 1)
        self.assertEqual(len(guided[0].corrections), 1)
        self.assertEqual(guided[0].corrections[0].reviewer_id, "human-reviewer")

    def test_builds_g61_dialogue_dataset_with_exact_split_coverage(self):
        split, base_lines, card, review = _dataset_fixture()
        rows = []
        for line in base_lines:
            outer = json.loads(line.decode("utf-8"))
            rows.append(({
                "experience_id": outer["experience_id"],
                "group_id": outer["group_id"],
                "source_locator": outer["source_locator"],
                "content": {
                    "task_type": "dialogue_scenario",
                    "task_id": "scenario-suite",
                    "scenario_id": "scenario-" + outer["experience_id"],
                    "author_role": "domain_expert",
                    "turns": [
                        {"turn_id": "turn-1", "user_utterance": "Find the relation.",
                         "expected_intent": "relational_inquiry", "expected_task_success": True},
                        {"turn_id": "turn-2", "user_utterance": "Explain the evidence.",
                         "expected_intent": "evidence_explanation", "expected_task_success": True,
                         "expected_evidence_refs": [outer["source_locator"]]},
                    ],
                },
            }, None))
        intake = normalize_provider_rows(rows, card=card, review=review, max_records=100)
        self.assertEqual(intake.rows_accepted, len(split.experience_groups), intake.rejected)
        dataset = build_dialogue_dataset(split, intake.jsonl_lines, card=card, review=review)
        self.assertEqual(len(dataset.scenarios), len(split.experience_groups))
        self.assertEqual(len(dataset.scenarios_for("validation")), len(split.validation_ids))
        self.assertTrue(all(row.provenance.source_kind == "expert_scenario"
                            for row in dataset.scenarios))

    def test_builds_human_blinded_preference_dataset_for_d2(self):
        split, base_lines, card, review = _dataset_fixture()
        rubric = PreferenceRubric("gaifia-core", "1")
        rows = []
        feature_names = rubric.feature_names
        for index, line in enumerate(base_lines):
            outer = json.loads(line.decode("utf-8"))
            experience_id = outer["experience_id"]
            left_id, right_id = f"candidate-a-{index}", f"candidate-b-{index}"
            left_features = {name: 0.8 for name in feature_names}
            right_features = {name: 0.2 for name in feature_names}
            rows.append(({
                "experience_id": experience_id,
                "group_id": outer["group_id"],
                "source_locator": "preference:" + experience_id,
                "content": {
                    "task_type": "preference_judgement",
                    "task_id": "core-preference-suite",
                    "rubric_id": rubric.rubric_id,
                    "judgement_id": "judgement-" + experience_id,
                    "candidates": [
                        {"candidate_id": left_id, "features": left_features,
                         "hard_constraints_passed": True, "safety_flags": [],
                         "evidence_refs": [outer["source_locator"]]},
                        {"candidate_id": right_id, "features": right_features,
                         "hard_constraints_passed": True, "safety_flags": [],
                         "evidence_refs": [outer["source_locator"]]},
                    ],
                    "left_candidate_id": left_id,
                    "right_candidate_id": right_id,
                    "preferred_candidate_id": left_id,
                    "display_order": [left_id, right_id],
                    "annotator_id": "reviewer-" + str(index % 3),
                    "annotator_role": "domain_expert" if index % 3 == 0 else "human",
                    "confidence": 0.9,
                    "rationale": "The preferred candidate is more correct and evidence-grounded.",
                },
            }, None))
        intake = normalize_provider_rows(rows, card=card, review=review, max_records=100)
        self.assertEqual(intake.rows_accepted, len(base_lines), intake.rejected)
        dataset = build_preference_dataset(
            split, intake.jsonl_lines, rubric, card=card, review=review,
        )
        self.assertEqual(len(dataset.candidates), 2 * len(split.experience_groups))
        self.assertEqual(len(dataset.judgements), len(split.experience_groups))
        self.assertEqual(len(dataset.judgements_for("train")), len(split.training_ids))
        self.assertEqual(len(dataset.judgements_for("validation")), len(split.validation_ids))
        self.assertEqual(len(dataset.judgements_for("test")), len(split.test_ids))
        self.assertEqual(dataset.disagreement_summary()["annotator_count"], 3)

    def test_assembles_three_independently_reviewed_sources_into_d0_workload(self):
        source = _dataset_fixture(
            "fixture/kinship-source", "social_sciences", 17, "source", "1" * 40,
            "kinship:grandparent",
        )
        held = _dataset_fixture(
            "fixture/kinship-heldout", "social_sciences", 23, "held", "3" * 40,
            "heldout:grandparent",
        )
        source_split, source_lines, source_card, source_review = source
        held_split, held_lines, held_card, held_review = held
        source_parts = build_foundational_provider_parts(source_split, source_lines)
        transfer = _transfer_fixture(source_parts)
        transfer_split, transfer_lines, transfer_card, transfer_review, _ = transfer
        workload = build_reviewed_d0_workload(
            source_split=source_split, source_rows=source_lines,
            source_card=source_card, source_review=source_review,
            held_out_split=held_split, held_out_rows=held_lines,
            held_out_card=held_card, held_out_review=held_review,
            transfer_split=transfer_split, transfer_rows=transfer_lines,
            transfer_card=transfer_card, transfer_review=transfer_review,
        )
        self.assertEqual(workload.source_split.dataset_pin.dataset_id, "fixture/kinship-source")
        self.assertEqual(workload.held_out.split_manifest.dataset_pin.dataset_id,
                         "fixture/kinship-heldout")
        self.assertEqual(workload.transfer.split_manifest.dataset_pin.dataset_id,
                         "fixture/transfer")
        self.assertEqual(len(workload.tasks), 1)
        self.assertEqual(set(workload.test_evidence), {"kinship:grandparent"})
        self.assertEqual(set(workload.calibration_evidence), {"kinship:grandparent"})
        pins = d0_workload_manifest_pins(workload)
        self.assertEqual(pins["d0_source_split_digest"], source_split.digest)
        self.assertEqual(pins["d0_held_out_split_digest"], held_split.digest)
        self.assertEqual(pins["d0_transfer_split_digest"], transfer_split.digest)
        self.assertEqual(pins["d0_source_license_id"], source_card.license_id)
        self.assertEqual(pins["d0_held_out_license_id"], held_card.license_id)
        self.assertEqual(pins["d0_transfer_license_id"], transfer_card.license_id)
        self.assertEqual(pins["d0_source_stream_digest"],
                         hashlib.sha256(b"".join(source_lines)).hexdigest())
        self.assertEqual(pins["d0_held_out_stream_digest"],
                         hashlib.sha256(b"".join(held_lines)).hexdigest())
        self.assertEqual(pins["d0_transfer_stream_digest"],
                         hashlib.sha256(b"".join(transfer_lines)).hexdigest())

    def test_full_d0_runs_provider_backed_source_heldout_and_transfer_evaluators(self):
        source = _dataset_fixture(
            "fixture/kinship-source", "social_sciences", 17, "source", "1" * 40,
            "kinship:grandparent",
        )
        held = _dataset_fixture(
            "fixture/kinship-heldout", "social_sciences", 23, "held", "3" * 40,
            "heldout:grandparent",
        )
        source_split, source_lines, _, _ = source
        held_split, held_lines, _, _ = held
        source_parts = build_foundational_provider_parts(source_split, source_lines)
        heldout = build_held_out_acquisition_challenge(held_split, held_lines)
        transfer_split, transfer_lines, _, _, _ = _transfer_fixture(source_parts)
        transfer = build_compositional_transfer_challenge(
            transfer_split, transfer_lines, source_parts.tasks,
        )
        with tempfile.TemporaryDirectory() as directory:
            live = PersistentCognitiveStore(Path(directory) / "live.json")
            parent_digest = stable_digest(live.snapshot())
            candidate_path = Path(directory) / "d0-candidate.json"
            report = run_d0_foundational_stage(
                live, source_split, source_parts.tasks, source_parts.test_evidence,
                calibration_evidence=source_parts.calibration_evidence,
                held_out_acquisition=heldout, compositional_transfer=transfer,
                candidate_state_path=candidate_path,
            )
            promoted_digest = commit_d0_candidate_snapshot(
                live, report, expected_parent_state_digest=parent_digest,
            )
        self.assertIsNotNone(report.held_out_acquisition)
        self.assertTrue(report.held_out_acquisition.passed, report.held_out_acquisition.reasons)
        self.assertIsNotNone(report.compositional_transfer)
        self.assertTrue(report.compositional_transfer.passed, report.compositional_transfer.reasons)
        self.assertTrue(report.promotion_ready, report.blockers)
        self.assertEqual(promoted_digest, report.candidate_state_digest)
        self.assertIsNotNone(live.get("kinship:grandparent"))

    def test_rejects_incomplete_provider_coverage(self):
        split, lines = _fixture()
        with self.assertRaisesRegex(ValueError, "exactly cover"):
            build_foundational_provider_parts(split, lines[:-1])

    def test_rejects_provider_group_that_disagrees_with_frozen_manifest(self):
        split, lines = _fixture()
        first = json.loads(lines[0])
        first["group_id"] = "forged-family"
        changed = (json.dumps(first, sort_keys=True, separators=(",", ":")) + "\n").encode()
        with self.assertRaisesRegex(ValueError, "group differs"):
            build_foundational_provider_parts(split, (changed,) + lines[1:])

    def test_rejects_insufficient_independent_calibration_groups(self):
        split, lines = _fixture()
        with self.assertRaisesRegex(ValueError, "calibration groups"):
            build_foundational_provider_parts(split, lines, calibration_group_count=100)

    def test_rejects_target_predicate_leakage_and_contradictory_labels_at_intake(self):
        bad = ({
            "experience_id": "bad-1", "group_id": "bad-family",
            "content": {
                "task_type": "foundational_relational_example",
                "task_id": "grandparent-rule", "procedure_id": "kinship:grandparent",
                "domain": "social_sciences", "target_predicate": "grandparent",
                "family": "chain",
                "facts": [_atom("grandparent", "A", "C")],
                "positive": [_atom("grandparent", "A", "C")],
                "negative": [_atom("grandparent", "A", "B")],
            },
        }, None)
        card = ProviderDatasetCard("fixture/kinship", "1" * 40, "CC-BY-4.0")
        review = ProviderReview("fixture/kinship", "1" * 40, "CC-BY-4.0",
                                "owner", "review", True, True, True, True, True)
        intake = normalize_provider_rows((bad,), card=card, review=review)
        self.assertEqual(intake.rows_accepted, 0)
        self.assertTrue(any("target_predicate_mismatch" in reason for reason in intake.rejected))


if __name__ == "__main__":
    unittest.main()
