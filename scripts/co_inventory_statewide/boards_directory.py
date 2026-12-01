#!/usr/bin/env python3
"""Reconcile the Governor's Boards and Commissions Directory.

The directory is an official alphabetical listing of boards and commissions
requiring gubernatorial appointment. This builder:
- deduplicates repeated entries,
- excludes entries that are not Colorado state public bodies, with reasons,
- matches entries already represented in the institutional inventory,
- adds the remaining bodies with stable IDs and the directory's official link.

Usage:
    python3 scripts/co_inventory_statewide/boards_directory.py
    python3 scripts/co_inventory_statewide/boards_directory.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "fixtures/co-inventory/statewide/boards-directory.json"
INSTITUTIONAL = ROOT / "data/colorado-inventory/institutional-bodies.json"
STATEWIDE = ROOT / "data/colorado-inventory/statewide-additions.json"
OUTPUT = ROOT / "data/colorado-inventory/boards-directory.json"
RECORDS_AUDIT = ROOT / "fixtures/co-inventory/statewide/records-audit.json"
SCHEMA = "pnull-boards-directory-v1"

EXCLUDED = {
    "Caring For Colorado Foundation Board of Directors": "private foundation board, not a Colorado state public body",
    "Humanities, Board of Directors": "Colorado Humanities is a nonprofit corporation, not a state public body",
    "Pinnacol Assurance": "state-chartered workers' compensation insurer; not established as a state public body by this register",
    "FAIR Plan Association Board of Directors": "private insurance association board, not a state public body",
    "Selective Service System Local Boards": "federal Selective Service System, not a Colorado public body",
    "Education Commission of the States": "interstate nonprofit compact organization, not a Colorado state public body",
}

DUPLICATES = {
    "Veterinary Education Loan Repayment Council": "State Veterinary Education Loan Repayment Council",
    "The Uninsured Employer Board": "Uninsured Employer Board",
}

PARENT_BY_HOST = {
    "dpo.colorado.gov": "us-co-state-regulatory-agencies",
    "dora.colorado.gov": "us-co-state-regulatory-agencies",
    "banking.colorado.gov": "us-co-state-regulatory-agencies",
    "securities.colorado.gov": "us-co-state-regulatory-agencies",
    "dre.colorado.gov": "us-co-state-regulatory-agencies",
    "insurance.colorado.gov": "us-co-state-regulatory-agencies",
    "puc.colorado.gov": "us-co-state-regulatory-agencies",
    "occ.colorado.gov": "us-co-state-regulatory-agencies",
    "cdhs.colorado.gov": "us-co-state-human-services",
    "cdphe.colorado.gov": "us-co-state-public-health-and-environment",
    "cdle.colorado.gov": "us-co-state-labor-and-employment",
    "cdhe.colorado.gov": "us-co-state-higher-education",
    "cde.state.co.us": "us-co-state-education",
    "codot.gov": "us-co-state-transportation",
    "cpw.state.co.us": "us-co-state-natural-resources",
    "dnr.colorado.gov": "us-co-state-natural-resources",
    "drms.colorado.gov": "us-co-state-natural-resources",
    "cwcb.colorado.gov": "us-co-state-natural-resources",
    "cdola.colorado.gov": "us-co-state-local-affairs",
    "treasury.colorado.gov": "us-co-state-treasury",
    "coag.gov": "us-co-state-law",
    "ag.colorado.gov": "us-co-state-agriculture",
    "cdps.colorado.gov": "us-co-state-public-safety",
    "csp.colorado.gov": "us-co-state-public-safety",
}

INTERSTATE = {
    "Arkansas River Compact Administration",
    "Upper Colorado River Commission",
    "Western States Water Council",
    "Western Interstate Energy Board",
    "Western Interstate Commission on Higher Education",
    "Rocky Mountain Low-Level Radioactive Waste Compact",
    "Cumbres & Toltec Scenic Railroad Commission",
    "Colorado River Adaptive Management Work Group",
}


def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def normalized(value: str) -> str:
    text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    text = text.replace("&", " and ")
    text = re.sub(r"\b(colorado|state|the|of|for|and|board|commission)\b", " ", text)
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def inverted(value: str) -> str:
    if "," in value:
        head, tail = value.rsplit(",", 1)
        tail = re.sub(r"^(for|of)\s+", "", tail.strip())
        return f"{tail} {head}".strip()
    return value


def load_existing() -> list[dict]:
    bodies = []
    for path in (INSTITUTIONAL, STATEWIDE):
        bodies.extend(json.loads(path.read_text(encoding="utf-8"))["bodies"])
    return bodies


def build() -> dict:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    entries = payload["entries"]
    existing = load_existing()
    index = defaultdict(list)
    for body in existing:
        for key in {normalized(body["name"]), normalized(inverted(body["name"]))}:
            index[key].append(body)

    excluded_rows = []
    duplicate_rows = []
    matches = []
    new_bodies = []
    seen = set()
    for entry in sorted(entries, key=lambda item: item["name"].casefold()):
        name = entry["name"]
        if name in EXCLUDED:
            excluded_rows.append({"name": name, "reason": EXCLUDED[name]})
            continue
        canonical = DUPLICATES.get(name)
        if canonical:
            duplicate_rows.append({"name": name, "canonical": canonical,
                                   "reason": "same body listed twice under an article/word-order variant"})
            continue
        key = normalized(inverted(name)) or normalized(name)
        if key in seen:
            duplicate_rows.append({"name": name, "canonical": name,
                                   "reason": "duplicate normalized identity within the directory"})
            continue
        seen.add(key)
        hit = index.get(key)
        if hit:
            matches.append({"directory_name": name, "body_id": hit[0]["id"], "body_name": hit[0]["name"]})
            continue
        identifier = f"us-co-board-{slug(inverted(name))}"
        if any(item["id"] == identifier for item in new_bodies):
            identifier = f"{identifier}-{slug(name)[-12:]}"
        scope = "interstate" if name in INTERSTATE else "state"
        host = ""
        if entry.get("url"):
            from urllib.parse import urlparse
            host = (urlparse(entry["url"]).hostname or "").lower()
            if host.startswith("www."):
                host = host[4:]
        parent = PARENT_BY_HOST.get(host)
        new_bodies.append(
            {
                "id": identifier,
                "name": name,
                "class": "board_or_commission",
                "scope": scope,
                "parent_id": parent,
                "parent_link_state": "official_link_host" if parent else "not_established",
                "homepage": entry.get("url"),
                "homepage_state": "listed" if entry.get("url") else "not_listed",
                "records_endpoint_state": "not_verified",
                "status": "active",
                "source_id": "governor_boards_directory",
                "source_locator": f"Governor's Boards and Commissions Directory: {name}",
                "note": "Department/parent linkage is not established by this register; the official link is the directory entry.",
            }
        )

    audit = {}
    if RECORDS_AUDIT.exists():
        for row in json.loads(RECORDS_AUDIT.read_text(encoding="utf-8"))["rows"]:
            audit[row["id"]] = row
    for item in new_bodies:
        row = audit.get(item["id"])
        if row:
            item["records_endpoint_state"] = row["state"]
            item["records_link_count"] = row["records_link_count"]
            item["records_link_sample"] = [link for link, _text in row.get("records_links", [])[:2]]
            item["records_audit_http"] = row.get("http")
            if row.get("parent") and not item["parent_id"]:
                parent = row["parent"]
                item["parent_id"] = parent["id"]
                item["parent_link_state"] = "official_page_title"
                item["parent_evidence"] = {
                    "method": parent.get("method", "official_page_title"),
                    "title": parent.get("title"),
                    "url": parent.get("evidence_url"),
                    "sha256": parent.get("evidence_sha256"),
                }
            endpoint = row.get("endpoint")
            if endpoint and row.get("state") in ("verified_index", "verified_record_page"):
                item["records_endpoint_url"] = endpoint.get("url")
                item["records_endpoint_title"] = endpoint.get("title", "")
                item["records_endpoint_http"] = endpoint.get("http")
                item["records_endpoint_sha256"] = endpoint.get("sha256")
                item["records_endpoint_kind"] = endpoint.get("index_kind", "")
                item["records_endpoint_dates_in_window"] = endpoint.get("dates_in_window", 0)
        else:
            item["records_endpoint_state"] = "not_audited"

    in_scope = len(entries) - len(excluded_rows) - len(duplicate_rows)
    return {
        "schema_version": SCHEMA,
        "generated_from": {
            "directory": {
                "path": "fixtures/co-inventory/statewide/boards-directory.json",
                "sha256": f"sha256:{hashlib.sha256(FIXTURE.read_bytes()).hexdigest()}",
                "source": payload["source"],
                "retrieved_at": payload["retrieved_at"],
                "page_sha256": payload["page_sha256"],
            }
        },
        "register": {
            "register_id": "governor_boards_directory",
            "publisher": payload["publisher"],
            "source_url": payload["source"],
            "retrieved_at": payload["retrieved_at"],
            "raw_rows": len(entries),
            "duplicate_rows": len(duplicate_rows),
            "excluded_rows": len(excluded_rows),
            "in_scope_rows": in_scope,
            "matched_existing": len(matches),
            "newly_represented": len(new_bodies),
            "unresolved_rows": 0,
            "note": payload["note"],
        },
        "excluded": excluded_rows,
        "duplicates": duplicate_rows,
        "existing_matches": matches,
        "totals": {
            "listed_rows": len(entries),
            "unique_in_scope": in_scope,
            "new_bodies": len(new_bodies),
            "matched_existing": len(matches),
            "excluded": len(excluded_rows),
            "duplicate_rows": len(duplicate_rows),
            "with_official_link": sum(1 for body in new_bodies if body["homepage"]),
            "without_official_link": sum(1 for body in new_bodies if not body["homepage"]),
            "interstate_bodies": sum(1 for body in new_bodies if body["scope"] == "interstate"),
            "parent_linked": sum(1 for body in new_bodies if body["parent_id"]),
            "parent_not_established": sum(1 for body in new_bodies if not body["parent_id"]),
            "records_endpoints_verified": sum(1 for row in audit.values() if row["state"] == "verified_index"),
            "records_meeting_pages_verified": sum(1 for row in audit.values() if row["state"] == "verified_record_page"),
            "records_pages_audited": len(audit),
            "records_index_candidates": sum(1 for row in audit.values() if row["state"] in ("index_candidate", "document_candidate")),
            "records_pages_unreachable": sum(1 for row in audit.values() if row.get("http") not in ("200",) and row.get("state") not in ("skipped_robots",)),
            "records_pages_skipped_robots": sum(1 for row in audit.values() if row.get("state") == "skipped_robots"),
            "records_pages_not_audited": sum(1 for body in new_bodies if body.get("homepage") and body["id"] not in audit),
        },
        "bodies": new_bodies,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    report = build()
    output = json.dumps(report, indent=1, sort_keys=False) + "\n"
    if args.check:
        if not OUTPUT.exists():
            raise SystemExit(f"missing {OUTPUT}")
        if OUTPUT.read_text(encoding="utf-8") != output:
            raise SystemExit("boards directory reconciliation is stale; rerun without --check")
        print("boards directory reconciliation is current")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(output, encoding="utf-8")
    print(json.dumps(report["totals"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
