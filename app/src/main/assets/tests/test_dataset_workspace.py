import unittest
from unittest.mock import patch

from gaifia.core import GaifiaError
from gaifia.dataset_workspace import (
    CodeVaultImportPage, CodeVaultReadOnlyClient, prepare_codevault_page,
    prepare_pasted_dataset,
)
from gaifia.codevault_read_api import (
    CodeVaultPage, CodeVaultSourceMetadata, CodeVaultSourceContent,
)


def cv_metadata(platform="github"):
    return CodeVaultSourceMetadata(
        "cv-file-1", platform, "owner/repo", "src/main.py", "main.py",
        "Python", 13, "a" * 40,
        "https://github.com/owner/repo/blob/main/src/main.py",
        "https://raw.githubusercontent.com/owner/repo/main/src/main.py",
    )


def cv_content(database="neon_postgresql", truncated=False):
    source = "print('hello')"
    return CodeVaultSourceContent(
        "cv-file-1", "github", "owner/repo", "src/main.py", "main.py",
        "Python", len(source.encode()), "a" * 40,
        "https://github.com/owner/repo/blob/main/src/main.py",
        "https://raw.githubusercontent.com/owner/repo/main/src/main.py",
        source, "utf-8", 9000 if truncated else len(source.encode()),
        len(source.encode()), truncated, database,
    )


class DatasetWorkspaceTests(unittest.TestCase):
    def test_plain_text_becomes_document_records(self):
        batch = prepare_pasted_dataset(
            "Photosynthesis converts light energy.\n\nPlants use chlorophyll.",
            dataset_name="biology notes", domain="biology",
            source_family_id="owner:biology-notes", format="text", language="en",
        )
        self.assertEqual(len(batch.rows), 2)
        self.assertEqual(batch.rows[0]["task_type"], "document_text")
        self.assertEqual(batch.rows[1]["language"], "en")
        self.assertEqual(batch.format, "text")

    def test_jsonl_preserves_typed_multimodal_manifest(self):
        row = {
            "task_type": "audio_transcription", "task_id": "audio-1",
            "audio_asset": "https://assets.example/audio/1.wav",
            "transcript": "hello there", "language": "en",
            "segments": [{"text": "hello there", "start_ms": 0, "end_ms": 800}],
        }
        batch = prepare_pasted_dataset(
            __import__("json").dumps(row), dataset_name="speech", domain="audio",
            source_family_id="dataset:speech", format="jsonl",
        )
        self.assertEqual(batch.rows[0]["audio_asset"], row["audio_asset"])

    def test_csv_preserves_tabular_rows_for_review(self):
        batch = prepare_pasted_dataset(
            "country,year,population\nNigeria,2024,220000000",
            dataset_name="population", domain="demography",
            source_family_id="owner:population", format="csv",
        )
        self.assertEqual(batch.rows[0]["country"], "Nigeria")
        self.assertEqual(batch.rows[0]["year"], "2024")

    def test_invalid_typed_task_is_rejected(self):
        with self.assertRaises(GaifiaError):
            prepare_pasted_dataset(
                '{"task_type":"audio_transcription","task_id":"bad"}',
                dataset_name="bad", domain="audio", source_family_id="bad", format="json",
            )

    def test_codevault_page_maps_to_pending_candidates_with_platform_provenance(self):
        source = "print('hello')"
        page = CodeVaultImportPage(({
            "provider": "github", "repository": "owner/repo", "path": "main.py",
            "language": "python", "source": source, "source_file_id": "cv-file-1",
            "source_reference": "https://codevault-edge.samzthedesigner.workers.dev/api/public/v1/source-files/cv-file-1/content",
            "source_database": "neon", "content_truncated": False,
        },), None, "codevault-public-api:1.1.0")
        batch = prepare_codevault_page(page, dataset_name="CodeVault export", domain="programming")
        row = batch.rows[0]
        self.assertEqual(row["task_type"], "code_artifact_candidate")
        self.assertEqual(row["provider"], "codevault")
        self.assertEqual(row["platform"], "github")
        self.assertEqual(row["review_status"], "pending")
        self.assertEqual(len(row["sha256"]), 64)
        self.assertNotIn("license_id", row)

    def test_codevault_bridge_requires_verified_public_api_host(self):
        with self.assertRaises(GaifiaError):
            CodeVaultReadOnlyClient("http://localhost:8000/api/public/v1")
        with self.assertRaises(GaifiaError):
            CodeVaultReadOnlyClient("https://example.com/api/public/v1")

    def test_codevault_client_uses_primary_neon_content_adapter(self):
        client = CodeVaultReadOnlyClient()
        metadata = cv_metadata()
        content = cv_content()
        with patch("gaifia.codevault_read_api.CodeVaultAPI.list_source_files",
                   return_value=CodeVaultPage((metadata,), 0, None)) as listing, \
             patch("gaifia.codevault_read_api.CodeVaultAPI.fetch_source_file",
                   return_value=content) as fetch:
            page = client.fetch_page(limit=1, query="python")
        self.assertEqual(len(page.records), 1)
        self.assertEqual(page.records[0]["source"], content.content)
        self.assertEqual(page.records[0]["provider"], "github")
        self.assertEqual(page.records[0]["source_database"], "neon")
        listing.assert_called_once()
        fetch.assert_called_once_with("cv-file-1")

    def test_codevault_client_reads_d1_mirror_separately_and_marks_truncation(self):
        client = CodeVaultReadOnlyClient()
        metadata = cv_metadata("codeberg")
        content = cv_content(database="cloudflare_d1", truncated=True)
        with patch("gaifia.codevault_read_api.CodeVaultAPI.list_source_files",
                   return_value=CodeVaultPage((metadata,), 0, None)), \
             patch("gaifia.codevault_read_api.CodeVaultAPI.fetch_mirror_content",
                   return_value=content) as fetch:
            page = client.fetch_page(limit=1, database="d1")
        self.assertTrue(page.records[0]["content_truncated"])
        self.assertEqual(page.records[0]["source_database"], "d1")
        fetch.assert_called_once_with("cv-file-1")

    def test_codevault_page_limit_and_database_are_bounded(self):
        client = CodeVaultReadOnlyClient()
        with self.assertRaises(GaifiaError):
            client.fetch_page(limit=11)
        with self.assertRaises(GaifiaError):
            client.fetch_page(database="other")


if __name__ == "__main__":
    unittest.main()
