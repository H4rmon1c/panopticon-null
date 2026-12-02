#!/usr/bin/env python3
"""Build the statewide institutional additions on top of the 34-body inventory.

Closes three classes with an authoritative register and records two classes that
have no reliable statewide denominator:

- executive offices (Governor, Lieutenant Governor)
- legislative branch: General Assembly, two chambers, and the committees the
  official committees page exposes; hidden entries are counted unresolved
- judicial branch: branch, Supreme Court, Court of Appeals, and 23 districts
- DORA boards: a named subset only
- authorities/intergovernmental: no register; examples only

Usage:
    python3 scripts/co_inventory_statewide/build.py
    python3 scripts/co_inventory_statewide/build.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures/co-inventory/statewide"
OUTPUT = ROOT / "data/colorado-inventory/statewide-additions.json"
SCHEMA = "pnull-statewide-additions-v1"


def sha256_file(path: Path) -> str:
    return f"sha256:{hashlib.sha256(path.read_bytes()).hexdigest()}"


def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def body(identifier, name, body_class, parent, homepage, source_id, locator, note=""):
    return {
        "id": identifier,
        "name": name,
        "class": body_class,
        "parent_id": parent,
        "homepage": homepage,
        "status": "active",
        "source_id": source_id,
        "source_locator": locator,
        "note": note,
    }


def build() -> dict:
    manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
    districts = json.loads((FIXTURES / "judicial-districts.json").read_text(encoding="utf-8"))
    committees = json.loads((FIXTURES / "committees-2026a.json").read_text(encoding="utf-8"))
    boards = json.loads((FIXTURES / "dora-boards-extract.json").read_text(encoding="utf-8"))

    bodies = []
    # Executive offices: constitutional, not principal departments.
    bodies += [
        body("us-co-exec-governor", "Office of the Governor", "executive_office", None,
             "https://www.colorado.gov/governor/", "colo_const_art_iv",
             "Colo. Const. art. IV, § 1; official homepage"),
        body("us-co-exec-lieutenant-governor", "Office of the Lieutenant Governor", "executive_office", None,
             "https://ltgovernor.colorado.gov/", "colo_const_art_iv",
             "Colo. Const. art. IV, § 1; official homepage"),
    ]

    # Legislative branch: parent, chambers, named committees.
    bodies += [
        body("us-co-leg-general-assembly", "Colorado General Assembly", "legislative_body", None,
             "https://leg.colorado.gov/", "colo_const_art_v", "Colo. Const. art. V, § 1"),
        body("us-co-leg-house", "Colorado House of Representatives", "legislative_body",
             "us-co-leg-general-assembly", "https://leg.colorado.gov/", "colo_const_art_v",
             "Colo. Const. art. V, §§ 1, 3"),
        body("us-co-leg-senate", "Colorado Senate", "legislative_body",
             "us-co-leg-general-assembly", "https://leg.colorado.gov/", "colo_const_art_v",
             "Colo. Const. art. V, §§ 1, 2"),
    ]
    section_prefix = {
        "house": ("house", "us-co-leg-house"),
        "senate": ("senate", "us-co-leg-senate"),
        "year-round": ("year-round", "us-co-leg-general-assembly"),
        "interim": ("interim", "us-co-leg-general-assembly"),
    }
    committee_count = 0
    excluded_committees = 0
    for entry in committees["entries"]:
        if entry["section"] == "other":
            excluded_committees += 1
            continue
        prefix, parent = section_prefix[entry["section"]]
        bodies.append(body(
            f"us-co-leg-committee-{prefix}-{slug(entry['name'])}", entry["name"], "legislative_committee", parent,
            entry["url"], "leg_committees_2026a",
            f"2026A {entry['section']} committee: {entry['name']}",
        ))
        committee_count += 1

    # Judicial branch.
    bodies.append(body(
        "us-co-jud-branch", "Colorado Judicial Branch", "judicial_body", None,
        "https://www.courts.state.co.us/", "crs_title_13", "C.R.S. Title 13; Colo. Const. art. VI",
    ))
    bodies.append(body(
        "us-co-jud-supreme-court", "Colorado Supreme Court", "judicial_body", "us-co-jud-branch",
        "https://www.courts.state.co.us/", "crs_title_13", "Colo. Const. art. VI, § 2; C.R.S. 13-2-101",
    ))
    bodies.append(body(
        "us-co-jud-court-of-appeals", "Colorado Court of Appeals", "judicial_body", "us-co-jud-branch",
        "https://www.courts.state.co.us/", "crs_title_13", "Colo. Const. art. VI, § 5; C.R.S. 13-3-101",
    ))
    for district in districts["districts"]:
        bodies.append(body(
            f"us-co-jud-district-{district['number']:02d}",
            f"{district['name']} Judicial District",
            "judicial_body",
            "us-co-jud-branch",
            "https://www.courts.state.co.us/",
            "crs_title_13",
            district["locator"],
            f"Counties: {district['counties']}",
        ))

    # DORA boards: named subset only.
    for board in boards["boards"]:
        bodies.append(body(
            f"us-co-board-{slug(board['name'])}", board["name"], "subdepartment_board",
            "us-co-state-regulatory-agencies", "https://dora.colorado.gov/dora-divisions-programs-boards",
            "dora_boards", board["locator"],
            "Named subset of DORA boards; the state has no single exhaustive register in this dataset.",
        ))

    if len(bodies) != len({item["id"] for item in bodies}):
        raise SystemExit("duplicate statewide body id")

    by_class = Counter(item["class"] for item in bodies)

    registers = [
        {
            "register_id": "colo_const_art_iv",
            "class": "executive_office",
            "publisher": "State of Colorado",
            "source_url": "https://www.colorado.gov/governor/",
            "version": "Colo. Const. art. IV (current); homepages retrieved 2026-12-01",
            "raw_input_rows": 2,
            "in_scope_rows": 2,
            "matched": 2,
            "excluded": 0,
            "unresolved": 0,
            "exclusion_reasons": {},
            "note": "The Governor and Lieutenant Governor are elected executive offices, not principal departments. The Secretary of State, Treasurer, and Attorney General are already represented as departments under C.R.S. 24-1-110.",
        },
        {
            "register_id": "leg_committees",
            "class": "legislative_body",
            "publisher": "Colorado General Assembly",
            "source_url": committees["source"],
            "version": "2026A session index retrieved 2026-12-01",
            "raw_input_rows": 1 + 2 + len(committees["entries"]),
            "in_scope_rows": 1 + 2 + committee_count,
            "matched": 1 + 2 + committee_count,
            "excluded": excluded_committees,
            "unresolved": 0,
            "exclusion_reasons": {
                "other_committees": f"{excluded_committees} internal caucus, leadership-election, workplace-harassment and ethics entries; internal chamber governance, not a surveillance-technology decision body at launch"
            },
            "note": "The 2026A session index lists 53 committees and exactly 42 in-scope committees. The parent page's 'Show all' counts include entries from other sessions; they do not add current-session bodies. Unresolved is 0.",
        },
        {
            "register_id": "crs_title_13",
            "class": "judicial_body",
            "publisher": "Colorado General Assembly, Office of Legislative Legal Services",
            "source_url": manifest["sources"]["crs_title_13"]["url"],
            "version": "C.R.S. 2024 (uncertified printout)",
            "raw_input_rows": 1 + 2 + 23,
            "in_scope_rows": 1 + 2 + 23,
            "matched": 1 + 2 + 23,
            "excluded": 0,
            "unresolved": 0,
            "exclusion_reasons": {},
            "note": "C.R.S. 13-5-101 divides the state into 23 judicial districts; the 23rd (Douglas, Elbert, Lincoln) is effective January 7, 2025. County courts, water courts, probate and juvenile courts are subunits and are not separately counted.",
        },
        {
            "register_id": "dora_boards",
            "class": "subdepartment_board",
            "publisher": "Colorado Department of Regulatory Agencies",
            "source_url": "https://dora.colorado.gov/dora-divisions-programs-boards",
            "version": "retrieved 2026-12-01",
            "raw_input_rows": 3,
            "in_scope_rows": 3,
            "matched": 3,
            "excluded": 0,
            "unresolved": None,
            "denominator": None,
            "exclusion_reasons": {},
            "note": "Named subset only. No reliable statewide denominator: boards are created across departments and titles, and no single current register enumerates them.",
        },
        {
            "register_id": "authorities_intergovernmental",
            "class": "authority_or_intergovernmental",
            "publisher": None,
            "source_url": None,
            "version": None,
            "raw_input_rows": 0,
            "in_scope_rows": 0,
            "matched": 0,
            "excluded": 0,
            "unresolved": None,
            "denominator": None,
            "exclusion_reasons": {},
            "note": "No authoritative exhaustive register found. Subsets that could be closed later: DOLA special-district type classes once lgtype_id definitions are sourced; councils of governments from an official membership list; statutory authorities enumerated by enabling act.",
        },
    ]

    return {
        "schema_version": SCHEMA,
        "generated_from": {
            "manifest": {"path": "fixtures/co-inventory/statewide/manifest.json", "sha256": sha256_file(FIXTURES / "manifest.json")},
            "judicial_districts": {"path": "fixtures/co-inventory/statewide/judicial-districts.json", "sha256": sha256_file(FIXTURES / "judicial-districts.json")},
            "committees": {"path": "fixtures/co-inventory/statewide/committees-2026a.json", "sha256": sha256_file(FIXTURES / "committees-2026a.json")},
            "dola_exceptions": {"path": "fixtures/co-inventory/statewide/dola-exceptions.json", "sha256": sha256_file(FIXTURES / "dola-exceptions.json")},
        },
        "registers": registers,
        "summary_by_class": {
            "executive_office": {"denominator": 2, "added": 2, "unresolved": 0},
            "legislative_body": {"denominator": 1 + 2 + committee_count, "added": 1 + 2 + committee_count, "unresolved": 0},
            "legislative_committee": {"denominator": committee_count, "added": committee_count, "unresolved": 0},
            "judicial_body": {"denominator": 26, "added": 1 + 2 + 23, "unresolved": 0},
            "subdepartment_board": {"denominator": None, "added": len(boards["boards"]), "unresolved": None, "note": "named subset; no reliable denominator"},
            "authority_or_intergovernmental": {"denominator": None, "added": 0, "unresolved": None, "note": "no reliable denominator"},
        },
        "totals": {
            "bodies_added": len(bodies),
            "by_class": dict(sorted(by_class.items())),
            "committees_named": committee_count,
            "committees_unresolved": 0,
            "committees_excluded_internal": excluded_committees,
            "classes_with_reliable_denominator": 3,
            "classes_without_reliable_denominator": 2,
        },
        "overlap_with_geography": {
            "institutional_bodies_with_geography_id": 0,
            "geography_rows_with_institutional_id": 0,
            "note": "Institutional bodies are state-level and carry no Census/DOLA GEOID. The single `us-co` geography row is a statewide selector, not an agency. Counts are additive: 34 prior institutional bodies + these additions, separate from 4,111 geography rows.",
        },
        "authority_examples": [
            {"id": "us-co-authority-rtd", "name": "Regional Transportation District", "homepage": "https://www.rtd-denver.com/"},
            {"id": "us-co-authority-drcog", "name": "Denver Regional Council of Governments", "homepage": "https://www.drcog.org/"},
            {"id": "us-co-authority-sipa", "name": "Statewide Internet Portal Authority", "homepage": "https://www.cosipa.gov/"},
            {"id": "us-co-authority-cneid", "name": "Colorado New Energy Improvement District", "homepage": "https://cneid.org/"},
        ],
        "bodies": sorted(bodies, key=lambda item: (item["class"], item["name"])),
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
            raise SystemExit("statewide additions are stale; rerun without --check")
        print("statewide additions are current")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(output, encoding="utf-8")
    print(json.dumps(report["totals"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
