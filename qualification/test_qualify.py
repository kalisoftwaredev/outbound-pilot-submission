"""Offline regression tests. Example records are invented and use reserved domains."""
import csv
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

from qualify import FIELDS, qualify


DAY = date(2026, 12, 6)


def fixture(**edits):
    record = {
        "domain": "fixture.example", "company": "Fixture", "hq_country": "US",
        "hq_city": "Boston, MA", "size_low": "51", "size_high": "200",
        "firmo_url": "https://directory.example/profile", "product_fit": "yes",
        "product_url": "https://fixture.example/product", "soc_url": "https://trust.fixture.example/reports",
        "soc_excerpt": "The SOC 2 Type II report is available on request.", "soc_context": "",
        "verified_on": "2026-12-06", "signal_type": "custom",
        "signal_fact": "Offers custom questionnaires.", "signal_url": "https://fixture.example/enterprise",
        "incumbent": "unknown", "contact_name": "", "contact_title": "", "contact_url": ""
    }
    return dict(record, **edits)


class QualificationTest(unittest.TestCase):
    def result(self, **changes):
        return qualify([fixture(**changes)], DAY)[0]

    def test_hard_and_incomplete_gates(self):
        cases = [
            ({"hq_country": "NL"}, "excluded"), ({"hq_country": "remote"}, "review"),
            ({"size_low":"10","size_high":"49"}, "excluded"),
            ({"size_low":"501","size_high":"1000"}, "excluded"),
            ({"size_low":"20","size_high":"99"}, "review"),
            ({"size_low":"201","size_high":"1000"}, "review"),
            ({"size_low":"50","size_high":"500"}, "qualified"),
            ({"size_high":"forty"}, "review"), ({"size_low":"42","size_high":"30"}, "review"),
            ({"product_fit":"no"}, "excluded"), ({"product_fit":"unknown"}, "review"),
            ({"firmo_url":""}, "review"), ({"signal_url":""}, "review"),
            ({"signal_type":"unsupported"}, "review"), ({"incumbent":"confirmed"}, "hold"),
            ({"verified_on":"2026-09-07"}, "qualified"), ({"verified_on":"2026-09-06"}, "review"),
            ({"verified_on":"2026-12-07"}, "review"), ({"verified_on":"20261206"}, "review")
        ]
        for change, expected in cases:
            with self.subTest(change=change):
                self.assertEqual(self.result(**change)["status"], expected)

    def test_evidence_controls(self):
        cases = [
            ({"soc_excerpt":"Completed a SOC 2 Type I report."}, "review"),
            ({"soc_excerpt":"SOC 2 Type III report available."}, "review"),
            ({"soc_excerpt":"SOC 2 Type II compliant."}, "review"),
            ({"soc_excerpt":"We are pursuing a SOC 2 Type II report."}, "review"),
            ({"soc_excerpt":"We do not have a SOC 2 Type II report."}, "review"),
            ({"soc_excerpt":"SOC 2 Type 2", "soc_context":"Audit reports available for download."}, "qualified"),
            ({"soc_url":"https://trust.fixture.example.impostor.example/docs"}, "review"),
            ({"soc_url":"https://fixture.example@impostor.example/docs"}, "review"),
            ({"soc_url":"file:///tmp/report"}, "review"),
            ({"soc_url":"https://fixture.example/report"}, "qualified")
        ]
        for change, expected in cases:
            with self.subTest(change=change):
                self.assertEqual(self.result(**change)["status"], expected)

    def test_duplicate_domains_hold_both_for_review(self):
        records = qualify([fixture(),fixture(domain="www.FIXTURE.example.")], DAY)
        self.assertTrue(all(r["status"] == "review" and r["rank"] == "" for r in records))

    def test_sort_reproducibility_and_contact_independence(self):
        records = [fixture(company="B",domain="b.example",soc_url="https://b.example/r"),
                   fixture(company="C",domain="c.example",soc_url="https://c.example/r", signal_type="review"),
                   fixture(company="A",domain="a.example",soc_url="https://a.example/r",contact_name="Jane")]
        output = qualify(records, DAY)
        self.assertEqual([r["company"] for r in output], ["A","B","C"])
        self.assertEqual([r["rank"] for r in output], [1,2,3])
        self.assertEqual(output[0]["contact_record"], "incomplete")
        self.assertEqual(qualify(records[::-1], DAY), output)

    def test_documented_responsibility_and_eligibility_outrank_custom(self):
        records = [fixture(company="A",domain="a.example",soc_url="https://a.example/r"),
                   fixture(company="Z",domain="z.example",soc_url="https://z.example/r",signal_type="policy")]
        first, second = qualify(records, DAY)
        self.assertEqual((first["company"],first["score"]), ("Z",4))
        self.assertEqual((second["company"],second["score"]), ("A",3))

    def test_cli_round_trip_and_safe_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            source, dest = folder / "in.csv", folder / "out.csv"
            with source.open("w",newline="",encoding="utf-8") as f:
                writer = csv.DictWriter(f,fieldnames=FIELDS)
                writer.writeheader()
                writer.writerow(fixture())
            cmd = [sys.executable, str(Path(__file__).with_name("qualify.py")),
                   str(source), str(dest), "--as-of", DAY.isoformat()]
            result = subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(result.returncode, 0)
            self.assertIn("1 qualified",result.stdout)
            with dest.open(newline="",encoding="utf-8") as f:
                self.assertEqual(next(csv.DictReader(f))["rank"], "1")
            previous = dest.read_bytes()
            source.write_text("wrong_header\nfoo\n",encoding="utf-8")
            self.assertEqual(subprocess.run(cmd,capture_output=True).returncode, 2)
            self.assertEqual(dest.read_bytes(), previous)


if __name__ == "__main__":
    unittest.main()
