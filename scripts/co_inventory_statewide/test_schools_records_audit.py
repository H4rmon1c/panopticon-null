#!/usr/bin/env python3
"""Regression checks for the school-district records-endpoint evidence."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AUDIT = ROOT / "fixtures/co-inventory/statewide/school-records-audit.json"
SCRIPT = ROOT / "scripts/co_inventory_statewide/schools_records_audit.py"
CONFIG = ROOT / "configs/states/co-school-websites.v1.json"
STATES = {"verified_index", "verified_record_page", "index_candidate", "document_candidate",
          "official_page_only", "skipped_robots", "skipped_http_only", "unreachable", "not_html"}


class Tests(unittest.TestCase):
    def setUp(self):
        self.audit = json.loads(AUDIT.read_text(encoding="utf-8"))
        self.rows = self.audit["rows"]
        self.config = json.loads(CONFIG.read_text(encoding="utf-8"))

    def test_rows_reference_the_reconciled_roster(self):
        refs = {row["jurisdiction_ref"] for row in self.config["school_districts"]}
        ids = [row["jurisdiction_ref"] for row in self.rows]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(set(ids) <= refs)
        for row in self.rows:
            self.assertIn(row["state"], STATES, row["jurisdiction_ref"])
            if row["state"] in ("verified_index", "verified_record_page"):
                endpoint = row["endpoint"]
                self.assertTrue(endpoint["url"].startswith("https://"))
                self.assertEqual(endpoint["http"], "200")
                self.assertRegex(endpoint["sha256"], r"^sha256:[0-9a-f]{64}$")

    def test_totals_match_rows(self):
        from collections import Counter
        states = Counter(row["state"] for row in self.rows)
        totals = self.audit["totals"]
        self.assertEqual(totals["pages_audited"], len(self.rows))
        self.assertEqual(totals["verified_indexes"], states.get("verified_index", 0))
        self.assertEqual(totals["verified_meeting_pages"], states.get("verified_record_page", 0))
        self.assertEqual(totals["http_only_skipped"], states.get("skipped_http_only", 0))
        self.assertEqual(totals["robots_skipped"], states.get("skipped_robots", 0))

    def test_fixture_check_passes(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "--check"],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("fixture is consistent", result.stdout)


if __name__ == "__main__":
    unittest.main()
