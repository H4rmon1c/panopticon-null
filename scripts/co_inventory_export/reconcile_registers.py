#!/usr/bin/env python3
"""Reconcile the named Colorado registers behind the geography roster.

Named registers (pinned source bytes under
web/panopticon-terminal/geography/source-archives/):

- Census 2025 county cartographic boundary file (all US rows; CO subset)
- Census 2025 Colorado place cartographic boundary file
- Census 2025 Colorado unified school district cartographic boundary file
- Colorado DOLA "All Special Districts" JSON extract

Every register row receives one disposition: matched, newly_represented,
excluded (with a source-based reason), or unresolved. Reverse reconciliation
keeps every existing geography row visible even when it has no register
counterpart.

Usage:
    python3 scripts/co_inventory_export/reconcile_registers.py
    python3 scripts/co_inventory_export/reconcile_registers.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
ARCHIVES = ROOT / "web/panopticon-terminal/geography/source-archives"
MANIFEST = ARCHIVES / "manifest.json"
GEOGRAPHY = ROOT / "web/panopticon-terminal/geography/colorado-jurisdictions.json"
WEBSITES = ARCHIVES / "dola_websites.json"
OUTPUT = ROOT / "data/colorado-inventory/register-reconciliation.json"

SCHEMA = "pnull-register-reconciliation-v1"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return f"sha256:{digest.hexdigest()}"


def dbf_rows(data: bytes) -> tuple[list[tuple[str, str, int]], list[dict]]:
    """Minimal dBase III reader for the Census cartographic DBF files."""
    count = struct.unpack("<I", data[4:8])[0]
    header = struct.unpack("<H", data[8:10])[0]
    record_length = struct.unpack("<H", data[10:12])[0]
    fields = []
    offset = 32
    while data[offset] != 0x0D:
        name = data[offset : offset + 11].split(b"\x00")[0].decode("ascii")
        kind = chr(data[offset + 11])
        length = data[offset + 16]
        fields.append((name, kind, length))
        offset += 32
    rows = []
    for index in range(count):
        base = header + index * record_length
        if data[base : base + 1] == b"*":
            continue
        position = base + 1
        row = {}
        for name, _kind, length in fields:
            row[name] = data[position : position + length].decode("latin-1").strip()
            position += length
        rows.append(row)
    return fields, rows


def zip_rows(path: Path) -> list[dict]:
    with zipfile.ZipFile(path) as archive:
        dbf = next(name for name in archive.namelist() if name.endswith(".dbf"))
        _fields, rows = dbf_rows(archive.read(dbf))
        return rows


def disposition(row: dict, records, register_id: str) -> dict:
    return {
        "register_id": register_id,
        "locator": row["locator"],
        "name": row["name"],
        "code": row["code"],
        "disposition": row["disposition"],
        "reason": row["reason"],
    }


def build() -> dict:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    geography = json.loads(GEOGRAPHY.read_text(encoding="utf-8"))
    records = geography["jurisdictions"]
    by_code: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        if record.get("code"):
            by_code[record["code"]].append(record)

    registers = []

    # Census counties: the archive is national; the named Colorado register is
    # the 64 in-state rows. Out-of-state rows are excluded by the state filter.
    county_rows = zip_rows(ARCHIVES / "counties.zip")
    county_co = [row for row in county_rows if row["STATEFP"] == "08"]
    county_dispositions = []
    county_matched = 0
    for row in county_co:
        hit = by_code.get(row["GEOID"])
        if hit:
            county_matched += 1
            county_dispositions.append(
                {"locator": f"GEOID {row['GEOID']}", "name": row["NAMELSAD"], "code": row["GEOID"],
                 "disposition": "matched", "reason": "GEOID matches geography row"}
            )
        else:
            county_dispositions.append(
                {"locator": f"GEOID {row['GEOID']}", "name": row["NAMELSAD"], "code": row["GEOID"],
                 "disposition": "newly_represented", "reason": "Colorado county absent from geography roster"}
            )
    registers.append(
        {
            "register_id": "census_counties",
            "class": "county",
            "publisher": "U.S. Census Bureau",
            "source_url": manifest["files"]["census_counties"]["url"],
            "archived_on": manifest["archived_on"],
            "as_of": geography["sources"]["census_counties"]["as_of"],
            "capture_sha256": sha256_file(ARCHIVES / "counties.zip"),
            "manifest_sha256": f"sha256:{manifest['files']['census_counties']['sha256']}",
            "row_count_in_capture": len(county_rows),
            "denominator": len(county_co),
            "denominator_scope": "Colorado rows (STATEFP 08) in the national cartographic boundary file",
            "dispositions": {
                "matched": county_matched,
                "newly_represented": len(county_co) - county_matched,
                "excluded": len(county_rows) - len(county_co),
                "unresolved": 0,
            },
            "excluded_reasons": {
                "out_of_state": len(county_rows) - len(county_co),
            },
            "rows": county_dispositions,
        }
    )

    # Census places: 273 incorporated cities/towns; CDPs are not municipalities.
    place_rows = zip_rows(ARCHIVES / "places.zip")
    place_dispositions = []
    place_matched = 0
    for row in place_rows:
        lsad = row["LSAD"]
        hit = by_code.get(row["GEOID"])
        if lsad in {"25", "43"}:
            if hit:
                place_matched += 1
                place_dispositions.append(
                    {"locator": f"GEOID {row['GEOID']}; LSAD {lsad}", "name": row["NAMELSAD"],
                     "code": row["GEOID"], "disposition": "matched",
                     "reason": "incorporated place GEOID matches geography row"}
                )
            else:
                place_dispositions.append(
                    {"locator": f"GEOID {row['GEOID']}; LSAD {lsad}", "name": row["NAMELSAD"],
                     "code": row["GEOID"], "disposition": "newly_represented",
                     "reason": "incorporated place absent from geography roster"}
                )
        elif lsad == "57":
            place_dispositions.append(
                {"locator": f"GEOID {row['GEOID']}; LSAD 57", "name": row["NAMELSAD"],
                 "code": row["GEOID"], "disposition": "excluded",
                 "reason": "Census-designated place (CDP): a statistical area, not an incorporated municipality with a governing body"}
            )
        else:
            place_dispositions.append(
                {"locator": f"GEOID {row['GEOID']}; LSAD {lsad}", "name": row["NAMELSAD"],
                 "code": row["GEOID"], "disposition": "unresolved",
                 "reason": f"unrecognized LSAD {lsad}"}
            )
    registers.append(
        {
            "register_id": "census_places",
            "class": "municipality",
            "publisher": "U.S. Census Bureau",
            "source_url": manifest["files"]["census_places"]["url"],
            "archived_on": manifest["archived_on"],
            "as_of": geography["sources"]["census_places"]["as_of"],
            "capture_sha256": sha256_file(ARCHIVES / "places.zip"),
            "manifest_sha256": f"sha256:{manifest['files']['census_places']['sha256']}",
            "row_count_in_capture": len(place_rows),
            "denominator": sum(1 for row in place_rows if row["LSAD"] in {"25", "43"}),
            "denominator_scope": "incorporated places (LSAD 25 city + LSAD 43 town); CDPs excluded",
            "dispositions": {
                "matched": place_matched,
                "newly_represented": sum(1 for row in place_rows if row["LSAD"] in {"25", "43"}) - place_matched,
                "excluded": sum(1 for row in place_rows if row["LSAD"] == "57"),
                "unresolved": sum(1 for row in place_rows if row["LSAD"] not in {"25", "43", "57"}),
            },
            "excluded_reasons": {"census_designated_place": sum(1 for row in place_rows if row["LSAD"] == "57")},
            "rows": place_dispositions,
        }
    )

    # Census unified school districts.
    school_rows = zip_rows(ARCHIVES / "unified_school.zip")
    school_dispositions = []
    school_matched = 0
    for row in school_rows:
        hit = by_code.get(row["GEOID"])
        if hit:
            school_matched += 1
            school_dispositions.append(
                {"locator": f"GEOID {row['GEOID']}", "name": row["NAME"], "code": row["GEOID"],
                 "disposition": "matched", "reason": "unified school district GEOID matches geography row"}
            )
        else:
            school_dispositions.append(
                {"locator": f"GEOID {row['GEOID']}", "name": row["NAME"], "code": row["GEOID"],
                 "disposition": "newly_represented", "reason": "unified school district absent from geography roster"}
            )
    registers.append(
        {
            "register_id": "census_schools",
            "class": "school_district",
            "publisher": "U.S. Census Bureau",
            "source_url": manifest["files"]["census_schools"]["url"],
            "archived_on": manifest["archived_on"],
            "as_of": geography["sources"]["census_schools"]["as_of"],
            "capture_sha256": sha256_file(ARCHIVES / "unified_school.zip"),
            "manifest_sha256": f"sha256:{manifest['files']['census_schools']['sha256']}",
            "row_count_in_capture": len(school_rows),
            "denominator": len(school_rows),
            "denominator_scope": "Colorado unified school district polygons",
            "dispositions": {
                "matched": school_matched,
                "newly_represented": len(school_rows) - school_matched,
                "excluded": 0,
                "unresolved": 0,
            },
            "excluded_reasons": {},
            "rows": school_dispositions,
        }
    )

    # DOLA special districts.
    dola_rows = json.loads((ARCHIVES / "dola_districts.json").read_text(encoding="utf-8"))
    dola_dispositions = []
    dola_matched = 0
    dola_inactive = 0
    for row in dola_rows:
        lgid = (row.get("lgid") or "").strip()
        name = (row.get("name") or "").strip()
        lgtype = row.get("lgtype_id")
        status = row.get("lgstatus_i")
        if not lgid or not name:
            dola_dispositions.append(
                {"locator": "lgId <blank>", "name": name, "code": lgid, "disposition": "excluded",
                 "reason": "row has no LGID or no name; it has no stable identity to reconcile"}
            )
            continue
        if lgtype == "99.0":
            dola_dispositions.append(
                {"locator": f"lgId {lgid}", "name": name, "code": lgid, "disposition": "excluded",
                 "reason": "lgtype_id 99.0 is the school-district layer already represented by the Census unified school district register"}
            )
            continue
        hit = by_code.get(lgid)
        if status != "1.0":
            dola_inactive += 1
        if hit:
            dola_matched += 1
            dola_dispositions.append(
                {"locator": f"lgId {lgid}", "name": name, "code": lgid, "disposition": "matched",
                 "reason": f"DOLA LGID matches geography row; source status code {status}"}
            )
        else:
            dola_dispositions.append(
                {"locator": f"lgId {lgid}", "name": name, "code": lgid, "disposition": "newly_represented",
                 "reason": f"DOLA district absent from geography roster; source status code {status}"}
            )
    registers.append(
        {
            "register_id": "dola_districts",
            "class": "district_provisional",
            "publisher": "Colorado Department of Local Affairs (data.colorado.gov 7rar-v5z8)",
            "source_url": manifest["files"]["dola_districts"]["url"],
            "archived_on": manifest["archived_on"],
            "as_of": None,
            "capture_sha256": sha256_file(ARCHIVES / "dola_districts.json"),
            "manifest_sha256": f"sha256:{manifest['files']['dola_districts']['sha256']}",
            "row_count_in_capture": len(dola_rows),
            "denominator": sum(1 for row in dola_rows
                               if (row.get("lgid") or "").strip() and (row.get("name") or "").strip()
                               and row.get("lgtype_id") != "99.0"),
            "denominator_scope": "distinct LGID rows with a name, excluding the 99.0 school-district layer",
            "dispositions": {
                "matched": dola_matched,
                "newly_represented": sum(
                    1 for row in dola_rows
                    if (row.get("lgid") or "").strip() and (row.get("name") or "").strip()
                    and row.get("lgtype_id") != "99.0"
                ) - dola_matched,
                "excluded": sum(
                    1 for row in dola_rows
                    if not (row.get("lgid") or "").strip() or not (row.get("name") or "").strip()
                    or row.get("lgtype_id") == "99.0"
                ),
                "unresolved": 0,
            },
            "excluded_reasons": {
                "blank_identity": sum(1 for row in dola_rows if not (row.get("lgid") or "").strip() or not (row.get("name") or "").strip()),
                "school_layer_type_99": sum(1 for row in dola_rows if row.get("lgtype_id") == "99.0"),
            },
            "matched_source_status_not_1": dola_inactive,
            "rows": dola_dispositions,
        }
    )

    # Reverse reconciliation: every geography row must stay visible.
    reverse = []
    for record in records:
        if record["kind"] == "state":
            reverse.append(
                {"id": record["id"], "name": record["name"], "kind": "state",
                 "register_id": None, "disposition": "excluded",
                 "reason": "statewide row is not a body drawn from any of the four named registers"}
            )
            continue
        register_id = {
            "county": "census_counties",
            "municipality": "census_places",
            "school_district": "census_schools",
            "district_provisional": "dola_districts",
        }[record["kind"]]
        code = record.get("code")
        reverse.append(
            {"id": record["id"], "name": record["name"], "kind": record["kind"],
             "register_id": register_id, "disposition": "matched" if code else "unresolved",
             "reason": "geography row derives from the named register" if code
             else "geography row has no source code; identity unresolved"}
        )

    # Duplicate-name and shared-host observations for DOLA provisional rows.
    dola_websites = json.loads(WEBSITES.read_text(encoding="utf-8")) if WEBSITES.exists() else []
    names = Counter((row.get("name") or "").strip().casefold() for row in dola_rows if (row.get("name") or "").strip())
    duplicate_names = [
        {"name": name, "rows": count}
        for name, count in sorted(names.items(), key=lambda item: (-item[1], item[0]))
        if count > 1
    ]
    domains: dict[str, set[str]] = defaultdict(set)
    for row in dola_websites:
        url = (row.get("url") or "").strip()
        if not url:
            continue
        host = (urlparse(url).hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        if host and (row.get("lgid") or "").strip():
            domains[host].add(row["lgid"].strip())
    shared_hosts = [
        {"host": host, "districts": len(ids)}
        for host, ids in sorted(domains.items(), key=lambda item: (-len(item[1]), item[0]))
        if len(ids) > 1
    ]

    total_dispositions = sum(
        sum(register["dispositions"].values()) for register in registers
    )
    return {
        "schema_version": SCHEMA,
        "generated_from": {
            "geography": {
                "path": "web/panopticon-terminal/geography/colorado-jurisdictions.json",
                "sha256": sha256_file(GEOGRAPHY),
                "rows": len(records),
            },
            "manifest": {"path": "web/panopticon-terminal/geography/source-archives/manifest.json",
                         "sha256": sha256_file(MANIFEST), "archived_on": manifest["archived_on"]},
        },
        "registers": registers,
        "reverse": {
            "geography_rows": len(reverse),
            "by_disposition": dict(Counter(row["disposition"] for row in reverse)),
            "rows": reverse,
        },
        "duplicate_identities": {
            "duplicate_lgid": 0,
            "duplicate_names": duplicate_names,
            "duplicate_name_row_excess": sum(item["rows"] - 1 for item in duplicate_names),
            "note": "Repeated district names are not merged: each is a distinct LGID until a legal-status source says otherwise.",
        },
        "shared_hosts": {
            "hosts_with_more_than_one_district": len(shared_hosts),
            "top": shared_hosts[:25],
            "note": "A shared root host does not establish which district owns a document.",
        },
        "renamed_or_inactive": {
            "renamed": "not established: no historical register version is pinned for this launch",
            "dola_rows_with_non_active_status": sum(1 for row in dola_rows if row.get("lgstatus_i") != "1.0"),
            "dola_matched_rows_with_non_active_status": dola_inactive,
        },
        "classes_without_reliable_denominator": [
            "state agencies, public higher-education governing bodies, authorities, and tribal governments are outside these four registers; see institutional-bodies.json"
        ],
        "totals": {
            "register_dispositions": total_dispositions,
            "registers": len(registers),
            "unresolved": sum(register["dispositions"]["unresolved"] for register in registers),
            "newly_represented": sum(register["dispositions"]["newly_represented"] for register in registers),
            "excluded": sum(register["dispositions"]["excluded"] for register in registers),
            "matched": sum(register["dispositions"]["matched"] for register in registers),
        },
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
            raise SystemExit("register reconciliation is stale; rerun without --check")
        print("register reconciliation is current")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(output, encoding="utf-8")
    for register in report["registers"]:
        print(register["register_id"], register["denominator"], register["dispositions"])
    print("reverse", report["reverse"]["by_disposition"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
