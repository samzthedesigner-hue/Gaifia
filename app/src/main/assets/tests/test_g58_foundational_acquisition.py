"""G58 provenance-bound foundational acquisition tests."""
import tempfile
import unittest
from pathlib import Path

from gaifia.core import Atom, GaifiaError, ResourceBudget, Term, TermKind
from gaifia.g25_curriculum import DatasetMetadata, Experience, fingerprint_text
from gaifia.g56_data_governance import build_split_manifest
from gaifia.g58_foundational_acquisition import (
    FoundationalEvidence, FoundationalTask, run_foundational_acquisition,
)
from gaifia.persistent_store import PersistentCognitiveStore


def atom(predicate, left, right):
    return Atom(predicate, (
        Term(left, TermKind.CONSTANT, "person"),
        Term(right, TermKind.CONSTANT, "person"),
    ), "kinship")


def curriculum():
    rows = tuple(
        Experience(f"row-{i}", "g58-dataset", "social_sciences", f"group-{i}",
                   f"reviewed unique source statement {i}",
                   fingerprint_text(f"reviewed unique source statement {i}"))
        for i in range(40)
    )
    metadata = DatasetMetadata(
        dataset_id="g58-dataset", title="Reviewed structured curriculum",
        domain="social_sciences", source_url="https://example.org/curriculum",
        creator="Gaifia test authors", license_id="CC-BY-4.0",
        license_url="https://example.org/license", version="release-1",
        provenance_note="Reviewed test fixture", quality_score=0.95,
        record_count=40, content_fingerprint="a" * 64, safety_reviewed=True,
    )
    return rows, build_split_manifest(metadata, rows, seed=12)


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


