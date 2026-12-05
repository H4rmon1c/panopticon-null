#!/usr/bin/env python3
"""Audit Colorado collection coverage from checked-in artifacts.

This does not run the collector and does not read the private store. It reports
only what the dated public snapshot establishes, groups the visible backlog by
source family and failure cause, and guards the dated snapshot against silent
mutation.

Usage:
    python3 scripts/co_collection/audit.py
    python3 scripts/co_collection/audit.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import json
import urllib.parse
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GEOGRAPHY = ROOT / "web/panopticon-terminal/geography/colorado-jurisdictions.json"
RESEARCH = ROOT / "web/panopticon-terminal/public/research-signals.json"
OUTPUT = ROOT / "data/colorado-inventory/collection-coverage.json"

SCHEMA = "pnull-collection-coverage-v1"

# The dated public snapshot this audit is bound to. A regeneration must update
# this digest and the expected counts deliberately; the guard refuses drift.
BOUND_SNAPSHOT = "47a417579d611d2ba33a40c3636687cd63cfbb08be28b389d059ceab897afb08"
EXPECTED = {
    "records": 289,
    "jurisdictions": 61,
    "search_attempts": 1580,
    "website_reached": 967,
    "documents_failed": 28884,
    "documents_redirected": 1836,
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_family(url: str | None) -> str:
    host = (urllib.parse.urlparse(url or "").hostname or "").lower()
    if "legistar" in host:
        return "legistar"
    if "civicplus" in host or "agendacenter" in host:
        return "civicplus"
    if "civicclerk" in host:
        return "civicclerk"
    if "towncloud" in host:
        return "towncloud"
    if "revize" in host:
        return "revize"
    if "agendasuite" in host:
        return "agendasuite"
    if "granicus" in host:
        return "granicus"
    if host.endswith(".gov") or host.endswith(".us"):
        return "direct_government"
    return "municipal_or_other"


def build() -> dict:
    geography = json.loads(GEOGRAPHY.read_text(encoding="utf-8"))
    research = json.loads(RESEARCH.read_text(encoding="utf-8"))
    coverage = research["coverage"]
    attempts = coverage["search_attempts"]
    records = research["records"]

    refs_by_jurisdiction = Counter(record.get("jurisdiction_ref") for record in records)
    kinds = Counter(record.get("kind") for record in records)
    families = Counter(source_family(record.get("source_url")) for record in records)

    reached = [attempt for attempt in attempts if attempt.get("website_check") == "site_checked"]
    unavailable = [attempt for attempt in attempts if attempt.get("website_check") == "unavailable"]
    portal = [
        attempt for attempt in attempts
        if (attempt.get("portal_pages_checked") or 0) > 0
        or (attempt.get("agenda_meeting_pages_screened") or 0) > 0
    ]
    failed = [attempt for attempt in attempts if (attempt.get("documents_failed") or 0) > 0]
    redirected = [attempt for attempt in attempts if (attempt.get("documents_redirected") or 0) > 0]
    both_failed_and_redirected = [
        attempt for attempt in attempts
        if (attempt.get("documents_failed") or 0) > 0 and (attempt.get("documents_redirected") or 0) > 0
    ]
    screened = [attempt for attempt in attempts if (attempt.get("documents_screened") or 0) > 0]
    queued = [attempt for attempt in attempts if (attempt.get("documents_queued") or 0) > 0]

    totals = {
        "roster_rows": len(geography["jurisdictions"]),
        "attempts": len(attempts),
        "website_reached": len(reached),
        "website_unavailable": len(unavailable),
        "portal_or_agenda_page": len(portal),
        "documents_failed": sum(attempt.get("documents_failed") or 0 for attempt in attempts),
        "attempts_with_failures": len(failed),
        "documents_redirected": sum(attempt.get("documents_redirected") or 0 for attempt in attempts),
        "attempts_with_redirects": len(redirected),
        "documents_screened": sum(attempt.get("documents_screened") or 0 for attempt in attempts),
        "attempts_with_screened_documents": len(screened),
        "documents_queued": sum(attempt.get("documents_queued") or 0 for attempt in attempts),
        "attempts_with_queued_documents": len(queued),
        "attempts_failed_and_redirected": len(both_failed_and_redirected),
        "preliminary_references": len(records),
        "jurisdictions_with_references": len([value for value in refs_by_jurisdiction.values() if value]),
        "bodies_with_complete_screening": 0,
        "bodies_with_measured_interval": 0,
    }

    checks = {
        "records": len(records),
        "jurisdictions": totals["jurisdictions_with_references"],
        "search_attempts": totals["attempts"],
        "website_reached": totals["website_reached"],
        "documents_failed": totals["documents_failed"],
        "documents_redirected": totals["documents_redirected"],
    }
    if sha256_file(RESEARCH) != BOUND_SNAPSHOT or checks != EXPECTED:
        raise SystemExit(
            "dated research snapshot changed; update BOUND_SNAPSHOT and EXPECTED deliberately: "
            f"{checks}"
        )

    return {
        "schema_version": SCHEMA,
        "bound_artifact": {
            "path": "web/panopticon-terminal/public/research-signals.json",
            "sha256": f"sha256:{BOUND_SNAPSHOT}",
            "generated_at": research.get("generated_at"),
            "state": research.get("state"),
        },
        "target_lookback": {
            "months": 24,
            "start": "2024-12-01",
            "end": "2026-12-01",
            "basis": "two annual meeting cycles before the launch date; chosen by the lead, not measured from a run",
            "achieved_bodies": 0,
            "achieved_intervals": 0,
            "note": "Every search attempt reports lookback_period: null. The target is an aspiration, not coverage.",
        },
        "achieved_coverage": {
            "state": "not_established",
            "bodies_with_measured_interval": 0,
            "bodies_with_complete_screening": 0,
            "bodies_with_partial_screen": None,
            "note": "Documents_screened is 0 on all 1,580 attempts while 28,884 failed screens remain. The historical 545 partial-screen measure cannot be recomputed from public data.",
        },
        "totals": totals,
        "roster_by_kind": dict(sorted(Counter(row["kind"] for row in geography["jurisdictions"]).items())),
        "references": {
            "by_kind": dict(sorted(kinds.items())),
            "by_source_family": dict(sorted(families.items())),
            "by_jurisdiction_kind": dict(sorted(Counter(
                next((row["kind"] for row in geography["jurisdictions"] if row["id"] == ref), "unmapped")
                for ref in refs_by_jurisdiction
            ).items())),
        },
        "backlog": {
            "by_cause": {
                "website_unavailable": len(unavailable),
                "documents_failed_incomplete_or_parser": totals["documents_failed"],
                "documents_redirected": totals["documents_redirected"],
                "portal_or_agenda_retrieved": len(portal),
                "documents_queued_reported": totals["documents_queued"],
            },
            "overlap": {
                "failed_and_redirected_attempts": len(both_failed_and_redirected),
                "note": "All redirected attempts also carry failed-screen counts, so redirect and failure totals must not be added as disjoint work.",
            },
            "largest_verifiable_group": {
                "group": "documents_failed (incomplete page/part or parser failure)",
                "count": totals["documents_failed"],
                "share_of_document_screen_outcomes": round(
                    totals["documents_failed"] / (totals["documents_failed"] + totals["documents_redirected"]), 4
                ),
                "share_of_attempts_with_any_screen": round(
                    len([attempt for attempt in attempts if (attempt.get("documents_failed") or 0) > 0]) / totals["attempts"], 4
                ),
                "repairability": "blocked: the private capture store, OCR/Tesseract sandbox, and bwrap are absent in this checkout",
            },
        },
        "discrepancies": [
            {
                "against": "docs/colorado-coverage-metrics-2026-11-11.md",
                "issue": "545 partial screens at 21:47Z cannot be recomputed; documents_screened is 0 in the checked-in export",
                "scope": "public snapshot only",
            },
            {
                "against": "docs/colorado-coverage-metrics-2026-11-11.md",
                "issue": "table preliminary-reference column sums to 56; the checked-in snapshot has 61 jurisdictions (municipalities 36, not 31)",
                "scope": "distinct jurisdictions with references",
            },
            {
                "against": "docs/colorado-coverage-metrics-2026-11-11.md",
                "issue": "289/61 is attributed to a private 2026-11-12T01:33Z snapshot; the public artifact is generated_at 2026-11-11T23:05:18Z",
                "scope": "artifact dating",
            },
        ],
        "operator_rerun": [
            "python3 scripts/colorado-research.py --data-dir /private/panopticon-research screen-documents --pnull-bin /absolute/path/to/pnull --retry-errors --ocr --limit 300",
            "python3 scripts/colorado-research.py --data-dir /private/panopticon-research ocr-saved --pnull-bin /absolute/path/to/pnull --limit 30 --workers 2",
            "python3 scripts/colorado-research.py --data-dir /private/panopticon-research export --output /absolute/staging/public/research-signals.json --assets-dir /absolute/staging/research-portraits",
        ],
        "notes": [
            "A website reached is not a search. A submitted query is not a complete lookback.",
            "A complete no-match requires complete screening; 0 bodies have it.",
            "Failures are preserved as errors, never counted as no-match results.",
            "The existing dated public snapshot is preserved; no new collection run is claimed.",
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
            raise SystemExit("collection coverage audit is stale; rerun without --check")
        print("collection coverage audit is current")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(output, encoding="utf-8")
    print(json.dumps(report["totals"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
