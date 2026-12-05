#!/usr/bin/env python3
"""Build the owner review packet and failure triage for board records sources.

The 40 ``content_verified`` board indexes are *not* policy-reviewed. This
builder deduplicates their official destinations by scheme/host/exact path,
retains every body binding, compares them with the repository's already
reviewed release sources, classifies the page shape conservatively, and emits
the exact owner decisions required to record source reviews with
``pnull source review capture/record/verify``.

It also groups the remaining board queue by measured failure stage so the same
body or host is not counted twice across homepage robots blocks, candidate-link
robots blocks, unreachable pages, and no-link pages.

Outputs ``data/colorado-inventory/board-records-review-packet.json``.
No review is recorded, no page is fetched, and no approval is inferred from a
robots check or an HTTP 200.

Usage:
    python3 scripts/co_inventory_statewide/build_board_review_packet.py
    python3 scripts/co_inventory_statewide/build_board_review_packet.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
BOARDS = ROOT / "data/colorado-inventory/boards-directory.json"
VERIFY = ROOT / "fixtures/co-inventory/statewide/records-index-verification.json"
AUDIT = ROOT / "fixtures/co-inventory/statewide/records-audit.json"
PARENT_AUDIT = ROOT / "fixtures/co-inventory/statewide/parent-route-audit.json"
INSTITUTIONAL = ROOT / "data/colorado-inventory/institutional-bodies.json"
STATEWIDE = ROOT / "data/colorado-inventory/statewide-additions.json"
RELEASE_SOURCES = ROOT / "deploy/selfhost/collection-release-sources.tsv"
CONFIG_DIR = ROOT / "configs/states"
OUTPUT = ROOT / "data/colorado-inventory/board-records-review-packet.json"
SCHEMA = "pnull-board-review-packet-v1"
REVIEW_EXPIRY = "2026-12-09T22:30:23Z"
PROPOSED_REVIEW_MONTHS = 3


def sha(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def slug(value):
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def source_id(host, path):
    clean_path = slug(path or "/")
    return f"board-records-{slug(host)}-{clean_path[:60]}".rstrip("-")


def classify_shape(url, title, meeting_link_count):
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    path = (parsed.path or "/").lower()
    title_text = (title or "").lower()
    reasons = []
    if "zoom.us" in host:
        return "event_registration", ["third-party meeting registration link, not an official records index"]
    if re.search(r"\.(pdf|docx?|xlsx?)$", path):
        return "single_document", ["single document URL, not an index"]
    if re.search(r"/(recipes?|recipe)/", path):
        return "non_record_page", ["URL path is not a meeting or records page"]
    if re.search(r"/(committee_meeting_hearing_items|committee_meeting_hearing_summary)/", path):
        return "single_record_page", ["specific committee hearing item, not an index"]
    if re.search(r"/(event|events)/", path) and re.search(r"(meeting|agenda|committee)", path):
        return "single_record_page", ["specific event page rather than an records index"]
    if title_text and re.search(r"(calendar|meetings? and events|agenda|minutes|board meetings?)", title_text):
        reasons.append("title names a meeting/calendar index")
    if meeting_link_count and meeting_link_count >= 2:
        reasons.append(f"{meeting_link_count} meeting/agenda links observed")
    if reasons:
        return "likely_index", reasons
    return "requires_live_shape_review", ["page fetched but index shape was not established from stored evidence"]


def existing_review_index():
    sources = {}
    for row in RELEASE_SOURCES.read_text(encoding="utf-8").splitlines():
        if not row.strip() or row.startswith("#"):
            continue
        config, source, _adapter = row.split("\t")
        sources[(config, source)] = None
    known_urls = {}
    for config in CONFIG_DIR.glob("*.toml"):
        text = config.read_text(encoding="utf-8")
        current = None
        for line in text.splitlines():
            match = re.match(r'\s*id\s*=\s*"([^"]+)"', line)
            if match:
                current = match.group(1)
            url = re.match(r'\s*url\s*=\s*"([^"]+)"', line)
            if current and url:
                known_urls[(str(config.relative_to(ROOT)), current)] = url.group(1)
            if current and re.match(r"\s*\[\[sources\]\]", line):
                current = None
    reviewed = []
    for (config, source) in sources:
        url = known_urls.get((config, source))
        if url:
            parsed = urlsplit(url)
            reviewed.append({"config": config, "source": source, "host": parsed.hostname,
                             "path": parsed.path, "url": url})
    return reviewed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    boards = load(BOARDS)
    verification = load(VERIFY)
    audit = load(AUDIT)
    institutional = {row["id"]: row for row in load(INSTITUTIONAL)["bodies"]}
    statewide = {row["id"]: row for row in load(STATEWIDE)["bodies"]}
    all_bodies = {row["id"]: row for row in boards["bodies"]}
    verification_by_id = {row["id"]: row for row in verification["rows"]}

    verified_bodies = [row for row in boards["bodies"] if row.get("records_index_state") == "content_verified"]
    grouped = defaultdict(list)
    for body in verified_bodies:
        parsed = urlsplit(body["records_index_url"])
        grouped[(parsed.scheme, parsed.hostname, parsed.path or "/")].append(body)

    reviewed = existing_review_index()
    reviewed_pairs = {(row["host"], row["path"]) for row in reviewed}
    sources = []
    for (scheme, host, path), bodies in sorted(grouped.items()):
        url = f"{scheme}://{host}{path}"
        evidence = verification_by_id.get(bodies[0]["id"], {})
        title = evidence.get("title")
        meeting_links = evidence.get("meeting_link_count", 0)
        shape, reasons = classify_shape(url, title, meeting_links)
        official = bool(host and host.endswith((".gov", ".us")))
        overlap = [(row["source"]) for row in reviewed
                   if row["host"] == host and (row["path"] == path or row["path"].rstrip("/") == path.rstrip("/"))]
        sources.append({
            "source_id": source_id(host, path),
            "url": url,
            "scheme": scheme,
            "host": host,
            "path": path,
            "official_host": official,
            "scheme_state": "https" if scheme == "https" else "http_candidate_requires_https_check",
            "tenant_binding_state": "official_government_host" if official else "tenant_identity_requires_review",
            "shape": shape,
            "shape_reasons": reasons,
            "body_bindings": [
                {"id": body["id"], "name": body["name"], "parent_id": body.get("parent_id")}
                for body in bodies
            ],
            "evidence": {
                "verification_state": evidence.get("state"),
                "http": evidence.get("http"),
                "content_type": evidence.get("content_type"),
                "title": title,
                "page_sha256": evidence.get("page_sha256"),
                "meeting_link_count": meeting_links,
                "text_bytes": evidence.get("text_bytes"),
                "retrieved_at": evidence.get("retrieved_at"),
            },
            "existing_release_review_overlap": sorted(set(overlap)),
            "policy_reviewed": False,
            "review_status": "owner_attestation_required",
            "proposed_limits": {
                "source_type": "html_or_document_index",
                "minimum_interval_seconds": 3600,
                "maximum_bytes": 2 * 1024 * 1024,
                "proposed_review_months": PROPOSED_REVIEW_MONTHS,
                "note": "Exact limits and expiry are the owner's decision; robots capture and human terms review are required first.",
            },
            "decision_needed": (
                "Owner/operator attests robots and site terms for this exact host/path, then runs "
                "pnull source review capture <source_id> and source review record <source_id> "
                "with reviewer, note, and expiry; record approval only after verify passes."
            ),
        })

    def ids_with_state(state):
        return sorted(row["id"] for row in audit["rows"] if row.get("state") == state)

    blocked_homepages = ids_with_state("skipped_robots")
    no_link_pages = ids_with_state("official_page_only")
    candidate_ids = ids_with_state("index_candidate")
    vrows = verification["rows"]
    candidate_blocked = sorted(row["id"] for row in vrows if row.get("state") == "robots_blocked")
    candidate_unreachable = sorted(row["id"] for row in vrows if row.get("state") == "unreachable")
    candidate_no_signals = sorted(row["id"] for row in vrows if row.get("state") == "content_no_index_signals")
    content_verified = sorted(row["id"] for row in vrows if row.get("state") == "content_verified_index")
    unlinked = sorted(row["id"] for row in all_bodies.values() if not row.get("homepage"))
    overlap_blocked = sorted(set(blocked_homepages) & set(candidate_blocked))
    overlap_no_signal = sorted(set(no_link_pages) & set(candidate_no_signals))

    def parent_route_counts(ids):
        result = Counter()
        for body_id in ids:
            parent = all_bodies.get(body_id, {}).get("parent_id")
            if parent:
                result[parent] += 1
        return result

    blocked_by_host = Counter(urlsplit(all_bodies[i]["homepage"]).hostname for i in blocked_homepages if i in all_bodies and all_bodies[i].get("homepage"))
    parent_opportunities = []
    for parent_id, count in parent_route_counts(blocked_homepages + unlinked + no_link_pages).most_common(15):
        record = institutional.get(parent_id) or statewide.get(parent_id) or {}
        parent_opportunities.append({
            "parent_id": parent_id,
            "parent_name": record.get("name"),
            "parent_homepage": record.get("homepage"),
            "affected_bodies": count,
            "route_state": "candidate_parent_agency_page_requires_verification",
        })

    packet = {
        "schema_version": SCHEMA,
        "generated_from": {
            "boards_directory": {"path": str(BOARDS.relative_to(ROOT)), "sha256": sha(BOARDS)},
            "records_index_verification": {"path": str(VERIFY.relative_to(ROOT)), "sha256": sha(VERIFY)},
            "records_audit": {"path": str(AUDIT.relative_to(ROOT)), "sha256": sha(AUDIT)},
            **({"parent_route_audit": {"path": str(PARENT_AUDIT.relative_to(ROOT)), "sha256": sha(PARENT_AUDIT)}} if PARENT_AUDIT.exists() else {}),
        },
        "review_policy": {
            "requirement": (
                "Live retrieval requires a persistent, expiring human review bound to preserved robots bytes and a "
                "fetch receipt. A robots file, an HTTP 200, or this packet is not an approval."
            ),
            "who_may_attest": "The project owner/operator acting as the human reviewer; agents may prepare but must not manufacture an attestation.",
            "commands": [
                "pnull source review capture <source_id>",
                "pnull source review record <source_id> --reviewer <name> --note <text> --expires <date>",
                "pnull source review show <source_id>",
                "pnull source review verify <source_id>",
            ],
            "capture_window_hours": 24,
            "existing_release_reviews": {
                "count": len(reviewed),
                "expiry": REVIEW_EXPIRY,
                "sources": reviewed,
                "note": "The 12 release-endpoint reviews live in the private store and are not available in this checkout; their current validity cannot be verified here.",
            },
            "existing_review_overlap_count": sum(1 for source in sources if source["existing_release_review_overlap"]),
        },
        "summary": {
            "content_verified_bodies": len(verified_bodies),
            "unique_sources": len(sources),
            "duplicate_bindings": len(verified_bodies) - len(sources),
            "official_government_hosts": sum(1 for source in sources if source["official_host"]),
            "tenant_identity_requires_review": sum(1 for source in sources if not source["official_host"]),
            "http_candidate_sources": sum(1 for source in sources if source["scheme_state"] != "https"),
            "shape_counts": dict(Counter(source["shape"] for source in sources)),
            "policy_reviewed": 0,
            "owner_decisions_needed": len(sources),
            "existing_review_overlaps": sum(1 for source in sources if source["existing_release_review_overlap"]),
        },
        "sources": sources,
        "triage": {
            "homepage_robots_skipped": {"count": len(blocked_homepages), "ids": blocked_homepages,
                                        "hosts": dict(blocked_by_host.most_common())},
            "candidate_link_robots_blocked": {"count": len(candidate_blocked), "ids": candidate_blocked},
            "candidate_unreachable": {"count": len(candidate_unreachable), "ids": candidate_unreachable},
            "candidate_no_index_signals": {"count": len(candidate_no_signals), "ids": candidate_no_signals},
            "no_link_or_non_html_pages": {"count": len(no_link_pages), "ids": no_link_pages},
            "unlinked_bodies": {"count": len(unlinked), "ids": unlinked},
            "overlap": {
                "homepage_blocked_and_candidate_blocked": {"count": len(overlap_blocked), "ids": overlap_blocked},
                "no_link_and_no_signal": {"count": len(overlap_no_signal), "ids": overlap_no_signal},
                "note": "Measured at different stages; intersections are reported instead of summing groups as disjoint work.",
            },
            "parent_agency_opportunities": parent_opportunities,
            "parent_agency_route_audit": (
                {
                    "path": str(PARENT_AUDIT.relative_to(ROOT)),
                    "sha256": sha(PARENT_AUDIT),
                    "summary": load(PARENT_AUDIT)["summary"],
                    "note": "Parent landing pages were audited once under robots policy; none exposed a verified shared board calendar. Robots blocks are preserved as blockers.",
                } if PARENT_AUDIT.exists() else None
            ),
        },
        "decisions_required": [
            "Attest review scope/terms for the exact unique sources listed above (or decline them).",
            "Choose review expiry and minimum interval for board records indexes.",
            "Decide whether shared-tenant sources (e.g. one host root bound to several bodies) may be reviewed once with explicit body bindings.",
            "Decide the route for robots-blocked pages: request permission, accept non-automated manual review, or leave not established.",
        ],
        "status": {
            "inventory_state": "content-verified only, policy-reviewed 0",
            "coverage_state": "not established for every body; no meeting was screened",
            "approval_state": "none; owner attestation required",
        },
    }
    output = json.dumps(packet, indent=1, sort_keys=False) + "\n"
    if args.check:
        if not OUTPUT.exists():
            raise SystemExit("missing review packet")
        if OUTPUT.read_text(encoding="utf-8") != output:
            raise SystemExit("board review packet is stale; rerun without --check")
        print("board review packet is current")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(output, encoding="utf-8")
    print(json.dumps(packet["summary"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
