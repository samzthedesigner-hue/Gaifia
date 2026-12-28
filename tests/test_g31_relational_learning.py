"""G31: relational chain learning through the shared resumable session."""
import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from gaifia.core import Atom, GaifiaError, Provenance, Term, TermKind
from gaifia.arithmetic_induction import ArithmeticExample
from gaifia.g26_learning_cohort import LearningEpisode
from gaifia.g28_nary_induction import NaryExample
from gaifia.g29_nary_learning_cycle import NaryLearningEpisode
from gaifia.g31_relational_learning_cycle import RelationalLearningEpisode, run_relational_learning_cycle
from gaifia.g27_training_session import run_training_session
from gaifia.persistent_store import PersistentCognitiveStore

def c(name): return Term(name,TermKind.CONSTANT,"person")
def atom(pred,a,b): return Atom(pred,(c(a),c(b)),"kin")

def relational_episode():
    train_facts=(atom("parent","a","b"),atom("parent","b","c"),
                 atom("parent","d","e"),atom("parent","e","f"),
                 atom("parent","h","i"),atom("parent","i","j"))
    train_pos=(atom("grandparent","a","c"),atom("grandparent","d","f"),
               atom("grandparent","h","j"))
    train_neg=(atom("grandparent","a","f"),atom("grandparent","d","c"),
               atom("grandparent","h","f"))
    valid_facts=(atom("parent","u","v"),atom("parent","v","w"),
                 atom("parent","q","r"),atom("parent","r","s"))
    valid_pos=(atom("grandparent","u","w"),atom("grandparent","q","s"))
    valid_neg=(atom("grandparent","u","s"),atom("grandparent","q","w"))
    return RelationalLearningEpisode("grandparent-chain","g31:grandparent",
        "grandparent",train_facts,train_pos,train_neg,valid_facts,valid_pos,
        valid_neg,Provenance("g31-controlled","synthetic",revision="1",locator="kinship"),
        min_body_length=2,max_body_length=2)

class G31RelationalLearningTests(unittest.TestCase):
    def test_relational_rule_is_induced_promoted_and_replayed(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"memory.json"
            episode=relational_episode()
            result=run_relational_learning_cycle(PersistentCognitiveStore(path),episode)
            self.assertEqual(result.status,"learned",result.reason)
            self.assertIn("post_restart_replay_passed",result.stages)
            reopened=PersistentCognitiveStore(path)
            self.assertIsNotNone(reopened.get("g31:grandparent"))
            self.assertIsNotNone(reopened.get("experience:g31:grandparent"))

    def test_one_session_runs_all_three_representation_adapters(self):
        arithmetic = LearningEpisode("two-input-add","g31:two-add",
            tuple(ArithmeticExample(*x) for x in [(2,5,7),(4,9,13),(7,3,10),(8,11,19)]),
            tuple(ArithmeticExample(*x) for x in [(13,17,30),(21,34,55)]),
            Provenance("g31-fixture","synthetic",revision="1"),max_operators=1)
        nary = NaryLearningEpisode("three-input-add","g31:three-add",
            tuple(NaryExample(x,sum(x)) for x in [(1,2,4),(3,5,8),(7,11,13),(2,17,19),(23,29,31)]),
            tuple(NaryExample(x,sum(x)) for x in [(101,203,307),(-5,12,44),(0,0,0)]),
            Provenance("g31-fixture","synthetic",revision="1"))
        with tempfile.TemporaryDirectory() as folder:
            sp,jp=Path(folder)/"memory.json",Path(folder)/"session.json"
            episodes=(arithmetic,nary,relational_episode())
            first=run_training_session(PersistentCognitiveStore(sp),jp,
                "three-adapter",episodes,max_episodes=2)
            self.assertTrue(first.paused)
            self.assertEqual(first.learned,("two-input-add","three-input-add"))
            second=run_training_session(PersistentCognitiveStore(sp),jp,
                "three-adapter",episodes,max_episodes=1)
            self.assertTrue(second.complete)
            self.assertEqual(second.learned,("two-input-add","three-input-add","grandparent-chain"))

    def test_held_out_entities_must_be_disjoint_before_write(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"memory.json"
            episode=relational_episode()
            overlapping=RelationalLearningEpisode(
                episode.episode_id,episode.procedure_id,episode.target_predicate,
                episode.training_facts,episode.training_positive,episode.training_negative,
                (atom("parent","u","v"),atom("parent","v","a")),
                episode.validation_positive,episode.validation_negative,
                episode.provenance,episode.min_body_length,episode.max_body_length)
            store=PersistentCognitiveStore(path)
            with self.assertRaisesRegex(GaifiaError,"entity sets must be disjoint"):
                run_relational_learning_cycle(store,overlapping)
            self.assertEqual(store.records(),())

    def test_relational_acquisition_recovers_after_interruption(self):
        with tempfile.TemporaryDirectory() as folder:
            sp,jp=Path(folder)/"memory.json",Path(folder)/"session.json"
            episode=relational_episode()
            with patch("gaifia.g31_relational_learning_cycle.induce_chain_rules",
                       side_effect=RuntimeError("simulated relational interruption")):
                with self.assertRaisesRegex(RuntimeError,"interruption"):
                    run_training_session(PersistentCognitiveStore(sp),jp,
                        "relational-recovery",(episode,),max_episodes=1)
            result=run_training_session(PersistentCognitiveStore(sp),jp,
                "relational-recovery",(episode,),max_episodes=1)
            self.assertTrue(result.complete)
            self.assertEqual(result.learned,("grandparent-chain",))

if __name__=="__main__": unittest.main()
