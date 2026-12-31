"""G24: end-to-end developmental learning-cycle tests."""
import tempfile
import unittest
from pathlib import Path

from gaifia.arithmetic_induction import ArithmeticExample
from gaifia.core import GaifiaError, Provenance, ResourceBudget
from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.g24_learning_cycle import run_arithmetic_learning_cycle


class G24LearningCycleTests(unittest.TestCase):
    def setUp(self):
        self.provenance = Provenance(
            "g24-generated-curriculum", "synthetic_experience",
            revision="1", locator="addition-transfer-fixture",
        )
        self.training = (
            ArithmeticExample(2, 5, 7),
            ArithmeticExample(4, 9, 13),
            ArithmeticExample(7, 3, 10),
            ArithmeticExample(8, 11, 19),
        )
        self.validation = (
            ArithmeticExample(13, 17, 30),
            ArithmeticExample(21, 34, 55),
            ArithmeticExample(101, 203, 304),
        )

    def test_complete_cycle_learns_transfers_and_survives_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            store = PersistentCognitiveStore(path)
            result = run_arithmetic_learning_cycle(
                store, "procedure:addition", self.training, self.validation,
                self.provenance,
            )
            self.assertEqual(result.status, "learned", result.reason)
            self.assertEqual(result.stages, (
                "experience_acquired", "candidate_induction",
                "candidate_validated", "consolidated",
                "post_restart_replay_passed", "monitored_use_ready",
            ))
            self.assertGreater(result.candidate_count, 0)
            self.assertIsNotNone(store.get(result.experience_id))
            reopened = PersistentCognitiveStore(path)
            self.assertIsNotNone(reopened.get("procedure:addition"))

    def test_overlapping_split_is_rejected_before_any_write(self):
        with tempfile.TemporaryDirectory() as folder:
            store = PersistentCognitiveStore(Path(folder) / "state.json")
            with self.assertRaisesRegex(GaifiaError, "disjoint"):
                run_arithmetic_learning_cycle(
                    store, "bad", self.training,
                    (ArithmeticExample(2, 5, 7),), self.provenance,
                )
            self.assertEqual(store.records(), ())

    def test_ambiguous_training_keeps_experience_but_does_not_promote(self):
        with tempfile.TemporaryDirectory() as folder:
            store = PersistentCognitiveStore(Path(folder) / "state.json")
            # One example admits many equally simple explanations.
            result = run_arithmetic_learning_cycle(
                store, "ambiguous",
                (ArithmeticExample(2, 2, 4),),
                (ArithmeticExample(3, 3, 6),),
                self.provenance,
            )
            self.assertEqual(result.status, "not_learned")
            self.assertIsNotNone(store.get(result.experience_id))
            self.assertIsNone(store.get("ambiguous"))

    def test_budget_exhaustion_defers_without_promoting(self):
        with tempfile.TemporaryDirectory() as folder:
            store = PersistentCognitiveStore(Path(folder) / "state.json")
            result = run_arithmetic_learning_cycle(
                store, "budgeted", self.training, self.validation,
                self.provenance,
                budget=ResourceBudget(max_steps=0, max_candidates=0,
                                      max_records=100, max_wall_seconds=5),
            )
            self.assertEqual(result.status, "deferred")
            self.assertIsNone(store.get("budgeted"))
            self.assertIsNotNone(store.get(result.experience_id))


if __name__ == "__main__":
    unittest.main()
