#!/usr/bin/env python3
"""Compose the single Colorado launch inventory index.

The detailed artifacts stay separate; this index binds them by SHA-256, reports
the per-class denominators and dispositions, and states the launch gaps. It is
the artifact to cite in the launch handoff.

Usage:
    python3 scripts/co_inventory_export/build_launch_inventory.py
    python3 scripts/co_inventory_export/build_launch_inventory.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INVENTORY = ROOT / "data/colorado-inventory"
OUTPUT = INVENTORY / "co-inventory.v1.json"
SCHEMA = "pnull-co-inventory-v1"

ARTIFACTS = {
    "register_reconciliation": "data/colorado-inventory/register-reconciliation.json",
    "institutional_bodies": "data/colorado-inventory/institutional-bodies.json",
    "atlas_coverage": "data/colorado-inventory/atlas-coverage.v1.json",
    "collection_coverage": "data/colorado-inventory/collection-coverage.json",
    "evidence_review": "data/colorado-inventory/evidence-review.json",
    "boards_directory": "data/colorado-inventory/boards-directory.json",
    "board_records_review_packet": "data/colorado-inventory/board-records-review-packet.json",
    "school_records_audit": "fixtures/co-inventory/statewide/school-records-audit.json",
    "dola_type_reconciliation": "data/colorado-inventory/dola-type-reconciliation.json",
    "lookback_shortlist": "data/colorado-inventory/lookback-shortlist.json",
    "statewide_additions": "data/colorado-inventory/statewide-additions.json",
    "authorities": "data/colorado-inventory/authorities.json",
    "board_official_sources": "fixtures/co-inventory/statewide/board-official-sources.json",
    "ccdhhdb_tenant_sources": "fixtures/co-inventory/statewide/ccdhhdb-tenant-sources.json",
    "robots_blocked_oedit_sources": "fixtures/co-inventory/statewide/robots-blocked-oedit-sources.json",
    "robots_blocked_cdphe_sources": "fixtures/co-inventory/statewide/robots-blocked-cdphe-sources.json",
    "robots_blocked_dpo_sources": "fixtures/co-inventory/statewide/robots-blocked-dpo-sources.json",
    "robots_blocked_mixed_sources": "fixtures/co-inventory/statewide/robots-blocked-mixed-sources.json",
    "robots_blocked_sweep_sources": "fixtures/co-inventory/statewide/robots-blocked-sweep-sources.json",
    "public_snapshot": "web/panopticon-terminal/public/public-snapshot.json",
    "research_signals": "web/panopticon-terminal/public/research-signals.json",
    "geography": "web/panopticon-terminal/geography/colorado-jurisdictions.json",
}


def digest(path: Path) -> str:
    return f"sha256:{hashlib.sha256(path.read_bytes()).hexdigest()}"


def build() -> dict:
    loaded = {}
    artifacts = {}
    for key, relative in ARTIFACTS.items():
        path = ROOT / relative
        if not path.exists():
            raise SystemExit(f"missing required artifact {relative}")
        artifacts[key] = {"path": relative, "bytes": path.stat().st_size, "sha256": digest(path)}
        loaded[key] = json.loads(path.read_text(encoding="utf-8"))

    registers = loaded["register_reconciliation"]["registers"]
    institutions = loaded["institutional_bodies"]
    coverage = loaded["atlas_coverage"]
    collection = loaded["collection_coverage"]
    evidence = loaded["evidence_review"]
    boards = loaded["boards_directory"]
    statewide = loaded["statewide_additions"]
    authorities = loaded["authorities"]
    board_packet = loaded["board_records_review_packet"]
    school_audit = loaded["school_records_audit"]
    dola_types = loaded["dola_type_reconciliation"]
    lookback = loaded["lookback_shortlist"]
    board_official_sources = loaded["board_official_sources"]
    ccdhhdb_tenant_sources = loaded["ccdhhdb_tenant_sources"]
    robots_blocked_oedit_sources = loaded["robots_blocked_oedit_sources"]
    robots_blocked_cdphe_sources = loaded["robots_blocked_cdphe_sources"]
    robots_blocked_dpo_sources = loaded["robots_blocked_dpo_sources"]
    robots_blocked_mixed_sources = loaded["robots_blocked_mixed_sources"]
    robots_blocked_sweep_sources = loaded["robots_blocked_sweep_sources"]

    classes = []
    for register in registers:
        classes.append(
            {
                "class": register["class"],
                "register": register["register_id"],
                "publisher": register["publisher"],
                "version": register.get("as_of") or register.get("archived_on"),
                "denominator": register["denominator"],
                "represented": register["dispositions"]["matched"],
                "excluded": register["dispositions"]["excluded"],
                "unresolved": register["dispositions"]["unresolved"],
                "artifact": "register-reconciliation.json",
            }
        )
    for register in institutions["registers"]:
        if register["class"] == "authority_or_intergovernmental":
            continue
        classes.append(
            {
                "class": register["class"],
                "register": register["register_id"],
                "publisher": register["publisher"],
                "version": register.get("version"),
                "denominator": register["denominator"],
                "represented": register["dispositions"]["matched"],
                "excluded": register["dispositions"]["excluded"],
                "unresolved": register["dispositions"]["unresolved"],
                "artifact": "institutional-bodies.json",
            }
        )
    classes.append(
        {
            "class": "board_or_commission",
            "register": "governor_boards_directory",
            "publisher": boards["register"]["publisher"],
            "version": boards["register"]["retrieved_at"],
            "denominator": boards["register"]["in_scope_rows"],
            "represented": boards["totals"]["new_bodies"] + boards["totals"]["matched_existing"],
            "excluded": boards["totals"]["excluded"],
            "unresolved": boards["register"]["unresolved_rows"],
            "artifact": "boards-directory.json",
            "note": "14 directory entries are already represented in other classes; 235 are new records in this class.",
        }
    )
    classes.append(
        {
            "class": "authority_or_intergovernmental",
            "register": None,
            "publisher": None,
            "version": None,
            "denominator": None,
            "represented": authorities["totals"]["bodies_added"],
            "excluded": 0,
            "unresolved": authorities["totals"]["unresolved_candidates"],
            "artifact": "authorities.json",
            "note": ("no reliable denominator; 26 unique DOLA candidate rows: 25 individually "
                     "verified against official pages/records, 1 unresolved (Poudre Fire Authority, "
                     "HTTP 403); type codes 81/85 remain unclassified"),
        }
    )

    return {
        "schema_version": SCHEMA,
        "generated_at": "2026-12-04T12:00:00Z",
        "baseline": {
            "main": "ddadf89c926b3390123976c6c74d040eae3aa00c",
            "inventory_branch": "co-inventory",
            "atlas_branch": "co-launch",
            "integration_branch": "co-launch-integration",
            "integration_candidate": "d9dd13638b00b959f83c3ddb71439a9a13b0cac4",
        },
        "artifacts": artifacts,
        "totals": {
            "roster_entries": coverage["totals"]["geography_entries"],
            "institutional_bodies": institutions["totals"]["bodies"] + statewide["totals"]["bodies_added"] + boards["totals"]["new_bodies"] + authorities["totals"]["bodies_added"],
            "statewide_additions": statewide["totals"]["bodies_added"],
            "authorities_verified": authorities["totals"]["bodies_added"],
            "boards_directory_rows": boards["totals"]["listed_rows"],
            "boards_directory_new": boards["totals"]["new_bodies"],
            "registered_classes_with_denominator": 8,
            "classes_without_denominator": 1,
            "published_decisions": coverage["totals"]["published_decisions"],
            "jurisdictions_with_published_records": coverage["totals"]["bodies_with_published_records"],
            "direct_vote_rows": coverage["totals"]["direct_vote_rows"],
            "preliminary_references": coverage["totals"]["preliminary_references"],
            "jurisdictions_with_preliminary_references": coverage["totals"]["bodies_with_preliminary_references"],
            "bodies_with_complete_screening": collection["totals"]["bodies_with_complete_screening"],
            "motion_sidecars": evidence["totals"]["sidecars"],
            "motion_sidecars_release_candidates": evidence["totals"]["atlas_release_candidates"],
        },
        "classes": sorted(classes, key=lambda item: item["class"]),
        "search_coverage": {
            "state": collection["achieved_coverage"]["state"],
            "target_lookback": collection["target_lookback"],
            "bodies_with_measured_interval": collection["totals"]["bodies_with_measured_interval"],
            "bodies_with_complete_screening": collection["totals"]["bodies_with_complete_screening"],
            "attempts": collection["totals"]["attempts"],
            "website_reached": collection["totals"]["website_reached"],
            "portal_or_agenda_page": collection["totals"]["portal_or_agenda_page"],
        },
        "boards_directory": {
            "register": boards["register"]["register_id"],
            "raw_rows": boards["totals"]["listed_rows"],
            "new_bodies": boards["totals"]["new_bodies"],
            "matched_existing": boards["totals"]["matched_existing"],
            "excluded": boards["totals"]["excluded"],
            "unresolved": boards["register"]["unresolved_rows"],
            "records_indexes_content_verified": boards["totals"].get("records_indexes_content_verified", 0),
            "records_policy_reviewed": boards["totals"].get("records_policy_reviewed", 0),
        },
        "lookback": {
            "target_months": lookback["target_window"]["months"],
            "candidate_sources": lookback["summary"]["candidate_sources"],
            "permitted_sources": lookback["summary"]["permitted_sources"],
            "owner_reviews_needed": lookback["summary"]["owner_reviews_needed_for_all"],
            "bodies_one_shared_tenant_review_could_unlock": lookback["summary"]["bodies_that_one_shared_tenant_review_could_unlock"],
            "measured_body_months": lookback["summary"]["measured_body_months"],
            "completed_body_lookbacks": lookback["summary"]["completed_body_lookbacks"],
            "state": lookback["status"]["first_lookback_state"],
        },
        "records_endpoint_audits": {
            "board_sources": {
                "content_verified_bodies": board_packet["summary"]["content_verified_bodies"],
                "unique_sources": board_packet["summary"]["unique_sources"],
                "policy_reviewed": board_packet["summary"]["policy_reviewed"],
                "owner_decisions_needed": board_packet["summary"]["owner_decisions_needed"],
                "triage": {
                    "homepage_robots_skipped": board_packet["triage"]["homepage_robots_skipped"]["count"],
                    "candidate_link_robots_blocked": board_packet["triage"]["candidate_link_robots_blocked"]["count"],
                    "unlinked_bodies": board_packet["triage"]["unlinked_bodies"]["count"],
                },
            },
            "robots_blocked_sweep_batch": {
                "in_batch": robots_blocked_sweep_sources["totals"]["in_batch"],
                "with_independent_official_source": robots_blocked_sweep_sources["totals"]["verified"],
                "unresolved": robots_blocked_sweep_sources["totals"]["unresolved"],
            },
            "robots_blocked_total": {
                "in_register": board_packet["triage"]["homepage_robots_skipped"]["count"],
                "with_independent_official_source": sum(
                    1 for bid in board_packet["triage"]["homepage_robots_skipped"]["ids"]
                    if any(
                        (row.get("board_id") == bid and (row.get("state") or "").startswith("verified"))
                        for fx in (ccdhhdb_tenant_sources, robots_blocked_oedit_sources,
                                   robots_blocked_cdphe_sources, robots_blocked_dpo_sources,
                                   robots_blocked_mixed_sources, robots_blocked_sweep_sources)
                        for row in (fx.get("rows") or []))),
            },
            "robots_blocked_mixed_batch": {
                "in_batch": robots_blocked_mixed_sources["totals"]["in_batch"],
                "with_independent_official_source": robots_blocked_mixed_sources["totals"]["verified"],
                "unresolved": robots_blocked_mixed_sources["totals"]["unresolved"],
            },
            "robots_blocked_dpo_family": {
                "in_batch": robots_blocked_dpo_sources["totals"]["in_batch"],
                "with_independent_official_source": robots_blocked_dpo_sources["totals"]["verified"] + robots_blocked_dpo_sources["totals"]["verified_name_variant"],
                "name_variants_documented": robots_blocked_dpo_sources["totals"]["verified_name_variant"],
                "unresolved": robots_blocked_dpo_sources["totals"]["unresolved"],
            },
            "robots_blocked_cdphe_family": {
                "in_batch": robots_blocked_cdphe_sources["totals"]["in_batch"],
                "with_independent_official_source": robots_blocked_cdphe_sources["totals"]["verified"],
                "unresolved": robots_blocked_cdphe_sources["totals"]["unresolved"],
            },
            "robots_blocked_oedit_family": {
                "in_batch": robots_blocked_oedit_sources["totals"]["in_batch"],
                "with_independent_official_source": robots_blocked_oedit_sources["totals"]["verified"],
                "unresolved": robots_blocked_oedit_sources["totals"]["unresolved"],
            },
            "ccdhhdb_tenant_independent_sources": {
                "boards_bound_to_tenant": len(ccdhhdb_tenant_sources["rows"]),
                "with_independent_official_source": sum(1 for r in ccdhhdb_tenant_sources["rows"] if r["matched"] == r["name_tokens"]),
                "single_host_could_cover_three_boards": "cdhs.colorado.gov",
            },
            "unlinked_boards": {
                "unlinked_in_register": board_official_sources["totals"]["unlinked_in_register"],
                "with_independent_official_source": board_official_sources["totals"]["verified"] + board_official_sources["totals"]["verified_name_variant"],
                "name_variants_documented": board_official_sources["totals"]["verified_name_variant"],
                "unresolved": board_official_sources["totals"]["unresolved"],
            },
            "dola_types": {
                "rows": dola_types["totals"]["dola_rows"],
                "classified_type_codes": dola_types["totals"]["classified_type_codes"],
                "unclassified_rows": dola_types["totals"]["unclassified_rows"],
                "authority_candidates": dola_types["totals"]["authority_candidates"],
                "authority_bodies_added": dola_types["totals"]["bodies_added"],
                "live_dictionary_state": dola_types["status"]["classification_state"],
            },
            "school_districts": {
                "leads_audited": school_audit["totals"]["pages_audited"],
                "verified_indexes": school_audit["totals"]["verified_indexes"],
                "verified_meeting_pages": school_audit["totals"]["verified_meeting_pages"],
                "unverified_candidates": school_audit["totals"]["candidates"],
                "http_only_leads": school_audit["totals"]["http_only_skipped"],
                "remaining_leads": 0,
            },
        },
        "known_gaps": [
            "authorities/intergovernmental bodies have no authoritative exhaustive register",
            "Governor/Lieutenant Governor offices, General Assembly, and Judicial Branch are outside the state-department register",
            "boards, commissions, and divisions inside the 20 principal departments are not separate rows",
            "3,595 DOLA district rows are provisional; 10 carry a non-active source status",
            "no body has a complete screened date window; no lookback is established",
            "36 deduplicated board records sources are content-verified but await owner source-policy attestation (policy-reviewed 0)",
            "the live DOLA lgTypeId dictionary is unavailable; 2 current type codes remain unclassified (81 Confluence Early Childhood Development Special District, 85 Front Range Passenger Rail District)",
            "of the 26 unique authority/intergovernmental DOLA candidate rows, 25 are individually verified (authorities.json) and 1 remains unresolved (Poudre Fire Authority, official site HTTP 403 from this egress, re-verified 2026-12-04)",
            "the first measured lookback is blocked: 0 of 28 candidate record sources is permitted (0 measured body-months)",
            "88 board pages and 25 candidate links are robots-blocked; 74 of the 88 robots-blocked boards now have independent official sources (batches of 2026-12-04/05), 14 remain unresolved with demonstrated blockers; of the 23 previously unlinked board bodies, 22 now have independent official sources (19 exact-name, 3 documented name variants); 1 remains unresolved (Colorado River Adaptive Management Work Group)",
            "robots-blocked oedit family worked 2026-12-04: 4 of 6 boards (Economic Development Commission, Venture Capital Authority, Creative Industries Council, Employee Ownership Commission) have independent official sources; Tourism Board and Minority Business Advisory Council remain unresolved (CID-encoded minutes / legacy leg host unreachable)",
            "robots-blocked cdphe family closed 2026-12-04: 7 of 7 boards (State Board of Health, WQCC, SHWC, WWFOCB, Radiation Advisory Committee, Nursing Homes Innovation Grant Board, Environmental Justice Advisory Board) have accessible official CDPHE pages",
            "robots-blocked dpo family closed 2026-12-04: 19 of 19 DORA licensing boards named in the official SOS CCR numerical agency list (17 exact-name, NPATCH via the official DORA boards listing) or documented name variant (Board of Registered / State Board of Unlicensed Psychotherapists)",
            "robots-blocked mixed batch closed 2026-12-04: 9 of 9 boards (Charitable Gaming, CCHSE, Real Estate Commission, Medical Services Board, Family Medicine Commission, Utility Consumers, Veterans Affairs, Juvenile Parole, State Board of Equalization) have independent official records",
            "0 of 11 motion sidecars is a released atlas decision",
            "private capture store, OCR sandbox, and bwrap are absent in this checkout; no live collection or OCR repair was run",
            "two C.R.S. PDFs were hashed but not committed (size); section extracts are committed",
            "the December 9, 2026 22:30:23 UTC source-review expiry cannot be verified without the private review store",
        ],
        "launch_claim": "partial_atlas_only",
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
            raise SystemExit("launch inventory index is stale; rerun without --check")
        print("launch inventory index is current")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(output, encoding="utf-8")
    print(json.dumps(report["totals"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
