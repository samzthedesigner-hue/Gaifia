import hashlib
import json
import unittest
from unittest.mock import patch

from gaifia.core import GaifiaError
from gaifia.codevault_read_api import (
    CodeVaultAPI, CodeVaultSourceMetadata, CodeVaultSourceContent,
    to_codevault_candidate, CODEVAULT_PLATFORMS,
)


def metadata_row(**overrides):
    row = {
        "id": "cv-file-1", "platform": "github", "repository_name": "owner/repo",
        "path": "src/main.py", "filename": "main.py", "language": "Python",
        "size_bytes": 12, "sha": "a" * 64,
        "source_url": "https://github.com/owner/repo/blob/abc/src/main.py",
        "raw_url": "https://raw.githubusercontent.com/owner/repo/abc/src/main.py",
    }
    row.update(overrides)
    return row


def content_row(**overrides):
    content = "print('hello')"
    row = {
        "id": "cv-file-1", "platform": "github", "repository_name": "owner/repo",
        "path": "src/main.py", "filename": "main.py", "language": "Python",
        "size_bytes": len(content.encode()), "sha": hashlib.sha256(content.encode()).hexdigest(),
        "source_url": "https://github.com/owner/repo/blob/abc/src/main.py",
        "raw_url": "https://raw.githubusercontent.com/owner/repo/abc/src/main.py",
        "content": content, "content_encoding": "utf-8",
        "content_bytes": len(content.encode()), "returned_bytes": len(content.encode()),
        "content_truncated": False, "database": "neon_postgresql",
    }
    row.update(overrides)
    return row


