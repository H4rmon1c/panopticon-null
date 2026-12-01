#!/usr/bin/env python3
"""Verify and bind official board meeting/records endpoints.

Reads the bounded board-page audit fixture, takes the pages that expose
meeting/agenda/minutes/calendar links, fetches at most one strongest official
.gov destination per board under a robots, rate, and byte budget, and records
what the fetched page actually establishes:

- ``verified_index``       fetched official page that is a meeting/records index
                            (dated meeting link list, calendar, or multiple
                            meeting references);
- ``verified_record_page`` fetched official page for one meeting record;
- ``index_candidate``      destination could not be fetched/verified, with an
                            explicit ``endpoint_error``;
- ``document_candidate``   destination is a document, not an index.

A link is never promoted on keyword match alone. No page is archived, no source
review is recorded, and no screening or search coverage is asserted.

Usage:
    python3 scripts/co_inventory_statewide/boards_records_verify.py
    python3 scripts/co_inventory_statewide/boards_records_verify.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
AUDIT = ROOT / "fixtures/co-inventory/statewide/records-audit.json"
WINDOW_START = "2024-12-01"
WINDOW_END = "2026-12-01"
PAGE_BYTES = 1_500_000
TOTAL_BUDGET = 64 * 1024 * 1024
MONTHS = ("january", "february", "march", "april", "may", "june", "july",
          "august", "september", "october", "november", "december")
DATE_PATTERNS = [
    re.compile(r"\b(" + "|".join(MONTHS) + r")\s+\d{1,2},\s*(20\d{2})\b", re.I),
    re.compile(r"\b(" + "|".join(month[:3] for month in MONTHS) + r")\.?\s+\d{1,2},\s*(20\d{2})\b", re.I),
    re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})\b"),
    re.compile(r"\b(\d{1,2})/(\d{1,2})/(20\d{2})\b"),
]
MEETING_TERMS = re.compile(r"\b(agenda|minutes|meeting|hearing|calendar|public notice|board packet|work session)\b", re.I)
LINK_TERMS = re.compile(r"(agenda|minutes|meeting|hearing|calendar|events?|records?|notice|packet|bylaws)", re.I)
EXCLUDED_LINK_PARTS = re.compile(
    r"(zoom\.us|teams\.microsoft|youtube|facebook|twitter|x\.com|linkedin|instagram|"
    r"drive\.google|docs\.google|forms\.|mailto:|javascript:|tel:)", re.I)
VERIFIED_STATES = ("verified_index", "verified_record_page")


class Budget:
    def __init__(self, total):
        self.remaining = total
        self.spent = 0

    def reserve(self, amount):
        if self.remaining < amount:
            return 0
        self.remaining -= amount
        return amount

    def release_unused(self, amount):
        self.remaining += max(0, amount)


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self._in_title = False
        self._in_anchor = False
        self._skip = 0
        self.text_parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        if tag == "a":
            self._in_anchor = True

    def handle_startendtag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag == "a":
            self._in_anchor = False
        if tag in ("script", "style", "noscript") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            text = data.strip()
            if text:
                self.text_parts.append(text)


def now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_research():
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("colorado_research", SCRIPTS / "colorado-research.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def observed_dates(text):
    found = set()
    for pattern in DATE_PATTERNS:
        for match in pattern.finditer(text):
            groups = match.groups()
            try:
                if len(groups) == 2 and groups[0].lower()[:3] in tuple(m[:3] for m in MONTHS):
                    month_name, year = groups
                    month_index = [m.lower() for m in MONTHS].index(month_name.lower()[:3]) + 1
                    day_match = re.search(r"\d{1,2}", match.group(0))
                    day = int(day_match.group(0)) if day_match else 1
                    value = f"{year}-{month_index:02d}-{day:02d}"
                elif len(groups) == 3 and len(groups[0]) == 4:
                    value = f"{groups[0]}-{int(groups[1]):02d}-{int(groups[2]):02d}"
                elif len(groups) == 3:
                    value = f"{groups[2]}-{int(groups[0]):02d}-{int(groups[1]):02d}"
                else:
                    continue
                if WINDOW_START <= value[:10] <= WINDOW_END:
                    found.add(value[:10])
            except (ValueError, IndexError):
                continue
    return sorted(found)


def redirect_chain(observations):
    rows = []
    for receipt, _body in observations:
        if receipt["status"] in (301, 302, 303, 307, 308) and receipt.get("redirect_target"):
            rows.append({"from": receipt["url"], "status": receipt["status"], "to": receipt["redirect_target"]})
    return rows


def robots(host, research, cache, budget=None):
    if host in cache:
        return cache[host]
    try:
        policy, observations = research.get_robots(host, budget=budget)
        state = {"state": "absent" if policy is None else "allowed", "policy": policy,
                 "status": observations[-1][0]["status"] if observations else None}
    except research.RobotsDenied as error:
        state = {"state": "denied", "detail": str(error)[:200]}
    except Exception as error:
        state = {"state": "unavailable", "detail": type(error).__name__}
    cache[host] = state
    return state


def strongest_candidate(links, page_url):
    page_host = (urlsplit(page_url).hostname or "").lower()
    ranked = []
    for url, text in links:
        if not url.startswith("https://") or EXCLUDED_LINK_PARTS.search(url + " " + text):
            continue
        host = (urlsplit(url).hostname or "").lower()
        if not (host.endswith(".gov") or host.endswith(".us")):
            continue
        if not LINK_TERMS.search(url + " " + text):
            continue
        score = 0
        if re.search(r"(agenda|minutes|meeting|hearing|packet)", url + " " + text, re.I):
            score += 3
        if host == page_host:
            score += 2
        if re.search(r"calendar|events?", url + " " + text, re.I):
            score += 1
        ranked.append({"url": url, "text": text, "score": score})
    ranked.sort(key=lambda row: (-row["score"], row["url"]))
    return ranked[0] if ranked else None


def classify(endpoint_url, endpoint_text, content_type, status, text, title):
    if status != 200:
        return "index_candidate", {"endpoint_error": f"http_{status}"}
    lowered_type = (content_type or "").lower()
    if "pdf" in lowered_type:
        return "document_candidate", {"endpoint_error": None}
    if "html" not in lowered_type:
        return "index_candidate", {"endpoint_error": "not_html"}
    dates = observed_dates(text)
    terms = len(MEETING_TERMS.findall(text))
    lowered = (endpoint_url + " " + endpoint_text + " " + (title or "")).lower()
    if len(dates) >= 2 or (dates and terms):
        return "verified_index", {"index_kind": "dated_meeting_list", "dates": dates, "terms": terms}
    if "calendar" in lowered and terms >= 1:
        return "verified_index", {"index_kind": "official_calendar", "dates": dates, "terms": terms}
    if (dates or terms >= 2) and LINK_TERMS.search(lowered):
        return "verified_record_page", {"index_kind": "single_meeting_record", "dates": dates, "terms": terms}
    return "index_candidate", {"index_kind": None, "dates": dates, "terms": terms}


def verify_row(row, research, budget, cache):
    if row.get("state") != "index_candidate" or not row.get("records_links"):
        return False
    # A homepage that already lists several dated meeting links is itself a
    # verified records index; do not spend a request on a single agenda.
    home_dates = observed_dates(" ".join(text for _url, text in row["records_links"]))
    if len(home_dates) >= 2:
        row["state"] = "verified_index"
        row["endpoint"] = {
            "url": row["url"], "text": "official board page meeting list",
            "http": row.get("http"), "content_type": row.get("content_type"),
            "final_url": row.get("url"), "sha256": row.get("page_sha256"),
            "bytes": None, "redirects": [], "title": row.get("title"),
            "dates_observed": home_dates[:10], "dates_in_window": len(home_dates),
            "meeting_terms": 0, "index_kind": "dated_meeting_link_list",
        }
        row.pop("endpoint_error", None)
        row["verified_at"] = now()
        return True
    endpoint = strongest_candidate(row["records_links"], row["url"])
    if endpoint is None:
        row["endpoint_error"] = "no_official_candidate"
        return False
    endpoint_host = (urlsplit(endpoint["url"]).hostname or "").lower()
    policy_info = robots(endpoint_host, research, cache, budget)
    if policy_info["state"] in ("denied", "unavailable"):
        row["endpoint_error"] = "robots_" + policy_info["state"]
        return False
    policy = policy_info.get("policy")
    if policy is not None and not policy.can_fetch(research.USER_AGENT, endpoint["url"]):
        row["endpoint_error"] = "robots_denied"
        return False
    try:
        observations = research.get(endpoint["url"], {endpoint_host}, maximum=PAGE_BYTES,
                                    timeout=15, interval=1.0, redirects=2, budget=budget)
    except Exception as error:
        row["endpoint_error"] = type(error).__name__
        return False
    receipt, body = observations[-1]
    text = body.decode("utf-8", "replace")
    parser = PageParser()
    try:
        parser.feed(text)
    except Exception:
        parser = None
    page_text = " ".join(parser.text_parts) if parser else ""
    title = parser.title.strip()[:300] if parser else ""
    state, detail = classify(endpoint["url"], endpoint["text"], receipt.get("content_type", ""), receipt["status"],
                             page_text, title)
    evidence = {
        "url": endpoint["url"], "text": endpoint["text"], "http": str(receipt["status"]),
        "content_type": receipt.get("content_type", ""), "final_url": receipt["url"],
        "sha256": "sha256:" + receipt["sha256"], "bytes": receipt["bytes"],
        "redirects": redirect_chain(observations), "title": title,
        "meeting_terms": detail.get("terms", 0),
        "dates_observed": detail.get("dates", [])[:10],
        "dates_in_window": len(detail.get("dates", [])),
        "index_kind": detail.get("index_kind"),
    }
    row["endpoint"] = evidence
    if state in VERIFIED_STATES:
        row["state"] = state
        row.pop("endpoint_error", None)
        row["verified_at"] = now()
        return True
    row["state"] = state
    if detail.get("endpoint_error"):
        row["endpoint_error"] = detail["endpoint_error"]
    else:
        row["endpoint_error"] = "keywords_only"
    return False


def summarize(rows):
    states = {}
    for row in rows:
        states[row["state"]] = states.get(row["state"], 0) + 1
    return {
        "pages_audited": len(rows),
        "verified_indexes": states.get("verified_index", 0),
        "verified_meeting_pages": states.get("verified_record_page", 0),
        "index_candidates": states.get("index_candidate", 0) + states.get("document_candidate", 0),
        "official_page_only": states.get("official_page_only", 0),
        "skipped_robots": states.get("skipped_robots", 0),
        "unreachable_or_not_html": sum(1 for row in rows if row.get("http") not in (None, "200", "PDF") and row["state"] not in ("skipped_robots", "index_candidate", "verified_index", "verified_record_page", "official_page_only", "document_candidate")),
        "states": states,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="verify at most N candidates (0 = all)")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    audit = json.loads(AUDIT.read_text(encoding="utf-8"))
    rows = audit["rows"]
    if args.check:
        errors = []
        seen = set()
        for row in rows:
            if row["id"] in seen:
                errors.append("duplicate " + row["id"])
            seen.add(row["id"])
            state = row.get("state")
            if state not in ("index_candidate", "official_page_only", "skipped_robots",
                             "verified_index", "verified_record_page", "document_candidate"):
                errors.append("unknown state " + row["id"] + " " + str(state))
            if state in VERIFIED_STATES:
                endpoint = row.get("endpoint") or {}
                if not str(endpoint.get("url", "")).startswith("https://"):
                    errors.append("verified row lacks https endpoint " + row["id"])
                if endpoint.get("http") != "200":
                    errors.append("verified row endpoint not 200 " + row["id"])
                if not re.fullmatch(r"sha256:[0-9a-f]{64}", endpoint.get("sha256", "")):
                    errors.append("verified row endpoint digest missing " + row["id"])
            if row.get("records_link_count", 0) < len(row.get("records_links", [])):
                errors.append("link count below sample " + row["id"])
        if errors:
            raise SystemExit("\n".join(errors))
        print("board records verification fixture is consistent: " + str(len(rows)) + " rows")
        return 0
    pending = [row for row in rows if row.get("state") == "index_candidate" and row.get("records_links")]
    if args.limit:
        pending = pending[:args.limit]
    research = load_research()
    budget = Budget(TOTAL_BUDGET)
    cache = {}
    changed = 0
    for index, row in enumerate(pending, 1):
        updated = verify_row(row, research, budget, cache)
        if updated:
            changed += 1
        print(f"[{index}/{len(pending)}] {row['state']:20s} {row['name'][:60]}", flush=True)
    if pending:
        audit["retrieved_at"] = now()
        audit["note"] = (f"Bounded audit of {len(rows)} official board pages. A meeting/records link is a candidate; "
                         "verified_index means the official HTML page was fetched and is a meeting/records index. "
                         "No page was archived and no screening or search coverage is asserted.")
        audit["verification"] = {"verified_at": audit["retrieved_at"], "attempts": len(pending),
                                 "newly_verified": changed, "totals": summarize(rows)}
        AUDIT.write_text(json.dumps(audit, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summarize(rows), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
