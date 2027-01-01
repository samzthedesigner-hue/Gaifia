"""G59 sealed foundational evaluation tests."""
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from gaifia.core import Atom, GaifiaError, Term, TermKind
from gaifia.g25_curriculum import DatasetMetadata, Experience, fingerprint_text
from gaifia.g56_data_governance import build_split_manifest
from gaifia.g58_foundational_acquisition import (
    FoundationalEvidence, FoundationalTask, run_foundational_acquisition,
)
from gaifia.g59_foundational_evaluation import (
    EvaluationThresholds, RetentionEvidence, evaluate_foundational_procedure,
    foundational_gate_evidence,
)
from gaifia.g55_training_contract import GateStatus, gate_by_id
from gaifia.persistent_store import PersistentCognitiveStore


def atom(predicate, left, right):
    return Atom(predicate, (
        Term(left, TermKind.CONSTANT, "person"),
        Term(right, TermKind.CONSTANT, "person"),
    ), "kinship")


def make_curriculum():
    rows = tuple(
        Experience(f"row-{i}", "g59-dataset", "social_sciences", f"group-{i}",
                   f"reviewed unique source statement {i}",
                   fingerprint_text(f"reviewed unique source statement {i}"))
        for i in range(40)
    )
    metadata = DatasetMetadata(
        dataset_id="g59-dataset", title="Reviewed structured curriculum",
        domain="social_sciences", source_url="https://example.org/curriculum",
        creator="Gaifia test authors", license_id="CC-BY-4.0",
        license_url="https://example.org/license", version="release-1",
        provenance_note="Reviewed test fixture", quality_score=0.95,
        record_count=40, content_fingerprint="a" * 64, safety_reviewed=True,
    )
    return build_split_manifest(metadata, rows, seed=12)


def evidence_for(ids, groups, prefix):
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


class G59FoundationalEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "memory.json"
        self.store = PersistentCognitiveStore(self.path)
        self.split = make_curriculum()
        groups = dict(self.split.experience_groups)
        self.task = FoundationalTask(
            "g59-kinship", "g59:grandparent", "social_sciences",
            "grandparent", "chain",
            evidence_for(self.split.training_ids[:3], groups, "train"),
            evidence_for(self.split.validation_ids[:2], groups, "valid"),
            min_body_length=2, max_body_length=2,
        )
        result = run_foundational_acquisition(self.store, self.split, (self.task,))
        self.assertEqual(result.learned, (self.task.task_id,))
        self.test = evidence_for(self.split.test_ids[:2], groups, "sealed")

    def test_sealed_test_evaluation_passes_without_mutating_memory(self):
        before = self.store.snapshot()
        result = evaluate_foundational_procedure(
            self.store, self.split, self.task.procedure_id,
            self.task.target_predicate, self.test,
        )
        self.assertTrue(result.passed, result.reasons)
        self.assertEqual(result.true_positive, 2)
        self.assertEqual(result.false_positive, 0)
        self.assertEqual(result.false_negative, 0)
        self.assertEqual(result.true_negative, 2)
        self.assertEqual(result.always_negative_baseline_accuracy, 0.5)
        self.assertEqual(result.calibration_status,
                         "validation_fitted_two_bin_beta_smoothed")
        self.assertAlmostEqual(result.positive_prediction_confidence, 0.75)
        self.assertAlmostEqual(result.negative_prediction_confidence, 0.75)
        self.assertAlmostEqual(result.calibration_score, 0.9375)
        self.assertAlmostEqual(result.brier_score, 0.0625)
        self.assertAlmostEqual(result.expected_calibration_error, 0.25)
        retention = RetentionEvidence(
            "1" * 64, "2" * 64, "3" * 64, 10, .90, .90, .05, "4" * 64,
        )
        d0 = foundational_gate_evidence(result, retention_evidence=retention)
        self.assertEqual(d0.gate_id, "D0_FOUNDATION")
        self.assertEqual(d0.status, GateStatus.PASSED)
        degraded = RetentionEvidence(
            "1" * 64, "5" * 64, "6" * 64, 10, .95, .70, .05, "7" * 64,
        )
        self.assertEqual(
            foundational_gate_evidence(result, retention_evidence=degraded).status,
            GateStatus.FAILED,
        )
        self.assertEqual(self.store.snapshot(), before)

    def test_training_or_validation_ids_cannot_be_used_as_sealed_test(self):
        with self.assertRaisesRegex(GaifiaError, "overlaps training or validation"):
            evaluate_foundational_procedure(
                self.store, self.split, self.task.procedure_id,
                self.task.target_predicate, (self.task.training[0],),
            )

    def test_test_entity_overlap_is_rejected(self):
        row = self.test[0]
        contaminated = replace(row, facts=(
            atom("parent", "train0a", "sealed-new"), *row.facts))
        with self.assertRaisesRegex(GaifiaError, "entities overlap"):
            evaluate_foundational_procedure(
                self.store, self.split, self.task.procedure_id,
                self.task.target_predicate, (contaminated, self.test[1]),
            )

    def test_weak_performance_fails_threshold(self):
        bad = FoundationalEvidence(
            self.test[0].experience_id, self.test[0].group_id, (),
            (atom("grandparent", "bad-a", "bad-b"),),
            (atom("grandparent", "bad-a", "bad-c"),),
        )
        result = evaluate_foundational_procedure(
            self.store, self.split, self.task.procedure_id,
            self.task.target_predicate, (bad, self.test[1]),
            thresholds=EvaluationThresholds(min_accuracy=1.0),
        )
        self.assertFalse(result.passed)
        self.assertTrue(result.reasons)

    def test_tampered_split_and_missing_source_manifest_fail_closed(self):
        bad_split = replace(self.split, seed=self.split.seed + 1)
        with self.assertRaisesRegex(GaifiaError, "verified split"):
            evaluate_foundational_procedure(
                self.store, bad_split, self.task.procedure_id,
                self.task.target_predicate, self.test,
            )
        with self.assertRaisesRegex(GaifiaError, "no G58 source-evidence manifest"):
            evaluate_foundational_procedure(
                self.store, self.split, "missing:procedure",
                self.task.target_predicate, self.test,
            )

    def test_invalid_thresholds_are_rejected(self):
        with self.assertRaises(GaifiaError):
            EvaluationThresholds(min_accuracy=1.1)

    def test_d0_gate_requires_explicit_retention_evidence(self):
        result = evaluate_foundational_procedure(
            self.store, self.split, self.task.procedure_id,
            self.task.target_predicate, self.test,
        )
        retention = RetentionEvidence(
            "1" * 64, "2" * 64, "3" * 64, 10, .95, .70, .05, "4" * 64,
        )
        evidence = foundational_gate_evidence(result, retention_evidence=retention)
        gate = gate_by_id("D0_FOUNDATION")
        self.assertEqual(evidence.status, GateStatus.FAILED)
        self.assertFalse(evidence.hard_constraints_passed)
        self.assertEqual(set(evidence.metrics), set(gate.required_metrics))


if __name__ == "__main__":
    unittest.main()
