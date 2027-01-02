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

    def test_codevault_page_maps_to_inert_code_artifacts(self):
        source = "print('hello')\n"
        page = CodeVaultImportPage(({
            "provider": "github", "repository": "owner/repo", "path": "main.py",
            "revision": "a" * 40, "license_id": "MIT", "language": "python",
            "source": source,
        },), None, "d" * 40)
        batch = prepare_codevault_page(page, dataset_name="CodeVault export", domain="programming")
        self.assertEqual(batch.rows[0]["task_type"], "code_artifact")
        self.assertEqual(batch.rows[0]["provider"], "github")
        self.assertEqual(len(batch.rows[0]["sha256"]), 64)

    def test_codevault_bridge_requires_https(self):
        with self.assertRaises(GaifiaError):
            CodeVaultReadOnlyClient("http://localhost:8000/datasets")

    def test_oversized_page_limit_rejected(self):
        client = CodeVaultReadOnlyClient("https://codevault.example/api/gaifia/datasets")
        with self.assertRaises(GaifiaError):
            client.fetch_page(limit=501)


if __name__ == "__main__":
    unittest.main()
