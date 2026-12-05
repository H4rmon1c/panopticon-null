#!/usr/bin/env python3
"""Regression checks for the DOLA type reconciliation and candidate classes."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "data/colorado-inventory/dola-type-reconciliation.json"
SCRIPT = ROOT / "scripts/co_inventory_statewide/dola_type_reconcile.py"
RAW = ROOT / "web/panopticon-terminal/geography/source-archives/dola_districts.json"
CLASSIFICATION = ROOT / "fixtures/co-inventory/statewide/dola-lgtype-classification.json"


class Tests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_text(encoding="utf-8"))
        self.raw = json.loads(RAW.read_text(encoding="utf-8"))
        self.codes = {row["code"]: row for row in json.loads(CLASSIFICATION.read_text(encoding="utf-8"))["codes"]}

    def test_historical_counts_never_used_as_current(self):
        self.assertFalse(self.report["classification_source"]["historical_counts_used_for_current_coverage"])
        self.assertEqual(self.report["totals"]["dola_rows"], len(self.raw))
        self.assertNotEqual(self.report["totals"]["dola_rows"], sum(row["count_2010"] for row in self.codes.values()))

    def test_every_present_type_is_classified_or_explicitly_unclassified(self):
        for row in self.report["by_type"]:
            self.assertEqual(row["classified"], row["lg_type_id"] in self.codes, row["lg_type_id"])
            if not row["classified"]:
                self.assertEqual(row["entity_type"], "unclassified")
        unclassified_names = {(row["lgid"], row["name"]) for row in self.raw
                              if (row.get("name") or "").strip() and int(float(row["lgtype_id"])) not in self.codes}
        self.assertEqual(self.report["totals"]["unclassified_rows"], len(unclassified_names))

    def test_authority_candidates_add_no_bodies(self):
        group = self.report["authority_and_intergovernmental"]
        self.assertEqual(self.report["totals"]["bodies_added"], 0)
        self.assertEqual(self.report["status"]["authority_register_state"], "candidate_rows_only; no denominator adopted")
        self.assertTrue(group["candidate_rows"])
        for row in group["candidate_rows"]:
            self.assertIn(row["lg_type_id"], group["authority_codes"] + group["intergovernmental_or_regional_codes"])
            self.assertIs(row["body_added"], False)

    def test_geography_relation_does_not_sum_populations(self):
        relation = self.report["geography_relation"]
        self.assertEqual(relation["identity_id_overlap_between_institutional_and_geography"], 0)
        self.assertEqual(relation["geography_rows"], 4111)
        self.assertEqual(relation["institutional_body_records"], 345)
        self.assertEqual(relation["dola_rows_mapped_to_geography"] + relation["dola_rows_not_in_geography"] + 40,
                         self.report["totals"]["dola_rows"])

    def test_report_check_passes(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "--check"],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("DOLA type reconciliation is current", result.stdout)


if __name__ == "__main__":
    unittest.main()
