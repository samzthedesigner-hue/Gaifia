"""G32: durable branching-relational learning and session integration."""
import tempfile, unittest
from pathlib import Path
from gaifia.core import Atom, GaifiaError, Provenance, Term
from gaifia.g32_branching_learning_cycle import BranchingRelationalLearningEpisode, run_branching_relational_learning_cycle
from gaifia.g27_training_session import run_training_session
from gaifia.persistent_store import PersistentCognitiveStore

def a(p,x,y,tx="person",ty="skill",ctx="staff"):
    return Atom(p,(Term(x,type_name=tx),Term(y,type_name=ty)),ctx)

def episode():
    facts=[]; pos=[]; neg=[]
    for i in range(4):
        p=f"p{i}"; s=f"s{i}"; r=f"r{i}"
        facts.extend((a("has_skill",p,s),a("skill_needed",s,r,"skill","role"),
                      a("has_experience",p,r,"person","role")))
        pos.append(a("qualified",p,r,"person","role"))
    facts.extend((a("skill_needed","s0","r1","skill","role"),
                  a("has_experience","p0","r3","person","role")))
    for i in range(4):
        for j in range(4):
            if i!=j: neg.append(a("qualified",f"p{i}",f"r{j}","person","role"))
    vf=[]; vp=[]; vn=[]
    for i in range(2):
        p=f"vp{i}"; s=f"vs{i}"; r=f"vr{i}"
        vf.extend((a("has_skill",p,s),a("skill_needed",s,r,"skill","role"),
                   a("has_experience",p,r,"person","role")))
        vp.append(a("qualified",p,r,"person","role"))
    vn.extend((a("qualified","vp0","vr1","person","role"),
               a("qualified","vp1","vr0","person","role")))
    return BranchingRelationalLearningEpisode("staffing-triangle","g32:staffing",
      "qualified",tuple(facts),tuple(pos),tuple(neg),tuple(vf),tuple(vp),tuple(vn),
      Provenance("g32-controlled","synthetic",revision="1"),3,3)

class G32Tests(unittest.TestCase):
    def test_branching_rule_learns_promotes_and_replays(self):
        with tempfile.TemporaryDirectory() as d:
            ep=episode(); result=run_branching_relational_learning_cycle(
              PersistentCognitiveStore(Path(d)/"m.json"),ep)
            self.assertEqual(result.status,"learned",result.reason)
            self.assertIn("post_restart_replay_passed",result.stages)
    def test_entity_leakage_rejected_before_write(self):
        with tempfile.TemporaryDirectory() as d:
            ep=episode()
            bad=BranchingRelationalLearningEpisode(ep.episode_id,ep.procedure_id,
              ep.target_predicate,ep.training_facts,ep.training_positive,ep.training_negative,
              ep.validation_facts+(a("has_skill","p0","vsx"),),ep.validation_positive,
              ep.validation_negative,ep.provenance,ep.body_length,ep.max_variables)
            store=PersistentCognitiveStore(Path(d)/"m.json")
            with self.assertRaisesRegex(GaifiaError,"entity sets must be disjoint"):
                run_branching_relational_learning_cycle(store,bad)
            self.assertEqual(store.records(),())
    def test_session_dispatches_branching_episode(self):
        with tempfile.TemporaryDirectory() as d:
            ep=episode()
            result=run_training_session(PersistentCognitiveStore(Path(d)/"m.json"),
              Path(d)/"s.json","g32-session",(ep,))
            self.assertTrue(result.complete)
            self.assertEqual(result.learned,(ep.episode_id,))

if __name__=="__main__": unittest.main()
