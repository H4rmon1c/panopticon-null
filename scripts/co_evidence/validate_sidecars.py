#!/usr/bin/env python3
"""Validate motion sidecar schema invariants.

Usage:
    python3 scripts/co_evidence/validate_sidecars.py [file ...]
    python3 scripts/co_evidence/validate_sidecars.py --self-test
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

PUBLIC = Path(__file__).resolve().parents[2] / "web/panopticon-terminal/public"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def validate(record: dict, name: str) -> list[str]:
    errors = []
    if not str(record.get("schema_version", "")).endswith("-motion-v1"):
        errors.append(f"{name}: schema_version must end with -motion-v1")
    if record.get("state") not in {"available", "not_available"}:
        errors.append(f"{name}: state must be available or not_available")
    if record.get("state") == "not_available":
        return errors
    if not re.fullmatch(r"us-co-(place|county)-[0-9]+", str(record.get("jurisdiction_ref", ""))):
        errors.append(f"{name}: jurisdiction_ref is not a Colorado geography ID")
    if not DATE.fullmatch(str(record.get("meeting_date", ""))):
        errors.append(f"{name}: meeting_date is not YYYY-MM-DD")
    source = record.get("source") or {}
    for field in ("sha256", "text_sha256", "receipt_sha256"):
        if not HEX64.fullmatch(str(source.get(field, ""))):
            errors.append(f"{name}: source.{field} is not a SHA-256 hex digest")
    if not source.get("motion_locator") and not source.get("motion_page"):
        errors.append(f"{name}: source.motion_locator (or motion_page) is missing")
    votes = record.get("votes") or []
    names = [vote.get("name") for vote in votes]
    if len(names) != len(set(names)):
        errors.append(f"{name}: duplicate voter names in one roll call")
    for vote in votes:
        if not vote.get("name") or not vote.get("position"):
            errors.append(f"{name}: vote row lacks name or position")
    if record.get("block_motion") and votes:
        errors.append(f"{name}: consent-block record must not carry item-level votes")
    if not record.get("motion"):
        errors.append(f"{name}: motion text is missing")
    if not record.get("notice"):
        errors.append(f"{name}: notice/gap statement is missing")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("files", nargs="*")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        malformed = {
            "schema_version": "pnull-bad-motion-v1",
            "state": "available",
            "jurisdiction_ref": "not-a-colorado-id",
            "meeting_date": "09/16/2026",
            "motion": "",
            "block_motion": "consent agenda",
            "votes": [{"name": "A", "position": "Aye"}, {"name": "A", "position": "Aye"}],
            "source": {"sha256": "bad", "text_sha256": "bad", "receipt_sha256": "bad"},
        }
        errors = validate(malformed, "negative-fixture")
        if len(errors) < 6:
            print(f"self-test failed: expected at least 6 errors, got {errors}", file=sys.stderr)
            return 1
        print(f"self-test passed: malformed fixture produced {len(errors)} errors")
        return 0

    paths = [Path(item) for item in args.files] if args.files else sorted(PUBLIC.glob("*-motion-v1.json"))
    if not paths:
        print("no sidecars found", file=sys.stderr)
        return 1
    failures = 0
    for path in paths:
        record = json.loads(path.read_text(encoding="utf-8"))
        errors = validate(record, path.name)
        if errors:
            failures += 1
            for error in errors:
                print(error, file=sys.stderr)
    if failures:
        print(f"{failures} of {len(paths)} sidecars failed validation", file=sys.stderr)
        return 1
    print(f"{len(paths)} motion sidecars passed schema invariants")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
