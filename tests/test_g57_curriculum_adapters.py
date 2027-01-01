"""G57 typed curriculum adapter registry tests."""
import hashlib
import json
import unittest

from gaifia.core import GaifiaError
from gaifia.g25_curriculum import DatasetMetadata
from gaifia.g57_curriculum_adapters import (
    AdapterOutput, AdapterRequest, AdapterSpec, CurriculumAdapterRegistry,
    default_curriculum_registry,
)


def metadata():
    # G33 pins the approved metadata fingerprint to the exact raw JSONL bytes.
    rows = [
        {"experience_id": f"e{i}", "group_id": f"family-{i}",
         "content": f"unique content {i}", "safety_reviewed": True,
         "contains_personal_data": False}
        for i in range(12)
    ]
    raw = b"".join((json.dumps(row, sort_keys=True) + "\n").encode() for row in rows)
    return rows, raw


def make_metadata(raw):
    return DatasetMetadata(
        dataset_id="g57-ds", title="Test curriculum", domain="programming",
        source_url="https://example.org/dataset", creator="Example Publisher",
        license_id="CC-BY-4.0", license_url="https://example.org/license",
        version="1", provenance_note="Pinned test fixture", quality_score=0.9,
        record_count=12, content_fingerprint=hashlib.sha256(raw).hexdigest(),
        safety_reviewed=True,
    )


class G57AdapterTests(unittest.TestCase):
    def test_registered_jsonl_adapter_normalizes_and_builds_three_way_split(self):
        _, raw = metadata()
        md = make_metadata(raw)
        prepared = default_curriculum_registry().prepare(
            AdapterRequest(md, raw.splitlines(keepends=True), md.content_fingerprint),
            format_id="jsonl", schema_version=1, seed=4,
        )
        self.assertEqual(len(prepared.experiences), 12)
        self.assertTrue(prepared.split_manifest.verify())
        self.assertEqual(prepared.adapter_version, "gaifia-jsonl-adapter/1")

    def test_unregistered_format_and_version_fail_closed(self):
        registry = default_curriculum_registry()
        with self.assertRaisesRegex(GaifiaError, "unregistered"):
            registry.get("csv", 1)
        with self.assertRaisesRegex(GaifiaError, "unregistered"):
            registry.get("jsonl", 99)

    def test_duplicate_registration_is_rejected(self):
        registry = default_curriculum_registry()
        spec = AdapterSpec("jsonl", 1, ("programming",), "duplicate", lambda _: None)
        with self.assertRaisesRegex(GaifiaError, "already registered"):
            registry.register(spec)

    def test_domain_mismatch_is_rejected_before_adapter_invocation(self):
        _, raw = metadata()
        md = make_metadata(raw)
        md = DatasetMetadata(**{**md.__dict__, "domain": "languages"}) if hasattr(md, "__dict__") else md
        registry = CurriculumAdapterRegistry()
        called = []
        registry.register(AdapterSpec("only-math", 1, ("mathematics",), "v1",
                                       lambda request: called.append(True)))
        with self.assertRaisesRegex(GaifiaError, "does not support"):
            registry.prepare(AdapterRequest(md, [], md.content_fingerprint),
                             format_id="only-math", schema_version=1)
        self.assertFalse(called)

    def test_invalid_adapter_output_is_rejected(self):
        _, raw = metadata()
        md = make_metadata(raw)
        registry = CurriculumAdapterRegistry()
        registry.register(AdapterSpec("bad", 1, ("programming",), "v1",
                                       lambda request: {"wrong": True}))
        with self.assertRaisesRegex(GaifiaError, "invalid output"):
            registry.prepare(AdapterRequest(md, [], md.content_fingerprint),
                             format_id="bad", schema_version=1)


if __name__ == "__main__":
    unittest.main()
