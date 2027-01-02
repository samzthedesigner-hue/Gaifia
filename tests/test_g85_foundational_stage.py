"""G85 D0 tests: isolated candidate acquisition, sealed evaluation and fail-closed promotion."""
import hashlib
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from gaifia.core import Atom, Term, TermKind, ResourceBudget, stable_digest
from gaifia.g25_curriculum import DatasetMetadata, Experience, fingerprint_text
from gaifia.g56_data_governance import build_split_manifest
from gaifia.g58_foundational_acquisition import FoundationalEvidence, FoundationalTask
from gaifia.g85_foundational_stage import (
    CompositionalTransferChallenge, HeldOutAcquisitionChallenge,
    run_d0_foundational_stage,
)
from gaifia.g55_training_contract import GateStatus, TrainingStage
from gaifia.g67_d0_adapter import bind_d0_foundational_campaign
from gaifia.g67_staged_training import StageContext, StagedTrainingManifest
from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.provider_curriculum import ProviderDatasetCard, ProviderReview
from gaifia.g67_workload_providers import (
    D0FoundationalWorkload, build_d0_foundational_stage_binding,
    d0_workload_manifest_pins,
)


def atom(predicate, left, right):
    return Atom(predicate, (
        Term(left, TermKind.CONSTANT, "person"),
        Term(right, TermKind.CONSTANT, "person"),
    ), "kinship")


