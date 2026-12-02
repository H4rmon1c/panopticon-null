#!/usr/bin/env python3
"""Triage the published motion sidecars through the publication gates.

The eleven `pnull-*-motion-v1` files are standalone research exhibits. They are
public, but they are NOT released atlas decisions: none has a case manifest, a
case-level release binding, or the `atlas_release` allowlist entry that the
Rust exporter requires. This tool records, per sidecar, what the record proves,
what it leaves unestablished, and why it is or is not a release candidate.

It never promotes a sidecar and never edits the public snapshot.

Usage:
    python3 scripts/co_evidence/build_evidence_review.py
    python3 scripts/co_evidence/build_evidence_review.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "web/panopticon-terminal/public"
SNAPSHOT = PUBLIC / "public-snapshot.json"
RESEARCH = PUBLIC / "research-signals.json"
OUTPUT = ROOT / "data/colorado-inventory/evidence-review.json"

SCHEMA = "pnull-evidence-review-v1"
SIDECAR_GLOB = "*-motion-v1.json"


def sha256_text(value: str) -> str:
    return "sha256:" + hashlib.sha256(value.encode("utf-8")).hexdigest()


def vote_scope(record: dict) -> str:
    if record.get("block_motion"):
        return "consent_block"
    if record.get("votes"):
        return "direct"
    return "not_established"


def gate(record: dict, scope: str) -> tuple[str, str]:
    """Return (decision, reason) using the repository's existing gates."""
    if record.get("state") != "available":
        return "withheld", f"sidecar state is {record.get('state')!r}, not 'available'"
    source = record.get("source") or {}
    if not re.fullmatch(r"[0-9a-f]{64}", str(source.get("sha256", ""))):
        return "withheld", "source bytes digest is missing or malformed"
    if not re.fullmatch(r"[0-9a-f]{64}", str(source.get("text_sha256", ""))):
        return "needs_review", "extracted-text digest is missing; visual table cannot be rechecked"
    if scope == "consent_block" and record.get("votes"):
        return "withheld", "consent-block record also carries item-level votes"
    return (
        "standalone_sidecar_only",
        "public research exhibit with source locator and digest; no case manifest, "
        "case-level release binding, or atlas_release allowlist entry, so it is not an atlas decision",
    )


def positions_without_individual_vote(attendance) -> list[str]:
    if not attendance:
        return []
    if isinstance(attendance, dict):
        entries = [{"name": key, **(value if isinstance(value, dict) else {})} for key, value in attendance.items()]
    else:
        entries = [entry for entry in attendance if isinstance(entry, dict)]
    return [entry.get("name") for entry in entries if entry.get("individual_vote")]


def authorization_state(record: dict) -> dict:
    notice = (record.get("notice") or "").lower()
    return {
        "authorization": "recorded" if "authorize" in (record.get("motion") or "").lower()
        or "approve" in (record.get("motion") or "").lower()
        or "nonrenewal" in (record.get("motion") or "").lower()
        else "not established",
        "execution": "not established" if "execution" in notice or "delivery" in notice else "not stated",
        "payment": "not established" if "payment" in notice or "contract execution" in notice else "not stated",
        "deployment": "not established" if "deployment" in notice or "installation" in notice or "removal" in notice else "not stated",
        "source_note": "Sidecar notice is authoritative for these gaps.",
    }


