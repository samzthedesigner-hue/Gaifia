"""Tests for bounded provider-side dataset streaming; no corpus downloads."""
import unittest
from unittest.mock import patch
from urllib.parse import urlparse, parse_qs

from gaifia.core import GaifiaError
from gaifia.remote_dataset_stream import (
    RemoteDatasetPin, RemoteStreamCheckpoint, stream_huggingface_rows,
    stream_huggingface_rows_resumable,
)


class FakeResponse:
    def __init__(self, payload):
        import json
        self.raw = json.dumps(payload).encode()
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self, size=-1): return self.raw[:size]


class RemoteDatasetStreamTests(unittest.TestCase):
    def setUp(self):
        self.pin = RemoteDatasetPin(
            "owner/sample", "a" * 40, "default", "train"
        )

    def test_revision_is_mandatory_and_immutable(self):
        with self.assertRaisesRegex(GaifiaError, "full 40-character"):
            RemoteDatasetPin("owner/sample", "main", "default", "train")

    def test_streams_small_pages_and_never_persists_corpus(self):
        calls = []
        def fake_open(request, timeout):
            url = request.full_url
            calls.append(url)
            if "huggingface.co/api/datasets/" in url:
                return FakeResponse({"sha": "a" * 40})
            query = parse_qs(urlparse(url).query)
            offset = int(query["offset"][0])
            rows = ([{"row": {"id": i}} for i in range(offset, min(offset + 2, 5))])
            return FakeResponse({"rows": rows, "num_rows_total": 5})
        with patch("gaifia.remote_dataset_stream.urlopen", side_effect=fake_open):
            items = list(stream_huggingface_rows(
                self.pin, max_records=5, page_size=2
            ))
        self.assertEqual([row["id"] for row, _ in items], [0, 1, 2, 3, 4])
        self.assertEqual(items[-1][1].pages_read, 3)
        self.assertFalse(items[-1][1].persisted_corpus)
        self.assertTrue(all("revision=" in url for url in calls if "/rows?" in url))

    def test_resume_starts_at_checkpoint_offset_without_replaying_prior_rows(self):
        calls = []
        def fake_open(request, timeout):
            url = request.full_url
            calls.append(url)
            if "huggingface.co/api/datasets/" in url:
                return FakeResponse({"sha": "a" * 40})
            query = parse_qs(urlparse(url).query)
            offset = int(query["offset"][0])
            rows = ([{"row": {"id": i}} for i in range(offset, min(offset + 2, 5))])
            return FakeResponse({"rows": rows, "num_rows_total": 5})
        with patch("gaifia.remote_dataset_stream.urlopen", side_effect=fake_open):
            items = list(stream_huggingface_rows(
                self.pin, max_records=3, page_size=2, start_offset=2
            ))
        self.assertEqual([row["id"] for row, _ in items], [2, 3, 4])
        self.assertEqual(items[0][1].next_offset, 3)
        self.assertEqual(items[-1][1].next_offset, 5)
        row_queries = [parse_qs(urlparse(url).query) for url in calls if "/rows?" in url]
        self.assertEqual(int(row_queries[0]["offset"][0]), 2)

    def test_rejects_negative_or_boolean_resume_offset(self):
        for offset in (-1, True):
            with self.assertRaisesRegex(GaifiaError, "start_offset"):
                list(stream_huggingface_rows(self.pin, start_offset=offset))

    def test_durable_checkpoint_resumes_without_persisting_rows(self):
        import tempfile
        from pathlib import Path
        calls = []
        def fake_open(request, timeout):
            url = request.full_url
            calls.append(url)
            if "huggingface.co/api/datasets/" in url:
                return FakeResponse({"sha": "a" * 40})
            query = parse_qs(urlparse(url).query)
            offset = int(query["offset"][0])
            rows = [{"row": {"id": i}} for i in range(offset, min(offset + 2, 5))]
            return FakeResponse({"rows": rows, "num_rows_total": 5})
        with tempfile.TemporaryDirectory() as folder:
            checkpoint = Path(folder) / "cursor.json"
            with patch("gaifia.remote_dataset_stream.urlopen", side_effect=fake_open):
                first = list(stream_huggingface_rows_resumable(
                    self.pin, checkpoint, max_records=2, page_size=2))
            saved = RemoteStreamCheckpoint.load(checkpoint, self.pin)
            self.assertEqual(saved.next_offset, 2)
            self.assertEqual(saved.rows_acknowledged, 2)
            with patch("gaifia.remote_dataset_stream.urlopen", side_effect=fake_open):
                second = list(stream_huggingface_rows_resumable(
                    self.pin, checkpoint, max_records=3, page_size=2))
            self.assertEqual([row["id"] for row, _ in first], [0, 1])
            self.assertEqual([row["id"] for row, _ in second], [2, 3, 4])
            final = RemoteStreamCheckpoint.load(checkpoint, self.pin)
            self.assertEqual(final.next_offset, 5)
            self.assertEqual(final.rows_acknowledged, 5)
            import json
            self.assertNotIn("rows", json.loads(checkpoint.read_text(encoding="utf-8")))
            self.assertNotIn("row", json.loads(checkpoint.read_text(encoding="utf-8")) )

    def test_checkpoint_rejects_tampering_and_wrong_pin(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "cursor.json"
            RemoteStreamCheckpoint(self.pin, 2, 2).save(path)
            text = path.read_text(encoding="utf-8").replace('"next_offset":2', '"next_offset":3')
            path.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(GaifiaError, "integrity"):
                RemoteStreamCheckpoint.load(path, self.pin)
            RemoteStreamCheckpoint(self.pin, 2, 2).save(path)
            other = RemoteDatasetPin("owner/other", "a" * 40, "default", "train")
            with self.assertRaisesRegex(GaifiaError, "different dataset pin"):
                RemoteStreamCheckpoint.load(path, other)

    def test_optional_token_authorizes_revision_and_row_requests_without_public_cache(self):
        headers = []
        def fake_open(request, timeout):
            headers.append((
                request.get_header("Authorization"),
                request.get_header("Cache-control"),
            ))
            if "huggingface.co/api/datasets/" in request.full_url:
                return FakeResponse({"sha": "a" * 40})
            return FakeResponse({"rows": [{"row": {"id": 1}}], "num_rows_total": 1})
        with patch("gaifia.remote_dataset_stream.urlopen", side_effect=fake_open):
            rows = list(stream_huggingface_rows(
                self.pin, max_records=1, token="hf_test_secret"
            ))
        self.assertEqual(rows[0][0]["id"], 1)
        self.assertEqual(headers, [
            ("Bearer hf_test_secret", None),
            ("Bearer hf_test_secret", None),
        ])

    def test_rejects_oversized_page_size(self):
        with self.assertRaisesRegex(GaifiaError, "100-row"):
            list(stream_huggingface_rows(self.pin, page_size=101))

    def test_rejects_bad_row_envelope(self):
        def fake_open(request, timeout):
            if "huggingface.co/api/datasets/" in request.full_url:
                return FakeResponse({"sha": "a" * 40})
            return FakeResponse({"rows": [{"wrong": {}}], "num_rows_total": 1})
        with patch("gaifia.remote_dataset_stream.urlopen", side_effect=fake_open):
            with self.assertRaisesRegex(GaifiaError, "malformed row"):
                list(stream_huggingface_rows(self.pin, max_records=1))

    def test_revision_mismatch_stops_before_rows(self):
        calls = []
        def fake_open(request, timeout):
            calls.append(request.full_url)
            return FakeResponse({"sha": "b" * 40})
        with patch("gaifia.remote_dataset_stream.urlopen", side_effect=fake_open):
            with self.assertRaisesRegex(GaifiaError, "did not match"):
                list(stream_huggingface_rows(self.pin, max_records=1))
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()


    def test_huggingface_search_discovers_metadata_without_fetching_dataset_files(self):
        from gaifia.remote_dataset_stream import search_huggingface_datasets
        def fake_open(request, timeout):
            self.assertIn("/api/datasets?", request.full_url)
            self.assertIn("search=audio", request.full_url)
            return FakeResponse([
                {"id": "owner/audio-corpus", "sha": "b" * 40,
                 "cardData": {"license": "CC-BY-4.0"},
                 "tags": ["task_categories:automatic-speech-recognition"],
                 "gated": False, "private": False},
                {"id": "owner/private-corpus", "sha": "c" * 40,
                 "cardData": {}, "gated": True, "private": False},
            ])
        with patch("gaifia.remote_dataset_stream.urlopen", side_effect=fake_open):
            rows = search_huggingface_datasets("audio", limit=10)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["license_id"], "CC-BY-4.0")
        self.assertEqual(rows[1]["gated"], True)
        self.assertEqual(rows[0]["revision"], "b" * 40)


    def test_huggingface_domain_discovery_uses_domain_terms_and_deduplicates(self):
        from gaifia.remote_dataset_stream import search_huggingface_domain
        calls = []
        def fake_open(request, timeout):
            calls.append(request.full_url)
            return FakeResponse([
                {"id": "owner/poetry-a", "sha": "a" * 40,
                 "cardData": {"license": "CC0-1.0"}, "tags": []},
                {"id": "owner/poetry-b", "sha": "b" * 40,
                 "cardData": {"license": "MIT"}, "tags": []},
            ])
        with patch("gaifia.remote_dataset_stream.urlopen", side_effect=fake_open):
            rows = search_huggingface_domain("poetry", limit=3)
        self.assertEqual(len(rows), 2)
        self.assertEqual(len(calls), 2)
        self.assertTrue(all("search=" in url for url in calls))
        with self.assertRaises(GaifiaError):
            search_huggingface_domain("unsupported-domain")


    def test_expanded_domain_search_reaches_nontraditional_domains(self):
        from gaifia.remote_dataset_stream import _HF_DOMAIN_TERMS
        for domain in ("law", "finance", "agriculture", "cybersecurity",
                       "multilingual", "philosophy", "robotics"):
            self.assertIn(domain, _HF_DOMAIN_TERMS)


    def test_all_hf_domain_terms_are_nonempty_tuples_not_character_iterables(self):
        from gaifia.remote_dataset_stream import _HF_DOMAIN_TERMS
        self.assertGreaterEqual(len(_HF_DOMAIN_TERMS), 65)
        for domain, terms in _HF_DOMAIN_TERMS.items():
            with self.subTest(domain=domain):
                self.assertIsInstance(terms, tuple)
                self.assertTrue(terms)
                self.assertTrue(all(isinstance(term, str) and term.strip() for term in terms))

    def test_registry_domain_names_have_huggingface_discovery_routes(self):
        from gaifia.dataset_provider_registry import provider_domains
        from gaifia.remote_dataset_stream import _HF_DOMAIN_TERMS
        self.assertTrue(set(provider_domains()).issubset(set(_HF_DOMAIN_TERMS)))
