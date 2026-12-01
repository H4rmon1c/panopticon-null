#!/usr/bin/env python3
"""Build the Colorado institutional-body inventory.

Registers:
- C.R.S. 24-1-110 (2024): 20 principal executive departments; 5 repealed or
  deleted clauses are accounted for as excluded.
- C.R.S. 23-5-124(6)(c) + 23-71-301 (2024): higher-education governing boards;
  11 active clauses, one of which (local college districts) is two bodies named
  by 23-71-301.
- Official tribal government sites: 2 sovereign tribal governments resident in
  Colorado.

Authorities/intergovernmental bodies have no authoritative exhaustive register;
they are recorded as having no reliable denominator and are not counted.

Usage:
    python3 scripts/co_inventory_institutions/build.py
    python3 scripts/co_inventory_institutions/build.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures/co-inventory/institutions"
BODIES = FIXTURES / "bodies.json"
MANIFEST = FIXTURES / "manifest.json"
OUTPUT = ROOT / "data/colorado-inventory/institutional-bodies.json"

SCHEMA = "pnull-institutional-bodies-v1"


def sha256_file(path: Path) -> str:
    return f"sha256:{hashlib.sha256(path.read_bytes()).hexdigest()}"


def build() -> dict:
    bodies = json.loads(BODIES.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    records = bodies["bodies"]

    if len(records) != len({record["id"] for record in records}):
        raise SystemExit("duplicate institutional body id")
    for record in records:
        for field in ("id", "name", "class", "source_id", "source_locator", "status"):
            if not record.get(field):
                raise SystemExit(f"missing {field} in {record.get('id')}")
        if record["class"] not in {
            "state_agency",
            "higher_education_governing_board",
            "tribal_government",
        }:
            raise SystemExit(f"unexpected class {record['class']}")

    by_class = Counter(record["class"] for record in records)
    state_rows = [record for record in records if record["class"] == "state_agency"]
    hied_rows = [record for record in records if record["class"] == "higher_education_governing_board"]
    tribal_rows = [record for record in records if record["class"] == "tribal_government"]

    registers = [
        {
            "register_id": "crs_24_1_110",
            "class": "state_agency",
            "publisher": manifest["sources"]["crs_24_1_110"]["publisher"],
            "source_url": manifest["sources"]["crs_24_1_110"]["url"],
            "version": "C.R.S. 2024 (uncertified printout)",
            "retrieved_at": manifest["retrieved_at"],
            "capture_sha256": f"sha256:{manifest['sources']['crs_24_1_110']['sha256']}",
            "extract": manifest["sources"]["crs_24_1_110"]["extract"],
            "denominator": 20,
            "denominator_scope": "principal executive departments created by C.R.S. 24-1-110(1)",
            "clauses_in_register": 25,
            "dispositions": {"matched": len(state_rows), "excluded": 5, "unresolved": 0},
            "excluded_reasons": {
                "repealed_or_deleted_clauses": [
                    "24-1-110(1)(f) repealed",
                    "24-1-110(1)(h) deleted by amendment",
                    "24-1-110(1)(j) deleted by amendment",
                    "24-1-110(1)(p) deleted by amendment",
                    "24-1-110(1)(s) repealed",
                ]
            },
            "not_in_register": [
                "Office of the Governor",
                "Office of the Lieutenant Governor",
                "Colorado General Assembly",
                "Colorado Judicial Branch",
                "boards, commissions and divisions inside a principal department",
            ],
        },
        {
            "register_id": "crs_23_5_124",
            "class": "higher_education_governing_board",
            "publisher": manifest["sources"]["crs_23_5_124"]["publisher"],
            "source_url": manifest["sources"]["crs_23_5_124"]["url"],
            "version": "C.R.S. 2024 (uncertified printout)",
            "retrieved_at": manifest["retrieved_at"],
            "capture_sha256": f"sha256:{manifest['sources']['crs_23_5_124']['sha256']}",
            "extract": manifest["sources"]["crs_23_5_124"]["extract"],
            "denominator": 12,
            "denominator_scope": "governing boards of state-supported institutions plus the two named local college district boards",
            "clauses_in_register": 12,
            "dispositions": {"matched": len(hied_rows), "excluded": 1, "unresolved": 0},
            "excluded_reasons": {
                "deleted_clause": ["23-5-124(6)(c)(V) deleted by amendment, L. 2003"],
            },
            "derivation": "10 named boards in 23-5-124(6)(c) + clause (VII) 'board of any local college district' resolved to Aims Community College and Colorado Mountain College by 23-71-301(1)",
            "not_in_register": [
                "Colorado Department of Higher Education (coordinating department, not a governing board)",
                "individual campuses, which are governed by their board",
                "private institutions",
            ],
        },
        {
            "register_id": "tribal_official_sites",
            "class": "tribal_government",
            "publisher": "official tribal governments",
            "source_url": "https://www.southernute-nsn.gov/ ; https://www.utemountainute.com/",
            "version": "official homepages retrieved 2026-12-01",
            "retrieved_at": manifest["retrieved_at"],
            "capture_sha256": {
                "southern_ute": f"sha256:{manifest['sources']['tribal_southern_ute']['sha256']}",
                "ute_mountain_ute": f"sha256:{manifest['sources']['tribal_ute_mountain_ute']['sha256']}",
            },
            "denominator": 2,
            "denominator_scope": "sovereign tribal governments with a reservation in Colorado",
            "dispositions": {"matched": len(tribal_rows), "excluded": 0, "unresolved": 0},
            "note": "Sovereignty means state and local public-record regimes do not govern these bodies; records requests must follow tribal law.",
        },
        {
            "register_id": "authorities_intergovernmental",
            "class": "authority_or_intergovernmental",
            "publisher": None,
            "source_url": None,
            "denominator": None,
            "denominator_scope": "no authoritative exhaustive register was found",
            "dispositions": {"matched": 0, "excluded": 0, "unresolved": None},
            "examples_not_counted": bodies["examples_not_counted"],
            "note": "Examples are listed for orientation only. They are not a denominator and must not be used to claim completeness.",
        },
    ]

    return {
        "schema_version": SCHEMA,
        "generated_from": {
            "bodies": {"path": "fixtures/co-inventory/institutions/bodies.json", "sha256": sha256_file(BODIES)},
            "manifest": {"path": "fixtures/co-inventory/institutions/manifest.json", "sha256": sha256_file(MANIFEST)},
        },
        "registers": registers,
        "summary_by_class": {
            "state_agency": {
                "register": "C.R.S. 24-1-110",
                "denominator": 20,
                "represented": len(state_rows),
                "unresolved": 0,
            },
            "higher_education_governing_board": {
                "register": "C.R.S. 23-5-124(6)(c) + 23-71-301",
                "denominator": 12,
                "represented": len(hied_rows),
                "unresolved": 0,
            },
            "tribal_government": {
                "register": "official tribal sites",
                "denominator": 2,
                "represented": len(tribal_rows),
                "unresolved": 0,
            },
            "authority_or_intergovernmental": {
                "register": None,
                "denominator": None,
                "represented": 0,
                "unresolved": None,
                "note": "no reliable denominator",
            },
        },
        "totals": {
            "bodies": len(records),
            "by_class": dict(sorted(by_class.items())),
            "classes_with_reliable_denominator": 3,
            "classes_without_reliable_denominator": 1,
            "unresolved": 0,
            "examples_not_counted": len(bodies["examples_not_counted"]),
        },
        "bodies": sorted(records, key=lambda record: (record["class"], record["name"])),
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
            raise SystemExit("institutional inventory is stale; rerun without --check")
        print("institutional inventory is current")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(output, encoding="utf-8")
    print(json.dumps(report["totals"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
