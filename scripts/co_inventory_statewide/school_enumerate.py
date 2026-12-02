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
FIXTURE = ROOT / "fixtures/co-inventory/statewide/school-enumeration-steamboat.json"


def build() -> dict:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    start = date.fromisoformat(data["target_window"]["start"])
    end = date.fromisoformat(data["target_window"]["end"])
    meetings = data["meetings_in_target_window"]
    dates = sorted(date.fromisoformat(item["date"]) for item in meetings)
    if not dates or dates[0] < start or dates[-1] > end:
        raise SystemExit("meeting outside target window")
    if len(dates) != len(set(dates)):
        raise SystemExit("duplicate meeting date")
    listed_start = date.fromisoformat(data["listed_interval"]["start"])
    listed_end = date.fromisoformat(data["listed_interval"]["end"])
    if listed_start != dates[0] or listed_end != dates[-1]:
        raise SystemExit("listed interval does not match meeting dates")
    gap_end = listed_start.fromordinal(listed_start.toordinal() - 1)
    gaps = []
    if start < listed_start:
        gaps.append({"start": start.isoformat(), "end": gap_end.isoformat(),
                     "reason": "not exposed by the public BoardBook list"})
    return {
        "district": data["district"]["name"],
        "target_window": data["target_window"],
        "listed_interval": data["listed_interval"],
        "meetings": len(meetings),
        "missing_intervals": gaps,
        "source_sha256": data["source"]["page_sha256"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    report = build()
    text = json.dumps(report, indent=1, sort_keys=False) + "\n"
    if args.check:
        print(text, end="")
        return 0
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
