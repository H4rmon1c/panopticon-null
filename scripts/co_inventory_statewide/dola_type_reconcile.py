#!/usr/bin/env python3
"""Apply the official local-government type classification to the DOLA extract.

The pinned DOLA district extract carries ``lg_type_id`` values but no code
dictionary. This builder joins it to the official Division of Property Taxation
classification fixture, reports current type/status counts (the fixture's 2010
counts are never used as current coverage), enumerates authority/intergovernmental
candidates without adding bodies, and preserves non-active/district-exception
identities and the institutional<->geography relationship.

Outputs ``data/colorado-inventory/dola-type-reconciliation.json``.

Usage:
    python3 scripts/co_inventory_statewide/dola_type_reconcile.py
    python3 scripts/co_inventory_statewide/dola_type_reconcile.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOLA = ROOT / "web/panopticon-terminal/geography/source-archives/dola_districts.json"
DOLA_WEBSITES = ROOT / "web/panopticon-terminal/geography/source-archives/dola_websites.json"
CLASSIFICATION = ROOT / "fixtures/co-inventory/statewide/dola-lgtype-classification.json"
DISTRICT_EXCEPTIONS = ROOT / "data/colorado-inventory/district-exceptions.json"
REGISTER = ROOT / "data/colorado-inventory/register-reconciliation.json"
GEOGRAPHY = ROOT / "web/panopticon-terminal/geography/colorado-jurisdictions.json"
INSTITUTIONAL = ROOT / "data/colorado-inventory/institutional-bodies.json"
STATEWIDE = ROOT / "data/colorado-inventory/statewide-additions.json"
BOARDS = ROOT / "data/colorado-inventory/boards-directory.json"
OUTPUT = ROOT / "data/colorado-inventory/dola-type-reconciliation.json"
SCHEMA = "pnull-dola-type-reconciliation-v1"
ACTIVE_STATUS = "1.0"


def sha(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def is_authority(entity_type):
    lowered = entity_type.lower()
    return "authorit" in lowered


# Entity types that are regional/intergovernmental even when the label says
# "District". These are candidate classifications, never added as bodies.
INTERGOVERNMENTAL_CODES = {37, 39, 52, 58, 63, 64, 67, 76}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    raw = load(DOLA)
    classification = load(CLASSIFICATION)
    codes = {row["code"]: row for row in classification["codes"]}
    rows = [row for row in raw if isinstance(row.get("name"), str) and row["name"].strip()]
    blank = [row for row in raw if not (row.get("name") or "").strip()]
    present_codes = sorted({int(float(row["lgtype_id"])) for row in rows if row.get("lgtype_id") not in (None, "", "0.0")})

    by_type = []
    for code in present_codes:
        group = [row for row in rows if int(float(row["lgtype_id"])) == code]
        meta = codes.get(code, {})
        by_type.append({
            "lg_type_id": code,
            "entity_type": meta.get("entity_type", "unclassified"),
            "statute": meta.get("statute"),
            "classified": code in codes,
            "rows_total": len(group),
            "rows_active": sum(1 for row in group if str(row.get("lgstatus_i")) == ACTIVE_STATUS),
            "rows_non_active": sum(1 for row in group if str(row.get("lgstatus_i")) != ACTIVE_STATUS),
        })
    unclassified_rows = [row for row in rows if int(float(row.get("lgtype_id") or 0)) not in codes]
    absent_codes = sorted(code for code in codes if code not in present_codes)

    authority_codes = sorted(code for code, meta in codes.items() if is_authority(meta["entity_type"]))
    authority_rows = [row for row in rows if int(float(row.get("lgtype_id") or 0)) in authority_codes]
    intergovernmental_rows = [row for row in rows if int(float(row.get("lgtype_id") or 0)) in INTERGOVERNMENTAL_CODES]
    authority_candidates = []
    for row in authority_rows + intergovernmental_rows:
        code = int(float(row["lgtype_id"]))
        authority_candidates.append({
            "lgid": row.get("lgid"),
            "name": row.get("name"),
            "lg_type_id": code,
            "entity_type": codes[code]["entity_type"],
            "statute": codes[code]["statute"],
            "status_code": row.get("lgstatus_i"),
            "active": str(row.get("lgstatus_i")) == ACTIVE_STATUS,
            "last_update": row.get("lastupdate"),
            "source": row.get("source"),
            "candidate_class": "intergovernmental_or_regional" if code in INTERGOVERNMENTAL_CODES else "statutory_authority",
            "body_added": False,
        })

    named_non_active = [
        {"lgid": row.get("lgid"), "name": row["name"], "lg_type_id": int(float(row["lgtype_id"])),
         "status_code": row.get("lgstatus_i"), "last_update": row.get("lastupdate")}
        for row in rows if str(row.get("lgstatus_i")) != ACTIVE_STATUS
    ]

    websites = load(DOLA_WEBSITES)
    host_map = defaultdict(set)
    url_map = defaultdict(set)
    for row in websites:
        url = (row.get("url") or "").strip()
        name = (row.get("name") or "").strip()
        if not url or not name:
            continue
        from urllib.parse import urlsplit
        host = (urlsplit(url).hostname or "").lower()
        host_map[host].add(name)
        url_map[url].add(name)
    shared_hosts = {host: sorted(names) for host, names in host_map.items() if len(names) > 1}

    geography = load(GEOGRAPHY)
    geography_ids = {row["id"] for row in geography["jurisdictions"]}
    institutional = load(INSTITUTIONAL)["bodies"]
    statewide = load(STATEWIDE)["bodies"]
    boards = load(BOARDS)["bodies"]
    institutional_ids = {row["id"] for row in institutional + statewide + boards}
    overlap_ids = sorted(geography_ids & institutional_ids)
    raw_ids = {str(row.get("lgid")) for row in raw if row.get("lgid")}
    geography_dola_ids = {row["id"].replace("dola-district-", "") for row in geography["jurisdictions"] if row["id"].startswith("dola-district-")}
    excluded_dola = sorted(raw_ids - geography_dola_ids)
    district_exceptions = load(DISTRICT_EXCEPTIONS)

    report = {
        "schema_version": SCHEMA,
        "generated_from": {
            "dola_districts": {"path": str(DOLA.relative_to(ROOT)), "sha256": sha(DOLA)},
            "classification": {"path": str(CLASSIFICATION.relative_to(ROOT)), "sha256": sha(CLASSIFICATION)},
            "district_exceptions": {"path": str(DISTRICT_EXCEPTIONS.relative_to(ROOT)), "sha256": sha(DISTRICT_EXCEPTIONS)},
            "register_reconciliation": {"path": str(REGISTER.relative_to(ROOT)), "sha256": sha(REGISTER)},
        },
        "classification_source": {
            "title": classification["source"]["title"],
            "version_note": classification["source"]["version_note"],
            "authority_note": classification["source"]["authority_note"],
            "historical_counts_used_for_current_coverage": False,
        },
        "totals": {
            "dola_rows": len(raw),
            "named_rows": len(rows),
            "blank_name_rows": len(blank),
            "active_rows": sum(1 for row in rows if str(row.get("lgstatus_i")) == ACTIVE_STATUS),
            "non_active_named_rows": len(named_non_active),
            "present_type_codes": len(present_codes),
            "classified_type_codes": sum(1 for code in present_codes if code in codes),
            "unclassified_rows": len(unclassified_rows),
            "types_absent_from_extract": len(absent_codes),
            "authority_candidates": len(authority_candidates),
            "authority_candidates_active": sum(1 for row in authority_candidates if row["active"]),
            "bodies_added": 0,
        },
        "by_type": sorted(by_type, key=lambda row: row["lg_type_id"]),
        "absent_classification_codes": absent_codes,
        "authority_and_intergovernmental": {
            "authority_codes": authority_codes,
            "intergovernmental_or_regional_codes": sorted(INTERGOVERNMENTAL_CODES),
            "candidate_rows": sorted(authority_candidates, key=lambda row: row["name"]),
            "note": ("Candidate classifications only. No body was added: identity, current legal status, meeting-record scope, "
                     "and reconciliation against existing institutional/authority registers are required first."),
            "extract_scope_caveat": "This DOLA layer is a district extract, not an exhaustive authority register; types absent here may still exist.",
        },
        "non_active_and_exceptions": {
            "named_non_active_rows": named_non_active,
            "blank_name_rows": len(blank),
            "district_exceptions_reference": {
                "statuses_resolved": district_exceptions["totals"]["statuses_resolved"],
                "statuses_unresolved": district_exceptions["totals"]["statuses_unresolved"],
                "identities_resolved": district_exceptions["totals"]["identities_resolved_rename"] + district_exceptions["totals"]["identities_resolved_succession"],
                "identity_groups_possible_duplicate": district_exceptions["totals"]["identity_groups_possible_duplicate"],
                "identity_groups_left_provisional": district_exceptions["totals"]["identity_groups_left_provisional"],
            },
        },
        "shared_hosts": {
            "hosts_with_multiple_district_names": len(shared_hosts),
            "examples": dict(list(shared_hosts.items())[:10]),
            "tenant_binding_state": "not verified; a shared host does not attribute records to a district",
        },
        "geography_relation": {
            "geography_rows": len(geography_ids),
            "dola_rows_mapped_to_geography": len(geography_dola_ids),
            "dola_rows_not_in_geography": len(excluded_dola),
            "institutional_body_records": len(institutional_ids),
            "identity_id_overlap_between_institutional_and_geography": len(overlap_ids),
            "note": ("Institutional bodies and geography rows are additive sets with no shared IDs; counts must not be added "
                     "as if they were disjoint populations. DOLA rows are provisional geography entries, and authority candidates "
                     "would overlap them if added without reconciliation."),
        },
        "classification_gaps": [
            "The live/versioned DOLA lgTypeId data dictionary was not located in this environment; the classification is an official state-report reproduction.",
            "DOLA status codes (0/2/3/6) have no public dictionary here; only status 1.0 is treated as active and non-active rows are preserved, not deleted.",
            "The district extract excludes some local-government types (e.g. urban renewal/urban drainage/RTD-style bodies absent from this layer); absence is not evidence they do not exist.",
            "Authority candidates are classifications only; no body was added and no geography population was summed with institutional records.",
        ],
        "status": {
            "classification_state": "official_report_reproduction_applied; live_dola_dictionary_pending",
            "authority_register_state": "candidate_rows_only; no denominator adopted",
            "bodies_added": 0,
        },
    }
    output = json.dumps(report, indent=1, sort_keys=False) + "\n"
    if args.check:
        if not OUTPUT.exists():
            raise SystemExit("missing DOLA type reconciliation")
        if OUTPUT.read_text(encoding="utf-8") != output:
            raise SystemExit("DOLA type reconciliation is stale; rerun without --check")
        print("DOLA type reconciliation is current")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(output, encoding="utf-8")
    print(json.dumps({key: report["totals"][key] for key in ("dola_rows", "named_rows", "active_rows", "non_active_named_rows",
                                                            "present_type_codes", "classified_type_codes", "unclassified_rows",
                                                            "authority_candidates", "bodies_added")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
