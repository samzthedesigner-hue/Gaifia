import json
import unittest
from unittest.mock import patch

from gaifia.core import GaifiaError
from gaifia.public_data_providers import (
    adapt_world_bank_observations, fetch_world_bank_indicator,
)


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode()
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self, limit=-1): return self.payload[:limit]


class WorldBankProviderTests(unittest.TestCase):
    def test_world_bank_fetch_pins_response_and_preserves_observations(self):
        payload = [
            {"page": 1, "pages": 1, "total": 2},
            [
                {"date": "2022", "value": "123.5", "unit": "current US$"},
                {"date": "2023", "value": None, "unit": ""},
            ],
        ]
        with patch("gaifia.public_data_providers.urlopen",
                   return_value=FakeResponse(payload)):
            snapshot = fetch_world_bank_indicator(
                "NGA", "NY.GDP.MKTP.CD", start_year=2022, end_year=2023,
            )
        self.assertEqual(len(snapshot["revision"]), 64)
        rows = adapt_world_bank_observations(snapshot)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["content"]["value"], 123.5)
        self.assertEqual(rows[0]["content"]["unit"], "current US$")
        self.assertEqual(rows[0]["content"]["task_type"], "geospatial_observation")

    def test_world_bank_refuses_partial_page_window(self):
        payload = [{"page": 1, "pages": 3, "total": 300}, []]
        with patch("gaifia.public_data_providers.urlopen",
                   return_value=FakeResponse(payload)):
            with self.assertRaisesRegex(GaifiaError, "page cap"):
                fetch_world_bank_indicator(
                    "NGA", "NY.GDP.MKTP.CD", start_year=2000, end_year=2020,
                    per_page=100, max_pages=1,
                )

    def test_world_bank_rejects_invalid_indicator(self):
        with self.assertRaises(GaifiaError):
            fetch_world_bank_indicator(
                "NGA", "../invalid", start_year=2000, end_year=2020,
            )


if __name__ == "__main__":
    unittest.main()
