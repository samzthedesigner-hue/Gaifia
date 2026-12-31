"""G30: one resumable session spanning multiple learning adapters."""
import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from gaifia.arithmetic_induction import ArithmeticExample
from gaifia.core import GaifiaError, Provenance
from gaifia.g26_learning_cohort import LearningEpisode
from gaifia.g28_nary_induction import NaryExample
from gaifia.g29_nary_learning_cycle import NaryLearningEpisode
from gaifia.g27_training_session import run_training_session
from gaifia.persistent_store import PersistentCognitiveStore

def arithmetic_episode():
    return LearningEpisode("two-input-add", "g30:two-add",
        tuple(ArithmeticExample(*x) for x in [(2,5,7),(4,9,13),(7,3,10),(8,11,19)]),
        tuple(ArithmeticExample(*x) for x in [(13,17,30),(21,34,55)]),
        Provenance("g30-fixture","synthetic",revision="1",locator="two-add"),
        max_operators=1)

def nary_episode():
    return NaryLearningEpisode("three-input-add", "g30:three-add",
        tuple(NaryExample(x,sum(x)) for x in
            [(1,2,4),(3,5,8),(7,11,13),(2,17,19),(23,29,31)]),
        tuple(NaryExample(x,sum(x)) for x in
            [(101,203,307),(-5,12,44),(0,0,0)]),
        Provenance("g30-fixture","synthetic",revision="1",locator="three-add"),
        max_operators=2)

class G30MultiDomainSessionTests(unittest.TestCase):
    def test_one_session_learns_two_and_three_input_tasks_across_resume(self):
        with tempfile.TemporaryDirectory() as folder:
            sp,jp=Path(folder)/"memory.json",Path(folder)/"session.json"
            episodes=(arithmetic_episode(),nary_episode())
            first=run_training_session(PersistentCognitiveStore(sp),jp,
                "mixed-curriculum",episodes,max_episodes=1)
            self.assertTrue(first.paused)
            self.assertEqual(first.learned,("two-input-add",))
            second=run_training_session(PersistentCognitiveStore(sp),jp,
                "mixed-curriculum",episodes,max_episodes=1)
            self.assertTrue(second.complete)
            self.assertEqual(second.learned,("two-input-add","three-input-add"))
            reopened=PersistentCognitiveStore(sp)
            self.assertIsNotNone(reopened.get("g30:two-add"))
            self.assertIsNotNone(reopened.get("g30:three-add"))

    def test_crash_during_nary_episode_resumes_from_acquired_experience(self):
        with tempfile.TemporaryDirectory() as folder:
            sp,jp=Path(folder)/"memory.json",Path(folder)/"session.json"
            episodes=(nary_episode(),)
            with patch("gaifia.g29_nary_learning_cycle.induce_nary_procedure",
                       side_effect=RuntimeError("simulated interruption")):
                with self.assertRaisesRegex(RuntimeError,"interruption"):
                    run_training_session(PersistentCognitiveStore(sp),jp,
                        "nary-recovery",episodes,max_episodes=1)
            resumed=run_training_session(PersistentCognitiveStore(sp),jp,
                "nary-recovery",episodes,max_episodes=1)
            self.assertTrue(resumed.complete)
            self.assertEqual(resumed.learned,("three-input-add",))

    def test_domain_change_in_manifest_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            sp,jp=Path(folder)/"memory.json",Path(folder)/"session.json"
            arithmetic=arithmetic_episode()
            run_training_session(PersistentCognitiveStore(sp),jp,
                "domain-bound", (arithmetic,), max_episodes=0)
            changed=(nary_episode(),)
            with self.assertRaisesRegex(GaifiaError,"manifest changed"):
                run_training_session(PersistentCognitiveStore(sp),jp,
                    "domain-bound",changed)

if __name__=="__main__": unittest.main()
