import copy
import json
import unittest
from pathlib import Path

from phichronos.roddenberry import audit

DATA = Path(__file__).resolve().parents[1] / "docs" / "roddenberry_ledger.json"


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.ledger = json.loads(DATA.read_text(encoding="utf-8"))

    def test_fixture(self):
        records = {r["id"]: r for r in audit(self.ledger)["records"]}
        self.assertEqual(len(records), 9)
        self.assertEqual(records["R01"]["chronology"], "PRE-NINE")
        self.assertEqual(records["R06"]["chronology"], "OVERLAP")
        self.assertEqual(records["R07"]["chronology"], "UNKNOWN")
        self.assertEqual(records["R07"]["status"], "hypothesis")
        self.assertEqual(records["R04"]["source_groups"], ["nine_publications"])

    def test_deterministic(self):
        expected = audit(self.ledger)
        self.ledger["claims"].reverse()
        self.ledger["sources"].reverse()
        self.assertEqual(audit(self.ledger), expected)

    def test_post_and_boundary(self):
        row = self.ledger["claims"][0]
        row.update(start="1980-01-01", end="1980-01-01")
        self.assertEqual(audit(self.ledger)["records"][0]["chronology"], "POST-NINE")
        row.update(start="1969-12-31", end="1970-01-01")
        self.assertEqual(audit(self.ledger)["records"][0]["chronology"], "OVERLAP")

    def test_missing_and_invalid_dates(self):
        for start, end in [(None, "1964-01-01"), ("1964-02-30", "1964-03-01"),
                           ("1964-02-02", "1964-02-01"), ("19640311", "1964-03-11")]:
            with self.subTest(start=start, end=end):
                ledger = copy.deepcopy(self.ledger)
                ledger["claims"][0].update(start=start, end=end)
                with self.assertRaises(ValueError):
                    audit(ledger)

    def test_dangling_and_duplicate_sources(self):
        for refs in [["missing"], ["S02", "S02"], []]:
            with self.subTest(refs=refs):
                ledger = copy.deepcopy(self.ledger)
                ledger["claims"][0]["sources"] = refs
                with self.assertRaises(ValueError):
                    audit(ledger)

    def test_duplicate_ids(self):
        self.ledger["claims"].append(copy.deepcopy(self.ledger["claims"][0]))
        with self.assertRaises(ValueError):
            audit(self.ledger)

    def test_no_promotion_from_testimony(self):
        self.ledger["claims"][3]["status"] = "documented"
        with self.assertRaises(ValueError):
            audit(self.ledger)

    def test_invalid_source_url(self):
        self.ledger["sources"][0]["url"] = "http://example.org"
        with self.assertRaises(ValueError):
            audit(self.ledger)

    def test_schema_and_status(self):
        for key, value in [("schema", True), ("schema", 2)]:
            ledger = copy.deepcopy(self.ledger)
            ledger[key] = value
            with self.assertRaises(ValueError):
                audit(ledger)
        self.ledger["claims"][0]["status"] = "proven"
        with self.assertRaises(ValueError):
            audit(self.ledger)
