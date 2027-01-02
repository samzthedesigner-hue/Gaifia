import unittest

from gaifia.core import GaifiaError
from gaifia.dataset_workspace import (
    CodeVaultImportPage, CodeVaultReadOnlyClient, prepare_codevault_page,
    prepare_pasted_dataset,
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

    def test_codevault_page_maps_to_review_only_candidates_without_inventing_license(self):
        source = "print('hello')\\n"
        page = CodeVaultImportPage(({
            "provider": "github", "repository": "owner/repo", "path": "main.py",
            "language": "python", "source": source,
            "source_file_id": "12345678-1234-1234-1234-123456789abc",
            "source_reference": "https://codevault-edge.samzthedesigner.workers.dev/api/public/v1/source-files/12345678-1234-1234-1234-123456789abc/content",
        },), None, "codevault-public-api:1.1.0")
        batch = prepare_codevault_page(page, dataset_name="CodeVault export", domain="programming")
        self.assertEqual(batch.rows[0]["task_type"], "code_artifact_candidate")
        self.assertEqual(batch.rows[0]["provider"], "github")
        self.assertEqual(batch.rows[0]["review_status"], "pending")
        self.assertEqual(len(batch.rows[0]["sha256"]), 64)
        self.assertNotIn("license_id", batch.rows[0])

    def test_codevault_bridge_requires_the_verified_public_api_host(self):
        with self.assertRaises(GaifiaError):
            CodeVaultReadOnlyClient("http://localhost:8000/api/public/v1")
        with self.assertRaises(GaifiaError):
            CodeVaultReadOnlyClient("https://example.com/api/public/v1")

    def test_codevault_client_reads_public_api_metadata_then_content(self):
        import json
        from unittest.mock import patch

        source = "print('hello')\\n"
        file_id = "12345678-1234-1234-1234-123456789abc"
        responses = [
            {"data": [{
                "id": file_id, "platform": "github", "repository_name": "owner/repo",
                "path": "main.py", "filename": "main.py", "language": "Python",
                "extension": ".py", "size_bytes": len(source), "sha": "a" * 40,
            }], "pagination": {"limit": 1, "offset": 0, "has_more": False, "next_offset": None}},
            {"data": {"content": source, "content_truncated": False},
             "meta": {"read_only": True, "api_version": "1.1.0"}},
        ]

        class Response:
            status = 200
            def __init__(self, payload): self.raw = json.dumps(payload).encode()
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, size=-1): return self.raw[:size]

        calls = []
        def fake_open(request, timeout):
            calls.append(request.full_url)
            return Response(responses.pop(0))

        client = CodeVaultReadOnlyClient()
        with patch("gaifia.dataset_workspace.urllib.request.urlopen", side_effect=fake_open):
            page = client.fetch_page(limit=1)
        self.assertEqual(len(page.records), 1)
        self.assertIn("/api/public/v1/source-files?", calls[0])
        self.assertIn("/source-files/" + file_id + "/content", calls[1])
        self.assertEqual(page.records[0]["source"], source)
        self.assertEqual(page.records[0]["provider"], "github")

    def test_codevault_page_limit_is_bounded(self):
        client = CodeVaultReadOnlyClient()
        with self.assertRaises(GaifiaError):
            client.fetch_page(limit=11)


if __name__ == "__main__":
    unittest.main()


    def test_codevault_client_can_read_the_d1_mirror_separately(self):
        import json
        from unittest.mock import patch

        file_id = "12345678-1234-1234-1234-123456789abc"
        responses = [
            {"data": [{
                "id": file_id, "platform": "codeberg", "repository_name": "owner/repo",
                "path": "src/main.py", "filename": "main.py", "language": "Python",
                "extension": ".py", "size_bytes": 20, "sha": "b" * 40,
            }], "pagination": {"limit": 1, "offset": 0, "has_more": False, "next_offset": None}},
            {"data": {"content": "print('d1')", "content_truncated": False},
             "meta": {"read_only": True, "api_version": "1.1.0", "database": "cloudflare_d1"}},
        ]

        class Response:
            status = 200
            def __init__(self, payload): self.raw = json.dumps(payload).encode()
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, size=-1): return self.raw[:size]

        calls = []
        def fake_open(request, timeout):
            calls.append(request.full_url)
            return Response(responses.pop(0))

        with patch("gaifia.dataset_workspace.urllib.request.urlopen", side_effect=fake_open):
            page = CodeVaultReadOnlyClient().fetch_page(limit=1, database="d1")
        self.assertIn("/mirror/source-files/" + file_id + "/content", calls[1])
        self.assertEqual(page.records[0]["source_database"], "d1")

    def test_codevault_client_rejects_unknown_database(self):
        with self.assertRaises(GaifiaError):
            CodeVaultReadOnlyClient().fetch_page(database="other")
