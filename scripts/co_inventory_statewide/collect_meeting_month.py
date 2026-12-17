#!/usr/bin/env python3
"""Unattended Colorado meeting-month coverage collector.

This is the resumable entry point for official-index discovery, automated
source-policy checks, bounded document capture, extraction, conservative
decision/vote screening, and sanitized publication. It requires no per-source
or per-record human approval. Run with the repository's Python environment that
provides pypdf:

    .venv/bin/python scripts/co_inventory_statewide/collect_meeting_month.py \
        --data-dir /private/panopticon-coverage collect --source ID --limit 60

Raw pages, PDFs, receipts, text, and the SQLite queue remain under the private
--data-dir. Public output is written only by the explicit ``export`` command.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from co_coverage.legistar import import_snapshot  # noqa: E402
from co_coverage.discovery import discover  # noqa: E402
from co_coverage.commands import (  # noqa: E402
    DEFAULT_CONFIG, backup, collect, configured_sources, export_dataset, load_config, reprocess,
    rescreen, status, sync_config, write_public_report,
)
from co_coverage.store import begin_run, finish_run, open_store, utcnow  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", required=True, type=Path,
                        help="absolute private store directory outside the public web root")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("bootstrap", help="load configured bodies and sources into the queue")
    d = subs.add_parser("discover", help="discover official meeting indexes from inventory-bound websites")
    d.add_argument("--queue", type=Path, default=ROOT / "data/colorado-inventory/public-body-work-queue.v1.json")
    d.add_argument("--limit", type=int, default=20)
    d.add_argument("--kinds", default="municipality,school_district,county,district_provisional",
                   help="comma-separated queue kinds to consider")
    d.add_argument("--interval", type=float, default=1.0)
    d.add_argument("--budget-mb", type=int, default=100)
    d.add_argument("--cooldown-days", type=int, default=30)
    d.add_argument("--body", action="append", help="limit discovery to one or more queue body ids")
    c = subs.add_parser("collect", help="check policy, enumerate indexes, capture and screen documents")
    c.add_argument("--source", action="append", help="limit to one or more configured source ids")
    c.add_argument("--limit", type=int, default=60, help="maximum documents to attempt across this run")
    c.add_argument("--per-source", type=int, help="maximum documents to attempt for each source")
    c.add_argument("--month", help="limit to a meeting month, YYYY-MM")
    c.add_argument("--interval", type=float, default=1.2, help="seconds between requests to one host")
    c.add_argument("--budget-mb", type=int, default=300, help="per-source download budget for this run")
    c.add_argument("--max-media-pages", type=int, default=10)
    e = subs.add_parser("export", help="write sanitized automated coverage JSON")
    e.add_argument("--output", required=True, type=Path)
    e.add_argument("--inventory-output", type=Path)
    r = subs.add_parser("reprocess", help="re-extract preserved captures, e.g. after enabling OCR")
    r.add_argument("--source", action="append", help="limit to one or more configured source ids")
    rs = subs.add_parser("rescreen", help="apply current extraction rules to preserved text without refetching")
    rs.add_argument("--source", action="append", help="limit to one or more configured source ids")
    lg = subs.add_parser("legistar-import", help="re-fetch and verify official Legistar API actions/votes from the public research lead snapshot")
    lg.add_argument("--snapshot", type=Path, default=ROOT / "web/panopticon-terminal/public/research-signals.json")
    lg.add_argument("--limit", type=int, default=200)
    lg.add_argument("--interval", type=float, default=1.0)
    lg.add_argument("--budget-mb", type=int, default=100)
    subs.add_parser("status", help="print current private-store coverage summary")
    b = subs.add_parser("backup", help="checkpoint the SQLite store without replacing an existing file")
    b.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.command == "collect":
        if not 1 <= args.limit <= 2000:
            parser.error("--limit must be between 1 and 2000")
        if args.per_source is not None and not 1 <= args.per_source <= 1000:
            parser.error("--per-source must be between 1 and 1000")
        if not 1 <= args.max_media_pages <= 20:
            parser.error("--max-media-pages must be between 1 and 20")
        if args.interval < 0.5 or not 0.5 <= args.interval <= 300:
            parser.error("--interval must be between 0.5 and 300 seconds")
        if not 1 <= args.budget_mb <= 2048:
            parser.error("--budget-mb must be between 1 and 2048")
        if args.month and not (len(args.month) == 7 and args.month[4] == "-" and args.month.replace("-", "").isdigit()):
            parser.error("--month must be YYYY-MM")
    config = load_config(args.config)
    conn, root = open_store(args.data_dir)
    try:
        if args.command == "bootstrap":
            sync_config(conn, config)
            print(json.dumps({"sources": len(configured_sources(config, None)), "data_dir": str(root),
                              "schema": "pnull-meeting-coverage-sources-v1"}, indent=2))
        elif args.command == "discover":
            if not 1 <= args.limit <= 200:
                parser.error("--limit must be between 1 and 200")
            if not 0.5 <= args.interval <= 300:
                parser.error("--interval must be between 0.5 and 300 seconds")
            if not 1 <= args.budget_mb <= 2048:
                parser.error("--budget-mb must be between 1 and 2048")
            if args.cooldown_days < 0:
                parser.error("--cooldown-days must not be negative")
            from co_coverage.fetching import Fetcher
            fetcher = Fetcher(conn, root, interval=args.interval, budget_bytes=args.budget_mb * 1024 * 1024)
            run_id = begin_run(conn, "discover", {"limit": args.limit, "kinds": args.kinds,
                                                  "cooldown_days": args.cooldown_days})
            try:
                counts = discover(conn, root, fetcher, args.queue,
                                  {kind.strip() for kind in args.kinds.split(",") if kind.strip()},
                                  args.limit, args.cooldown_days,
                                  set(args.body) if args.body else None)
            except Exception as error:
                finish_run(conn, run_id, "failed", {"error": str(error)[:500]})
                raise
            finish_run(conn, run_id, "ok", counts)
            print(json.dumps({"run_id": run_id, "counts": counts}, indent=2))
        elif args.command == "collect":
            sync_config(conn, config)
            run_id = begin_run(conn, "collect", {
                "sources": args.source, "limit": args.limit, "per_source": args.per_source,
                "month": args.month, "interval": args.interval, "budget_mb": args.budget_mb,
                "max_media_pages": args.max_media_pages,
            })
            counts: dict = {}
            state = "ok"
            try:
                counts = collect(conn, root, config, args)
            except Exception as error:  # keep a checkpoint even when one batch fails
                state = "failed"
                counts["error"] = f"{type(error).__name__}: {error}"[:500]
                finish_run(conn, run_id, "failed", counts)
                raise
            finish_run(conn, run_id, state, counts)
            print(json.dumps({"run_id": run_id, "counts": counts}, indent=2))
        elif args.command == "legistar-import":
            if not 1 <= args.limit <= 1000:
                parser.error("--limit must be between 1 and 1000")
            if not 0.5 <= args.interval <= 300:
                parser.error("--interval must be between 0.5 and 300 seconds")
            from co_coverage.fetching import Fetcher
            fetcher = Fetcher(conn, root, interval=args.interval, budget_bytes=args.budget_mb * 1024 * 1024)
            run_id = begin_run(conn, "legistar-import", {"snapshot": str(args.snapshot), "limit": args.limit})
            try:
                counts = import_snapshot(conn, root, fetcher, args.snapshot, args.limit)
            except Exception as error:
                finish_run(conn, run_id, "failed", {"error": str(error)[:500]})
                raise
            finish_run(conn, run_id, "ok", counts)
            print(json.dumps({"run_id": run_id, "counts": counts}, indent=2))
        elif args.command == "reprocess":
            counts = reprocess(conn, root, config, args)
            print(json.dumps({"counts": counts}, indent=2))
        elif args.command == "rescreen":
            counts = rescreen(conn, root, config, args)
            print(json.dumps({"counts": counts}, indent=2))
        elif args.command == "export":
            conn.execute("BEGIN")
            try:
                report = export_dataset(conn)
            finally:
                conn.execute("COMMIT")
            write_public_report(report, args.output)
            if args.inventory_output:
                write_public_report(report, args.inventory_output)
            print(json.dumps({"output": str(args.output), "counts": report["counts"]}, indent=2))
        elif args.command == "status":
            print(json.dumps(status(conn), indent=2))
        elif args.command == "backup":
            path = backup(conn, root, args.output)
            print(json.dumps({"backup": str(path)}, indent=2))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
