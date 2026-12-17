#!/usr/bin/env python3
"""Regression checks for the durable public-body coverage queue."""
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from co_inventory_statewide.build_public_body_queue import build  # noqa: E402

QUEUE = ROOT / "data/colorado-inventory/public-body-work-queue.v1.json"


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(QUEUE.read_text(encoding="utf-8"))
        cls.atlas = json.loads((ROOT / "data/colorado-inventory/atlas-coverage.v1.json").read_text(encoding="utf-8"))

    def test_queue_is_unique_and_covers_every_register_row(self):
        ids = [body["id"] for body in self.report["bodies"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(self.report["schema_version"], "pnull-public-body-work-queue-v1")
        self.assertEqual(self.report["totals"]["bodies"], 4481)
        self.assertEqual({body["id"] for body in self.atlas["bodies"]} - set(ids), set())
        self.assertEqual(len(ids), self.report["totals"]["bodies"])
        self.assertEqual(self.report["totals"]["register_rows"], sum(self.report["totals"]["by_register"].values()))

    def test_directory_presence_never_becomes_coverage(self):
        fresh = build()
        for body in fresh["bodies"]:
            self.assertIsNone(body["automated"])
            self.assertEqual(body["verified"]["published_decisions"], body["verified"]["published_decisions"])
        self.assertEqual(fresh["totals"]["bodies_with_automated_collection"], 0)
        self.assertEqual(fresh["totals"]["automated_decisions_published"], 0)
        self.assertEqual(fresh["totals"]["bodies_with_complete_24_month_lookback"], 0)
        self.assertNotIn("coverage_state", json.dumps(fresh["totals"]).lower())

    def test_missing_websites_and_shared_hosts_are_explicit(self):
        missing = [body for body in self.report["bodies"] if not body["website"]]
        self.assertEqual(len(missing), self.report["totals"]["bodies_without_website"])
        self.assertGreater(len(missing), 2500)
        for body in missing:
            self.assertEqual(body["website_state"], "missing_in_inventories")
            self.assertIn(body["queue_state"], {"website_missing", "identity_or_status_unresolved",
                                               "official_records_endpoint_known", "automated_collection_started",
                                               "automated_policy_allowed_index_pending", "blocked_source_access"})
        shared = [body for body in self.report["bodies"] if body["shared_host"]]
        self.assertEqual(len(shared), self.report["totals"]["shared_host_bodies"])
        self.assertGreater(len(shared), 100)
        for body in shared:
            self.assertGreater(body["shared_host_count"], 1)
            self.assertTrue(any(flag["kind"] == "shared_host" for flag in body["identity_flags"]))

    def test_inactive_dissolved_and_duplicate_identity_flags_are_kept(self):
        unresolved = [body for body in self.report["bodies"] if body["status"] != "active"]
        self.assertEqual(len(unresolved), self.report["totals"]["identity_or_status_unresolved"])
        self.assertGreater(len(unresolved), 0)
        self.assertTrue(any(flag["kind"] == "duplicate_name_group" for body in self.report["bodies"]
                            for flag in body["identity_flags"]))
        self.assertTrue(any(body["status"] == "inactive" and body["inactive_basis"]
                            for body in unresolved))
        for body in unresolved:
            self.assertEqual(body["queue_state"], "identity_or_status_unresolved")
            self.assertTrue(body["next_action"])

    def test_released_decisions_are_counted_separately_from_automation(self):
        released = sum(body["verified"]["published_decisions"] for body in self.report["bodies"])
        self.assertEqual(released, 5)
        self.assertEqual(self.report["totals"]["bodies_with_verified_released_decisions"], 4)
        self.assertEqual(sum((body.get("automated") or {}).get("decisions_published", 0)
                             for body in self.report["bodies"]),
                         self.report["totals"]["automated_decisions_published"])

    def test_work_queue_keeps_register_provenance_and_future_collection_order(self):
        for body in self.report["bodies"]:
            self.assertTrue(body["registers"])
            self.assertTrue(body["queue_state"])
            self.assertTrue(body["next_action"])
            self.assertIn(body["priority"], (1, 2, 3, 4, 5))
        self.assertTrue(self.report["next_batch"])
        self.assertEqual(len(self.report["next_batch"]), len(set(self.report["next_batch"])))
        self.assertTrue(all(body["queue_state"] for body in self.report["bodies"]))
        states = Counter(body["queue_state"] for body in self.report["bodies"])
        self.assertEqual(states["identity_or_status_unresolved"],
                         self.report["totals"]["identity_or_status_unresolved"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