def build() -> dict:
    sidecars = []
    for path in sorted(PUBLIC.glob(SIDECAR_GLOB)):
        record = json.loads(path.read_text(encoding="utf-8"))
        scope = vote_scope(record)
        decision, reason = gate(record, scope)
        source = record.get("source") or {}
        sidecars.append(
            {
                "file": path.name,
                "schema_version": record.get("schema_version"),
                "state": record.get("state"),
                "jurisdiction_ref": record.get("jurisdiction_ref"),
                "jurisdiction": record.get("jurisdiction"),
                "body": record.get("body"),
                "meeting_date": record.get("meeting_date"),
                "motion": record.get("motion"),
                "outcome": record.get("outcome"),
                "vote_record_state": scope,
                "direct_vote_rows": len(record.get("votes") or []),
                "consent_block_roll_call_rows": len((record.get("block_motion") or {}).get("roll_call") or []) if isinstance(record.get("block_motion"), dict) else 0,
                "positions_without_individual_vote": positions_without_individual_vote(record.get("attendance")),
                "unrecorded_vote": record.get("unrecorded_vote"),
                "corrections": record.get("corrections") or [],
                "source": {
                    "url": source.get("url"),
                    "sha256": source.get("sha256"),
                    "text_sha256": source.get("text_sha256"),
                    "locator": source.get("motion_locator") or (f"page {source['motion_page']}" if source.get("motion_page") else None),
                    "receipt_sha256": source.get("receipt_sha256"),
                    "captured_at": source.get("captured_at"),
                },
                "authorization_vs_execution": authorization_state(record),
                "gate_decision": decision,
                "gate_reason": reason,
                "atlas_release_candidate": False,
                "atlas_release_blocker": "no case manifest + case-level release binding + atlas_release allowlist entry",
            }
        )

    research = json.loads(RESEARCH.read_text(encoding="utf-8"))
    reference_classes = {}
    for record in research["records"]:
        kind = record.get("kind") or "unknown"
        reference_classes[kind] = reference_classes.get(kind, 0) + 1

    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    released = [entity for entity in snapshot["entities"] if entity.get("type") == "DECISION"]

    return {
        "schema_version": SCHEMA,
        "generated_from": {
            "sidecar_glob": SIDECAR_GLOB,
            "sidecar_digests": {path.name: sha256_text(path.read_text(encoding="utf-8")) for path in sorted(PUBLIC.glob(SIDECAR_GLOB))},
            "snapshot_decisions": len(released),
            "research_records": len(research["records"]),
        },
        "gate_path_to_promote": [
            "add a fixtures/atlas/cases/<case>.v2.json manifest citing this sidecar's exact source and locator",
            "record a current source-policy review for the exact endpoint",
            "preserve a private HTTPS fetch receipt whose SHA-256 matches the cited bytes",
            "run `cargo run --locked -p pnull-cli -- atlas requirements` to get the case-level release binding",
            "record the release decision / atlas_release allowlist entry",
            "export with `cargo run --locked -p pnull-cli -- --site-url \"$PNUL_SITE_URL\" atlas export`",
        ],
        "sidecars": sidecars,
        "totals": {
            "sidecars": len(sidecars),
            "available": sum(1 for item in sidecars if item["state"] == "available"),
            "vote_record_state": {
                state: sum(1 for item in sidecars if item["vote_record_state"] == state)
                for state in ("direct", "consent_block", "not_established")
            },
            "direct_vote_rows": sum(item["direct_vote_rows"] for item in sidecars),
            "atlas_release_candidates": 0,
            "standalone_sidecar_only": sum(1 for item in sidecars if item["gate_decision"] == "standalone_sidecar_only"),
            "withheld": sum(1 for item in sidecars if item["gate_decision"] == "withheld"),
            "needs_review": sum(1 for item in sidecars if item["gate_decision"] == "needs_review"),
        },
        "preliminary_references": {
            "records": len(research["records"]),
            "by_kind": dict(sorted(reference_classes.items())),
            "publication_gate": "A preliminary reference is never a decision. Promotion requires a case manifest, exact locator, digest-verified bytes, a current source-policy review, and the atlas release gates.",
            "promoted_this_review": 0,
        },
        "notes": [
            "A consent-block roll call is context for the block motion and is never attributed to an individual consent item.",
            "A unanimous voice vote with no named positions stays not_established; the sidecars preserve this.",
            "Authorization is not execution, payment, or deployment; each sidecar notice states its own gaps.",
            "Nothing in this review changes the checked-in public snapshot or research snapshot.",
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
            raise SystemExit("evidence review is stale; rerun without --check")
        print("evidence review is current")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(output, encoding="utf-8")
    print(json.dumps(report["totals"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
