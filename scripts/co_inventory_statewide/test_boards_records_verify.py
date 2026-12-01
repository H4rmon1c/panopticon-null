#!/usr/bin/env python3
"""Regression checks for the board records-endpoint verification evidence."""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/co_inventory_statewide"))
import boards_directory  # noqa: E402

AUDIT = ROOT / "fixtures/co-inventory/statewide/records-audit.json"
VERIFY = ROOT / "scripts/co_inventory_statewide/boards_records_verify.py"
STATES = {"index_candidate", "official_page_only", "skipped_robots",
          "verified_index", "verified_record_page", "document_candidate"}


class Tests(unittest.TestCase):
    def setUp(self):
        self.audit = json.loads(AUDIT.read_text(encoding="utf-8"))
        self.rows = self.audit["rows"]

    def test_evidence_rows_are_consistent(self):
        ids = [row["id"] for row in self.rows]
        self.assertEqual(len(ids), len(set(ids)))
        for row in self.rows:
            self.assertIn(row["state"], STATES, row["id"])
            self.assertGreaterEqual(row.get("records_link_count", 0), len(row.get("records_links", [])), row["id"])
            if row["state"] in ("verified_index", "verified_record_page"):
                endpoint = row["endpoint"]
                self.assertTrue(endpoint["url"].startswith("https://"), row["id"])
                self.assertEqual(endpoint["http"], "200", row["id"])
                self.assertRegex(endpoint["sha256"], r"^sha256:[0-9a-f]{64}$")

    def test_builder_reports_verified_endpoints_consistently(self):
        report = boards_directory.build()
        verified = [row for row in self.rows if row["state"] in ("verified_index", "verified_record_page")]
        self.assertEqual(report["totals"]["records_endpoints_verified"],
                         sum(1 for row in self.rows if row["state"] == "verified_index"))
        self.assertEqual(report["totals"]["records_meeting_pages_verified"],
                         sum(1 for row in self.rows if row["state"] == "verified_record_page"))
        self.assertEqual(report["totals"]["records_pages_audited"], len(self.rows))
        by_id = {body["id"]: body for body in report["bodies"]}
        for row in verified:
            body = by_id[row["id"]]
            self.assertEqual(body["records_endpoint_state"], row["state"])
            self.assertEqual(body["records_endpoint_url"], row["endpoint"]["url"])
            self.assertRegex(body["records_endpoint_sha256"], r"^sha256:[0-9a-f]{64}$")

    def test_parent_evidence_is_official_and_complete(self):
        report = boards_directory.build()
        by_id = {body["id"]: body for body in report["bodies"]}
        linked = [row for row in self.rows if row.get("parent")]
        self.assertTrue(linked, "expected at least one title-evidenced parent link")
        for row in linked:
            parent = row["parent"]
            self.assertTrue(parent["id"].startswith("us-co-state-"))
            self.assertTrue(parent["evidence_url"].startswith("https://"))
            self.assertRegex(parent["evidence_sha256"], r"^sha256:[0-9a-f]{64}$")
            self.assertTrue(parent["title"])
            body = by_id[row["id"]]
            self.assertEqual(body["parent_id"], parent["id"])
            # Host-derived linkage is preferred where it exists; otherwise the
            # official title evidence is projected into the body record.
            if body["parent_link_state"] == "official_page_title":
                self.assertEqual(body["parent_evidence"]["url"], parent["evidence_url"])

    def test_verification_fixture_check_passes(self):
        result = subprocess.run([sys.executable, str(VERIFY), "--check"],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("fixture is consistent", result.stdout)


if __name__ == "__main__":
    unittest.main()
