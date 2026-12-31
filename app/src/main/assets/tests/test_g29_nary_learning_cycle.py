"""G29: end-to-end n-ary acquisition, validation and durable promotion."""
import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from gaifia.core import GaifiaError, Provenance, ResourceBudget
from gaifia.g28_nary_induction import NaryExample
from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.g29_nary_learning_cycle import run_nary_learning_cycle

class G29NaryLearningCycleTests(unittest.TestCase):
    def setUp(self):
        self.provenance = Provenance("g29-synthetic", "controlled_experience",
                                     revision="1", locator="three-input-sum")
        self.train = tuple(NaryExample(x, sum(x)) for x in
            [(1,2,4),(3,5,8),(7,11,13),(2,17,19),(23,29,31)])
        self.valid = tuple(NaryExample(x, sum(x)) for x in
            [(101,203,307),(-5,12,44),(0,0,0)])

    def test_nary_learning_is_promoted_and_replayed_after_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"memory.json"
            result=run_nary_learning_cycle(PersistentCognitiveStore(path),
                "procedure:three_sum",self.train,self.valid,self.provenance)
            self.assertEqual(result.status,"learned",result.reason)
            self.assertIn("post_restart_replay_passed",result.stages)
            reopened=PersistentCognitiveStore(path)
            self.assertIsNotNone(reopened.get("procedure:three_sum"))
            self.assertIsNotNone(reopened.get("experience:procedure:three_sum"))

    def test_validation_failure_does_not_promote(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"memory.json"
            bad=(NaryExample((101,203,307), 0),)
            result=run_nary_learning_cycle(PersistentCognitiveStore(path),
                "bad_sum",self.train,bad,self.provenance)
            self.assertEqual(result.status,"not_learned")
            self.assertIsNone(PersistentCognitiveStore(path).get("bad_sum"))
            self.assertIsNotNone(PersistentCognitiveStore(path).get("experience:bad_sum"))

    def test_disjoint_split_is_required_before_write(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"memory.json"
            with self.assertRaisesRegex(GaifiaError,"disjoint"):
                run_nary_learning_cycle(PersistentCognitiveStore(path),"overlap",
                    self.train,(self.train[0],),self.provenance)
            self.assertEqual(PersistentCognitiveStore(path).records(),())

    def test_acquired_experience_is_reused_only_for_identical_resume_input(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"memory.json"
            with patch("gaifia.g29_nary_learning_cycle.induce_nary_procedure",
                       side_effect=RuntimeError("interrupted after acquisition")):
                with self.assertRaisesRegex(RuntimeError,"interrupted"):
                    run_nary_learning_cycle(PersistentCognitiveStore(path),
                        "resume_sum",self.train,self.valid,self.provenance)
            resumed=run_nary_learning_cycle(PersistentCognitiveStore(path),
                "resume_sum",self.train,self.valid,self.provenance)
            self.assertEqual(resumed.status,"learned",resumed.reason)
            changed=(NaryExample((101,203,307), 611),)
            with self.assertRaisesRegex(GaifiaError,"does not match"):
                run_nary_learning_cycle(PersistentCognitiveStore(path),
                    "resume_sum",self.train,changed,self.provenance)

    def test_budget_exhaustion_is_deferred_and_not_promoted(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"memory.json"
            result=run_nary_learning_cycle(PersistentCognitiveStore(path),
                "budgeted",self.train,self.valid,self.provenance,
                budget=ResourceBudget(max_candidates=0,max_steps=100,
                    max_records=100,max_wall_seconds=5))
            self.assertEqual(result.status,"deferred")
            self.assertIsNone(PersistentCognitiveStore(path).get("budgeted"))

if __name__=="__main__": unittest.main()
