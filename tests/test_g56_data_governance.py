"""G56 dataset pinning, split integrity and leakage tests."""
import unittest
from dataclasses import replace

from gaifia.core import GaifiaError
from gaifia.g25_curriculum import DatasetMetadata, Experience, fingerprint_text
from gaifia.g56_data_governance import DatasetSourcePin, build_split_manifest


def metadata(**changes):
    values = dict(
        dataset_id="ds-g56", title="Curated fundamentals", domain="programming",
        source_url="https://example.org/data", creator="Example Institute",
        license_id="CC-BY-4.0", license_url="https://example.org/license",
        version="v1.2", provenance_note="Publisher release manifest",
        quality_score=0.95, record_count=12, content_fingerprint="a" * 64,
        safety_reviewed=True,
    )
    values.update(changes)
    return DatasetMetadata(**values)


def rows():
    return tuple(
        Experience(f"e{i}", "ds-g56", "programming", f"source-family-{i}",
                   f"independent unique record {i}", fingerprint_text(
                       f"independent unique record {i}"))
        for i in range(12)
    )


class G56DataGovernanceTests(unittest.TestCase):
    def test_source_pin_preserves_version_creator_and_licence(self):
        pin = DatasetSourcePin.from_metadata(metadata())
        self.assertEqual(pin.version, "v1.2")
        self.assertEqual(pin.domain, "programming")
        self.assertEqual(pin.creator, "Example Institute")
        self.assertEqual(pin.license_id, "CC-BY-4.0")

    def test_three_way_split_is_deterministic_and_verified(self):
        a = build_split_manifest(metadata(), rows(), seed=17)
        b = build_split_manifest(metadata(), rows(), seed=17)
        self.assertEqual(a, b)
        self.assertTrue(a.verify())
        self.assertTrue(a.training_ids and a.validation_ids and a.test_ids)

    def test_group_families_are_disjoint(self):
        manifest = build_split_manifest(metadata(), rows())
        assignments = dict(manifest.group_assignments)
        self.assertEqual(len(assignments), 12)
        self.assertEqual(set(assignments.values()),
                         {"train", "validation", "test"})

    def test_changed_seed_changes_split_fingerprint(self):
        a = build_split_manifest(metadata(), rows(), seed=1)
        b = build_split_manifest(metadata(), rows(), seed=2)
        self.assertNotEqual(a.digest, b.digest)

    def test_source_mismatch_and_duplicate_content_are_rejected(self):
        bad_source = replace(rows()[0], dataset_id="other-dataset")
        duplicate = replace(rows()[1], content=rows()[2].content,
                            content_fingerprint=rows()[2].content_fingerprint)
        manifest = build_split_manifest(metadata(), (bad_source, duplicate, *rows()[2:]))
        self.assertTrue(any("source_or_required_field_mismatch" in x
                            for x in manifest.rejected))
        self.assertTrue(any("duplicate_id_or_content" in x
                            for x in manifest.rejected))

    def test_ineligible_dataset_fails_closed(self):
        with self.assertRaises(GaifiaError):
            build_split_manifest(metadata(license_id="unknown"), rows())

    def test_requires_three_independent_groups(self):
        limited = tuple(replace(row, group_id="one-family") for row in rows()[:3])
        with self.assertRaisesRegex(GaifiaError, "three independent groups"):
            build_split_manifest(metadata(), limited)

    def test_fraction_and_budget_validation(self):
        with self.assertRaises(GaifiaError):
            build_split_manifest(metadata(), rows(), train_fraction=0.7)
        with self.assertRaises(GaifiaError):
            build_split_manifest(metadata(), rows(), max_records=2)

    def test_manifest_detects_tampering(self):
        original = build_split_manifest(metadata(), rows())
        changed = replace(original, seed=original.seed + 1)
        self.assertFalse(changed.verify())


if __name__ == "__main__":
    unittest.main()
