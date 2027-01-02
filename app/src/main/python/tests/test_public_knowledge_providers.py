import json
import unittest
from unittest.mock import patch

from gaifia.core import GaifiaError
from gaifia.public_knowledge_providers import (
    adapt_wikidata_entity, adapt_wikipedia_page,
    fetch_wikidata_entity, fetch_wikipedia_page,
)


class PublicKnowledgeProviderTests(unittest.TestCase):
    def test_wikidata_entity_conversion_preserves_references_and_qualifiers(self):
        entity = {
            "id": "Q42",
            "labels": {"en": {"value": "Douglas Adams"}},
            "claims": {
                "P19": [{
                    "id": "Q42$statement1", "rank": "normal",
                    "mainsnak": {"snaktype": "value", "datavalue": {"value": {"id": "Q350"}}},
                    "qualifiers": {"P580": [{"datavalue": {"value": "+1952-03-11T00:00:00Z"}}]},
                    "references": [
                        {"snaks": {"P248": [
                            {"datavalue": {"value": {"id": "Q123"}}}
                        ]}}
                    ],
                }],
                "P999": [{
                    "id": "Q42$unreferenced",
                    "mainsnak": {"snaktype": "value", "datavalue": {"value": "ignored"}},
                    "references": [],
                }],
            },
        }
        snapshot = {"provider": "wikidata", "qid": "Q42", "entity": entity}
        rows = adapt_wikidata_entity(snapshot)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["content"]["task_type"], "fact_assertion")
        self.assertEqual(rows[0]["content"]["subject"], "Douglas Adams")
        self.assertIn("P580", rows[0]["content"]["qualifiers"]["wikidata_qualifiers"])
        self.assertIn("claim-Q42$statement1", rows[0]["content"]["source_reference"])

    def test_wikipedia_page_adapter_preserves_exact_revision_and_source(self):
        snapshot = {
            "provider": "wikipedia", "page_id": 123, "revision_id": 456,
            "text": "Revision-pinned encyclopaedia text.",
            "source_reference": "https://en.wikipedia.org/w/index.php?oldid=456",
        }
        row = adapt_wikipedia_page(snapshot)
        self.assertEqual(row["content"]["task_type"], "document_text")
        self.assertIn("oldid=456", row["content"]["source_reference"])

    def test_wikidata_fetch_hashes_immutable_response(self):
        body = json.dumps({"entities": {"Q42": {"id": "Q42", "claims": {}}}}).encode()
        with patch("gaifia.public_knowledge_providers._get_json",
                   return_value=({"entities": {"Q42": {"id": "Q42", "claims": {}}}}, body)):
            result = fetch_wikidata_entity("Q42")
        self.assertEqual(len(result["revision"]), 64)
        self.assertEqual(result["license_id"], "CC0-1.0")

    def test_invalid_wikidata_identifier_fails_closed(self):
        with self.assertRaises(GaifiaError):
            fetch_wikidata_entity("not-a-qid")


if __name__ == "__main__":
    unittest.main()
