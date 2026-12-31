"""G26 adverse tests for repeated episodes sharing persistent cognitive state."""
import tempfile
import unittest
from pathlib import Path

from gaifia.arithmetic_induction import ArithmeticExample
from gaifia.core import Provenance, ResourceBudget
from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.g26_learning_cohort import LearningEpisode, run_learning_cohort


def episode(name, operator, train, valid):
    return LearningEpisode(
        name, "procedure:" + name,
        tuple(ArithmeticExample(*x) for x in train),
        tuple(ArithmeticExample(*x) for x in valid),
        Provenance("g26-synthetic", "controlled_experience", revision="1",
                   locator=name),
        max_operators=1,
    )


class G26LearningCohortTests(unittest.TestCase):
    def test_three_distinct_tasks_learn_in_one_persistent_cohort(self):
        rows = (
            episode("addition", "+",
                    [(2, 5, 7), (4, 9, 13), (7, 3, 10), (8, 11, 19)],
                    [(13, 17, 30), (21, 34, 55)]),
            episode("subtraction", "-",
                    [(9, 2, 7), (13, 4, 9), (20, 3, 17), (31, 8, 23)],
                    [(50, 19, 31), (101, 37, 64)]),
            episode("multiplication", "*",
                    [(2, 3, 6), (4, 5, 20), (7, 3, 21), (8, 6, 48)],
                    [(11, 13, 143), (17, 19, 323)]),
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "cohort.json"
            store = PersistentCognitiveStore(path)
            result = run_learning_cohort(store, rows)
            self.assertEqual(len(result.learned), 3, result)
            self.assertTrue(result.complete)
            restarted = PersistentCognitiveStore(path)
            for row in rows:
                self.assertIsNotNone(restarted.get(row.procedure_id))
                self.assertIsNotNone(restarted.get("experience:" + row.procedure_id))

    def test_contradictory_episode_does_not_block_later_valid_episode(self):
        bad = episode("contradiction", "x+y",
                      [(2, 3, 5), (2, 3, 99), (4, 5, 9)],
                      [(8, 9, 17)])
        good = episode("later-addition", "x+y",
                       [(2, 5, 7), (4, 9, 13), (7, 3, 10), (8, 11, 19)],
                       [(13, 17, 30), (21, 34, 55)])
        with tempfile.TemporaryDirectory() as folder:
            store = PersistentCognitiveStore(Path(folder) / "state.json")
            result = run_learning_cohort(store, (bad, good))
            self.assertEqual(len(result.learned), 1)
            self.assertTrue(any(x.startswith("contradiction:")
                                for x in result.invalid))
            self.assertIsNotNone(store.get(good.procedure_id))
            self.assertIsNone(store.get(bad.procedure_id))

    def test_budget_exhaustion_is_reported_without_false_learning(self):
        row = episode("budgeted", "addition",
                      [(2, 5, 7), (4, 9, 13), (7, 3, 10), (8, 11, 19)],
                      [(13, 17, 30)])
        with tempfile.TemporaryDirectory() as folder:
            store = PersistentCognitiveStore(Path(folder) / "state.json")
            result = run_learning_cohort(
                store, (row,),
                budget_per_episode=ResourceBudget(
                    max_steps=0, max_candidates=0, max_records=100,
                    max_wall_seconds=5,
                ),
            )
            self.assertEqual(result.learned, ())
            self.assertEqual(len(result.deferred), 1)
            self.assertFalse(result.complete)
            self.assertIsNone(store.get(row.procedure_id))

    def test_duplicate_episode_ids_rejected_before_writes(self):
        row = episode("same", "add", [(2, 5, 7), (4, 9, 13)],
                      [(13, 17, 30)])
        duplicate = LearningEpisode(
            row.episode_id, "different", row.training, row.validation,
            row.provenance, row.max_operators, row.constants,
        )
        with tempfile.TemporaryDirectory() as folder:
            store = PersistentCognitiveStore(Path(folder) / "state.json")
            with self.assertRaisesRegex(Exception, "unique"):
                run_learning_cohort(store, (row, duplicate))
            self.assertEqual(store.records(), ())


if __name__ == "__main__":
    unittest.main()
