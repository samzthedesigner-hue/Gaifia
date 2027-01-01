"""G59 sealed foundational evaluation tests."""
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from gaifia.core import Atom, GaifiaError, Term, TermKind
from gaifia.g58_foundational_acquisition import FoundationalEvidence, run_foundational_acquisition
from gaifia.g59_foundational_evaluation import (
    EvaluationThresholds, evaluate_foundational_procedure,
)
from gaifia.persistent_store import PersistentCognitiveStore
from tests.test_g58_foundational_acquisition import curriculum, evidence_for
from tests.test_g58_foundational_acquisition import G58FoundationalAcquisitionTests


class G59FoundationalEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "memory.json"
        self.store = PersistentCognitiveStore(self.path)
        _, self.split = curriculum()
        self.task = G58FoundationalAcquisitionTests().make_task(self.split)
        result = run_foundational_acquisition(self.store, self.split, (self.task,))
        self.assertEqual(result.learned, (self.task.task_id,))
        groups = dict(self.split.experience_groups)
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
                         "not_estimable_deterministic_binary_adapter")
        self.assertEqual(self.store.snapshot(), before)

    def test_training_or_validation_ids_cannot_be_used_as_sealed_test(self):
        leaked = (self.task.training[0],)
        with self.assertRaisesRegex(GaifiaError, "overlaps training or validation|not assigned to the sealed test"):
            evaluate_foundational_procedure(
                self.store, self.split, self.task.procedure_id,
                self.task.target_predicate, leaked,
            )

    def test_test_entity_overlap_is_rejected(self):
        row = self.test[0]
        overlap_atom = Atom("parent", (
            Term("train0a", TermKind.CONSTANT, "person"),
            Term("sealed-new", TermKind.CONSTANT, "person"),
        ), "kinship")
        contaminated = replace(row, facts=(overlap_atom, *row.facts))
        with self.assertRaisesRegex(GaifiaError, "entities overlap"):
            evaluate_foundational_procedure(
                self.store, self.split, self.task.procedure_id,
                self.task.target_predicate, (contaminated, self.test[1]),
            )

    def test_weak_performance_fails_threshold(self):
        row = self.test[0]
        bad = replace(row, facts=(), positive=row.positive,
                      negative=row.positive)
        result = evaluate_foundational_procedure(
            self.store, self.split, self.task.procedure_id,
            self.task.target_predicate, (bad, self.test[1]),
            thresholds=EvaluationThresholds(min_accuracy=1.0),
        )
        self.assertFalse(result.passed)
        self.assertTrue(result.reasons)

    def test_tampered_split_or_missing_procedure_fails_closed(self):
        bad_split = replace(self.split, seed=self.split.seed + 1)
        with self.assertRaisesRegex(GaifiaError, "verified split"):
            evaluate_foundational_procedure(
                self.store, bad_split, self.task.procedure_id,
                self.task.target_predicate, self.test,
            )
        with self.assertRaisesRegex(GaifiaError, "active promoted procedure"):
            evaluate_foundational_procedure(
                self.store, self.split, "missing:procedure",
                self.task.target_predicate, self.test,
            )

    def test_invalid_thresholds_are_rejected(self):
        with self.assertRaises(GaifiaError):
            EvaluationThresholds(min_accuracy=1.1)


if __name__ == "__main__":
    unittest.main()
