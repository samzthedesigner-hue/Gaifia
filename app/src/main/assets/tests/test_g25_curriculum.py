"""G25 metadata gate, curriculum split and adverse-input tests."""
import unittest

from gaifia.g25_curriculum import (
    DatasetMetadata, Experience, IntakeStatus, assess_catalog, assess_dataset,
    fingerprint_text, split_experiences,
)


def metadata(**changes):
    values = dict(
        dataset_id="ds-1", title="Introductory algorithms", domain="programming",
        source_url="https://example.org/data", creator="Example University",
        license_id="CC-BY-4.0", license_url="https://example.org/license",
        version="1.0", provenance_note="Official course release",
        quality_score=0.95, record_count=100,
        content_fingerprint="a" * 64, safety_reviewed=True,
    )
    values.update(changes)
    return DatasetMetadata(**values)


def experience(name, group, content):
    return Experience(name, "ds-1", "programming", group, content,
                      fingerprint_text(content))


class G25CurriculumTests(unittest.TestCase):
    def test_broad_domain_taxonomy_and_clean_metadata_eligibility(self):
        self.assertEqual(assess_dataset(metadata()).status, IntakeStatus.ELIGIBLE)
        self.assertIn("health_knowledge", __import__(
            "gaifia.g25_curriculum", fromlist=["DOMAINS"]).DOMAINS)

    def test_unknown_or_ambiguous_license_fails_closed(self):
        result = assess_dataset(metadata(license_id="unknown"))
        self.assertEqual(result.status, IntakeStatus.REJECTED)
        self.assertTrue(any("licence" in x for x in result.reasons))

    def test_missing_safety_review_is_quarantined_not_accepted(self):
        self.assertEqual(assess_dataset(metadata(safety_reviewed=False)).status,
                         IntakeStatus.QUARANTINED)

    def test_benchmark_contamination_personal_data_and_executable_payload_rejected(self):
        for field in ("known_benchmark_contamination", "contains_personal_data",
                      "executable_payloads"):
            with self.subTest(field=field):
                self.assertEqual(assess_dataset(metadata(**{field: True})).status,
                                 IntakeStatus.REJECTED)

    def test_duplicate_dataset_fingerprint_rejected_across_catalog(self):
        a = metadata(dataset_id="a")
        b = metadata(dataset_id="b")
        self.assertTrue(all(x.status == IntakeStatus.REJECTED
                            for x in assess_catalog((a, b))))

    def test_split_is_group_disjoint_and_reproducible(self):
        rows = tuple(experience(f"e{i}", f"family-{i}", f"unique item {i}")
                     for i in range(12))
        a = split_experiences(rows)
        b = split_experiences(rows)
        self.assertEqual(a, b)
        train = {x.group_id for x in a.training}
        valid = {x.group_id for x in a.validation}
        self.assertTrue(train and valid)
        self.assertFalse(train & valid)

    def test_same_group_never_crosses_split(self):
        rows = (
            experience("a", "repo-family", "commit one change"),
            experience("b", "repo-family", "commit two change"),
            experience("c", "other-family", "independent algorithm"),
            experience("d", "third-family", "different mathematical proof"),
        )
        split = split_experiences(rows, validation_fraction=0.34)
        train_ids = {x.experience_id for x in split.training}
        valid_ids = {x.experience_id for x in split.validation}
        self.assertFalse(train_ids & valid_ids)
        for group in {x.group_id for x in rows}:
            locations = ({x.group_id for x in split.training} & {group},
                         {x.group_id for x in split.validation} & {group})
            self.assertFalse(all(locations))

    def test_duplicate_content_and_bad_fingerprint_are_rejected(self):
        rows = (
            experience("a", "g1", "same content"),
            experience("b", "g2", "same content"),
            Experience("c", "ds-1", "programming", "g3", "other content", "0" * 64),
            experience("d", "g4", "fresh content"),
        )
        split = split_experiences(rows)
        self.assertIn("b:duplicate_experience", split.rejected)
        self.assertIn("c:fingerprint_mismatch", split.rejected)

    def test_no_training_occurs_during_metadata_assessment(self):
        # Metadata acceptance is only a decision; no Experience or learned
        # procedure is created by this API.
        result = assess_dataset(metadata())
        self.assertEqual(result.status, IntakeStatus.ELIGIBLE)
        self.assertFalse(hasattr(result, "procedure_id"))

    def test_budget_exhaustion_is_explicit(self):
        rows = tuple(experience(f"e{i}", f"g{i}", f"content {i}") for i in range(5))
        split = split_experiences(rows, max_records=3)
        self.assertTrue(any("record_budget_exhausted" in x for x in split.rejected))
        self.assertLessEqual(len(split.training) + len(split.validation), 3)

    def test_invalid_fraction_is_rejected(self):
        with self.assertRaises(ValueError):
            split_experiences((), validation_fraction=1.0)


if __name__ == "__main__":
    unittest.main()