def make_fixture():
    rows = tuple(
        Experience(f"row-{i}", "gaifia/g85-dataset", "social_sciences", f"group-{i}",
                   f"reviewed unique source statement {i}",
                   fingerprint_text(f"reviewed unique source statement {i}"))
        for i in range(40)
    )
    metadata = DatasetMetadata(
        dataset_id="gaifia/g85-dataset", title="Reviewed D0 fixture",
        domain="social_sciences", source_url="https://huggingface.co/datasets/gaifia/g85-dataset",
        creator="Gaifia test authors", license_id="CC-BY-4.0",
        license_url="https://example.org/license", version="1111111111111111111111111111111111111111",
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
        Experience(f"held-row-{i}", "gaifia/g85-heldout-dataset", "social_sciences",
                   f"held-group-{i}", f"heldout unique source statement {i}",
                   fingerprint_text(f"heldout unique source statement {i}"))
        for i in range(40)
    )
    metadata = DatasetMetadata(
        dataset_id="gaifia/g85-heldout-dataset", title="Independent held-out acquisition",
        domain="social_sciences", source_url="https://huggingface.co/datasets/gaifia/g85-heldout-dataset",
        creator="Gaifia test authors", license_id="CC-BY-4.0",
        license_url="https://example.org/license", version="2222222222222222222222222222222222222222",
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


def make_transfer_challenge():
    rows = tuple(
        Experience(f"transfer-row-{i}", "gaifia/g85-transfer-dataset", "natural_sciences",
                   f"transfer-group-{i}", f"transfer unique source statement {i}",
                   fingerprint_text(f"transfer unique source statement {i}"))
        for i in range(40)
    )
    metadata = DatasetMetadata(
        dataset_id="gaifia/g85-transfer-dataset", title="Sealed compositional transfer",
        domain="natural_sciences", source_url="https://huggingface.co/datasets/gaifia/g85-transfer-dataset",
        creator="Gaifia test authors", license_id="CC-BY-4.0",
        license_url="https://example.org/license", version="3333333333333333333333333333333333333333",
        provenance_note="Independent cross-domain transfer fixture", quality_score=0.95,
        record_count=40, content_fingerprint="c" * 64, safety_reviewed=True,
    )
    split = build_split_manifest(metadata, rows, seed=31)
    groups = dict(split.experience_groups)
    target_rule = {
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
    examples = [
        {"case_id": split.test_ids[0], "group_id": groups[split.test_ids[0]],
         "expected": True, "facts": [
             {"predicate": "flows_to", "arguments": [
                 {"name": "transfer-a", "type_name": "person"},
                 {"name": "transfer-b", "type_name": "person"}]},
             {"predicate": "flows_to", "arguments": [
                 {"name": "transfer-b", "type_name": "person"},
                 {"name": "transfer-c", "type_name": "person"}]},
         ]},
        {"case_id": split.test_ids[1], "group_id": groups[split.test_ids[1]],
         "expected": False, "facts": [
             {"predicate": "flows_to", "arguments": [
                 {"name": "transfer-d", "type_name": "person"},
                 {"name": "transfer-e", "type_name": "person"}]},
         ]},
    ]
    return CompositionalTransferChallenge(split, {
        "g85:grandparent": {
            "source_domain_id": "social_sciences",
            "target_domain_id": "natural_sciences",
            "target_context": "natural_sciences",
            "target_rule": target_rule,
            "examples": examples,
        }
    })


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
            self.assertEqual(report.gate_evidence.metrics["compositional_transfer"], 0.0)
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
            parent_digest = stable_digest(store.snapshot())
            candidate_path = Path(directory) / "quarantine" / "d0-candidate.json"
            report = run_d0_foundational_stage(
                store, split, (task,), {task.procedure_id: sealed},
                calibration_evidence={task.procedure_id: calibration},
                held_out_acquisition=challenge,
                compositional_transfer=make_transfer_challenge(),
                candidate_state_path=candidate_path,
            )
            self.assertIsNotNone(report.held_out_acquisition)
            self.assertTrue(report.held_out_acquisition.passed,
                            report.held_out_acquisition.reasons)
            self.assertEqual(report.gate_evidence.metrics["held_out_acquisition"], 1.0)
            self.assertIsNotNone(report.compositional_transfer)
            self.assertTrue(report.compositional_transfer.passed,
                            report.compositional_transfer.reasons)
            self.assertEqual(report.gate_evidence.metrics["compositional_transfer"], 1.0)
            self.assertEqual(report.gate_evidence.status, GateStatus.PASSED)
            self.assertTrue(report.promotion_ready)
            self.assertEqual(report.blockers, ())
            # Independent challenges run in quarantine; only the base D0 candidate is exportable.
            self.assertIsNone(store.get("g85-heldout:grandparent"))
            staged_manifest = StagedTrainingManifest(
                "g85-test-run", "a" * 64, "learner-v1", "evaluator-v1",
                split.digest, {"dataset": split.dataset_pin.dataset_id}, 31,
                {"max_steps": 100000, "max_candidates": 10000, "max_records": 100000,
                 "max_wall_seconds": 300, "max_depth": 32},
                parent_digest,
            )
            stage_manifest = staged_manifest.stage_manifest(
                TrainingStage.FOUNDATIONAL_ACQUISITION, parent_digest,
            )
            stage_context = StageContext(
                TrainingStage.FOUNDATIONAL_ACQUISITION, stage_manifest, {},
                parent_digest, ResourceBudget(
                    max_steps=100000, max_candidates=10000, max_records=100000,
                    max_wall_seconds=300, max_depth=32,
                ),
            )
            binding = bind_d0_foundational_campaign(lambda: report, store)
            staged_result = binding.runner(stage_context)
            self.assertEqual(staged_result.gate_evidence.status, GateStatus.PASSED)
            committed = binding.commit(staged_result.candidate_state_digest, parent_digest)
            self.assertEqual(committed, report.candidate_state_digest)
            self.assertIsNotNone(store.get("g85:grandparent"))

    def test_transfer_domain_must_match_target_dataset_pin(self):
        from dataclasses import replace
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
        challenge = make_transfer_challenge()
        request = dict(challenge.requests["g85:grandparent"])
        request["target_domain_id"] = "programming"
        invalid = replace(challenge, requests={"g85:grandparent": request})
        with tempfile.TemporaryDirectory() as folder:
            report = run_d0_foundational_stage(
                PersistentCognitiveStore(Path(folder) / "memory.json"),
                split, (task,), {task.procedure_id: sealed},
                calibration_evidence={task.procedure_id: calibration},
                held_out_acquisition=make_held_out_challenge(),
                compositional_transfer=invalid,
            )
        self.assertFalse(report.promotion_ready)
        self.assertEqual(report.gate_evidence.status, GateStatus.BLOCKED)
        self.assertTrue(any("target dataset domain" in reason
                            for reason in report.compositional_transfer.reasons))

    def test_calibration_and_sealed_test_entities_must_be_disjoint(self):
        split, task, sealed = make_fixture()
        groups = dict(split.experience_groups)
        calibration = (
            FoundationalEvidence(
                split.validation_ids[2], groups[split.validation_ids[2]],
                (atom("parent", "shared-a", "shared-b"),
                 atom("parent", "shared-b", "shared-c")),
                (atom("grandparent", "shared-a", "shared-c"),),
                (atom("grandparent", "shared-a", "shared-b"),),
            ),
            FoundationalEvidence(
                split.validation_ids[3], groups[split.validation_ids[3]],
                (atom("parent", "cal-other-a", "cal-other-b"),
                 atom("parent", "cal-other-b", "cal-other-c")),
                (atom("grandparent", "cal-other-a", "cal-other-c"),),
                (atom("grandparent", "cal-other-a", "cal-other-b"),),
            ),
        )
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


    def test_provider_bound_d0_runner_executes_and_recovers_after_restart(self):
        split, task, sealed = make_fixture()
        groups = dict(split.experience_groups)
        calibration = tuple(
            FoundationalEvidence(
                experience_id, groups[experience_id],
                (atom("parent", f"provider-cal{index}a", f"provider-cal{index}b"),
                 atom("parent", f"provider-cal{index}b", f"provider-cal{index}c")),
                (atom("grandparent", f"provider-cal{index}a", f"provider-cal{index}c"),),
                (atom("grandparent", f"provider-cal{index}a", f"provider-cal{index}b"),),
            )
            for index, experience_id in enumerate(split.validation_ids[2:4])
        )
        held_out = make_held_out_challenge()
        transfer = make_transfer_challenge()

        def card_and_review(pin, suffix):
            card = ProviderDatasetCard(pin.dataset_id, pin.version, pin.license_id)
            review = ProviderReview(
                pin.dataset_id, pin.version, pin.license_id,
                "test-owner", "review-" + suffix, True, True, True, True, True,
            )
            return card, review

        source_card, source_review = card_and_review(split.dataset_pin, "source")
        held_card, held_review = card_and_review(held_out.split_manifest.dataset_pin, "held")
        transfer_card, transfer_review = card_and_review(
            transfer.split_manifest.dataset_pin, "transfer",
        )
        workload = D0FoundationalWorkload(
            split, (task,), {task.procedure_id: sealed},
            {task.procedure_id: calibration}, held_out, transfer,
            source_card, source_review, held_card, held_review,
            transfer_card, transfer_review,
            hashlib.sha256(b"source-stream").hexdigest(),
            hashlib.sha256(b"held-out-stream").hexdigest(),
            hashlib.sha256(b"transfer-stream").hexdigest(),
        )
        configuration = d0_workload_manifest_pins(workload)

        with tempfile.TemporaryDirectory() as directory:
            live = PersistentCognitiveStore(Path(directory) / "live.json")
            parent = stable_digest(live.snapshot())
            manifest = StagedTrainingManifest(
                "g85-provider-run", "f" * 64, "learner-v1", "evaluator-v1",
                split.digest, configuration, 17,
                {"max_steps": 100000, "max_candidates": 10000,
                 "max_records": 100000, "max_wall_seconds": 300, "max_depth": 32},
                parent,
            )
            context = StageContext(
                TrainingStage.FOUNDATIONAL_ACQUISITION,
                manifest.stage_manifest(TrainingStage.FOUNDATIONAL_ACQUISITION, parent),
                {}, parent,
                ResourceBudget(max_steps=100000, max_candidates=10000,
                               max_records=100000, max_wall_seconds=300, max_depth=32),
            )
            root = Path(directory) / "candidate-vault"
            binding = build_d0_foundational_stage_binding(
                live_store=live, candidate_root=root, run_id=manifest.run_id,
                workload_provider=lambda _context: workload,
            )
            result = binding.runner(context)
            self.assertTrue(result.gate_evidence.hard_constraints_passed)
            self.assertEqual(result.gate_evidence.status, GateStatus.PASSED)
            self.assertEqual(binding.commit(result.candidate_state_digest, parent),
                             result.candidate_state_digest)
            self.assertIsNotNone(live.get(task.procedure_id))

            restarted = build_d0_foundational_stage_binding(
                live_store=live, candidate_root=root, run_id=manifest.run_id,
                workload_provider=lambda _context: (_ for _ in ()).throw(
                    AssertionError("D0 workload must not rerun after restart")
                ),
            )
            self.assertEqual(restarted.commit(result.candidate_state_digest, parent),
                             result.candidate_state_digest)


if __name__ == "__main__":
    unittest.main()
