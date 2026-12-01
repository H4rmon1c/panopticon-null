#!/usr/bin/env python3
"""Bounded audit of school-district official pages for meeting/records indexes.

Uses the existing reconciled school website roster
(``configs/states/co-school-websites.v1.json``, 177 leads) and fetches each
official district page once under a robots, rate, and byte budget. It records
meeting/agenda/minutes/calendar links as candidates and verifies at most one
strongest official ``.gov``/``.us`` destination, so a keyword link is never
promoted without fetching the official page.

Rows are evidence only: no archive, no source-review attestation, no screening,
and no coverage or lookback claim.

Usage:
    python3 scripts/co_inventory_statewide/schools_records_audit.py --limit 30
    python3 scripts/co_inventory_statewide/schools_records_audit.py --check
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
CONFIG = ROOT / "configs/states/co-school-websites.v1.json"
AUDIT = ROOT / "fixtures/co-inventory/statewide/school-records-audit.json"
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
LINK_TERMS = re.compile(r"(agenda|minutes|meeting|hearing|calendar|events?|records?|notice|packet)", re.I)
EXCLUDED_LINK_PARTS = re.compile(
    r"(zoom\.us|teams\.microsoft|youtube|facebook|twitter|x\.com|linkedin|instagram|"
    r"drive\.google|docs\.google|forms\.|mailto:|javascript:|tel:)", re.I)
STATES = {"verified_index", "verified_record_page", "index_candidate", "document_candidate",
          "official_page_only", "skipped_robots", "skipped_http_only", "unreachable", "not_html"}


class Budget:
    def __init__(self, total):
        self.remaining = total

    def reserve(self, amount):
        if self.remaining < amount:
            return 0
        self.remaining -= amount
        return amount

    def release_unused(self, amount):
        self.remaining += max(0, amount)


class AnchorParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self._in_title = False
        self._href = None
        self._text = ""
        self.anchors = []
        self._skip = 0
        self.text_parts = []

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
        elif not self._skip:
            self.text_parts.append(data.strip())
            if self._href is not None:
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
                    value = f"{year}-{month_index:02d}-{int(day_match.group(0)) if day_match else 1:02d}"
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


def robots(host, research, cache, budget):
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


def candidate_links(anchors, page_url):
    page_host = (urlsplit(page_url).hostname or "").lower()
    rows, seen = [], set()
    for href, text in anchors:
        if not href or href.startswith(("#", "mailto:", "javascript:", "tel:")):
            continue
        absolute = urljoin(page_url, href)
        if absolute in seen:
            continue
        seen.add(absolute)
        if not absolute.startswith("https://") or EXCLUDED_LINK_PARTS.search(absolute + " " + text):
            continue
        host = (urlsplit(absolute).hostname or "").lower()
        if not (host.endswith(".gov") or host.endswith(".us")):
            continue
        if not LINK_TERMS.search(absolute + " " + text):
            continue
        score = 3 if re.search(r"(agenda|minutes|meeting|hearing|packet)", absolute + " " + text, re.I) else 0
        score += 2 if host == page_host else 0
        rows.append({"url": absolute, "text": text, "score": score})
    rows.sort(key=lambda row: (-row["score"], row["url"]))
    return rows


def classify(url, text, content_type, status, page_text, title):
    if status != 200:
        return "index_candidate", {"endpoint_error": f"http_{status}"}
    lowered = (content_type or "").lower()
    if "pdf" in lowered:
        return "document_candidate", {}
    if "html" not in lowered:
        return "index_candidate", {"endpoint_error": "not_html"}
    dates = observed_dates(page_text + " " + (title or ""))
    terms = len(MEETING_TERMS.findall(page_text))
    hint = (url + " " + text + " " + (title or "")).lower()
    if len(dates) >= 2 or (dates and terms):
        return "verified_index", {"index_kind": "dated_meeting_list", "dates": dates, "terms": terms}
    if "calendar" in hint and terms >= 1:
        return "verified_index", {"index_kind": "official_calendar", "dates": dates, "terms": terms}
    if (dates or terms >= 2) and LINK_TERMS.search(hint):
        return "verified_record_page", {"index_kind": "single_meeting_record", "dates": dates, "terms": terms}
    return "index_candidate", {"endpoint_error": "keywords_only", "dates": dates, "terms": terms}


def audit_district(district, research, budget, cache):
    url = district["website_url"]
    row = {"jurisdiction_ref": district["jurisdiction_ref"], "name": district["listing_name"],
           "url": url, "retrieved_at": now(), "records_link_count": 0, "records_links": []}
    if not url.startswith("https://"):
        # The roster includes http:// leads from an older directory. Try the
        # same official host over HTTPS once; never invent a different host.
        upgraded = "https://" + url[len("http://"):] if url.startswith("http://") else None
        if upgraded:
            try:
                probe = research.get(upgraded, {(urlsplit(upgraded).hostname or "").lower()},
                                     maximum=PAGE_BYTES, timeout=15, interval=1.0, redirects=2, budget=budget)
                receipt, raw = probe[-1]
                if receipt["status"] == 200 and "html" in receipt.get("content_type", "").lower():
                    row["url_upgraded_from_http"] = url
                    url = upgraded
                    row["url"] = upgraded
                else:
                    row.update({"state": "skipped_http_only", "http": None})
                    return row
            except Exception as error:
                row.update({"state": "skipped_http_only", "http": None, "error": type(error).__name__})
                return row
        else:
            row.update({"state": "skipped_http_only", "http": None})
            return row
    host = (urlsplit(url).hostname or "").lower()
    robot = robots(host, research, cache, budget)
    if robot["state"] in ("denied", "unavailable"):
        row.update({"state": "skipped_robots", "http": None, "robots_state": robot["state"],
                    "robots_detail": robot.get("detail", "")[:200]})
        return row
    policy = robot.get("policy")
    if policy is not None and not policy.can_fetch(research.USER_AGENT, url):
        row.update({"state": "skipped_robots", "http": None, "robots_state": "denied_rule"})
        return row
    try:
        observations = research.get(url, {host}, maximum=PAGE_BYTES, timeout=15, interval=1.0,
                                    redirects=2, budget=budget)
    except Exception as error:
        row.update({"state": "unreachable", "http": "000", "error": type(error).__name__})
        return row
    receipt, raw = observations[-1]
    row.update({"http": str(receipt["status"]), "content_type": receipt.get("content_type", ""),
                "page_sha256": "sha256:" + receipt["sha256"], "bytes": receipt["bytes"],
                "final_url": receipt["url"], "redirects": redirect_chain(observations)})
    if receipt["status"] != 200:
        row.update({"state": "unreachable", "title": None})
        return row
    if "html" not in row["content_type"].lower():
        row.update({"state": "not_html", "title": None})
        return row
    parser = AnchorParser()
    try:
        parser.feed(raw.decode("utf-8", "replace"))
    except Exception:
        row.update({"state": "not_html", "title": None})
        return row
    row["title"] = parser.title.strip()[:300]
    links = candidate_links(parser.anchors, receipt["url"])
    row["records_link_count"] = len(links)
    row["records_links"] = [[item["url"], item["text"]] for item in links[:10]]
    if not links:
        row["state"] = "official_page_only"
        return row
    row["state"] = "index_candidate"
    endpoint = links[0]
    endpoint_host = (urlsplit(endpoint["url"]).hostname or "").lower()
    endpoint_robot = robots(endpoint_host, research, cache, budget)
    if endpoint_robot["state"] in ("denied", "unavailable"):
        row["endpoint_error"] = "robots_" + endpoint_robot["state"]
        return row
    endpoint_policy = endpoint_robot.get("policy")
    if endpoint_policy is not None and not endpoint_policy.can_fetch(research.USER_AGENT, endpoint["url"]):
        row["endpoint_error"] = "robots_denied"
        return row
    try:
        endpoint_observations = research.get(endpoint["url"], {endpoint_host}, maximum=PAGE_BYTES,
                                             timeout=15, interval=1.0, redirects=2, budget=budget)
    except Exception as error:
        row["endpoint_error"] = type(error).__name__
        return row
    endpoint_receipt, endpoint_raw = endpoint_observations[-1]
    page_text = ""
    endpoint_title = ""
    try:
        parser = AnchorParser()
        parser.feed(endpoint_raw.decode("utf-8", "replace"))
        page_text = " ".join(parser.text_parts)
        endpoint_title = parser.title.strip()[:300]
    except Exception:
        pass
    state, detail = classify(endpoint["url"], endpoint["text"], endpoint_receipt.get("content_type", ""),
                             endpoint_receipt["status"], page_text, endpoint_title)
    row["endpoint"] = {
        "url": endpoint["url"], "text": endpoint["text"], "http": str(endpoint_receipt["status"]),
        "content_type": endpoint_receipt.get("content_type", ""), "final_url": endpoint_receipt["url"],
        "sha256": "sha256:" + endpoint_receipt["sha256"], "bytes": endpoint_receipt["bytes"],
        "redirects": redirect_chain(endpoint_observations), "title": endpoint_title,
        "meeting_terms": detail.get("terms", 0), "dates_observed": detail.get("dates", [])[:10],
        "dates_in_window": len(detail.get("dates", [])), "index_kind": detail.get("index_kind"),
    }
    row["state"] = state
    if detail.get("endpoint_error"):
        row["endpoint_error"] = detail["endpoint_error"]
    elif state in ("index_candidate",):
        row["endpoint_error"] = "keywords_only"
    return row


def summarize(rows):
    from collections import Counter
    states = Counter(row["state"] for row in rows)
    return {"pages_audited": len(rows), "verified_indexes": states.get("verified_index", 0),
            "verified_meeting_pages": states.get("verified_record_page", 0),
            "candidates": states.get("index_candidate", 0) + states.get("document_candidate", 0),
            "robots_skipped": states.get("skipped_robots", 0),
            "http_only_skipped": states.get("skipped_http_only", 0),
            "unreachable": states.get("unreachable", 0) + states.get("not_html", 0),
            "official_page_only": states.get("official_page_only", 0), "states": dict(states)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    districts = [row for row in config["school_districts"] if row.get("website_url")]
    existing = json.loads(AUDIT.read_text(encoding="utf-8")) if AUDIT.exists() else {
        "schema_version": "pnull-school-records-audit-v1", "rows": [], "note": ""}
    rows = {row["jurisdiction_ref"]: row for row in existing["rows"]}
    if args.check:
        for row in rows.values():
            if row["state"] not in STATES:
                raise SystemExit("unknown state " + row["jurisdiction_ref"])
            if row["state"] in ("verified_index", "verified_record_page"):
                endpoint = row["endpoint"]
                if not endpoint["url"].startswith("https://") or endpoint["http"] != "200":
                    raise SystemExit("verified row lacks official endpoint " + row["jurisdiction_ref"])
                if not re.fullmatch(r"sha256:[0-9a-f]{64}", endpoint["sha256"]):
                    raise SystemExit("verified row lacks digest " + row["jurisdiction_ref"])
        print("school records audit fixture is consistent: " + str(len(rows)) + " rows")
        return 0
    pending = [district for district in districts if district["jurisdiction_ref"] not in rows]
    pending.sort(key=lambda item: item["jurisdiction_ref"])
    batch = pending[:args.limit]
    if not batch:
        print("no unaudited school district pages remain")
        return 0
    research = load_research()
    budget = Budget(TOTAL_BUDGET)
    cache = {}
    from collections import Counter
    processed = Counter()
    for index, district in enumerate(batch, 1):
        row = audit_district(district, research, budget, cache)
        rows[row["jurisdiction_ref"]] = row
        processed[row["state"]] += 1
        print(f"[{index}/{len(batch)}] {row['state']:20s} {district['listing_name'][:60]}", flush=True)
    ordered = [rows[key] for key in sorted(rows)]
    batch_record = {"audited_at": now(), "new_rows": len(batch), "processed": dict(sorted(processed.items()))}
    audit = {"schema_version": "pnull-school-records-audit-v1", "retrieved_at": batch_record["audited_at"],
             "window": {"start": WINDOW_START, "end": WINDOW_END, "target_months": 24,
                        "note": "An index observation is not a date-window traversal; no coverage interval is established."},
             "note": (f"Bounded audit of {len(ordered)} school-district official pages. A meeting/records "
                      "link is a candidate; verified_index means the official HTML page was fetched and lists "
                      "meetings. No page was archived and no screening or coverage is asserted."),
             "batches": existing.get("batches", []) + [batch_record],
             "totals": summarize(ordered), "rows": ordered}
    AUDIT.parent.mkdir(parents=True, exist_ok=True)
    AUDIT.write_text(json.dumps(audit, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(audit["totals"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
