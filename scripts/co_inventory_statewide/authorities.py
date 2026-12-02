#!/usr/bin/env python3
"""Add individually verified authority/intergovernmental bodies.

The DOLA district layer is not an authority register and has no statewide
denominator. This builder adds only candidates whose official link answered 200
and whose page contains every significant name token; everything else stays
unresolved with a reason.
"""
from __future__ import annotations
import argparse, hashlib, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RECON = ROOT / "data/colorado-inventory/dola-type-reconciliation.json"
WEBSITES = ROOT / "web/panopticon-terminal/geography/source-archives/dola_websites.json"
VERIFY = ROOT / "fixtures/co-inventory/statewide/authority-verifications.json"
OUTPUT = ROOT / "data/colorado-inventory/authorities.json"
SCHEMA = "pnull-authorities-v1"


def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def build() -> dict:
    recon = json.loads(RECON.read_text(encoding="utf-8"))
    candidates = recon["authority_and_intergovernmental"]["candidate_rows"]
    unique = {}
    for row in candidates:
        unique.setdefault(row["lgid"], row)
    verify = {row["lgid"]: row for row in json.loads(VERIFY.read_text(encoding="utf-8"))["rows"]}

    bodies, unresolved = [], []
    for lgid, row in sorted(unique.items()):
        v = verify.get(lgid)
        supported = v and v.get("http") == "200" and v.get("name_token_matches") == v.get("name_tokens") and v.get("name_tokens", 0) > 0
        if not supported:
            reason = "no official link in the DOLA website extract" if not v else f"official link {v.get('http')} or name mismatch"
            unresolved.append({"lgid": lgid, "name": row["name"], "reason": reason,
                               "official_url": (v or {}).get("verified_url")})
            continue
        body_id = "us-co-authority-" + ("rtd" if row["name"] == "Regional Transportation District" else slug(row["name"]))
        bodies.append({
            "id": body_id, "name": row["name"], "class": "authority_or_intergovernmental",
            "scope": "regional_or_local", "parent_id": None, "homepage": v["verified_url"],
            "status": "active" if row.get("active") else "status_unresolved",
            "source_id": "dola_type_reconciliation",
            "source_locator": f"DOLA LGID {lgid}; {row['entity_type']}; C.R.S. {row['statute']}; last update {row['last_update']}",
            "official_page_title": v.get("title"), "official_page_sha256": v.get("page_sha256"),
            "note": "Identity supported by the official name match; DOLA type code supplies the statutory class. This is not a statewide denominator.",
        })
    codes = [
        {"code": 81, "name": "Confluence Early Childhood Development Special District",
         "state": "unresolved", "reason": "absent from the reproduced DOLA type table; live dictionary not located"},
        {"code": 85, "name": "Front Range Passenger Rail District",
         "state": "unresolved", "reason": "absent from the reproduced DOLA type table; live dictionary not located"},
    ]
    return {
        "schema_version": SCHEMA,
        "generated_from": {"reconciliation": {"path": str(RECON.relative_to(ROOT)), "sha256": "sha256:" + hashlib.sha256(RECON.read_bytes()).hexdigest()},
                           "verifications": {"path": str(VERIFY.relative_to(ROOT)), "sha256": "sha256:" + hashlib.sha256(VERIFY.read_bytes()).hexdigest()}},
        "register": {"source": "DOLA 7rar-v5z8 via dola-type-reconciliation", "candidate_rows": len(candidates),
                     "unique_candidates": len(unique), "with_official_link": len(verify),
                     "supported_bodies": len(bodies), "unresolved": len(unresolved),
                     "denominator": None, "denominator_note": "No exhaustive authority register; counts are a verified subset, not completeness."},
        "unresolved_codes": codes,
        "unsupported_candidates": unresolved,
        "totals": {"bodies_added": len(bodies), "unresolved_candidates": len(unresolved), "codes_unresolved": len(codes)},
        "bodies": bodies,
    }


def main() -> int:
    p = argparse.ArgumentParser(); p.add_argument("--check", action="store_true"); a = p.parse_args()
    report = build(); text = json.dumps(report, indent=1) + "\n"
    if a.check:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != text:
            raise SystemExit("authorities artifact is stale")
        print("authorities artifact is current"); return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True); OUTPUT.write_text(text, encoding="utf-8")
    print(json.dumps(report["totals"], indent=1)); return 0


if __name__ == "__main__":
    raise SystemExit(main())
