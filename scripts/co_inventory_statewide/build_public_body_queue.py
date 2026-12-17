#!/usr/bin/env python3
"""Build the durable Colorado public-body coverage work queue.

This resolves the existing register artifacts into one row per stable body ID.
It never derives coverage from directory presence. Missing websites, inactive or
dissolved bodies, unresolved duplicate identity groups, and shared hosts stay
explicit, and only a supplied measured coverage export can mark collection
progress.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
INVENTORY = ROOT / "data/colorado-inventory"
DEFAULT_OUTPUT = INVENTORY / "public-body-work-queue.v1.json"
GEOGRAPHY = ROOT / "web/panopticon-terminal/geography/colorado-jurisdictions.json"
INPUTS = {
    "atlas": INVENTORY / "atlas-coverage.v1.json",
    "institutional": INVENTORY / "institutional-bodies.json",
    "statewide": INVENTORY / "statewide-additions.json",
    "boards": INVENTORY / "boards-directory.json",
    "authorities": INVENTORY / "authorities.json",
    "district_exceptions": INVENTORY / "district-exceptions.json",
    "municipal_directory": ROOT / "configs/states/co-municipal-websites.v1.json",
    "school_directory": ROOT / "configs/states/co-school-websites.v1.json",
    "dola_websites": ROOT / "web/panopticon-terminal/geography/source-archives/dola_websites.json",
}
GENERIC_HOSTS = {"sites.google.com", "facebook.com", "www.facebook.com", "colorado.gov"}


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def norm_website(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value or any(ord(ch) < 32 for ch in value):
        return None
    if "://" not in value:
        value = "https://" + value
    try:
        parsed = urlsplit(value)
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
        return None
    if parsed.port not in (None, 80, 443):
        return None
    return value


def host_of(value):
    if not value:
        return None
    try:
        return urlsplit(value).hostname.removeprefix("www.").lower()
    except ValueError:
        return None


def stable_sort_key(item):
    return item["id"]


def build(coverage: dict | None = None) -> dict:
    atlas = load(INPUTS["atlas"])
    institutional = load(INPUTS["institutional"])
    statewide = load(INPUTS["statewide"])
    boards = load(INPUTS["boards"])
    authorities = load(INPUTS["authorities"])
    exceptions = load(INPUTS["district_exceptions"])
    municipal_dir = load(INPUTS["municipal_directory"])
    school_dir = load(INPUTS["school_directory"])
    geography_raw = load(GEOGRAPHY)

    websites = {}
    for row in municipal_dir.get("municipalities", []):
        if row.get("jurisdiction_ref") and norm_website(row.get("website_url")):
            websites[row["jurisdiction_ref"]] = norm_website(row["website_url"])
    for row in school_dir.get("school_districts", []):
        if row.get("jurisdiction_ref") and norm_website(row.get("website_url")):
            websites[row["jurisdiction_ref"]] = norm_website(row["website_url"])

    # Reuse the repository's conservative DOLA lead rule. Shared hosts and
    # non-active districts are excluded there rather than guessed at here.
    try:
        import colorado_special_districts
        for body_id, _name, url in colorado_special_districts.build(
                colorado_special_districts.pinned_source(), geography_raw["jurisdictions"]):
            websites[body_id] = url
    except (ValueError, OSError):
        # The queue still builds if a pinned archive is unavailable; the gap is
        # left visible instead of substituting a directory URL from elsewhere.
        pass

    bodies: dict[str, dict] = {}

    def add(record: dict, register: dict):
        ident = record["id"]
        if not isinstance(ident, str) or not ident or len(ident) > 220:
            raise ValueError("invalid public body id")
        entry = bodies.get(ident)
        if entry is None:
            entry = {
                "id": ident, "name": record.get("name") or ident,
                "kind": record.get("kind"), "class": record.get("class"),
                "parent_id": record.get("parent_id"), "status": record.get("status") or "active",
                "website": None, "website_state": "missing_in_inventories",
                "official_records_index": record.get("records_index_url"),
                "records_endpoint_state": record.get("records_endpoint_state"),
                "aliases": [], "registers": [], "identity_flags": [], "shared_host": False,
                "shared_host_count": 1, "inactive_basis": None, "notes": [],
                "verified": {"published_decisions": 0, "preliminary_references": 0, "body_state": "records_not_indexed"},
                "automated": None,
            }
            bodies[ident] = entry
        else:
            # Merge cross-register facts without overwriting a more specific
            # class or identity. Coverage and website facts are filled below.
            if not entry.get("parent_id") and record.get("parent_id"):
                entry["parent_id"] = record["parent_id"]
            if not entry.get("official_records_index") and record.get("records_index_url"):
                entry["official_records_index"] = record["records_index_url"]
        if record.get("homepage"):
            href = norm_website(record["homepage"])
            if href and href != entry.get("website"):
                if entry.get("website") and not entry["website_state"].startswith("present"):
                    pass
                entry["website"] = entry.get("website") or href
        for field in ("name",):
            if record.get(field) and entry.get(field) == ident:
                entry[field] = record[field]
        entry["registers"].append(register)

    for item in atlas.get("bodies", []):
        add({
            "id": item["id"], "name": item["name"], "kind": item.get("kind"),
            "parent_id": item.get("parent_id"), "status": "active",
        }, {"register": "colorado_geography_roster", "source_id": item.get("register", {}).get("source_id"),
            "source_locator": item.get("register", {}).get("locator")})
    for item in institutional.get("bodies", []):
        add({"id": item["id"], "name": item["name"], "class": item.get("class"),
             "parent_id": item.get("parent_id"), "homepage": item.get("homepage"),
             "status": item.get("status", "active")},
            {"register": "institutional_registers", "source_id": item.get("source_id"),
             "source_locator": item.get("source_locator")})
    for item in statewide.get("bodies", []):
        add({"id": item["id"], "name": item["name"], "class": item.get("class"),
             "parent_id": item.get("parent_id"), "homepage": item.get("homepage"),
             "status": item.get("status", "active")},
            {"register": "statewide_additions", "source_id": item.get("source_id"),
             "source_locator": item.get("source_locator")})
    for item in authorities.get("bodies", []):
        add({"id": item["id"], "name": item["name"], "class": item.get("class"),
             "parent_id": item.get("parent_id"), "homepage": item.get("homepage"),
             "status": item.get("status", "active")},
            {"register": "dola_authorities", "source_id": item.get("source_id"),
             "source_locator": item.get("source_locator")})
    for item in boards.get("bodies", []):
        add({"id": item["id"], "name": item["name"], "class": item.get("class"),
             "parent_id": item.get("parent_id"), "homepage": item.get("homepage"),
             "status": item.get("status", "active"),
             "records_index_url": item.get("records_index_url"),
             "records_endpoint_state": item.get("records_endpoint_state")},
            {"register": "governor_boards_and_commissions", "source_id": item.get("source_id"),
             "source_locator": item.get("source_locator")})

    # Apply explicit inactive/dissolved and duplicate identity findings.
    for flag in exceptions.get("non_active", {}).get("rows", []):
        body = bodies.get("dola-district-" + str(flag.get("lgid")))
        if not body:
            continue
        resolution = flag.get("resolution") or "non_active"
        body["status"] = "inactive" if resolution == "dissolved" else "status_unresolved"
        body["identity_flags"].append({"kind": "dola_status", "value": resolution,
                                       "basis": flag.get("basis") or flag.get("reason")})
        if resolution == "dissolved":
            body["inactive_basis"] = flag.get("basis")
        if flag.get("prev_name") and flag["prev_name"] not in body["aliases"]:
            body["aliases"].append(flag["prev_name"])
            body["identity_flags"].append({"kind": "renamed", "value": flag["prev_name"],
                                           "basis": "DOLA previous name field"})
    for group in exceptions.get("duplicate_names", {}).get("groups", []):
        resolution = group.get("resolution", "unresolved")
        for row in group.get("rows", []):
            body = bodies.get("dola-district-" + str(row.get("lgid")))
            if not body:
                continue
            body["identity_flags"].append({"kind": "duplicate_name_group", "value": resolution,
                                           "basis": group.get("reason")})
            if resolution in ("possible_duplicate", "unresolved"):
                body["status"] = "identity_unresolved"
    for row in load(INVENTORY / "dola-type-reconciliation.json").get("non_active_and_exceptions", {}).get("named_non_active_rows", []):
        body = bodies.get("dola-district-" + str(row.get("lgid")))
        if body and body["status"] == "active":
            body["status"] = "non_active_in_dola"
            body["identity_flags"].append({"kind": "dola_non_active_status",
                                           "value": str(row.get("status_code")),
                                           "basis": "DOLA status code and last_update " + str(row.get("last_update"))})
    # Non-geography artifacts may carry their own inactive marker.
    for item in boards.get("bodies", []):
        body = bodies.get(item["id"])
        if body and item.get("status") not in (None, "active"):
            body["status"] = item["status"]
            body["identity_flags"].append({"kind": "register_status", "value": item["status"],
                                           "basis": "board directory status"})

    # Website and shared-host facts. A website is not evidence that records
    # were searched or that a relevant decision exists.
    for ident, body in bodies.items():
        known = websites.get(ident) or body.get("website")
        if known:
            body["website"] = known
            body["website_state"] = "official_site_lead"
        if not body.get("official_records_index") and body.get("records_endpoint_state") in (None, "no_candidate"):
            # Keep any record endpoint that a register actually pinned.
            pass
    host_counts = Counter(host_of(body.get("website")) for body in bodies.values() if body.get("website"))
    for body in bodies.values():
        host = host_of(body.get("website"))
        if host:
            count = host_counts[host]
            body["shared_host_count"] = count
            body["shared_host"] = count > 1 and host not in GENERIC_HOSTS
            if body["shared_host"]:
                body["identity_flags"].append({"kind": "shared_host", "value": host,
                                               "basis": "more than one body uses this host; tenant attribution is required"})
        if not body.get("website"):
            body["website_state"] = "missing_in_inventories"
        if body.get("status") != "active":
            body["identity_flags"].append({"kind": "inactive_or_unresolved_body", "value": body["status"],
                                           "basis": "register status was not active"})
        body["registers"] = sorted({json.dumps(item, sort_keys=True) for item in body["registers"]})
        body["registers"] = [json.loads(item) for item in body["registers"]]

    # Verified released decisions are counted separately from automated extracts.
    for item in atlas.get("bodies", []):
        body = bodies.get(item["id"])
        if not body:
            continue
        published = item.get("published", {})
        preliminary = item.get("preliminary", {})
        body["verified"] = {
            "published_decisions": published.get("decision_count", 0),
            "direct_vote_rows": published.get("direct_vote_rows", 0),
            "preliminary_references": preliminary.get("reference_count", 0),
            "body_state": published.get("state", "records_not_indexed"),
        }

    measured = {}
    if coverage:
        for row in coverage.get("bodies", []):
            measured.setdefault(row["body_id"], []).append(row)
    for ident, rows in measured.items():
        body = bodies.get(ident)
        if not body:
            continue
        body["automated"] = {
            "sources": [
                {
                    "source_id": row["source_id"], "policy": row["policy"],
                    "index_checked": row["index_checked"], "months_assessed": row["months_assessed"],
                    "months_with_indexed_meeting": row["months_with_indexed_meeting"],
                    "months_with_screened_documents": row["months_with_screened_documents"],
                    "meetings_in_target": row["meetings_in_target"],
                    "documents_discovered": row["documents_discovered"],
                    "documents_screened": row["documents_screened"],
                    "documents_partial": row["documents_partial"],
                    "documents_failed": row["documents_failed"],
                    "decisions_published": row["decisions_published"],
                    "named_votes_direct": row["named_votes_direct"],
                    "named_votes_consent_block": row["named_votes_consent_block"],
                    "complete_months": row["complete_months"],
                    "lookback_complete": row["complete_24_month_lookback"],
                }
                for row in rows
            ],
            "decisions_published": sum(row["decisions_published"] for row in rows),
            "named_votes_direct": sum(row["named_votes_direct"] for row in rows),
            "named_votes_consent_block": sum(row["named_votes_consent_block"] for row in rows),
            "months_checked": max((row["months_assessed"] for row in rows), default=0),
            "complete_24_month_lookback": any(row["complete_24_month_lookback"] for row in rows),
            "generated_at": coverage.get("generated_at"),
        }

    def queue_state(body):
        if body["status"] != "active":
            return "identity_or_status_unresolved", 5, "verify body identity/status before collection"
        automated = body.get("automated")
        if automated:
            sources = automated.get("sources", [])
            allowed = any((source.get("policy") or {}).get("decision") == "allowed" for source in sources)
            blocked_only = bool(sources) and all((source.get("policy") or {}).get("decision") == "blocked" for source in sources)
            indexed = any(source.get("index_checked") for source in sources)
            if allowed and indexed:
                return "automated_collection_started", 1, "continue 24-month collection and screening"
            if allowed:
                return "automated_policy_allowed_index_pending", 2, "read and reconcile the official meeting index"
            if blocked_only:
                return "blocked_source_access", 2, "find an alternative official source; do not bypass the blocked host"
        if body.get("official_records_index"):
            return "official_records_endpoint_known", 2, "run a document-first adapter on the official records endpoint"
        if body.get("website"):
            return "official_site_known", 3, "discover the official meeting index and bind the body to it"
        return "website_missing", 4, "discover the official site through a clerk, state, or register directory"

    for body in bodies.values():
        state, priority, action = queue_state(body)
        body["queue_state"] = state
        body["priority"] = priority
        body["next_action"] = action

    ordered = sorted(bodies.values(), key=lambda item: (item["priority"], item["id"]))
    kinds = Counter(body.get("kind") or body.get("class") or "unclassified" for body in ordered)
    registers = Counter(register["register"] for body in ordered for register in body["registers"])
    statuses = Counter(body["status"] for body in ordered)
    queue_states = Counter(body["queue_state"] for body in ordered)
    report = {
        "schema_version": "pnull-public-body-work-queue-v1",
        "generated_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat().replace("+00:00", "Z"),
        "inputs": [
            {"path": str(path.relative_to(ROOT)), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
            for path in INPUTS.values() if path.exists()
        ],
        "scope_note": "One row per stable body id after merging the existing reconciled registers. A directory row is not coverage. Counts of bodies and bodies with websites must not be reported as searched jurisdictions.",
        "target_lookback": {"months": 24, "start": "2024-12-01", "end": "2026-12-01"},
        "totals": {
            "bodies": len(ordered), "register_rows": sum(registers.values()),
            "by_kind": dict(sorted(kinds.items())), "by_status": dict(sorted(statuses.items())),
            "by_queue_state": dict(sorted(queue_states.items())), "by_register": dict(sorted(registers.items())),
            "bodies_with_official_website": sum(1 for body in ordered if body.get("website")),
            "bodies_without_website": sum(1 for body in ordered if not body.get("website")),
            "shared_host_bodies": sum(1 for body in ordered if body.get("shared_host")),
            "identity_or_status_unresolved": sum(1 for body in ordered if body["status"] != "active"),
            "bodies_with_verified_released_decisions": sum(1 for body in ordered if body["verified"]["published_decisions"]),
            "bodies_with_automated_collection": sum(1 for body in ordered if body.get("automated")),
            "bodies_with_complete_24_month_lookback": sum(1 for body in ordered if (body.get("automated") or {}).get("complete_24_month_lookback")),
            "automated_decisions_published": sum((body.get("automated") or {}).get("decisions_published", 0) for body in ordered),
        },
        "next_batch": [body["id"] for body in ordered[:100]],
        "bodies": ordered,
    }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--coverage", type=Path, help="measured automated coverage export to attach")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--check", action="store_true", help="verify the output matches a fresh build (ignoring generated_at)")
    args = parser.parse_args()
    coverage = load(args.coverage) if args.coverage else None
    report = build(coverage)
    if args.check:
        current = load(args.output)
        left = {k: v for k, v in current.items() if k not in ("generated_at",)}
        right = {k: v for k, v in report.items() if k not in ("generated_at",)}
        if left != right:
            raise SystemExit("public-body work queue is not current")
        print("public-body work queue is current")
        return
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_name("." + args.output.name + ".tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    temporary.replace(args.output)
    print(f"wrote {report['totals']['bodies']} bodies to {args.output}")


if __name__ == "__main__":
    main()
