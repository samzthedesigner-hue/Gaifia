"""G60-to-G67 integration: isolated guided learning and durable D1 quarantine."""
import tempfile
import unittest
from pathlib import Path

from gaifia.core import Atom, CognitiveRecord, GaifiaError, Provenance, ResourceBudget, Term, TermKind, stable_digest
from gaifia.g25_curriculum import DatasetMetadata, Experience, fingerprint_text
from gaifia.g55_training_contract import GateEvidence, GateStatus, TrainingStage, gate_by_id
from gaifia.g56_data_governance import build_split_manifest
from gaifia.g58_foundational_acquisition import FoundationalEvidence, FoundationalTask
from gaifia.g60_guided_competence import GuidedDemonstration, GuidedCompetenceTask
from gaifia.g67_candidate_vault import StagedCandidateVault, candidate_snapshot_callback
from gaifia.g67_d1_d2_adapters import build_g60_guided_training_callback
from gaifia.g67_staged_training import StageContext, StagedTrainingManifest
from gaifia.persistent_store import PersistentCognitiveStore


def atom(predicate, left, right):
    return Atom(predicate, (
        Term(left, TermKind.CONSTANT, "person"),
        Term(right, TermKind.CONSTANT, "person"),
    ), "kinship")


def guided_fixture():
    rows = tuple(
        Experience(f"guided-row-{i}", "g67-guided", "social_sciences",
                   f"guided-group-{i}", f"reviewed guided example {i}",
                   fingerprint_text(f"reviewed guided example {i}"))
        for i in range(60)
    )
    metadata = DatasetMetadata(
        "g67-guided", "Reviewed guided curriculum", "social_sciences",
        "https://example.org/guided", "Gaifia test authors", "CC-BY-4.0",
        "https://example.org/license", "v1", "reviewed integration fixture",
        0.99, 60, "a" * 64, True,
    )
    split = build_split_manifest(metadata, rows, seed=44)
    groups = dict(split.experience_groups)
    training = tuple(
        FoundationalEvidence(
            experience_id, groups[experience_id],
            (atom("parent", f"tr{i}a", f"tr{i}b"),
             atom("parent", f"tr{i}b", f"tr{i}c")),
            (atom("grandparent", f"tr{i}a", f"tr{i}c"),),
            (atom("grandparent", f"tr{i}a", f"tr{i}b"),),
        )
        for i, experience_id in enumerate(split.training_ids[:3])
    )
    validation = tuple(
        FoundationalEvidence(
            experience_id, groups[experience_id],
            (atom("parent", f"va{i}a", f"va{i}b"),
             atom("parent", f"va{i}b", f"va{i}c")),
            (atom("grandparent", f"va{i}a", f"va{i}c"),),
            (atom("grandparent", f"va{i}a", f"va{i}b"),),
        )
        for i, experience_id in enumerate(split.validation_ids[:2])
    )
    task = FoundationalTask(
        "guided-grandparent", "guided:grandparent", "social_sciences",
        "grandparent", "chain", training, validation,
        min_body_length=2, max_body_length=2,
    )
    demos = tuple(
        GuidedDemonstration(
            f"demo-{i}", task.task_id, row, "derive_two_link_relation",
            ("match_first_link", "join_second_link"),
            "Two connected parent relations entail a grandparent relation.",
        )
        for i, row in enumerate(training)
    )
    return split, GuidedCompetenceTask(task, demos)


class G60ToG67IntegrationTests(unittest.TestCase):
    def test_guided_training_is_candidate_isolated_and_durably_quarantined(self):
        split, guided_task = guided_fixture()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            live = PersistentCognitiveStore(root / "live.json")
            parent = stable_digest(live.snapshot())
            manifest = StagedTrainingManifest(
                "g60-integration", "b" * 64, "g60-v1", "g61-v1",
                split.digest, {"workload": "reviewed"}, 7,
                {"max_steps": 100000, "max_candidates": 10000,
                 "max_records": 10000, "max_wall_seconds": 30, "max_depth": 64},
                parent,
            )
            stage_manifest = manifest.stage_manifest(
                TrainingStage.GUIDED_COMPETENCE, parent,
            )
            gate = gate_by_id("D0_FOUNDATION")
            d0 = GateEvidence(
                gate.gate_id, GateStatus.PASSED,
                {name: 1.0 for name in gate.required_metrics},
                20, "c" * 64, True, stable_digest({"D0": "passed"}),
            )
            context = StageContext(
                TrainingStage.GUIDED_COMPETENCE, stage_manifest,
                {"D0_FOUNDATION": d0}, parent,
                ResourceBudget(max_steps=100000, max_candidates=10000,
                               max_records=10000, max_wall_seconds=30, max_depth=64),
            )
            vault = StagedCandidateVault(root / "vault", manifest.run_id, live)
            callback = build_g60_guided_training_callback(
                live_store=live,
                guided_workload=lambda _: (split, (guided_task,)),
                candidate_snapshot=candidate_snapshot_callback(vault),
            )
            digest = callback(context)
            snapshot_path = root / "vault" / "D1.snapshot.json"
            self.assertTrue(snapshot_path.is_file())
            self.assertEqual(digest, stable_digest(snapshot_path.read_text(encoding="utf-8")))
            candidate = PersistentCognitiveStore(snapshot_path)
            self.assertIsNotNone(candidate.get("guided:grandparent"))
            self.assertIsNotNone(candidate.get("guided-demonstration:demo-0"))
            self.assertEqual(live.records(), ())
            self.assertEqual(stable_digest(live.snapshot()), parent)

    def test_refuses_stale_parent_before_loading_guided_workload(self):
        split, guided_task = guided_fixture()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            live = PersistentCognitiveStore(root / "live.json")
            parent = stable_digest(live.snapshot())
            manifest = StagedTrainingManifest(
                "g60-stale", "b" * 64, "g60-v1", "g61-v1",
                split.digest, {}, 1,
                {"max_steps": 1000, "max_candidates": 100,
                 "max_records": 100, "max_wall_seconds": 5},
                parent,
            )
            stage_manifest = manifest.stage_manifest(
                TrainingStage.GUIDED_COMPETENCE, parent,
            )
            gate = gate_by_id("D0_FOUNDATION")
            d0 = GateEvidence(
                gate.gate_id, GateStatus.PASSED,
                {name: 1.0 for name in gate.required_metrics},
                20, "c" * 64, True, stable_digest({"D0": "passed"}),
            )
            context = StageContext(
                TrainingStage.GUIDED_COMPETENCE, stage_manifest,
                {"D0_FOUNDATION": d0}, parent,
                ResourceBudget(max_steps=1000, max_candidates=100,
                               max_records=100, max_wall_seconds=5),
            )
            live.add(CognitiveRecord(
                "concurrent", "semantic_fact", {"value": "new"},
                Provenance("test", "concurrent_update"),
            ))
            calls = []
            callback = build_g60_guided_training_callback(
                live_store=live,
                guided_workload=lambda _: calls.append("load") or (split, (guided_task,)),
                candidate_snapshot=lambda *_: "d" * 64,
            )
            with self.assertRaisesRegex(GaifiaError, "stale parent memory"):
                callback(context)
            self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
