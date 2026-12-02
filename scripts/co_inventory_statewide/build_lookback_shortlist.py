#!/usr/bin/env python3
"""Rank record sources for the first measured 24-month lookback attempt.

Uses only already-collected evidence (board review packet, school audit, the 12
reviewed release endpoints). It selects tractable official meeting/records
indexes, groups shared tenants, states the exact permission/review blocker for
each, and defines the measurement protocol (meetings enumerated, cancelled or
missing packets, attachment access, body-months, completed interval).

No source is treated as permitted: the ranked list exists so the first owner
review immediately unlocks a measurement. No fetch, archive, screening or
coverage claim is made here.

Outputs ``data/colorado-inventory/lookback-shortlist.json``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKET = ROOT / "data/colorado-inventory/board-records-review-packet.json"
SCHOOL = ROOT / "fixtures/co-inventory/statewide/school-records-audit.json"
RELEASE_SOURCES = ROOT / "deploy/selfhost/collection-release-sources.tsv"
CONFIG_DIR = ROOT / "configs/states"
BOARDS = ROOT / "data/colorado-inventory/boards-directory.json"
OUTPUT = ROOT / "data/colorado-inventory/lookback-shortlist.json"
SCHEMA = "pnull-lookback-shortlist-v1"
WINDOW_START = "2024-12-01"
WINDOW_END = "2026-12-01"
MEASUREMENT_FIELDS = [
    "body_id", "source_id", "permitted_scope", "observed_meetings", "meetings_in_window",
    "cancelled_or_special", "missing_packets", "inaccessible_attachments", "earliest_meeting",
    "latest_meeting", "body_months_covered", "complete_interval", "notes",
]


def sha(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def reviewed_release_scope():
    rows = []
    for line in RELEASE_SOURCES.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        config, source, _adapter = line.split("\t")
        url = None
        current = None
        for row in (ROOT / config).read_text(encoding="utf-8").splitlines():
            if row.strip() == "[[sources]]":
                current = None
            match = __import__("re").match(r'\s*id\s*=\s*"([^"]+)"', row)
            if match:
                current = match.group(1)
            match = __import__("re").match(r'\s*url\s*=\s*"([^"]+)"', row)
            if match and current == source:
                url = match.group(1)
        rows.append({"source_id": source, "config": config, "url": url,
                     "scope_state": "reviewed_release_endpoint_scope",
                     "meeting_index_state": "not_a_meeting_index"})
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    packet = load(PACKET)
    school = load(SCHOOL)
    boards = {row["id"]: row for row in load(BOARDS)["bodies"]}

    candidates = []
    for source in packet["sources"]:
        if source["shape"] != "likely_index":
            continue
        bodies = source["body_bindings"]
        score = 0
        score += 3 if source["official_host"] else 0
        score += 3 if source["scheme_state"] == "https" else 0
        score += min(3, len(bodies))
        score += 2 if (source["evidence"].get("meeting_link_count") or 0) >= 2 else 0
        score -= 2 if not source["official_host"] else 0
        candidates.append({
            "source_id": source["source_id"],
            "url": source["url"],
            "host": source["host"],
            "path": source["path"],
            "kind": "board_records_index",
            "official_host": source["official_host"],
            "scheme_state": source["scheme_state"],
            "shape": source["shape"],
            "body_bindings": bodies,
            "shared_tenant": len(bodies) > 1,
            "evidence": source["evidence"],
            "permission_state": "owner_attestation_required",
            "policy_reviewed": False,
            "blocker": "no human source review recorded; packet lists the exact scope",
            "tractability_score": score,
        })
    school_verified = [row for row in school["rows"] if row["state"] in ("verified_index", "verified_record_page")]
    for row in school_verified:
        endpoint = row["endpoint"]
        candidates.append({
            "source_id": "school-records-" + row["jurisdiction_ref"].replace("us-co-school-", ""),
            "url": endpoint["url"],
            "host": (endpoint["url"].split("/")[2] if "://" in endpoint["url"] else ""),
            "path": "/" + "/".join(endpoint["url"].split("/")[3:]),
            "kind": "school_records_index" if row["state"] == "verified_index" else "school_meeting_record",
            "official_host": bool((endpoint["url"].split("/")[2] if "://" in endpoint["url"] else "").endswith((".gov", ".us"))),
            "scheme_state": "https",
            "shape": "likely_index" if row["state"] == "verified_index" else "single_record",
            "body_bindings": [{"id": row["jurisdiction_ref"], "name": row["name"]}],
            "shared_tenant": False,
            "evidence": {"http": endpoint.get("http"), "title": endpoint.get("title"),
                         "page_sha256": endpoint.get("sha256"), "meeting_link_count": None,
                         "retrieved_at": row.get("retrieved_at")},
            "permission_state": "owner_attestation_required",
            "policy_reviewed": False,
            "blocker": "no human source review recorded",
            "tractability_score": 5 if row["state"] == "verified_index" else 3,
        })

    candidates.sort(key=lambda item: (-item["tractability_score"], item["host"], item["path"]))
    shared_groups = defaultdict(list)
    for candidate in candidates:
        if candidate["shared_tenant"]:
            shared_groups[candidate["source_id"]].append(candidate)
    parent_routes = packet["triage"].get("parent_agency_opportunities", [])

    reviewed = reviewed_release_scope()
    permitted = [candidate for candidate in candidates if candidate["policy_reviewed"]]
    report = {
        "schema_version": SCHEMA,
        "generated_from": {
            "board_review_packet": {"path": str(PACKET.relative_to(ROOT)), "sha256": sha(PACKET)},
            "school_records_audit": {"path": str(SCHOOL.relative_to(ROOT)), "sha256": sha(SCHOOL)},
        },
        "target_window": {"start": WINDOW_START, "end": WINDOW_END, "months": 24,
                          "state": "not_measured",
                          "note": "No source has a recorded review, so no body-months have been measured."},
        "summary": {
            "candidate_sources": len(candidates),
            "board_candidates": sum(1 for candidate in candidates if candidate["kind"].startswith("board")),
            "school_candidates": sum(1 for candidate in candidates if candidate["kind"].startswith("school")),
            "permitted_sources": len(permitted),
            "owner_reviews_needed_for_all": len({candidate["source_id"] for candidate in candidates}),
            "bodies_that_one_shared_tenant_review_could_unlock": max(
                [len(item["body_bindings"]) for item in candidates], default=0),
            "already_reviewed_release_endpoints": len(reviewed),
            "already_reviewed_meeting_indexes": sum(1 for row in reviewed if row["meeting_index_state"] == "not_a_meeting_index") - len(reviewed),
            "measured_body_months": 0,
            "completed_body_lookbacks": 0,
        },
        "first_unlock_actions": [
            "Record one owner source review for the shared ccdhhdb.colorado.gov tenant (five body bindings) or the CODOT group (three sources) — this is the smallest owner action that unlocks the first measurement.",
            "Provide the private capture store, OCR/Tesseract sandbox and reviewed policies for document screening after the index enumeration.",
            "Renew the 12 release-endpoint reviews before 2026-12-09T22:30:23Z (separate scope; private store absent here).",
        ],
        "candidates": candidates,
        "shared_tenant_groups": {key: value for key, value in shared_groups.items()},
        "parent_agency_routes_unverified": parent_routes,
        "already_reviewed_release_endpoints": reviewed,
        "measurement_protocol": {
            "fields": MEASUREMENT_FIELDS,
            "steps": [
                "After an owner review is verified, enumerate the exact permitted index path over the target window and record every meeting/entry date.",
                "Reconcile cancellations, special meetings, missing packets, archived periods and inaccessible attachments.",
                "Record the shortest substantiated interval and body-months; a complete zero-qualifying-decision window is a useful documented result.",
                "Screen captured documents only under the evidence rules; keep motion, vote, contract, spending and deployment distinct.",
            ],
            "state": "blocked_no_reviewed_source",
        },
        "status": {
            "first_lookback_state": "blocked_no_source_review",
            "search_coverage_state": "not_established",
            "bodies_with_completed_lookback": 0,
            "bodies_with_measured_interval": 0,
        },
    }
    output = json.dumps(report, indent=1, sort_keys=False) + "\n"
    if args.check:
        if not OUTPUT.exists():
            raise SystemExit("missing lookback shortlist")
        if OUTPUT.read_text(encoding="utf-8") != output:
            raise SystemExit("lookback shortlist is stale; rerun without --check")
        print("lookback shortlist is current")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(output, encoding="utf-8")
    print(json.dumps(report["summary"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
