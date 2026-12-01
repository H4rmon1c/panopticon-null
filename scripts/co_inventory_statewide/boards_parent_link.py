#!/usr/bin/env python3
"""Link board bodies to a parent department only from official page evidence.

The Governor's appointment directory does not name a department. The existing
builder links 75 boards from an official-link host owned by a known department.
This script adds a second, narrower source: when the audited official page title
itself names one of the institutional department records, record that parent with
the page URL, digest, and title as evidence. Everything else stays
``not_established``; no inference from a board's name or mission.

Usage:
    python3 scripts/co_inventory_statewide/boards_parent_link.py
    python3 scripts/co_inventory_statewide/boards_parent_link.py --check
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AUDIT = ROOT / "fixtures/co-inventory/statewide/records-audit.json"
INSTITUTIONAL = ROOT / "data/colorado-inventory/institutional-bodies.json"
SCHEMA = "pnull-records-audit-v1"


def now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def department_index():
    bodies = json.loads(INSTITUTIONAL.read_text(encoding="utf-8"))["bodies"]
    rows = []
    for body in bodies:
        name = body["name"]
        if not name.lower().startswith("department of"):
            continue
        rows.append((name, f"Department of {name[len('Department of '):]}", body["id"]))
    rows.sort(key=lambda row: len(row[0]), reverse=True)
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    audit = json.loads(AUDIT.read_text(encoding="utf-8"))
    departments = department_index()
    if args.check:
        for row in audit["rows"]:
            parent = row.get("parent")
            if parent:
                if not parent.get("id") or not parent.get("evidence_url") or not parent.get("title"):
                    raise SystemExit("incomplete parent evidence on " + row["id"])
        known = {body["id"] for body in json.loads(INSTITUTIONAL.read_text(encoding="utf-8"))["bodies"]}
        for row in audit["rows"]:
            if row.get("parent") and row["parent"]["id"] not in known:
                raise SystemExit("unknown parent " + row["parent"]["id"])
        print("board parent linkage fixture is consistent")
        return 0
    changed = 0
    for row in audit["rows"]:
        if row.get("parent") or row.get("state") != "verified_record_page" and not row.get("title"):
            continue
        title = row.get("title") or ""
        for name, prefixed, identifier in departments:
            if re.search(r"\b" + re.escape(name) + r"\b", title, re.I) or re.search(r"\b" + re.escape(prefixed) + r"\b", title, re.I):
                row["parent"] = {
                    "id": identifier, "name": name,
                    "evidence_url": row["url"], "evidence_sha256": row.get("page_sha256"),
                    "title": title, "method": "official_page_title",
                }
                changed += 1
                break
    audit["retrieved_at"] = now()
    audit["parent_linkage"] = {"linked_from_titles": changed, "linked_at": audit["retrieved_at"]}
    AUDIT.write_text(json.dumps(audit, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"newly_linked": changed,
                      "parent_linkable_rows": sum(1 for row in audit["rows"] if row.get("title"))}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
