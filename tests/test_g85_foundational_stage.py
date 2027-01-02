"""G85 D0 tests: isolated candidate acquisition, sealed evaluation and fail-closed promotion."""
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from gaifia.core import Atom, Term, TermKind
from gaifia.g25_curriculum import DatasetMetadata, Experience, fingerprint_text
from gaifia.g56_data_governance import build_split_manifest
from gaifia.g58_foundational_acquisition import FoundationalEvidence, FoundationalTask
from gaifia.g85_foundational_stage import HeldOutAcquisitionChallenge, run_d0_foundational_stage
from gaifia.g55_training_contract import GateStatus
from gaifia.persistent_store import PersistentCognitiveStore


def atom(predicate, left, right):
    return Atom(predicate, (
        Term(left, TermKind.CONSTANT, "person"),
        Term(right, TermKind.CONSTANT, "person"),
    ), "kinship")


def make_fixture():
    rows = tuple(
        Experience(f"row-{i}", "g85-dataset", "social_sciences", f"group-{i}",
                   f"reviewed unique source statement {i}",
                   fingerprint_text(f"reviewed unique source statement {i}"))
        for i in range(40)
    )
    metadata = DatasetMetadata(
        dataset_id="g85-dataset", title="Reviewed D0 fixture",
        domain="social_sciences", source_url="https://example.org/curriculum",
        creator="Gaifia test authors", license_id="CC-BY-4.0",
        license_url="https://example.org/license", version="release-1",
        provenance_note="Reviewed test fixture", quality_score=0.95,
        record_count=40, content_fingerprint="a" * 64, safety_reviewed=True,
    )
    split = build_split_manifest(metadata, rows, seed=12)
    groups = dict(split.experience_groups)

    def evidence(ids, prefix):
        result = []
        for index, experience_id in enumerate(ids):
            base = f"{prefix}{index}"
            result.append(FoundationalEvidence(
                experience_id, groups[experience_id],
                (atom("parent", base + "a", base + "b"),
                 atom("parent", base + "b", base + "c")),
                (atom("grandparent", base + "a", base + "c"),),
                (atom("grandparent", base + "a", base + "b"),),
            ))
        return tuple(result)

    task = FoundationalTask(
        "g85-kinship", "g85:grandparent", "social_sciences",
        "grandparent", "chain",
        evidence(split.training_ids[:3], "train"),
        evidence(split.validation_ids[:2], "valid"),
        min_body_length=2, max_body_length=2,
    )
    sealed = evidence(split.test_ids[:2], "sealed")
    return split, task, sealed


def make_held_out_challenge():
    rows = tuple(
        Experience(f"held-row-{i}", "g85-heldout-dataset", "social_sciences",
                   f"held-group-{i}", f"heldout unique source statement {i}",
                   fingerprint_text(f"heldout unique source statement {i}"))
        for i in range(40)
    )
    metadata = DatasetMetadata(
        dataset_id="g85-heldout-dataset", title="Independent held-out acquisition",
        domain="social_sciences", source_url="https://example.org/heldout",
        creator="Gaifia test authors", license_id="CC-BY-4.0",
        license_url="https://example.org/license", version="release-2",
        provenance_note="Independent held-out challenge fixture", quality_score=0.95,
        record_count=40, content_fingerprint="b" * 64, safety_reviewed=True,
    )
    split = build_split_manifest(metadata, rows, seed=22)
    groups = dict(split.experience_groups)
    def evidence(ids, prefix):
        return tuple(
            FoundationalEvidence(
                experience_id, groups[experience_id],
                (atom("parent", f"{prefix}{i}a", f"{prefix}{i}b"),
                 atom("parent", f"{prefix}{i}b", f"{prefix}{i}c")),
                (atom("grandparent", f"{prefix}{i}a", f"{prefix}{i}c"),),
                (atom("grandparent", f"{prefix}{i}a", f"{prefix}{i}b"),),
            )
            for i, experience_id in enumerate(ids)
        )
    task = FoundationalTask(
        "g85-heldout-kinship", "g85-heldout:grandparent", "social_sciences",
        "grandparent", "chain",
        evidence(split.training_ids[:3], "heldtrain"),
        evidence(split.validation_ids[:2], "heldvalid"),
        min_body_length=2, max_body_length=2,
    )
    sealed = evidence(split.test_ids[:2], "heldsealed")
    return HeldOutAcquisitionChallenge(
        split, (task,), {task.procedure_id: sealed},
    )


