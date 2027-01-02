import json
import unittest

from gaifia.g25_curriculum import DatasetMetadata, Experience, fingerprint_text
from gaifia.g56_data_governance import build_split_manifest
from gaifia.g85_provider_adapter import (
    build_foundational_provider_parts, build_held_out_acquisition_challenge,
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
