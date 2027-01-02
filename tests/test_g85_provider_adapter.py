import json
import unittest

from gaifia.g25_curriculum import DatasetMetadata, Experience, fingerprint_text
from gaifia.g56_data_governance import build_split_manifest
from gaifia.g85_provider_adapter import (
    build_foundational_provider_parts, build_held_out_acquisition_challenge,
    build_compositional_transfer_challenge,
)
from gaifia.g85_foundational_stage import run_d0_foundational_stage
from gaifia.persistent_store import PersistentCognitiveStore
from pathlib import Path
import tempfile
from gaifia.provider_curriculum import ProviderDatasetCard, ProviderReview, normalize_provider_rows


def _atom(predicate, left, right):
    return {"predicate": predicate, "arguments": [left, right], "context": "kinship"}


def _fixture():
    rows = tuple(
        Experience(
            f"kinship-{i}", "fixture/kinship", "social_sciences", f"family-{i}",
            f"unique kinship family statement {i}",
            fingerprint_text(f"unique kinship family statement {i}"),
        )
        for i in range(60)
    )
    metadata = DatasetMetadata(
        dataset_id="fixture/kinship", title="Reviewed relational fixture",
        domain="social_sciences", source_url="https://huggingface.co/datasets/fixture/kinship",
        creator="fixture authors", license_id="CC-BY-4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        version="1" * 40, provenance_note="test-only structured fixture",
        quality_score=0.95, record_count=len(rows),
        content_fingerprint="a" * 64, safety_reviewed=True,
    )
    split = build_split_manifest(metadata, rows, seed=17)
    payload_rows = []
    for i, experience in enumerate(rows):
        prefix = f"family{i}"
        payload_rows.append(({
            "experience_id": experience.experience_id,
            "group_id": experience.group_id,
            "source_locator": f"kinship:{i}",
            "content": {
                "task_type": "foundational_relational_example",
                "task_id": "grandparent-rule",
                "procedure_id": "kinship:grandparent",
                "domain": "social_sciences",
                "target_predicate": "grandparent",
                "family": "chain",
                "facts": [
                    _atom("parent", prefix + "a", prefix + "b"),
                    _atom("parent", prefix + "b", prefix + "c"),
                ],
                "positive": [_atom("grandparent", prefix + "a", prefix + "c")],
                "negative": [_atom("grandparent", prefix + "a", prefix + "b")],
            },
        }, None))
    card = ProviderDatasetCard(
        "fixture/kinship", "1" * 40, "CC-BY-4.0",
    )
    review = ProviderReview(
        "fixture/kinship", "1" * 40, "CC-BY-4.0", "test-owner",
        "review-kinship", True, True, True, True, True,
    )
    intake = normalize_provider_rows(
        payload_rows, card=card, review=review, max_records=100,
    )
    assert intake.rows_accepted == len(rows), intake.rejected
    return split, intake.jsonl_lines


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
        self.assertEqual(report.acquisition.learned, ("grandparent-rule",))
        self.assertEqual(len(report.evaluations), 1)
        self.assertTrue(report.evaluations[0].passed)
        self.assertEqual(len(report.calibration_evaluations), 1)
        self.assertTrue(report.calibration_evaluations[0].passed)
        self.assertFalse(report.promotion_ready)
        self.assertTrue(any("held-out acquisition" in reason for reason in report.blockers))
        self.assertTrue(any("compositional transfer" in reason for reason in report.blockers))

    def test_held_out_challenge_builder_preserves_independent_sealed_test_partition(self):
        split, lines = _fixture()
        challenge = build_held_out_acquisition_challenge(split, lines)
        self.assertIs(challenge.split_manifest, split)
        self.assertEqual(len(challenge.tasks), 1)
        self.assertTrue(challenge.test_evidence["kinship:grandparent"])
        self.assertTrue(all(row.experience_id in split.test_ids
                            for row in challenge.test_evidence["kinship:grandparent"]))


    def test_builds_separate_held_out_acquisition_challenge(self):
        split, lines = _fixture()
        challenge = build_held_out_acquisition_challenge(split, lines)
        self.assertEqual(challenge.split_manifest.digest, split.digest)
        self.assertEqual(len(challenge.tasks), 1)
        self.assertTrue(challenge.test_evidence[challenge.tasks[0].procedure_id])

    def test_builds_transfer_challenge_from_sealed_provider_rows(self):
        source_split, source_lines = _fixture()
        source_parts = build_foundational_provider_parts(source_split, source_lines)
        rows = tuple(
            Experience(
                f"transfer-{i}", "fixture/transfer", "natural_sciences",
                f"target-family-{i}", f"unique transfer family statement {i}",
                fingerprint_text(f"unique transfer family statement {i}"),
            )
            for i in range(60)
        )
        metadata = DatasetMetadata(
            dataset_id="fixture/transfer", title="Reviewed transfer fixture",
            domain="natural_sciences", source_url="https://huggingface.co/datasets/fixture/transfer",
            creator="fixture authors", license_id="CC-BY-4.0",
            license_url="https://creativecommons.org/licenses/by/4.0/",
            version="2" * 40, provenance_note="test-only transfer fixture",
            quality_score=0.95, record_count=len(rows),
            content_fingerprint="b" * 64, safety_reviewed=True,
        )
        split = build_split_manifest(metadata, rows, seed=29)
        groups = dict(split.experience_groups)
        rule = {
            "rule_id": "ecology:upstream",
            "head": {"predicate": "upstream", "arguments": [
                {"name": "X", "type_name": "person"},
                {"name": "Z", "type_name": "person"},
            ]},
            "body": [
                {"predicate": "flows_to", "arguments": [
                    {"name": "X", "type_name": "person"},
                    {"name": "Y", "type_name": "person"},
                ]},
                {"predicate": "flows_to", "arguments": [
                    {"name": "Y", "type_name": "person"},
                    {"name": "Z", "type_name": "person"},
                ]},
            ],
        }
        provider_rows = []
        for index, case_id in enumerate(split.test_ids):
            prefix = f"target{index}"
            facts = [
                {"predicate": "flows_to", "arguments": [
                    {"name": prefix + "a", "type_name": "person"},
                    {"name": prefix + "b", "type_name": "person"},
                ]}
            ]
            expected = False
            if index % 2 == 0:
                facts.append({"predicate": "flows_to", "arguments": [
                    {"name": prefix + "b", "type_name": "person"},
                    {"name": prefix + "c", "type_name": "person"},
                ]})
                expected = True
            provider_rows.append(({
                "experience_id": case_id, "group_id": groups[case_id],
                "source_locator": f"transfer:{index}",
                "content": {
                    "task_type": "compositional_transfer_case",
                    "task_id": "kinship-to-ecology",
                    "procedure_id": source_parts.tasks[0].procedure_id,
                    "source_domain_id": "social_sciences",
                    "target_domain_id": "natural_sciences",
                    "target_context": "natural_sciences",
                    "target_rule": rule, "expected": expected, "facts": facts,
                },
            }, None))
        card = ProviderDatasetCard("fixture/transfer", "2" * 40, "CC-BY-4.0")
        review = ProviderReview("fixture/transfer", "2" * 40, "CC-BY-4.0",
                                "test-owner", "transfer-review", True, True, True, True, True)
        intake = normalize_provider_rows(provider_rows, card=card, review=review)
        self.assertEqual(intake.rows_accepted, len(provider_rows), intake.rejected)
        challenge = build_compositional_transfer_challenge(
            split, intake.jsonl_lines, source_parts.tasks,
        )
        request = challenge.requests[source_parts.tasks[0].procedure_id]
        self.assertEqual(request["source_domain_id"], "social_sciences")
        self.assertEqual(request["target_domain_id"], "natural_sciences")
        self.assertEqual(len(request["examples"]), len(split.test_ids))
        self.assertEqual(request["target_rule"], rule)

    def test_compositional_transfer_builder_uses_only_sealed_target_rows(self):
        rows = tuple(
            Experience(
                f"bio-{i}", "fixture/biology", "biology", f"organism-{i}",
                f"unique organism relation observation {i}",
                fingerprint_text(f"unique organism relation observation {i}"),
            )
            for i in range(60)
        )
        metadata = DatasetMetadata(
            dataset_id="fixture/biology", title="Reviewed transfer fixture",
            domain="biology", source_url="https://huggingface.co/datasets/fixture/biology",
            creator="fixture authors", license_id="CC-BY-4.0",
            license_url="https://creativecommons.org/licenses/by/4.0/",
            version="2" * 40, provenance_note="test-only transfer fixture",
            quality_score=0.95, record_count=len(rows),
            content_fingerprint="b" * 64, safety_reviewed=True,
        )
        split = build_split_manifest(metadata, rows, seed=19)
        target_rule = {
            "rule_id": "offspring-composition",
            "head": {"predicate": "offspring", "arguments": [
                {"name": "X", "type_name": "entity"},
                {"name": "Z", "type_name": "entity"}]},
            "body": [
                {"predicate": "parent", "arguments": [
                    {"name": "X", "type_name": "entity"},
                    {"name": "Y", "type_name": "entity"}]},
                {"predicate": "parent", "arguments": [
                    {"name": "Y", "type_name": "entity"},
                    {"name": "Z", "type_name": "entity"}]},
            ],
        }
        payload_rows = []
        for i, experience in enumerate(rows):
            payload_rows.append(({
                "experience_id": experience.experience_id,
                "group_id": experience.group_id,
                "source_locator": f"biology:{i}",
                "content": {
                    "task_type": "compositional_transfer_example",
                    "task_id": "offspring-transfer",
                    "source_procedure_id": "kinship:grandparent",
                    "source_domain_id": "social_sciences",
                    "target_domain_id": "biology",
                    "target_context": "organism",
                    "target_rule": target_rule,
                    "expected": True,
                    "facts": [{"predicate": "parent", "arguments": [
                        f"organism{i}a", f"organism{i}b"]},
                        {"predicate": "parent", "arguments": [
                            f"organism{i}b", f"organism{i}c"]}],
                },
            }, None))
        card = ProviderDatasetCard("fixture/biology", "2" * 40, "CC-BY-4.0")
        review = ProviderReview("fixture/biology", "2" * 40, "CC-BY-4.0",
                                "test-owner", "review-biology", True, True, True, True, True)
        intake = normalize_provider_rows(payload_rows, card=card, review=review)
        self.assertEqual(intake.rows_accepted, len(rows), intake.rejected)
        challenge = build_compositional_transfer_challenge(split, intake.jsonl_lines)
        self.assertEqual(challenge.split_manifest.digest, split.digest)
        request = challenge.requests["kinship:grandparent"]
        self.assertEqual(len(request["examples"]), len(split.test_ids))
        self.assertEqual({row["case_id"] for row in request["examples"]}, set(split.test_ids))
        self.assertGreaterEqual(len({row["group_id"] for row in request["examples"]}), 2)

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
        split, _ = _fixture()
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