class G85FoundationalStageTests(unittest.TestCase):
    def test_executes_native_learning_and_sealed_evaluation_but_blocks_uncalibrated_gate(self):
        split, task, sealed = make_fixture()
        with tempfile.TemporaryDirectory() as directory:
            store = PersistentCognitiveStore(Path(directory) / "memory.json")
            report = run_d0_foundational_stage(
                store, split, (task,), {task.procedure_id: sealed},
            )
            self.assertEqual(report.acquisition.learned, (task.task_id,))
            self.assertEqual(len(report.evaluations), 1)
            self.assertTrue(report.evaluations[0].passed)
            self.assertEqual(report.gate_evidence.status, GateStatus.BLOCKED)
            self.assertFalse(report.promotion_ready)
            self.assertTrue(any("calibration" in reason for reason in report.blockers))
            self.assertTrue(any("compositional transfer" in reason for reason in report.blockers))
            self.assertTrue(any("held-out acquisition" in reason for reason in report.blockers))
            self.assertEqual(report.gate_evidence.metrics["calibration"], 0.0)
            self.assertNotIn("compositional_transfer", report.gate_evidence.metrics)
            self.assertEqual(report.gate_evidence.metrics["held_out_acquisition"], 0.0)
            self.assertEqual(report.split_manifest_digest, split.digest)
            self.assertEqual(len(report.candidate_state_digest), 64)
            # Candidate learning is isolated: blocked D0 cannot mutate live memory.
            self.assertIsNone(store.get("foundation-source:" + task.procedure_id))
            self.assertIsNone(store.get(task.procedure_id))

    def test_measures_calibration_on_a_disjoint_validation_slice(self):
        split, task, sealed = make_fixture()
        groups = dict(split.experience_groups)
        calibration = tuple(
            FoundationalEvidence(
                experience_id, groups[experience_id],
                (atom("parent", f"cal{index}a", f"cal{index}b"),
                 atom("parent", f"cal{index}b", f"cal{index}c")),
                (atom("grandparent", f"cal{index}a", f"cal{index}c"),),
                (atom("grandparent", f"cal{index}a", f"cal{index}b"),),
            )
            for index, experience_id in enumerate(split.validation_ids[2:4])
        )
        with tempfile.TemporaryDirectory() as directory:
            store = PersistentCognitiveStore(Path(directory) / "memory.json")
            report = run_d0_foundational_stage(
                store, split, (task,), {task.procedure_id: sealed},
                calibration_evidence={task.procedure_id: calibration},
            )
            self.assertEqual(len(report.calibration_evaluations), 1)
            self.assertTrue(report.calibration_evaluations[0].passed)
            self.assertEqual(report.gate_evidence.metrics["calibration"], 1.0)
            self.assertFalse(any("calibration" in reason for reason in report.blockers))
            self.assertEqual(report.gate_evidence.status, GateStatus.BLOCKED)
            self.assertTrue(any("compositional transfer" in reason for reason in report.blockers))
            self.assertTrue(any("held-out acquisition" in reason for reason in report.blockers))

    def test_measures_acquisition_on_a_separate_pinned_dataset(self):
        split, task, sealed = make_fixture()
        groups = dict(split.experience_groups)
        calibration = tuple(
            FoundationalEvidence(
                experience_id, groups[experience_id],
                (atom("parent", f"cal{index}a", f"cal{index}b"),
                 atom("parent", f"cal{index}b", f"cal{index}c")),
                (atom("grandparent", f"cal{index}a", f"cal{index}c"),),
                (atom("grandparent", f"cal{index}a", f"cal{index}b"),),
            )
            for index, experience_id in enumerate(split.validation_ids[2:4])
        )
        challenge = make_held_out_challenge()
        with tempfile.TemporaryDirectory() as directory:
            store = PersistentCognitiveStore(Path(directory) / "memory.json")
            report = run_d0_foundational_stage(
                store, split, (task,), {task.procedure_id: sealed},
                calibration_evidence={task.procedure_id: calibration},
                held_out_acquisition=challenge,
            )
            self.assertIsNotNone(report.held_out_acquisition)
            self.assertTrue(report.held_out_acquisition.passed,
                            report.held_out_acquisition.reasons)
            self.assertEqual(report.gate_evidence.metrics["held_out_acquisition"], 1.0)
            self.assertFalse(any("held-out acquisition" in reason
                                 for reason in report.blockers))
            self.assertTrue(any("compositional transfer" in reason
                                for reason in report.blockers))
            self.assertEqual(report.gate_evidence.status, GateStatus.BLOCKED)
            # The challenge is measured in quarantine and is not merged into live memory.
            self.assertIsNone(store.get("g85-heldout:grandparent"))

    def test_calibration_and_sealed_test_entities_must_be_disjoint(self):
        split, task, sealed = make_fixture()
        groups = dict(split.experience_groups)
        calibration = (FoundationalEvidence(
            split.validation_ids[2], groups[split.validation_ids[2]],
            (atom("parent", "shared-a", "shared-b"),
             atom("parent", "shared-b", "shared-c")),
            (atom("grandparent", "shared-a", "shared-c"),),
            (atom("grandparent", "shared-a", "shared-b"),),
        ),)
        contaminated_test = (replace(
            sealed[0],
            facts=(atom("parent", "shared-a", "sealed-z"),),
        ), *sealed[1:])
        with tempfile.TemporaryDirectory() as directory:
            store = PersistentCognitiveStore(Path(directory) / "memory.json")
            with self.assertRaisesRegex(ValueError, "calibration entities overlap"):
                run_d0_foundational_stage(
                    store, split, (task,), {task.procedure_id: contaminated_test},
                    calibration_evidence={task.procedure_id: calibration},
                )

    def test_candidate_snapshot_can_be_persisted_in_a_quarantine_path(self):
        from gaifia.core import stable_digest
        split, task, sealed = make_fixture()
        with tempfile.TemporaryDirectory() as directory:
            store = PersistentCognitiveStore(Path(directory) / "live-memory.json")
            candidate_path = Path(directory) / "quarantine" / "d0-candidate.json"
            report = run_d0_foundational_stage(
                store, split, (task,), {task.procedure_id: sealed},
                candidate_state_path=candidate_path,
            )
            self.assertTrue(candidate_path.is_file())
            self.assertEqual(report.candidate_state_path, str(candidate_path.resolve()))
            self.assertEqual(stable_digest(candidate_path.read_text()), report.candidate_state_digest)
            self.assertFalse(report.promotion_ready)
            # Durable quarantine is exportable to G67, but never changes live memory.
            self.assertIsNone(store.get(task.procedure_id))
            with self.assertRaisesRegex(ValueError, "already exists"):
                run_d0_foundational_stage(
                    store, split, (task,), {task.procedure_id: sealed},
                    candidate_state_path=candidate_path,
                )

    def test_rejects_test_entity_leakage_before_mutating_cognitive_memory(self):
        split, task, sealed = make_fixture()
        leaking = replace(
            sealed[0],
            facts=(atom("parent", "train0a", "sealed-x"),
                   atom("parent", "sealed-x", "sealed-y")),
            positive=(atom("grandparent", "train0a", "sealed-y"),),
            negative=(atom("grandparent", "train0a", "sealed-x"),),
        )
        with tempfile.TemporaryDirectory() as directory:
            store = PersistentCognitiveStore(Path(directory) / "memory.json")
            with self.assertRaisesRegex(ValueError, "overlap training or validation"):
                run_d0_foundational_stage(
                    store, split, (task,), {task.procedure_id: (leaking,)},
                )
            self.assertIsNone(store.get("foundation-source:" + task.procedure_id))
            self.assertIsNone(store.get(task.procedure_id))

    def test_rejects_missing_or_mismatched_test_evidence(self):
        split, task, sealed = make_fixture()
        with tempfile.TemporaryDirectory() as directory:
            store = PersistentCognitiveStore(Path(directory) / "memory.json")
            with self.assertRaisesRegex(ValueError, "exactly one"):
                run_d0_foundational_stage(store, split, (task,), {})
            with self.assertRaisesRegex(ValueError, "exactly match"):
                run_d0_foundational_stage(
                    store, split, (task,), {"wrong:procedure": sealed},
                )


if __name__ == "__main__":
    unittest.main()
