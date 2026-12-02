#!/usr/bin/env python3
"""Validate the school-district meeting enumeration fixture.

The fixture is an index-level enumeration, not a screening result. This script
checks the window arithmetic, meeting counts, and the explicit missing interval.
"""
from __future__ import annotations
import argparse, json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT = "fixtures/co-inventory/statewide/school-enumeration-steamboat.json"


def build(fixture: Path) -> dict:
    data = json.loads(fixture.read_text(encoding="utf-8"))
    start = date.fromisoformat(data["target_window"]["start"])
    end = date.fromisoformat(data["target_window"]["end"])
    meetings = data.get("meetings") if "meetings" in data else data["meetings_in_target_window"]
    dates = sorted(date.fromisoformat(item["date"]) for item in meetings)
    if not dates or dates[0] < start or dates[-1] > end:
        raise SystemExit("meeting outside target window")
    keys = [(item["date"], item.get("type", "")) for item in meetings]
    if len(keys) != len(set(keys)):
        raise SystemExit("duplicate meeting date/type")
    if "listed_interval" in data:
        listed_start = date.fromisoformat(data["listed_interval"]["start"])
        listed_end = date.fromisoformat(data["listed_interval"]["end"])
    else:
        listed_start, listed_end = dates[0], dates[-1]
    if listed_start != dates[0] or listed_end != dates[-1]:
        raise SystemExit("listed interval does not match meeting dates")
    gap_end = listed_start.fromordinal(listed_start.toordinal() - 1)
    gaps = []
    if start < listed_start:
        gaps.append({"start": start.isoformat(), "end": gap_end.isoformat(),
                     "reason": "not exposed by the public index"})
    if listed_end < end:
        gaps.append({"start": listed_end.fromordinal(listed_end.toordinal() + 1).isoformat(),
                     "end": end.isoformat(), "reason": "not exposed by the public index"})
    return {
        "district": data["district"]["name"],
        "target_window": data["target_window"],
        "listed_interval": {"start": listed_start.isoformat(), "end": listed_end.isoformat()},
        "meetings": len(meetings),
        "missing_intervals": gaps,
        "missing_regular_months": data.get("missing_regular_months", []),
        "source_sha256": data.get("source", {}).get("page_sha256") or [item["page_sha256"] for item in data.get("sources", [])],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", default=DEFAULT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    report = build(ROOT / args.fixture)
    text = json.dumps(report, indent=1, sort_keys=False) + "\n"
    if args.check:
        print(text, end="")
        return 0
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