class CodeVaultReadAPITests(unittest.TestCase):
    def test_platform_coverage_matches_codevault_sources(self):
        self.assertEqual(CODEVAULT_PLATFORMS,
                         {"github", "gitlab", "codeberg", "software_heritage"})

    def test_only_verified_https_endpoint_is_accepted(self):
        with self.assertRaises(GaifiaError):
            CodeVaultAPI(base_url="http://codevault-edge.samzthedesigner.workers.dev/api/public/v1")
        with self.assertRaises(GaifiaError):
            CodeVaultAPI(base_url="https://attacker.example/api/public/v1")

    def test_metadata_validates_identity_and_platform(self):
        row = CodeVaultSourceMetadata.from_api(metadata_row())
        self.assertEqual(row.source_file_id, "cv-file-1")
        with self.assertRaises(GaifiaError):
            CodeVaultSourceMetadata.from_api(metadata_row(platform="huggingface"))
        with self.assertRaises(GaifiaError):
            CodeVaultSourceMetadata.from_api(metadata_row(path="../secret.py"))

    def test_primary_content_requires_complete_utf8_neon_record(self):
        row = CodeVaultSourceContent.from_api(content_row())
        self.assertEqual(row.database, "neon_postgresql")
        with self.assertRaises(GaifiaError):
            CodeVaultSourceContent.from_api(content_row(content_truncated=True))
        with self.assertRaises(GaifiaError):
            CodeVaultSourceContent.from_api(content_row(database="cloudflare_d1"), allow_truncated=True)

    def test_candidate_preserves_provenance_and_stays_pending_review(self):
        metadata = CodeVaultSourceMetadata.from_api(metadata_row())
        content = CodeVaultSourceContent.from_api(content_row())
        candidate = to_codevault_candidate(metadata, content)
        payload = candidate["content"]
        self.assertEqual(payload["provider"], "codevault")
        self.assertEqual(payload["platform"], "github")
        self.assertEqual(payload["review_status"], "pending")
        self.assertEqual(candidate["group_id"], "github:owner/repo")
        self.assertEqual(payload["sha256"], hashlib.sha256(content.content.encode()).hexdigest())
        self.assertNotIn("license_approved", payload)
        self.assertFalse(payload["training_eligible"])
        self.assertTrue(payload["review_only"])

    def test_candidate_rejects_mismatched_metadata_and_content(self):
        metadata = CodeVaultSourceMetadata.from_api(metadata_row())
        content = CodeVaultSourceContent.from_api(content_row(repository_name="other/repo"))
        with self.assertRaises(GaifiaError):
            to_codevault_candidate(metadata, content)

    def test_candidate_rejects_inconsistent_sha(self):
        metadata = CodeVaultSourceMetadata.from_api(metadata_row())
        content = CodeVaultSourceContent.from_api(content_row(sha="0" * 64))
        with self.assertRaises(GaifiaError):
            to_codevault_candidate(metadata, content)

    def test_listing_uses_documented_pagination_contract(self):
        api = CodeVaultAPI()
        payload = {
            "data": [metadata_row()],
            "pagination": {"next_offset": 1},
        }
        with patch("gaifia.codevault_read_api.CodeVaultAPI._get_json", return_value=payload) as request:
            page = api.list_source_files(query="python", platform="github", language="Python")
        self.assertEqual(page.next_offset, 1)
        self.assertEqual(page.records[0].source_file_id, "cv-file-1")
        self.assertEqual(request.call_args.args[0], "/source-files")

    def test_content_fetch_uses_primary_neon_route(self):
        api = CodeVaultAPI()
        with patch("gaifia.codevault_read_api.CodeVaultAPI._get_json", return_value={
            "data": content_row(), "meta": {"read_only": True, "database": "neon_postgresql"}
        }) as request:
            result = api.fetch_source_file("cv-file-1")
        self.assertEqual(result.database, "neon_postgresql")
        self.assertIn("/source-files/cv-file-1/content", request.call_args.args[0])

    def test_mirror_preview_can_be_read_but_not_promoted(self):
        api = CodeVaultAPI()
        preview = content_row(database="cloudflare_d1", content_truncated=True,
                              content_bytes=100, returned_bytes=len("print('hello')"))
        with patch("gaifia.codevault_read_api.CodeVaultAPI._get_json", return_value={"data": preview, "meta": {"read_only": True, "database": "cloudflare_d1"}}):
            mirror = api.fetch_mirror_content("cv-file-1")
        self.assertTrue(mirror.content_truncated)
        metadata = CodeVaultSourceMetadata.from_api(metadata_row())
        with self.assertRaises(GaifiaError):
            to_codevault_candidate(metadata, mirror)
        preview_candidate = to_codevault_candidate(metadata, mirror, allow_d1_preview=True)
        assert preview_candidate["content"]["training_eligible"] is False
        assert preview_candidate["content"]["content_truncated"] is True


if __name__ == "__main__":
    unittest.main()


def test_codevault_candidate_passes_g77_typed_candidate_contract():
    from gaifia.provider_curriculum import _validate_task
    metadata = CodeVaultSourceMetadata.from_api(metadata_row())
    content = CodeVaultSourceContent.from_api(content_row())
    candidate = to_codevault_candidate(metadata, content)
    assert _validate_task(candidate["content"]) is None
    assert candidate["content"]["training_eligible"] is False


def test_codevault_candidate_passes_g77_typed_candidate_contract():
    from gaifia.provider_curriculum import _validate_task
    metadata = CodeVaultSourceMetadata.from_api(metadata_row())
    content = CodeVaultSourceContent.from_api(content_row())
    candidate = to_codevault_candidate(metadata, content)
    assert _validate_task(candidate["content"]) is None


def test_complete_d1_mirror_content_requires_explicit_review_only_import():
    metadata = CodeVaultSourceMetadata.from_api(metadata_row())
    mirror = CodeVaultSourceContent.from_api(content_row(database="cloudflare_d1"))
    with __import__("pytest").raises(GaifiaError):
        to_codevault_candidate(metadata, mirror)
    candidate = to_codevault_candidate(metadata, mirror, allow_d1_preview=True)
    assert candidate["content"]["codevault_database"] == "cloudflare_d1"
    assert candidate["content"]["review_status"] == "pending"
    assert candidate["content"]["training_eligible"] is False
    assert candidate["content"]["review_only"] is True
    assert candidate["content"]["content_complete"] is True