class G58FoundationalAcquisitionTests(unittest.TestCase):
    def make_task(self, split, *, task_id="g58-kinship", procedure_id="g58:grandparent"):
        groups = dict(split.experience_groups)
        train_ids = split.training_ids[:3]
        valid_ids = split.validation_ids[:2]
        return FoundationalTask(
            task_id, procedure_id, "social_sciences", "grandparent", "chain",
            evidence_for(train_ids, groups, "train"),
            evidence_for(valid_ids, groups, "valid"),
            min_body_length=2, max_body_length=2,
        )

    def test_acquires_a_pinned_foundation_and_replays_after_restart(self):
        _, split = curriculum()
        task = self.make_task(split)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "memory.json"
            result = run_foundational_acquisition(
                PersistentCognitiveStore(path), split, (task,)
            )
            self.assertEqual(result.learned, (task.task_id,))
            self.assertEqual(result.dataset_id, "g58-dataset")
            self.assertEqual(result.dataset_version, "release-1")
            reopened = PersistentCognitiveStore(path)
            self.assertIsNotNone(reopened.get(task.procedure_id))
            experience = reopened.get("experience:" + task.procedure_id)
            self.assertEqual(experience.provenance.source_id, "g58-dataset")
            self.assertEqual(experience.provenance.revision, "release-1")


    def test_acquires_branching_foundation_through_g32(self):
        _, split = curriculum()
        groups = dict(split.experience_groups)
        train_ids, valid_ids = split.training_ids[:4], split.validation_ids[:2]

        def typed(predicate, left, right, left_type="person", right_type="skill"):
            return Atom(predicate, (
                Term(left, TermKind.CONSTANT, left_type),
                Term(right, TermKind.CONSTANT, right_type),
            ), "staff")

        training = []
        for i, experience_id in enumerate(train_ids):
            person, skill, role = f"tp{i}", f"ts{i}", f"tr{i}"
            facts = [
                typed("has_skill", person, skill),
                typed("skill_needed", skill, role, "skill", "role"),
                typed("has_experience", person, role, "person", "role"),
            ]
            if i == 0:
                facts.extend([
                    typed("skill_needed", skill, "tr1", "skill", "role"),
                    typed("has_experience", person, "tr3", "person", "role"),
                ])
            negatives = tuple(
                typed("qualified", person, f"tr{j}", "person", "role")
                for j in range(4) if j != i
            )
            training.append(FoundationalEvidence(
                experience_id, groups[experience_id], tuple(facts),
                (typed("qualified", person, role, "person", "role"),),
                negatives,
            ))
        validation = []
        for i, experience_id in enumerate(valid_ids):
            person, skill, role = f"vp{i}", f"vs{i}", f"vr{i}"
            facts = (
                typed("has_skill", person, skill),
                typed("skill_needed", skill, role, "skill", "role"),
                typed("has_experience", person, role, "person", "role"),
            )
            negative = (typed("qualified", person, f"vr{1-i}", "person", "role"),)
            validation.append(FoundationalEvidence(
                experience_id, groups[experience_id], facts,
                (typed("qualified", person, role, "person", "role"),),
                negative,
            ))
        task = FoundationalTask(
            "g58-staffing-branch", "g58:staffing", "social_sciences",
            "qualified", "branching", tuple(training), tuple(validation),
            branching_body_length=3, max_variables=3,
        )
        with tempfile.TemporaryDirectory() as folder:
            result = run_foundational_acquisition(
                PersistentCognitiveStore(Path(folder) / "memory.json"),
                split, (task,),
            )
            self.assertEqual(result.learned, (task.task_id,),
                             result.task_results[0].reason)

    def test_rejects_task_domain_mismatch_with_pinned_dataset(self):
        from dataclasses import replace
        _, split = curriculum()
        task = replace(self.make_task(split), domain="programming")
        with tempfile.TemporaryDirectory() as folder:
            store = PersistentCognitiveStore(Path(folder) / "memory.json")
            with self.assertRaisesRegex(GaifiaError, "domain differs from its pinned dataset"):
                run_foundational_acquisition(store, split, (task,))
            self.assertEqual(store.records(), ())

    def test_rejects_train_validation_id_leakage_before_writing(self):
        _, split = curriculum()
        groups = dict(split.experience_groups)
        task = self.make_task(split)
        leaked = FoundationalTask(
            task.task_id, task.procedure_id, task.domain, task.target_predicate,
            task.family, task.training,
            (task.validation[0], task.training[0]),
            min_body_length=2, max_body_length=2,
        )
        with tempfile.TemporaryDirectory() as folder:
            store = PersistentCognitiveStore(Path(folder) / "memory.json")
            with self.assertRaisesRegex(GaifiaError, "not assigned to the validation"):
                run_foundational_acquisition(store, split, (leaked,))
            self.assertEqual(store.records(), ())

    def test_rejects_group_mismatch_and_target_fact_leakage(self):
        _, split = curriculum()
        task = self.make_task(split)
        bad_group = FoundationalEvidence(
            task.training[0].experience_id, "wrong-group",
            task.training[0].facts, task.training[0].positive,
            task.training[0].negative,
        )
        bad = FoundationalTask(task.task_id, task.procedure_id, task.domain,
            task.target_predicate, task.family, (bad_group, *task.training[1:]),
            task.validation, min_body_length=2, max_body_length=2)
        with tempfile.TemporaryDirectory() as folder:
            store = PersistentCognitiveStore(Path(folder) / "memory.json")
            with self.assertRaisesRegex(GaifiaError, "not bound to the supplied source group"):
                run_foundational_acquisition(store, split, (bad,))
            self.assertEqual(store.records(), ())
        leaked = FoundationalEvidence(
            task.training[0].experience_id, task.training[0].group_id,
            (atom("grandparent", "train0a", "train0c"),),
            task.training[0].positive, task.training[0].negative,
        )
        bad2 = FoundationalTask(task.task_id, task.procedure_id, task.domain,
            task.target_predicate, task.family, (leaked, *task.training[1:]),
            task.validation, min_body_length=2, max_body_length=2)
        with tempfile.TemporaryDirectory() as folder:
            store = PersistentCognitiveStore(Path(folder) / "memory.json")
            with self.assertRaisesRegex(GaifiaError, "target predicate leakage"):
                run_foundational_acquisition(store, split, (bad2,))
            self.assertEqual(store.records(), ())

    def test_rejects_tampered_manifest_and_invalid_batch(self):
        _, split = curriculum()
        task = self.make_task(split)
        from dataclasses import replace
        tampered = replace(split, seed=split.seed + 1)
        with tempfile.TemporaryDirectory() as folder:
            store = PersistentCognitiveStore(Path(folder) / "memory.json")
            with self.assertRaisesRegex(GaifiaError, "integrity"):
                run_foundational_acquisition(store, tampered, (task,))
            with self.assertRaisesRegex(GaifiaError, "empty or exceeds"):
                run_foundational_acquisition(store, split, ())
            self.assertEqual(store.records(), ())

    def test_budget_exhaustion_does_not_claim_learning(self):
        _, split = curriculum()
        task = self.make_task(split)
        with tempfile.TemporaryDirectory() as folder:
            result = run_foundational_acquisition(
                PersistentCognitiveStore(Path(folder) / "memory.json"),
                split, (task,),
                budget=ResourceBudget(max_steps=0, max_candidates=0,
                                      max_records=100, max_wall_seconds=5),
            )
            self.assertIn(result.task_results[0].status, ("deferred", "not_learned"))
            self.assertNotIn(task.task_id, result.learned)


if __name__ == "__main__":
    unittest.main()
