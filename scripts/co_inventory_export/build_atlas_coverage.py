#!/usr/bin/env python3
"""Build the Colorado coverage export used by the launch inventory.

This is an *accounting* artifact, not a new collection run. It joins three
checked-in public artifacts and states, per body, exactly what is known:

- web/panopticon-terminal/geography/colorado-jurisdictions.json (roster)
- web/panopticon-terminal/public/public-snapshot.json (released decisions)
- web/panopticon-terminal/public/research-signals.json (preliminary references)
- data/colorado-inventory/collection-coverage.json (optional, when present)

Every unknown is null, never zero. "records_not_indexed" means the repository
has no released decision for that body. It never means the body has no
surveillance technology. "search_not_established" means no public artifact
records a completed search of a stated date window.

Usage:
    python3 scripts/co_inventory_export/build_atlas_coverage.py
    python3 scripts/co_inventory_export/build_atlas_coverage.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GEOGRAPHY = ROOT / "web/panopticon-terminal/geography/colorado-jurisdictions.json"
SNAPSHOT = ROOT / "web/panopticon-terminal/public/public-snapshot.json"
RESEARCH = ROOT / "web/panopticon-terminal/public/research-signals.json"
COLLECTION = ROOT / "data/colorado-inventory/collection-coverage.json"
OUTPUT = ROOT / "data/colorado-inventory/atlas-coverage.v1.json"

SCHEMA = "pnull-atlas-coverage-v1"


def load(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build() -> dict:
    geography = load(GEOGRAPHY)
    snapshot = load(SNAPSHOT)
    research = load(RESEARCH)

    jurisdiction_ref = {
        entity["id"]: entity.get("jurisdiction_ref")
        for entity in snapshot["entities"]
        if entity.get("type") == "JURISDICTION"
    }
    decisions_by_geography: dict[str, list[dict]] = {}
    for decision in snapshot["entities"]:
        if decision.get("type") != "DECISION":
            continue
        for jurisdiction_id in decision.get("jurisdiction_ids") or []:
            ref = jurisdiction_ref.get(jurisdiction_id)
            if ref:
                decisions_by_geography.setdefault(ref, []).append(decision)

    references = Counter()
    reference_kinds: dict[str, Counter] = {}
    for record in research["records"]:
        ref = record.get("jurisdiction_ref")
        if not ref:
            continue
        references[ref] += 1
        reference_kinds.setdefault(ref, Counter())[record.get("kind", "unknown")] += 1

    attempts = {
        attempt["jurisdiction_ref"]: attempt
        for attempt in (research.get("coverage") or {}).get("search_attempts") or []
        if attempt.get("jurisdiction_ref")
    }

    collection_bodies: dict[str, dict] = {}
    collection_present = COLLECTION.exists()
    if collection_present:
        payload = load(COLLECTION)
        for body in payload.get("bodies") or []:
            if body.get("id"):
                collection_bodies[body["id"]] = body

    bodies = []
    for record in geography["jurisdictions"]:
        decisions = decisions_by_geography.get(record["id"], [])
        direct_rows = sum(len(decision.get("votes") or []) for decision in decisions)
        consent_rows = sum(
            len((decision.get("consent_block") or {}).get("roll_call") or [])
            for decision in decisions
        )
        attempt = attempts.get(record["id"])
        body = collection_bodies.get(record["id"], {})

        if decisions:
            search_state = body.get("screening_state", "not_established")
        elif attempt:
            search_state = "attempted_not_established"
        else:
            search_state = "not_attempted"

        bodies.append(
            {
                "id": record["id"],
                "name": record["name"],
                "kind": record["kind"],
                "code": record.get("code"),
                "register": {
                    "source_id": record.get("source_id"),
                    "locator": record.get("source_locator"),
                },
                "published": {
                    "state": "published_records" if decisions else "records_not_indexed",
                    "decision_count": len(decisions),
                    "decision_ids": sorted(decision["slug"] for decision in decisions),
                    "direct_vote_rows": direct_rows,
                    "consent_motion_rows": consent_rows,
                },
                "preliminary": {
                    "state": "preliminary_references" if references.get(record["id"]) else "none_indexed",
                    "reference_count": references.get(record["id"], 0),
                    "reference_kinds": dict(sorted(reference_kinds.get(record["id"], Counter()).items())),
                    "notice": "A preliminary reference is a lead, not an approval, award, or vote.",
                },
                "search": {
                    "state": search_state,
                    "last_checked_at": (attempt or {}).get("checked_at"),
                    "website_check": (attempt or {}).get("website_check"),
                    "documents_screened": (attempt or {}).get("documents_screened"),
                    "documents_failed": (attempt or {}).get("documents_failed"),
                    "documents_redirected": (attempt or {}).get("documents_redirected"),
                    "documents_queued": (attempt or {}).get("documents_queued"),
                    "portal_pages_checked": (attempt or {}).get("portal_pages_checked"),
                    "agenda_meeting_pages_screened": (attempt or {}).get("agenda_meeting_pages_screened"),
                    "lookback_period": (attempt or {}).get("lookback_period"),
                    "screening_complete": body.get("screening_complete", False),
                    "measured_interval": body.get("measured_interval"),
                },
            }
        )

    by_kind = Counter(body["kind"] for body in bodies)
    published = [body for body in bodies if body["published"]["decision_count"]]
    preliminary = [body for body in bodies if body["preliminary"]["reference_count"]]
    attempted = [body for body in bodies if body["search"]["website_check"]]
    reached = [body for body in bodies if body["search"].get("website_check") == "site_checked"]
    portal = [
        body
        for body in bodies
        if (body["search"].get("portal_pages_checked") or 0) > 0
        or (body["search"].get("agenda_meeting_pages_screened") or 0) > 0
    ]
    screening_complete = [body for body in bodies if body["search"]["screening_complete"]]

    return {
        "schema_version": SCHEMA,
        "generated_from": {
            "geography": {
                "path": "web/panopticon-terminal/geography/colorado-jurisdictions.json",
                "bytes": GEOGRAPHY.stat().st_size,
                "sha256": sha256_file(GEOGRAPHY),
                "source_archived_on": geography.get("source_archived_on"),
            },
            "snapshot": {
                "path": "web/panopticon-terminal/public/public-snapshot.json",
                "bytes": SNAPSHOT.stat().st_size,
                "sha256": sha256_file(SNAPSHOT),
                "dataset_version": snapshot.get("status", {}).get("dataset_version"),
            },
            "research": {
                "path": "web/panopticon-terminal/public/research-signals.json",
                "bytes": RESEARCH.stat().st_size,
                "sha256": sha256_file(RESEARCH),
                "generated_at": research.get("generated_at"),
            },
            "collection_coverage_present": collection_present,
        },
        "target_lookback": None,
        "search_coverage_state": "not_established",
        "caveats": [
            "records_not_indexed means this repository has no released decision for the body; it does not mean the body has no surveillance technology.",
            "preliminary_references are unconfirmed leads. They are not approvals, awards, votes, or deployments.",
            "search_not_established means no checked-in artifact establishes a completed search over a stated date window.",
            "The geography roster is not a complete inventory of Colorado public bodies.",
            "Portal pages can include other public bodies; a portal reference does not establish the responsible body.",
        ],
        "totals": {
            "geography_entries": len(bodies),
            "by_kind": dict(sorted(by_kind.items())),
            "bodies_with_published_records": len(published),
            "published_decisions": sum(body["published"]["decision_count"] for body in published),
            "direct_vote_rows": sum(body["published"]["direct_vote_rows"] for body in published),
            "bodies_with_preliminary_references": len(preliminary),
            "preliminary_references": sum(body["preliminary"]["reference_count"] for body in preliminary),
            "bodies_with_website_attempt": len(attempted),
            "bodies_with_website_reached": len(reached),
            "bodies_with_portal_or_agenda_screen": len(portal),
            "bodies_with_complete_screening": len(screening_complete),
            "bodies_without_published_records": len(bodies) - len(published),
        },
        "bodies": bodies,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail if the committed export differs")
    args = parser.parse_args()

    report = build()
    output = json.dumps(report, indent=1, sort_keys=False) + "\n"
    if args.check:
        if not OUTPUT.exists():
            raise SystemExit(f"missing {OUTPUT}")
        if OUTPUT.read_text(encoding="utf-8") != output:
            raise SystemExit("atlas coverage export is stale; rerun without --check")
        print("atlas coverage export is current")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(output, encoding="utf-8")
    totals = report["totals"]
    print(
        f"Wrote {OUTPUT.relative_to(ROOT)}: {totals['geography_entries']} bodies, "
        f"{totals['published_decisions']} published decisions, "
        f"{totals['preliminary_references']} preliminary references, "
        f"{totals['bodies_with_portal_or_agenda_screen']} portal/agenda screens"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
