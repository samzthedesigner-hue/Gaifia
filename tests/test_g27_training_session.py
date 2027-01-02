"""G27: continuous-session recovery, determinism and safety tests."""
import json, tempfile, unittest, fcntl, os
from unittest.mock import patch
from pathlib import Path
from gaifia.arithmetic_induction import ArithmeticExample
from gaifia.core import GaifiaError, Provenance, stable_digest
from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.g26_learning_cohort import LearningEpisode
from gaifia.g27_training_session import run_training_session

def episode(name, train, valid):
    return LearningEpisode(name, "procedure:" + name,
        tuple(ArithmeticExample(*x) for x in train),
        tuple(ArithmeticExample(*x) for x in valid),
        Provenance("g27-controlled", "synthetic_experience",
                   revision="1", locator=name), max_operators=1)

def curriculum():
    return (
      episode("addition", [(2,5,7),(4,9,13),(7,3,10),(8,11,19)], [(13,17,30),(21,34,55)]),
      episode("subtraction", [(9,2,7),(13,4,9),(20,3,17),(31,8,23)], [(50,19,31),(101,37,64)]),
      episode("multiplication", [(2,3,6),(4,5,20),(7,3,21),(8,6,48)], [(11,13,143),(17,19,323)]),
    )

class G27TrainingSessionTests(unittest.TestCase):
    def test_session_pauses_and_resumes_across_store_reopen(self):
        with tempfile.TemporaryDirectory() as folder:
            sp, jp = Path(folder)/"memory.json", Path(folder)/"session.json"
            first = run_training_session(PersistentCognitiveStore(sp), jp,
                                         "dec31-run", curriculum(), max_episodes=1)
            self.assertTrue(first.paused); self.assertEqual(first.next_episode, 1)
            resumed = run_training_session(PersistentCognitiveStore(sp), jp,
                                           "dec31-run", curriculum(), max_episodes=2)
            self.assertTrue(resumed.complete)
            self.assertEqual(resumed.learned, ("addition","subtraction","multiplication"))
            self.assertEqual(resumed.next_episode, 3)

    def test_manifest_change_is_rejected_before_more_learning(self):
        with tempfile.TemporaryDirectory() as folder:
            sp, jp = Path(folder)/"memory.json", Path(folder)/"session.json"
            run_training_session(PersistentCognitiveStore(sp), jp, "fixed",
                                 curriculum(), max_episodes=1)
            changed = list(curriculum())
            changed[1] = episode("subtraction",
                [(9,2,7),(13,4,9),(20,3,17),(31,8,23)], [(50,19,31),(101,37,65)])
            with self.assertRaisesRegex(GaifiaError, "manifest changed"):
                run_training_session(PersistentCognitiveStore(sp), jp, "fixed", changed)
            self.assertIsNone(PersistentCognitiveStore(sp).get("procedure:subtraction"))

    def test_journal_corruption_is_detected(self):
        with tempfile.TemporaryDirectory() as folder:
            sp, jp = Path(folder)/"memory.json", Path(folder)/"session.json"
            run_training_session(PersistentCognitiveStore(sp), jp, "fixed",
                                 curriculum(), max_episodes=1)
            envelope = json.loads(jp.read_text())
            envelope["payload"]["next_episode"] = 99
            jp.write_text(json.dumps(envelope))
            with self.assertRaisesRegex(GaifiaError, "integrity"):
                run_training_session(PersistentCognitiveStore(sp), jp, "fixed", curriculum())

    def test_recovery_rejects_out_of_range_cursor_even_with_valid_digest(self):
        with tempfile.TemporaryDirectory() as folder:
            sp, jp = Path(folder)/"memory.json", Path(folder)/"session.json"
            run_training_session(PersistentCognitiveStore(sp), jp, "fixed",
                                 curriculum(), max_episodes=1)
            envelope = json.loads(jp.read_text())
            envelope["payload"]["next_episode"] = 99
            envelope["digest"] = stable_digest(envelope["payload"])
            jp.write_text(json.dumps(envelope))
            with self.assertRaisesRegex(GaifiaError, "cursor is outside"):
                run_training_session(PersistentCognitiveStore(sp), jp, "fixed",
                                     curriculum(), max_episodes=1)
            self.assertIsNotNone(PersistentCognitiveStore(sp).get("procedure:addition"))
            self.assertIsNone(PersistentCognitiveStore(sp).get("procedure:subtraction"))

    def test_recovery_rejects_inconsistent_committed_outcome_categories(self):
        with tempfile.TemporaryDirectory() as folder:
            sp, jp = Path(folder)/"memory.json", Path(folder)/"session.json"
            run_training_session(PersistentCognitiveStore(sp), jp, "fixed",
                                 curriculum(), max_episodes=1)
            envelope = json.loads(jp.read_text())
            envelope["payload"]["learned"] = []
            envelope["digest"] = stable_digest(envelope["payload"])
            jp.write_text(json.dumps(envelope))
            with self.assertRaisesRegex(GaifiaError, "outcome categories"):
                run_training_session(PersistentCognitiveStore(sp), jp, "fixed",
                                     curriculum(), max_episodes=1)
            self.assertIsNone(PersistentCognitiveStore(sp).get("procedure:subtraction"))

    def test_zero_episode_budget_does_not_advance(self):
        with tempfile.TemporaryDirectory() as folder:
            sp, jp = Path(folder)/"memory.json", Path(folder)/"session.json"
            progress = run_training_session(PersistentCognitiveStore(sp), jp,
                                            "fixed", curriculum(), max_episodes=0)
            self.assertEqual(progress.next_episode, 0)
            self.assertTrue(progress.paused); self.assertEqual(progress.completed, ())

    def test_crash_after_acquisition_can_resume_without_duplicate_experience(self):
        with tempfile.TemporaryDirectory() as folder:
            sp, jp = Path(folder)/"memory.json", Path(folder)/"session.json"
            with patch("gaifia.g24_learning_cycle.induce_arithmetic_procedures",
                       side_effect=RuntimeError("simulated process interruption")):
                with self.assertRaisesRegex(RuntimeError, "interruption"):
                    run_training_session(PersistentCognitiveStore(sp), jp,
                                         "interrupted", curriculum(), max_episodes=1)
            recovered = run_training_session(PersistentCognitiveStore(sp), jp,
                                             "interrupted", curriculum(), max_episodes=1)
            self.assertEqual(recovered.next_episode, 1)
            self.assertEqual(recovered.learned, ("addition",))
            reopened = PersistentCognitiveStore(sp)
            self.assertIsNotNone(reopened.get("experience:procedure:addition"))
            self.assertIsNotNone(reopened.get("procedure:addition"))

    def test_second_writer_times_out_instead_of_racing_journal(self):
        with tempfile.TemporaryDirectory() as folder:
            sp, jp = Path(folder)/"memory.json", Path(folder)/"session.json"
            lock_path = Path(str(jp) + ".lock")
            lock_path.touch()
            with lock_path.open("r+") as held:
                fcntl.flock(held.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                with self.assertRaisesRegex(GaifiaError, "already active"):
                    run_training_session(PersistentCognitiveStore(sp), jp,
                        "fixed", curriculum(), lock_timeout_seconds=0.01)
                fcntl.flock(held.fileno(), fcntl.LOCK_UN)
            # Lock is released by the OS; a subsequent process can recover.
            progress = run_training_session(PersistentCognitiveStore(sp), jp,
                "fixed", curriculum(), max_episodes=0)
            self.assertEqual(progress.next_episode, 0)

    def test_completed_session_is_idempotent(self):
        with tempfile.TemporaryDirectory() as folder:
            sp, jp = Path(folder)/"memory.json", Path(folder)/"session.json"
            first = run_training_session(PersistentCognitiveStore(sp), jp, "fixed", curriculum())
            second = run_training_session(PersistentCognitiveStore(sp), jp, "fixed", curriculum())
            self.assertTrue(first.complete and second.complete)
            self.assertEqual(first, second)

if __name__ == "__main__": unittest.main()
