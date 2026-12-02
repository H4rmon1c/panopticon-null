#!/usr/bin/env python3
"""Regression checks for the first-lookback shortlist and permission discipline."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHORTLIST = ROOT / "data/colorado-inventory/lookback-shortlist.json"
SCRIPT = ROOT / "scripts/co_inventory_statewide/build_lookback_shortlist.py"


class Tests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(SHORTLIST.read_text(encoding="utf-8"))

    def test_nothing_is_treated_as_permitted(self):
        self.assertEqual(self.report["summary"]["permitted_sources"], 0)
        self.assertEqual(self.report["status"]["search_coverage_state"], "not_established")
        self.assertEqual(self.report["status"]["bodies_with_completed_lookback"], 0)
        self.assertEqual(self.report["status"]["bodies_with_measured_interval"], 0)
        for candidate in self.report["candidates"]:
            self.assertFalse(candidate["policy_reviewed"])
            self.assertEqual(candidate["permission_state"], "owner_attestation_required")

    def test_candidates_keep_body_bindings_and_shapes(self):
        ids = [candidate["source_id"] for candidate in self.report["candidates"]]
        self.assertEqual(len(ids), len(set(ids)))
        bound = {body["id"] for candidate in self.report["candidates"] for body in candidate["body_bindings"]}
        self.assertGreaterEqual(len(bound), 30)
        for candidate in self.report["candidates"]:
            self.assertIn(candidate["shape"], {"likely_index", "single_record", "calendar_not_meeting_index",
                                               "blocked_page", "enumerated_meetings"})
            self.assertTrue(candidate["blocker"])
            self.assertTrue(candidate["stage"])

    def test_school_stages_are_distinct(self):
        summary = self.report["summary"]
        self.assertEqual(summary["school_meeting_indexes"], 0)
        self.assertEqual(summary["school_district_calendars"], 4)
        self.assertEqual(summary["school_blocked_pages"], 1)
        self.assertEqual(summary["school_enumerated_meetings"], 2)
        self.assertEqual(summary["documents_screened"], 0)
        dolores = [c for c in self.report["candidates"]
                   if c.get("body_bindings") and c["body_bindings"][0]["id"] == "us-co-school-0803390"]
        self.assertEqual(len(dolores), 1)
        self.assertEqual(dolores[0]["observed_meetings"], 53)
        self.assertEqual(dolores[0]["stage"], "meetings_enumerated_not_screened")

    def test_measurement_protocol_is_complete(self):
        fields = self.report["measurement_protocol"]["fields"]
        for required in ("body_id", "source_id", "body_months_covered", "complete_interval", "missing_packets"):
            self.assertIn(required, fields)
        self.assertEqual(self.report["measurement_protocol"]["state"], "blocked_no_reviewed_source")

    def test_shortlist_check_passes(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "--check"],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("lookback shortlist is current", result.stdout)


if __name__ == "__main__":
    unittest.main()
