"""G60 guided competence and external resource intake tests."""
import tempfile
import unittest
from pathlib import Path

from gaifia.core import Atom, GaifiaError, Term, TermKind
from gaifia.g25_curriculum import DatasetMetadata, Experience, fingerprint_text
from gaifia.g56_data_governance import build_split_manifest
from gaifia.g58_foundational_acquisition import FoundationalEvidence, FoundationalTask
from gaifia.g60_guided_competence import (
    GuidedDemonstration, GuidedCorrection, GuidedCompetenceTask, run_guided_competence,
)
from gaifia.external_resource_intake import submit_external_resource, list_external_resources
from gaifia.persistent_store import PersistentCognitiveStore


def atom(predicate, a, b):
    return Atom(predicate, (Term(a, TermKind.CONSTANT, "person"),
                            Term(b, TermKind.CONSTANT, "person")), "kinship")


def fixture():
    rows = tuple(Experience(f"r{i}", "guided-set", "social_sciences", f"g{i}",
        f"reviewed example {i}", fingerprint_text(f"reviewed example {i}")) for i in range(60))
    metadata = DatasetMetadata("guided-set", "Guided fixture", "social_sciences",
        "https://example.org/data", "Test author", "CC-BY-4.0",
        "https://example.org/license", "v1", "reviewed fixture", 0.99, 60,
        "a" * 64, True)
    split = build_split_manifest(metadata, rows, seed=44)
    groups = dict(split.experience_groups)
    training = []
    for i, rid in enumerate(split.training_ids[:3]):
        a, b, c = f"tr{i}a", f"tr{i}b", f"tr{i}c"
        training.append(FoundationalEvidence(rid, groups[rid],
            (atom("parent", a, b), atom("parent", b, c)),
            (atom("grandparent", a, c),), (atom("grandparent", a, b),)))
    validation = []
    for i, rid in enumerate(split.validation_ids[:2]):
        a, b, c = f"va{i}a", f"va{i}b", f"va{i}c"
        validation.append(FoundationalEvidence(rid, groups[rid],
            (atom("parent", a, b), atom("parent", b, c)),
            (atom("grandparent", a, c),), (atom("grandparent", a, b),)))
    task = FoundationalTask("guided-grandparent", "guided:grandparent",
        "social_sciences", "grandparent", "chain", tuple(training),
        tuple(validation), min_body_length=2, max_body_length=2)
    demos = tuple(GuidedDemonstration(f"demo-{i}", task.task_id, row,
        "derive_two_link_relation", ("match_first_link", "join_second_link"),
        "A two-edge path entails the target relation.")
        for i, row in enumerate(training))
    return split, task, demos


class G60Tests(unittest.TestCase):
    def test_guided_demonstrations_acquire_validated_procedure(self):
        split, task, demos = fixture()
        with tempfile.TemporaryDirectory() as d:
            store = PersistentCognitiveStore(Path(d) / "memory.json")
            result = run_guided_competence(store, split,
                (GuidedCompetenceTask(task, demos),))
            self.assertEqual(result.acquisition.learned, (task.task_id,))
            self.assertEqual(result.demonstration_count, 3)
            self.assertEqual(len([r for r in store.records() if r.kind == "guided_demonstration"]), 3)

    def test_correction_replaces_demonstration_labels_and_is_audited(self):
        split, task, demos = fixture()
        original = demos[0].evidence
        correction = GuidedCorrection("fix-1", demos[0].demonstration_id,
            original.positive, original.negative, "Reviewed corrected target labels", "reviewer-1")
        with tempfile.TemporaryDirectory() as d:
            store = PersistentCognitiveStore(Path(d) / "memory.json")
            result = run_guided_competence(store,
                split, (GuidedCompetenceTask(task, demos, (correction,)),))
            self.assertEqual(result.correction_count, 1)
            correction_record = store.get("guided-correction:fix-1")
            self.assertEqual(correction_record.kind, "guided_correction")
            self.assertEqual(correction_record.payload["reviewer_id"], "reviewer-1")
            self.assertEqual(correction_record.payload["rationale"], "Reviewed corrected target labels")

    def test_rejects_demo_from_validation_partition(self):
        split, task, demos = fixture()
        row = task.validation[0]
        bad = GuidedDemonstration("leak", task.task_id, row, "leaked")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(GaifiaError, "training split"):
                run_guided_competence(PersistentCognitiveStore(Path(d) / "memory.json"),
                    split, (GuidedCompetenceTask(task, (bad,)),))

    def test_link_submission_is_inert_and_deduplicated(self):
        with tempfile.TemporaryDirectory() as d:
            store = PersistentCognitiveStore(Path(d) / "memory.json")
            first = submit_external_resource(store, "https://example.org/data",
                resource_kind="dataset", title="Example data")
            second = submit_external_resource(store, "https://example.org/data",
                resource_kind="dataset", title="Example data")
            self.assertEqual(first.submission_id, second.submission_id)
            listed = list_external_resources(store)
            self.assertEqual(len(listed), 1)
            self.assertEqual(listed[0].status, "pending_review")
            row = next(x for x in store.records() if x.record_id == first.submission_id)
            self.assertFalse(row.payload["network_fetched"])
            self.assertFalse(row.payload["training_eligible"])

    def test_rejects_unsafe_or_non_https_urls(self):
        with tempfile.TemporaryDirectory() as d:
            store = PersistentCognitiveStore(Path(d) / "memory.json")
            for url in ("http://example.org", "https://localhost/data",
                        "https://127.0.0.1/data", "https://user:pass@example.org",
                        "https://example.org:8443/data"):
                with self.subTest(url=url), self.assertRaises(GaifiaError):
                    submit_external_resource(store, url)


if __name__ == "__main__":
    unittest.main()
