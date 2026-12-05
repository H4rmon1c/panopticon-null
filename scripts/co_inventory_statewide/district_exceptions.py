#!/usr/bin/env python3
"""Resolve the DOLA district exceptions as far as the official fields permit.

The pinned DOLA extract supplies lgStatus, dateForme, dateDisso, prevName and
official URLs. Reconciliation with the register is already complete; this tool
reviews the 10 non-active matched rows and the 15 repeated names for legal
identity and current status. It never merges two LGIDs.

Usage:
    python3 scripts/co_inventory_statewide/district_exceptions.py
    python3 scripts/co_inventory_statewide/district_exceptions.py --check
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "fixtures/co-inventory/statewide/dola-exceptions.json"
OUTPUT = ROOT / "data/colorado-inventory/district-exceptions.json"
SCHEMA = "pnull-district-exceptions-v1"


def date(value):
    return (value or "")[:10] or None


def build() -> dict:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))

    inactive = []
    for row in data["non_active_matched"]:
        dissolved = date(row.get("date_disso"))
        if dissolved:
            resolution = "dissolved"
            basis = f"official dateDisso {dissolved}"
        else:
            resolution = "unresolved_status"
            basis = f"source status code {row.get('lgstatus_i')} with no dateDisso; code meaning is not defined in the pinned metadata"
        inactive.append(
            {
                "lgid": row["lgid"],
                "name": row["name"],
                "lgtype_id": row.get("lgtype_id"),
                "lgstatus_i": row.get("lgstatus_i"),
                "date_forme": date(row.get("date_forme")),
                "date_disso": dissolved,
                "prev_name": row.get("prev_name") or None,
                "resolution": resolution,
                "basis": basis,
            }
        )

    groups = []
    for group in data["duplicate_name_groups"]:
        rows = group["rows"]
        by_id = {row["lgid"]: row for row in rows}
        detail = []
        resolution = "distinct_provisional"
        reason = "distinct LGIDs with different formation dates or official URLs; not merged, status remains provisional"
        if any(row.get("prev_name") for row in rows):
            renamed = next(row for row in rows if row.get("prev_name"))
            detail.append(f"LGID {renamed['lgid']} previously named {renamed['prev_name']}")
            resolution = "renamed"
            reason = "a pinned prevName field records the rename; identity is resolved but both LGIDs stay distinct"
        elif any(date(row.get("date_disso")) for row in rows) and any(
            date(row.get("date_forme")) == date(next(r for r in rows if date(r.get("date_disso"))).get("date_disso"))
            for row in rows
        ):
            resolution = "dissolved_and_successor"
            reason = "one LGID has a dateDisso and another was formed the same day; succession is recorded, not a duplicate"
        elif len({(row.get("url") or "").strip().lower().replace("https://", "").replace("http://", "").rstrip("/") for row in rows if row.get("url")}) == 1 and sum(1 for row in rows if row.get("url")) > 1:
            resolution = "possible_duplicate_identity"
            reason = "two LGIDs share the same official URL; legal identity is not established, so they stay distinct and provisional"
        for row in rows:
            detail.append(
                f"LGID {row['lgid']} status {row.get('lgstatus_i')} formed {date(row.get('date_forme')) or 'unknown'} "
                f"dissolved {date(row.get('date_disso')) or '—'} city {row.get('mail_city') or row.get('phys_city') or '—'}"
            )
        groups.append(
            {
                "name": group["name"],
                "row_count": len(rows),
                "resolution": resolution,
                "reason": reason,
                "rows": [
                    {
                        "lgid": row["lgid"],
                        "lgstatus_i": row.get("lgstatus_i"),
                        "date_forme": date(row.get("date_forme")),
                        "date_disso": date(row.get("date_disso")),
                        "prev_name": row.get("prev_name") or None,
                        "city": row.get("mail_city") or row.get("phys_city") or None,
                        "url": row.get("url") or None,
                    }
                    for row in rows
                ],
                "evidence": detail,
            }
        )

    resolutions = Counter(group["resolution"] for group in groups)
    return {
        "schema_version": SCHEMA,
        "source": {
            "url": data["source"],
            "retrieved_at": data["retrieved_at"],
            "full_response_sha256": data["full_response_sha256"],
            "full_response_bytes": data["full_response_bytes"],
            "note": data["note"],
        },
        "non_active": {
            "rows": inactive,
            "total": len(inactive),
            "dissolved_resolved": sum(1 for row in inactive if row["resolution"] == "dissolved"),
            "unresolved": sum(1 for row in inactive if row["resolution"] == "unresolved_status"),
        },
        "duplicate_names": {
            "groups": groups,
            "total_groups": len(groups),
            "total_rows": sum(group["row_count"] for group in groups),
            "by_resolution": dict(sorted(resolutions.items())),
            "merged_or_changed": 0,
        },
        "totals": {
            "statuses_resolved": sum(1 for row in inactive if row["resolution"] == "dissolved"),
            "statuses_unresolved": sum(1 for row in inactive if row["resolution"] == "unresolved_status"),
            "identities_resolved_rename": resolutions.get("renamed", 0),
            "identities_resolved_succession": resolutions.get("dissolved_and_successor", 0),
            "identity_groups_possible_duplicate": resolutions.get("possible_duplicate_identity", 0),
            "identity_groups_left_provisional": resolutions.get("distinct_provisional", 0),
            "source_rows_changed": 0,
        },
        "notes": [
            "Matching every row in the register establishes reconciliation with that register, not legal identity or current operating status.",
            "Two bodies on one shared host remain distinct; a shared URL does not prove duplication.",
            "No LGID was merged, renamed in our data, or deleted. The resolution is an annotation.",
        ],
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
            raise SystemExit("district exceptions are stale; rerun without --check")
        print("district exceptions are current")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(output, encoding="utf-8")
    print(json.dumps(report["totals"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
