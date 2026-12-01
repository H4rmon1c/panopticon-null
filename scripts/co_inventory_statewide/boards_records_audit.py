#!/usr/bin/env python3
"""Audit remaining official board pages for meeting/records endpoints.

Continues the bounded board records audit on top of the existing 50-page
fixture: fetch each remaining linked board page once under a robots, rate, and
byte budget, record meeting/agenda/minutes/calendar links as candidates, and
immediately try to verify one strongest official destination using the same
rules as ``boards_records_verify.py``.

Rows use the existing fixture schema and state vocabulary:
``skipped_robots``, ``official_page_only``, ``index_candidate``, plus the
verification states ``verified_index``/``verified_record_page``/
``document_candidate`` when a destination is fetched.

Usage:
    python3 scripts/co_inventory_statewide/boards_records_audit.py --limit 40
    python3 scripts/co_inventory_statewide/boards_records_audit.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
STATE_DIR = ROOT / "scripts/co_inventory_statewide"
BOARDS = ROOT / "data/colorado-inventory/boards-directory.json"
AUDIT = ROOT / "fixtures/co-inventory/statewide/records-audit.json"
WINDOW_START = "2024-12-01"
WINDOW_END = "2026-12-01"
PAGE_BYTES = 1_500_000
TOTAL_BUDGET = 64 * 1024 * 1024

sys.path.insert(0, str(STATE_DIR))
import boards_records_verify as verify  # noqa: E402


def now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class AnchorParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self._in_title = False
        self._href = None
        self._text = ""
        self.anchors = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        if tag == "a" and not self._skip:
            href = dict(attrs).get("href")
            if href:
                self._href = href.strip()
                self._text = ""

    def handle_startendtag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self._skip += 1

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif self._href is not None and not self._skip:
            self._text += " " + data.strip()

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag == "a" and self._href is not None:
            self.anchors.append((self._href, " ".join(self._text.split())[:160]))
            self._href = None
            self._text = ""
        if tag in ("script", "style", "noscript") and self._skip:
            self._skip -= 1


def candidate_rows(anchors, page_url):
    page_host = (urlsplit(page_url).hostname or "").lower()
    rows, seen = [], set()
    for href, text in anchors:
        if not href or href.startswith(("#", "mailto:", "javascript:", "tel:")):
            continue
        absolute = urljoin(page_url, href)
        if absolute in seen:
            continue
        seen.add(absolute)
        if not absolute.startswith("https://"):
            continue
        if verify.EXCLUDED_LINK_PARTS.search(absolute + " " + text):
            continue
        host = (urlsplit(absolute).hostname or "").lower()
        if not (host.endswith(".gov") or host.endswith(".us")):
            continue
        if not verify.LINK_TERMS.search(absolute + " " + text):
            continue
        rows.append((absolute, text))
    return rows


def load_boards():
    return json.loads(BOARDS.read_text(encoding="utf-8"))["bodies"]


def audit_body(body, research, budget, cache, link_terms, excluded):
    url = body["homepage"]
    host = (urlsplit(url).hostname or "").lower()
    created = now()
    robots = verify.robots(host, research, cache, budget)
    if robots["state"] in ("denied", "unavailable"):
        return {"id": body["id"], "name": body["name"], "url": url, "state": "skipped_robots",
                "http": None, "records_link_count": 0, "records_links": [], "retrieved_at": created,
                "robots_state": robots["state"], "robots_detail": robots.get("detail", "")[:200]}
    policy = robots.get("policy")
    if policy is not None and not policy.can_fetch(research.USER_AGENT, url):
        return {"id": body["id"], "name": body["name"], "url": url, "state": "skipped_robots",
                "http": None, "records_link_count": 0, "records_links": [], "retrieved_at": created,
                "robots_state": "denied_rule"}
    try:
        observations = research.get(url, {host}, maximum=PAGE_BYTES, timeout=15, interval=1.0,
                                    redirects=2, budget=budget)
    except Exception as error:
        return {"id": body["id"], "name": body["name"], "url": url, "state": "official_page_only",
                "http": "000", "content_type": "", "title": None, "records_link_count": 0,
                "records_links": [], "page_sha256": "sha256:" + hashlib.sha256(b"").hexdigest(),
                "retrieved_at": created, "error": type(error).__name__}
    receipt, raw = observations[-1]
    row = {"id": body["id"], "name": body["name"], "url": url,
           "http": str(receipt["status"]), "content_type": receipt.get("content_type", ""),
           "page_sha256": "sha256:" + receipt["sha256"], "bytes": receipt["bytes"],
           "retrieved_at": created, "records_link_count": 0, "records_links": [],
           "redirects": verify.redirect_chain(observations)}
    if receipt["status"] != 200 or "html" not in row["content_type"].lower():
        row["state"] = "official_page_only"
        row["title"] = None
        return row
    parser = AnchorParser()
    try:
        parser.feed(raw.decode("utf-8", "replace"))
    except Exception:
        row["state"] = "official_page_only"
        row["title"] = None
        return row
    row["title"] = parser.title.strip()[:300]
    links = candidate_rows(parser.anchors, receipt["url"])
    row["records_link_count"] = len(links)
    row["records_links"] = [[link, text] for link, text in links[:10]]
    if not links:
        row["state"] = "official_page_only"
        return row
    row["state"] = "index_candidate"
    verify.verify_row(row, research, budget, cache)
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    audit = json.loads(AUDIT.read_text(encoding="utf-8"))
    rows = audit["rows"]
    boards = load_boards()
    audited = {row["id"] for row in rows}
    if args.check:
        ids = [row["id"] for row in rows]
        if len(ids) != len(set(ids)):
            raise SystemExit("duplicate audit ids")
        known = {body["id"] for body in boards}
        unknown = [row["id"] for row in rows if row["id"] not in known]
        if unknown:
            raise SystemExit("unknown board ids: " + ", ".join(unknown[:5]))
        print(f"board records audit fixture is consistent: {len(rows)} rows")
        return 0
    remaining = [body for body in boards if body.get("homepage") and body["id"] not in audited]
    remaining.sort(key=lambda item: item["id"])
    batch = remaining[:args.limit]
    if not batch:
        print("no unaudited linked board pages remain")
        return 0
    research = verify.load_research()
    budget = verify.Budget(TOTAL_BUDGET)
    cache = {}
    link_terms = verify.LINK_TERMS
    excluded = verify.EXCLUDED_LINK_PARTS
    processed = Counter()
    for index, body in enumerate(batch, 1):
        row = audit_body(body, research, budget, cache, link_terms, excluded)
        processed[row["state"]] += 1
        rows.append(row)
        print(f"[{index}/{len(batch)}] {row['state']:20s} {body['name'][:60]}", flush=True)
    audit["rows"] = sorted(rows, key=lambda row: row["id"])
    audit["retrieved_at"] = now()
    audit["note"] = (f"Bounded audit of {len(audit['rows'])} official board pages. A meeting/records link is a candidate; "
                     "verified_index means the official HTML page was fetched and is a meeting/records index. "
                     "No page was archived and no screening or search coverage is asserted.")
    batches = audit.get("batches", [])
    batches.append({"audited_at": audit["retrieved_at"], "new_rows": len(batch),
                    "processed": dict(sorted(processed.items()))})
    audit["batches"] = batches
    AUDIT.write_text(json.dumps(audit, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"new_rows": len(batch), "processed": dict(sorted(processed.items())),
                      "audited_total": len(audit["rows"])}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
