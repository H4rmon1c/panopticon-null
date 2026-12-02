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
        self.assertGreaterEqual(len(bound), 28)
        for candidate in self.report["candidates"]:
            self.assertIn(candidate["shape"], {"likely_index", "single_record"})
            self.assertTrue(candidate["blocker"])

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
