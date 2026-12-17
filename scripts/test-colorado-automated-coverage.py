#!/usr/bin/env python3
"""Offline regression tests for the automated Colorado coverage pipeline."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

try:
    from co_coverage.adapters import enumerate_html_index, is_document_link, parse_date
    from co_coverage.commands import (
        _store_decisions, export_dataset, _update_coverage,
    )
    from co_coverage.extract import extract_document
    from co_coverage.discovery import _candidate_pages, _https, _name_tokens
    from co_coverage.fetching import RobotsResult, automated_policy_check
    from co_coverage.screen import parse_votes, privacy_flags, screen_blocks, signals_in
    from co_coverage.store import (
        digest, ensure_body, ensure_source, open_store, upsert_document, upsert_meeting, utcnow,
    )
    from pypdf import PdfReader  # noqa: F401
    HAVE_PYPDF = True
except ImportError:
    HAVE_PYPDF = False


def block(line: str, number: int) -> dict:
    return {"page": 1, "block": number, "text": line, "locator": f"page 1 line {number}"}


@unittest.skipUnless(HAVE_PYPDF, "pypdf is unavailable")
class AdapterTests(unittest.TestCase):
    def test_date_variants(self):
        self.assertEqual(parse_date("Board Packet October 5th 2026"), "2026-10-05")
        self.assertEqual(parse_date("Minutes-December-4th-2024-Regular-Meeting.pdf"), "2024-12-04")
        self.assertEqual(parse_date("12.11.24-BOE-Study-Session-Agenda.pdf"), "2024-12-11")
        self.assertEqual(parse_date("Dec. 18, 2024 Minutes"), "2024-12-18")
        self.assertEqual(parse_date("Council-Agenda-261006"), "2026-10-06")
        self.assertEqual(parse_date("121324M"), "2024-12-13")
        self.assertTrue(is_document_link("https://www.avon.org/DocumentCenter/View/25661/Council-Agenda-261006"))
        self.assertFalse(is_document_link("https://www.avon.org/952/Agendas-Packets-Minutes"))
        self.assertIsNone(parse_date("No date in this title"))

    def test_html_index_groups_agenda_minutes_and_blocks_foreign_hosts(self):
        html = b"""<!doctype html><html><body>
          <a href="/uploads/2026/05/Regular-Board-Agenda-May-12-2026.pdf">May 12, 2026</a>
          <a href="/uploads/2026/05/Minutes-May-12-2026.pdf">May 12, 2026 minutes</a>
          <a href="/uploads/2026/05/Special-Workshop-Agenda-May-12-2026.pdf">May 12, 2026 special workshop</a>
          <a href="/uploads/2026/05/Board-Packet-June-9-2026.pdf">Board Packet June 9, 2026</a>
          <a href="/DocumentCenter/View/25661/Council-Agenda-261006">Town Council Agenda</a>
          <a href="/uploads/2026/05/Employee-Handbook.pdf">Employee Handbook 2026</a>
          <a href="https://attacker.example/uploads/May-13-2026-Agenda.pdf">May 13, 2026 agenda</a>
          <a href="/calendar/action~month/">Meeting calendar</a>
        </body></html>"""
        source = {"source_id": "s", "body_id": "b", "adapter": "html_index",
                  "target_start": "2024-12-01", "target_end": "2026-12-01",
                  "doc_prefixes": ["https://example.gov/uploads/", "https://example.gov/DocumentCenter/"]}
        page = {"url": "https://example.gov/board/", "body": html,
                "sha256": digest(html), "receipt": {"status": 200}}
        result = enumerate_html_index(source, [page])
        self.assertEqual(len(result.meetings), 4)
        self.assertEqual(len(result.documents), 5)
        kinds = sorted((row["date"], row["kind"]) for row in result.documents)
        self.assertEqual(kinds, [("2026-05-12", "agenda"), ("2026-05-12", "agenda"),
                                 ("2026-05-12", "minutes"), ("2026-06-09", "packet"),
                                 ("2026-10-06", "agenda")])
        self.assertTrue(any("outside scoped" in row["reason"] for row in result.rejected))
        for document in result.documents:
            self.assertTrue(document["url"].startswith(("https://example.gov/uploads/", "https://example.gov/DocumentCenter/")))

    def test_discovery_stays_on_site_and_prioritises_meeting_indexes(self):
        html = b"""<html><body>
          <a href="https://example.gov/board/agendas-minutes">Agendas and Minutes</a>
          <a href="https://example.gov/board/agenda123.pdf">Agenda packet</a>
          <a href="https://example.gov/calendar/events?date=1">Meeting calendar</a>
          <a href="https://other.gov/agendas">Agendas</a>
          <a href="http://example.gov/board/meetings">Meetings</a>
          <a href="https://example.gov/board/contact">Contact</a>
        </body></html>"""
        pages = _candidate_pages(html, "https://example.gov/", "example.gov")
        self.assertEqual(pages, ["https://example.gov/board/agendas-minutes"])
        self.assertEqual(_https("http://example.gov/agendas"), "https://example.gov/agendas")
        self.assertIsNone(_https("https://user:pass@example.gov/agendas"))
        tokens = _name_tokens("Town of Exampleville")
        self.assertEqual(tokens, ["exampleville"])

    def test_live_event_policy_is_automated_and_never_names_a_human_reviewer(self):
        class Rules:
            def __init__(self, allow):
                self.allow = allow

            def can_fetch(self, url, user_agent):
                return self.allow

        class FakeFetcher:
            def __init__(self, root, allow=True):
                self.root = root
                self.allow = allow

            def robots(self, host):
                return RobotsResult(host, f"https://{host}/robots.txt", 200, b"User-agent: *\nAllow: /\n",
                                    Rules(self.allow), [{"url": f"https://{host}/robots.txt", "status": 200}],
                                    f"https://{host}/robots.txt")

            def allowed(self, url):
                return self.allow

            def fetch(self, url, *, maximum, kind="document", allowed_hosts=None):
                body = b"<html><title>Official board page</title></html>"
                receipt = {"url": url, "status": 200, "content_type": "text/html",
                           "bytes": len(body), "sha256": digest(body), "retrieved_at": utcnow()}
                return body, receipt, [receipt]

        source = {"source_id": "policy-test", "body_id": "b", "name": "Example", "adapter": "html_index",
                  "pages": ["https://example.gov/board/"], "doc_prefixes": ["https://example.gov/uploads/"],
                  "maximum_bytes": 100000, "target_start": "2024-12-01", "target_end": "2026-12-01"}
        with tempfile.TemporaryDirectory() as directory:
            conn, root = open_store(Path(directory) / "private")
            try:
                check, pages = automated_policy_check(conn, root, FakeFetcher(root), source)
                self.assertEqual(check["decision"], "allowed")
                self.assertEqual(check["actor"], "automated-source-policy-v1")
                self.assertTrue(any("not attested by a human reviewer" in item for item in check["limitations"]))
                self.assertEqual(len(pages), 1)
                stored = conn.execute("SELECT * FROM policy_checks WHERE id=?", (check["id"],)).fetchone()
                self.assertEqual(stored["actor"], "automated-source-policy-v1")
                self.assertNotIn("reviewer", dict(stored))
                blocked, _ = automated_policy_check(conn, root, FakeFetcher(root, allow=False), source)
                self.assertEqual(blocked["decision"], "blocked")
            finally:
                conn.close()


@unittest.skipUnless(HAVE_PYPDF, "pypdf is unavailable")
class ScreeningTests(unittest.TestCase):
    def test_direct_roll_call_with_failed_and_named_positions(self):
        blocks = [block("Flock Safety camera purchase", 1),
                  block("Motion by Trustee Jane Doe, seconded by Trustee John Smith, to approve the purchase of Flock Safety license plate readers.", 2),
                  block("Roll call: Aye: Trustee Jane Doe, Trustee John Smith; Nay: Trustee Alex Brown; Abstain: Trustee Chris Green.", 3),
                  block("Motion carried 3-1.", 4)]
        result = screen_blocks(blocks, body_id="b", meeting_id="m", document_url="https://example.gov/m.pdf",
                               document_sha="a" * 64, decision_date="2026-01-01")
        self.assertEqual(len(result.decisions), 1)
        decision = result.decisions[0]
        self.assertEqual((decision["action"], decision["outcome"]), ("approve", "approved"))
        self.assertEqual(decision["vote_scope"], "item")
        self.assertEqual(decision["moved_by"], "Jane Doe")
        self.assertEqual(decision["seconded_by"], "John Smith")
        self.assertEqual([(vote["name"], vote["value"]) for vote in decision["votes"]],
                         [("Jane Doe", "Aye"), ("John Smith", "Aye"), ("Alex Brown", "Nay"), ("Chris Green", "Abstain")])

    def test_consent_block_is_context_never_an_individual_item_vote(self):
        blocks = [block("6. CONSENT AGENDA", 1), block("6.a. Routine minutes", 2),
                  block("6.b. FLOCK Camera Contract Coverage Expansion", 3),
                  block("A motion was made by Commissioner Alpha, seconded by Commissioner Beta, to approve items on the Consent Agenda.", 4),
                  block("The motion carried by the following vote:", 5),
                  block("Commissioner Alpha, Commissioner Beta, and Commissioner Gamma", 6),
                  block("Aye:", 7), block("6.c. Other business", 8)]
        result = screen_blocks(blocks, body_id="b", meeting_id="m", document_url="https://example.gov/m.pdf",
                               document_sha="b" * 64, decision_date="2026-01-02")
        self.assertEqual(len(result.decisions), 1)
        decision = result.decisions[0]
        self.assertEqual(decision["vote_scope"], "consent_block")
        self.assertEqual([(vote["name"], vote["value"]) for vote in decision["votes"]],
                         [("Alpha", "Aye"), ("Beta", "Aye"), ("Gamma", "Aye")])
        self.assertIn("consent-block roll call", " ".join(decision["gaps"]).lower())

    def test_aggregate_and_failed_motions_do_not_create_named_votes(self):
        aggregate = [block("Flock Safety cameras", 1),
                     block("Motion to approve the Flock Safety camera purchase carried unanimously. All in favor.", 2)]
        result = screen_blocks(aggregate, body_id="b", meeting_id="m", document_url="https://example.gov/m.pdf",
                               document_sha="c" * 64, decision_date="2026-01-03")
        self.assertEqual(len(result.decisions), 1)
        self.assertEqual(result.decisions[0]["vote_scope"], "aggregate_only")
        self.assertEqual(result.decisions[0]["votes"], [])
        failed = [block("Flock Safety camera purchase", 1),
                  block("Motion to approve the Flock Safety camera purchase failed 2-4.", 2)]
        result = screen_blocks(failed, body_id="b", meeting_id="m", document_url="https://example.gov/m.pdf",
                               document_sha="d" * 64, decision_date="2026-01-04")
        self.assertEqual(result.decisions[0]["outcome"], "failed")
        self.assertEqual(result.decisions[0]["action"], "failed")

    def test_incidental_security_clause_in_an_unrelated_mou_is_not_a_decision(self):
        blocks = [block("Memorandum of Understanding between a school district and a health center", 1),
                  block("This Memorandum of Understanding is made and entered into this day of September 2026 between the District and the Medical Sponsor.", 2),
                  block("The Medical Sponsor will provide security services, including security cameras and access control, at the school-based health center.", 3),
                  block("The parties agree to collaborate on operating the health center.", 4)]
        result = screen_blocks(blocks, body_id="b", meeting_id="m", document_url="https://example.gov/mou.pdf",
                               document_sha="1" * 64, decision_date="2026-09-01")
        self.assertEqual(result.decisions, [])
        self.assertTrue(result.mentions)

    def test_agenda_title_is_a_mention_not_a_decision(self):
        blocks = [block("Approval of the Flock Safety camera purchase", 1),
                  block("This item was presented for discussion. No action was taken.", 2)]
        result = screen_blocks(blocks, body_id="b", meeting_id="m", document_url="https://example.gov/a.pdf",
                               document_sha="e" * 64, decision_date="2026-01-05")
        self.assertEqual(result.decisions, [])
        self.assertEqual(len(result.mentions), 1)
        self.assertEqual(result.mentions[0]["signals"], ["Flock Safety"])

    def test_personal_contact_or_address_data_is_withheld_from_public_copy(self):
        blocks = [block("Flock Safety camera purchase", 1),
                  block("Motion to approve the Flock Safety camera purchase at 123 Private Street. Contact clerk@example.gov.", 2),
                  block("Motion carried by roll call. Aye: Jane Doe, John Smith. Nay: Alex Brown.", 3)]
        result = screen_blocks(blocks, body_id="b", meeting_id="m", document_url="https://example.gov/m.pdf",
                               document_sha="f" * 64, decision_date="2026-01-06")
        self.assertEqual(result.decisions[0]["privacy_state"], "withheld_personal_information")
        self.assertIsNone(result.decisions[0]["evidence_quote"])
        self.assertTrue(set(privacy_flags("123 Private Street, clerk@example.gov")) >= {"street_address", "email"})
        self.assertIn("Flock Safety", signals_in("The board discussed Flock Safety cameras."))
        votes, aggregates = parse_votes("Roll call vote: Aye: A, B. Nay: C. Absent: D.")
        self.assertEqual(len(votes), 4)
        self.assertEqual([vote["value"] for vote in votes], ["Aye", "Aye", "Nay", "Absent"])

    def test_real_commerce_city_minutes_keep_failed_and_approved_motions_distinct(self):
        path = ROOT / "fixtures/co-commerce/minutes-2026-04-06.pdf"
        extracted = extract_document(path.read_bytes(), "application/pdf", str(path))
        self.assertEqual(extracted["status"], "text_extracted")
        result = screen_blocks(extracted["blocks"], body_id="us-co-place-0816495",
                               meeting_id="m", document_url="https://example.gov/minutes.pdf",
                               document_sha=digest(path.read_bytes()), decision_date="2026-04-06")
        outcomes = {(decision["action"], decision["outcome"]) for decision in result.decisions}
        self.assertIn(("failed", "failed"), outcomes)
        self.assertIn(("approved", "approved"), outcomes)
        approved = [d for d in result.decisions if d["action"] == "approved"][0]
        self.assertEqual(len(approved["votes"]), 9)
        self.assertEqual({vote["value"] for vote in approved["votes"]}, {"Aye", "Nay"})
        self.assertTrue(any("Flock" in context["quote"] for context in approved["signal_contexts"]))

    def test_real_arapahoe_minutes_label_consent_vote_as_block_context(self):
        path = ROOT / "fixtures/co-arapahoe/minutes-2025-07-22.pdf"
        extracted = extract_document(path.read_bytes(), "application/pdf", str(path))
        result = screen_blocks(extracted["blocks"], body_id="us-co-county-08005", meeting_id="m",
                               document_url="https://example.gov/minutes.pdf",
                               document_sha=digest(path.read_bytes()), decision_date="2025-07-22")
        flak = [d for d in result.decisions if any("Flock" in x for x in d["signals"])]
        self.assertEqual(len(flak), 1)
        self.assertEqual(flak[0]["vote_scope"], "consent_block")
        self.assertEqual([vote["name"] for vote in flak[0]["votes"]],
                         ["Warren-Gully", "Campbell", "Baker", "Summey", "Fields"])
        self.assertTrue(all(vote["value"] == "Aye" for vote in flak[0]["votes"]))


@unittest.skipUnless(HAVE_PYPDF, "pypdf is unavailable")
class PublicationAndIdempotenceTests(unittest.TestCase):
    def test_screened_decision_is_stored_once_and_exported_without_private_review_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            conn, private = open_store(root / "private")
            try:
                ensure_body(conn, {"body_id": "us-co-place-0816495", "name": "Commerce City",
                                   "kind": "municipality", "website": "https://example.gov/"})
                source = {"source_id": "s", "body_id": "us-co-place-0816495", "name": "Commerce City",
                          "adapter": "html_index", "pages": ["https://example.gov/"], "doc_prefixes": ["https://example.gov/uploads/"],
                          "target_start": "2024-12-01", "target_end": "2026-12-01"}
                ensure_source(conn, source)
                meeting = {"id": "meeting-1", "body_id": "us-co-place-0816495", "source_id": "s",
                           "date": "2026-04-06", "meeting_type": "Regular", "title": "Regular meeting",
                           "index_urls": ["https://example.gov/"]}
                upsert_meeting(conn, meeting)
                upsert_document(conn, {"body_id": "us-co-place-0816495", "url": "https://example.gov/uploads/minutes.pdf",
                                       "meeting_id": "meeting-1", "kind": "minutes", "source_id": "s"})
                path = ROOT / "fixtures/co-commerce/minutes-2026-04-06.pdf"
                extracted = extract_document(path.read_bytes(), "application/pdf", str(path))
                result = screen_blocks(extracted["blocks"], body_id="us-co-place-0816495", meeting_id="meeting-1",
                                       document_url="https://example.gov/uploads/minutes.pdf",
                                       document_sha=digest(path.read_bytes()), decision_date="2026-04-06")
                for decision in result.decisions:
                    _store_decisions(conn, decision, "2026-04-06", "text_extracted")
                count = conn.execute("SELECT count(*) FROM decisions").fetchone()[0]
                for decision in result.decisions:
                    _store_decisions(conn, decision, "2026-04-06", "text_extracted")
                self.assertEqual(conn.execute("SELECT count(*) FROM decisions").fetchone()[0], count)
                report = export_dataset(conn)
                self.assertEqual(report["state"], "automated_checks_passed_not_human_reviewed")
                self.assertEqual(report["counts"]["decisions_evidence_backed"], count)
                self.assertGreaterEqual(report["counts"]["named_votes_direct"], 9)
                self.assertTrue(all(item["review_state"] == "automated_checks_passed_not_human_reviewed"
                                    for item in report["decisions"]))
                def all_keys(value):
                    if isinstance(value, dict):
                        for key, child in value.items():
                            yield key
                            yield from all_keys(child)
                    elif isinstance(value, list):
                        for child in value:
                            yield from all_keys(child)
                self.assertNotIn("reviewer", set(all_keys(report)))
                self.assertNotIn("reviewer_kind", set(all_keys(report)))
                self.assertNotIn(str(private), json.dumps(report))
                for item in report["decisions"]:
                    self.assertEqual(len(item["evidence"]["sha256"]), 64)
                    self.assertTrue(item["evidence"]["locator"].startswith("page "))
                    # Every decision must expose its technology context, even
                    # when the motion itself does not repeat the vendor name.
                    contexts = " ".join(context["quote"] for context in item["context_evidence"]["signal_quotes"])
                    self.assertIn("Flock", item["evidence"]["quote"] + " " + contexts)
                # A withheld passage is preserved privately but excluded publicly.
                withheld = dict(result.decisions[0])
                withheld.update({"id": "withheld-test", "privacy_state": "withheld_personal_information",
                                 "evidence_quote": None, "votes": []})
                _store_decisions(conn, withheld, "2026-04-06", "text_extracted")
                report = export_dataset(conn)
                self.assertFalse(any(item["id"] == "withheld-test" for item in report["decisions"]))
                self.assertGreaterEqual(report["counts"]["decisions_withheld_privacy"], 1)
            finally:
                conn.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
