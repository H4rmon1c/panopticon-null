#!/usr/bin/env python3
"""Regression checks for the board owner review packet and failure triage."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKET = ROOT / "data/colorado-inventory/board-records-review-packet.json"
SCRIPT = ROOT / "scripts/co_inventory_statewide/build_board_review_packet.py"
BOARDS = ROOT / "data/colorado-inventory/boards-directory.json"


class Tests(unittest.TestCase):
    def setUp(self):
        self.packet = json.loads(PACKET.read_text(encoding="utf-8"))
        self.bodies = {row["id"]: row for row in json.loads(BOARDS.read_text(encoding="utf-8"))["bodies"]}

    def test_no_review_is_claimed(self):
        self.assertEqual(self.packet["summary"]["policy_reviewed"], 0)
        for source in self.packet["sources"]:
            self.assertFalse(source["policy_reviewed"])
            self.assertEqual(source["review_status"], "owner_attestation_required")
            self.assertIn("not an approval", self.packet["review_policy"]["requirement"])

    def test_sources_are_deduplicated_and_keep_body_bindings(self):
        keys = [(source["scheme"], source["host"], source["path"]) for source in self.packet["sources"]]
        self.assertEqual(len(keys), len(set(keys)))
        bound = [body["id"] for source in self.packet["sources"] for body in source["body_bindings"]]
        self.assertEqual(len(bound), len(set(bound)))
        self.assertEqual(len(bound), self.packet["summary"]["content_verified_bodies"])
        for body_id in bound:
            self.assertIn(body_id, self.bodies)

    def test_existing_release_reviews_are_reread_not_assumed(self):
        existing = self.packet["review_policy"]["existing_release_reviews"]
        self.assertEqual(existing["count"], 12)
        self.assertEqual(existing["expiry"], "2026-12-09T22:30:23Z")
        self.assertEqual(self.packet["summary"]["existing_review_overlaps"], 0)

    def test_triage_groups_report_identities_and_overlap(self):
        triage = self.packet["triage"]
        self.assertEqual(triage["homepage_robots_skipped"]["count"], 88)
        self.assertEqual(triage["candidate_link_robots_blocked"]["count"], 25)
        blocked = set(triage["homepage_robots_skipped"]["ids"])
        candidates = set(triage["candidate_link_robots_blocked"]["ids"])
        self.assertEqual(triage["overlap"]["homepage_blocked_and_candidate_blocked"]["count"], len(blocked & candidates))
        for group in ("candidate_unreachable", "candidate_no_index_signals", "no_link_or_non_html_pages", "unlinked_bodies"):
            self.assertEqual(triage[group]["count"], len(triage[group]["ids"]), group)
        parent = triage["parent_agency_route_audit"]
        self.assertEqual(parent["summary"]["shared_parent_calendars_verified"], 0)
        self.assertEqual(parent["summary"]["accessible_board_meeting_pages"], 0)
        self.assertGreaterEqual(parent["summary"]["robots_blocked"], 5)

    def test_packet_check_passes(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "--check"],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("board review packet is current", result.stdout)


if __name__ == "__main__":
    unittest.main()
