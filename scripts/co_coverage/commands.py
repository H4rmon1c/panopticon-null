"""Command implementations for the automated Colorado coverage pipeline."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlsplit

# public_http is provided by the repository's scripts/ directory.
from public_http import BudgetExhausted

from . import EXTRACT_VERSION
from .adapters import Enumeration, enumerate_html_index, enumerate_wordpress_media
from .fetching import (
    Fetcher, PolicyBlocked, automated_policy_check, record_blocked_policy_check, retry_after,
)
from .extract import extract_document
from .screen import attach_official_records, screen_blocks
from .store import (
    add_failure, begin_run, digest, ensure_body, ensure_source, finish_run, json_dump,
    sqlite_backup, stable_id, upsert_document, upsert_meeting, utcnow, write_text,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "configs/states/co-meeting-coverage-sources.v1.json"


def load_config(path: Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("schema_version") != "pnull-meeting-coverage-sources-v1":
        raise ValueError("unexpected coverage source config schema")
    if not isinstance(data.get("sources"), list) or not data["sources"]:
        raise ValueError("coverage source config has no sources")
    seen = set()
    for source in data["sources"]:
        for field in ("source_id", "body_id", "name", "adapter", "pages", "doc_prefixes"):
            if not source.get(field):
                raise ValueError(f"source is missing {field}")
        if source["source_id"] in seen:
            raise ValueError("duplicate source_id in coverage config")
        seen.add(source["source_id"])
        if source["adapter"] not in {"html_index", "wordpress_media"}:
            raise ValueError(f"unsupported adapter {source['adapter']}")
        for url in list(source["pages"]) + list(source["doc_prefixes"]):
            parsed = urlsplit(url)
            if parsed.scheme != "https" or not parsed.hostname:
                raise ValueError("coverage source URLs must be HTTPS")
    return data


def configured_sources(config: dict[str, Any], selected: list[str] | None,
                       extra_sources: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    sources = list(config["sources"])
    known = {item["source_id"] for item in sources}
    for source in extra_sources or []:
        if source["source_id"] not in known:
            sources.append(source)
            known.add(source["source_id"])
    if selected:
        wanted = set(selected)
        missing = wanted - known
        if missing:
            raise ValueError(f"unknown source ids: {sorted(missing)}")
        sources = [item for item in sources if item["source_id"] in wanted]
    return sources


def discovered_sources(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    result = []
    for row in conn.execute("SELECT id,config_json FROM sources WHERE active=1"):
        try:
            data = json.loads(row["config_json"])
        except (TypeError, json.JSONDecodeError):
            continue
        if data.get("discovered") and data.get("source_id") == row["id"]:
            result.append(data)
    return result


def sync_config(conn: sqlite3.Connection, config: dict[str, Any]) -> None:
    window = config.get("target_window", {})
    for item in config["sources"]:
        source = dict(item)
        source.setdefault("target_start", window.get("start"))
        source.setdefault("target_end", window.get("end"))
        if not source.get("target_start") or not source.get("target_end"):
            raise ValueError("target window is required")
        ensure_body(conn, {
            "body_id": source["body_id"], "name": source["name"], "kind": source.get("kind"),
            "website": source["pages"][0],
            "provenance": {"coverage_source": source["source_id"], "basis": "official source matrix"},
        })
        ensure_source(conn, source)


def _index_checks(conn: sqlite3.Connection, source_id: str, pages: list[dict[str, Any]]) -> None:
    now = utcnow()
    for page in pages:
        conn.execute(
            """INSERT OR REPLACE INTO index_checks(source_id,page_url,checked_at,http_status,sha256,outcome,detail)
               VALUES(?,?,?,?,?,?,?)""",
            (source_id, page["url"], now, page["receipt"].get("status"), page["sha256"],
             "fetched", page["receipt"].get("content_type")),
        )


def _fetch_media_items(fetcher: Fetcher, source: dict[str, Any], max_pages: int = 10) -> list[dict[str, Any]]:
    api = source.get("media_api_url")
    if not api:
        raise PolicyBlocked("wordpress_media source has no media_api_url")
    host = urlsplit(api).hostname
    if not host:
        raise PolicyBlocked("invalid WordPress media API URL")
    items: list[dict[str, Any]] = []
    total_limit = 100
    for page in range(1, max_pages + 1):
        query = urlencode({
            "per_page": 100, "page": page, "mime_type": "application/pdf",
            "after": source["target_start"] + "T00:00:00",
            "before": (date.fromisoformat(source["target_end"]) + timedelta(days=1)).isoformat() + "T00:00:00",
            "_fields": "id,date,source_url,title,mime_type",
        })
        url = f"{api}?{query}"
        body, receipt, _ = fetcher.fetch(url, maximum=2 * 1024 * 1024, kind="media_api",
                                         allowed_hosts={host})
        if receipt.get("status") != 200:
            if page == 1:
                raise PolicyBlocked(f"WordPress media API returned HTTP {receipt.get('status')}")
            break
        try:
            data = json.loads(body)
        except json.JSONDecodeError as error:
            raise PolicyBlocked("WordPress media API returned invalid JSON") from error
        if not isinstance(data, list):
            raise PolicyBlocked("WordPress media API did not return an array")
        items.extend(data)
        if len(data) < total_limit:
            break
    return items


def _store_meetings(conn: sqlite3.Connection, source: dict[str, Any], enumeration: Enumeration) -> None:
    for meeting in enumeration.meetings:
        upsert_meeting(conn, meeting)
    for document in enumeration.documents:
        upsert_document(conn, document)


def _record_source_index(conn: sqlite3.Connection, source: dict[str, Any], fetcher: Fetcher,
                         config: dict[str, Any], max_media_pages: int) -> tuple[str, Enumeration]:
    """Run the automated policy check and current index adapter for one source."""
    extra = [source["media_api_url"]] if source["adapter"] == "wordpress_media" else []
    check, pages = automated_policy_check(conn, fetcher.root, fetcher, source, extra_urls=extra)
    _index_checks(conn, source["source_id"], pages)
    if check["decision"] != "allowed":
        raise PolicyBlocked("; ".join(check["reasons"])[:500])
    if source["adapter"] == "html_index":
        enumeration = enumerate_html_index(source, pages)
    elif source["adapter"] == "wordpress_media":
        items = _fetch_media_items(fetcher, source, max_media_pages)
        enumeration = enumerate_wordpress_media(source, pages, items)
    else:
        raise PolicyBlocked("unknown adapter")
    _store_meetings(conn, source, enumeration)
    return check["id"], enumeration


def _store_decisions(conn: sqlite3.Connection, decision: dict[str, Any], meeting_date: str | None,
                     document_status: str, source_id: str | None = None) -> None:
    now = utcnow()
    gaps = list(decision.get("gaps", []))
    if document_status == "partial_text":
        gaps.append("document text extraction is partial; image-only pages were not screened")
    if document_status == "text_extracted":
        pass
    payload = dict(decision)
    payload["gaps"] = gaps
    payload["extraction_complete"] = document_status == "text_extracted"
    conn.execute(
        """INSERT INTO decisions(id,body_id,meeting_id,document_url,document_sha256,decision_date,title,
               technology_json,action,outcome,vote_scope,aggregate_outcome,contract_link,matter_id,
               evidence_quote,evidence_page,evidence_block,evidence_locator,extraction_version,
               extraction_json,first_seen_at,updated_at,current,published,privacy_state,gaps_json,source_id)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET title=excluded.title, technology_json=excluded.technology_json,
             action=excluded.action, outcome=excluded.outcome, vote_scope=excluded.vote_scope,
             aggregate_outcome=excluded.aggregate_outcome, contract_link=excluded.contract_link,
             matter_id=excluded.matter_id, evidence_quote=excluded.evidence_quote,
             evidence_page=excluded.evidence_page, evidence_block=excluded.evidence_block,
             evidence_locator=excluded.evidence_locator, extraction_json=excluded.extraction_json,
             updated_at=excluded.updated_at, current=1, published=excluded.published,
             privacy_state=excluded.privacy_state, gaps_json=excluded.gaps_json,
             source_id=COALESCE(excluded.source_id, decisions.source_id)""",
        (
            decision["id"], decision["body_id"], decision.get("meeting_id"), decision["document_url"],
            decision["document_sha256"], meeting_date, decision["title"],
            json_dump(decision.get("signals", [])), decision["action"], decision["outcome"],
            decision["vote_scope"], decision.get("aggregate_outcome"), decision["contract_link"],
            decision.get("matter_id"),
            decision.get("evidence_quote"), decision.get("evidence_page"), decision.get("evidence_block"),
            decision["evidence_locator"], decision["extraction_version"], json_dump(payload),
            now, now, 1 if decision.get("privacy_state") == "clear" else 0,
            decision.get("privacy_state"), json_dump(gaps), source_id or decision.get("source_id"),
        ),
    )
    for vote in decision.get("votes", []):
        vote_id = stable_id("vote", decision["id"], vote["normalized_name"], vote["value"], vote.get("scope", ""))
        conn.execute(
            """INSERT INTO votes(id,decision_id,body_id,name,normalized_name,role,value,scope,
                   evidence_locator,evidence_quote,document_sha256,official_id,first_seen_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET name=excluded.name, value=excluded.value,
                 scope=excluded.scope, role=excluded.role, evidence_locator=excluded.evidence_locator,
                 evidence_quote=excluded.evidence_quote""",
            (
                vote_id, decision["id"], decision["body_id"], vote.get("name"),
                vote.get("normalized_name"), vote.get("title") or "recorded vote", vote["value"],
                vote.get("scope", "not_established"), decision["evidence_locator"],
                decision.get("evidence_quote"), decision["document_sha256"],
                stable_id("official", decision["body_id"], vote.get("normalized_name", "")), now,
            ),
        )


def _store_mentions(conn: sqlite3.Connection, mention: dict[str, Any]) -> None:
    now = utcnow()
    conn.execute(
        """INSERT INTO mentions(id,body_id,meeting_id,document_url,document_sha256,quote,
               signals_json,locator,page,block,extraction_version,extraction_json,
               first_seen_at,updated_at,current,privacy_state)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?)
           ON CONFLICT(id) DO UPDATE SET quote=excluded.quote, signals_json=excluded.signals_json,
             locator=excluded.locator, extraction_json=excluded.extraction_json,
             updated_at=excluded.updated_at, current=1, privacy_state=excluded.privacy_state""",
        (
            mention["id"], mention["body_id"], mention["meeting_id"], mention["document_url"],
            mention["document_sha256"], mention.get("quote"), json_dump(mention.get("signals", [])),
            mention["locator"], mention.get("page"), mention.get("block"), EXTRACT_VERSION,
            json_dump(mention), now, now, mention.get("privacy_state", "clear"),
        ),
    )


def _store_officials(conn: sqlite3.Connection, decision_entries: list[dict[str, Any]]) -> None:
    now = utcnow()
    grouped: dict[str, dict[str, Any]] = {}
    for decision in decision_entries:
        for person in attach_official_records([decision], decision["body_id"]):
            current = grouped.get(person["id"])
            roles = {person["role"]}
            if current:
                roles |= set(current["roles"])
                current["roles"] = sorted(roles)
                if not current.get("source_url"):
                    current.update({k: person[k] for k in ("source_url", "source_sha256", "evidence_locator")})
            else:
                person["roles"] = sorted(roles)
                grouped[person["id"]] = person
    for ident, person in grouped.items():
        conn.execute(
            """INSERT INTO officials(id,body_id,name,normalized_name,role,role_basis,source_url,
                   source_sha256,evidence_locator,first_seen_at,updated_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET role=excluded.role, role_basis=excluded.role_basis,
                 source_url=excluded.source_url, source_sha256=excluded.source_sha256,
                 evidence_locator=excluded.evidence_locator, updated_at=excluded.updated_at""",
            (
                ident, person["body_id"], person["name"], person["normalized_name"],
                "; ".join(person["roles"]), person["role_basis"], person["source_url"],
                person["source_sha256"], person["evidence_locator"], now, now,
            ),
        )


def _retire_old(conn: sqlite3.Connection, body_id: str, url: str) -> None:
    conn.execute("UPDATE decisions SET current=0, published=0, updated_at=? WHERE body_id=? AND document_url=?",
                 (utcnow(), body_id, url))
    conn.execute("UPDATE mentions SET current=0, updated_at=? WHERE body_id=? AND document_url=?",
                 (utcnow(), body_id, url))


def _process_document(conn: sqlite3.Connection, root: Path, fetcher: Fetcher,
                      source: dict[str, Any], document: sqlite3.Row) -> str:
    now = utcnow()
    max_bytes = int(source.get("maximum_bytes", 20 * 1024 * 1024))
    hosts = {urlsplit(source["pages"][0]).hostname.lower()}
    for prefix in source.get("doc_prefixes", []):
        hosts.add(urlsplit(prefix).hostname.lower())
    conn.execute(
        "UPDATE documents SET last_attempt_at=?, attempts=attempts+1 WHERE body_id=? AND url=?",
        (now, document["body_id"], document["url"]),
    )
    try:
        body, receipt, _ = fetcher.fetch(
            document["url"], maximum=max_bytes, kind=document["kind"], allowed_hosts=hosts,
        )
    except PolicyBlocked as error:
        conn.execute(
            """UPDATE documents SET extract_status='blocked', failure_reason=?, next_retry_at=NULL
               WHERE body_id=? AND url=?""",
            (str(error)[:500], document["body_id"], document["url"]),
        )
        add_failure(conn, source_id=source["source_id"], body_id=document["body_id"],
                    stage="fetch", target=document["url"], error=str(error), retryable=False)
        return "policy_blocked"
    except BudgetExhausted:
        raise
    except (OSError, RuntimeError, ValueError) as error:
        retryable = True
        attempts = int(document["attempts"] or 0) + 1
        next_at = retry_after(attempts)
        conn.execute(
            """UPDATE documents SET extract_status='fetch_error', failure_reason=?, next_retry_at=?
               WHERE body_id=? AND url=?""",
            (str(error)[:500], next_at, document["body_id"], document["url"]),
        )
        add_failure(conn, source_id=source["source_id"], body_id=document["body_id"],
                    stage="fetch", target=document["url"], error=str(error), retryable=True,
                    attempts=attempts, next_retry_at=next_at)
        return "fetch_error"
    status = int(receipt.get("status", 0))
    if status != 200:
        retryable = status in (429,) or status >= 500
        attempts = int(document["attempts"] or 0) + 1
        next_at = retry_after(attempts) if retryable else None
        failure = f"HTTP {status}"
        conn.execute(
            """UPDATE documents SET http_status=?, extract_status=?, failure_reason=?, next_retry_at=?, last_fetched_at=?
               WHERE body_id=? AND url=?""",
            (status, "fetch_error", failure, next_at, now, document["body_id"], document["url"]),
        )
        add_failure(conn, source_id=source["source_id"], body_id=document["body_id"],
                    stage="fetch", target=document["url"], error=failure, retryable=retryable,
                    attempts=attempts, next_retry_at=next_at)
        return "fetch_error"
    sha = digest(body)
    conn.execute(
        """INSERT OR IGNORE INTO captures(body_id,url,sha256,captured_at,content_type,content_length,receipt_json,first_seen_at)
           VALUES(?,?,?,?,?,?,?,?)""",
        (document["body_id"], document["url"], sha, receipt.get("retrieved_at", now),
         receipt.get("content_type"), receipt.get("bytes"), json_dump(receipt), now),
    )
    extracted = extract_document(body, receipt.get("content_type") or "", document["url"])
    decision_count = _screen_extracted(conn, root, source, document, sha, extracted)
    conn.execute(
        """UPDATE documents SET last_fetched_at=?, http_status=?, content_type=?, content_length=?,
             sha256=?, current_capture_at=?, extract_version=?, extract_status=?, extract_error=?,
             text_sha256=?, failure_reason=?, next_retry_at=NULL
           WHERE body_id=? AND url=?""",
        (
            now, status, receipt.get("content_type"), receipt.get("bytes"), sha, now,
            EXTRACT_VERSION, extracted.get("status"), extracted.get("error"),
            digest(extracted.get("text", "")) if extracted.get("text") else None,
            extracted.get("error") if extracted.get("status") == "error" else None,
            document["body_id"], document["url"],
        ),
    )
    if extracted.get("status") in ("ocr_required", "ocr_limit_or_failure", "unsupported_content", "error"):
        add_failure(conn, source_id=source["source_id"], body_id=document["body_id"],
                    stage="extract", target=document["url"],
                    error=str(extracted.get("error") or extracted.get("status")), retryable=True,
                    attempts=int(document["attempts"] or 0) + 1)
        return str(extracted.get("status"))
    return "screened" if decision_count else "no_relevant_decision"


def _screen_extracted(conn: sqlite3.Connection, root: Path, source: dict[str, Any],
                      document: sqlite3.Row, sha: str, extracted: dict[str, Any]) -> int:
    """Persist text and conservative extracts for one already-preserved capture."""
    if extracted.get("text"):
        write_text(conn, root, document["body_id"], document["url"], sha, EXTRACT_VERSION, extracted)
    meeting = conn.execute("SELECT date FROM meetings WHERE id=?", (document["meeting_id"],)).fetchone()
    meeting_date = meeting["date"] if meeting else None
    decision_count = 0
    if extracted.get("status") in ("text_extracted", "partial_text"):
        _retire_old(conn, document["body_id"], document["url"])
        screened = screen_blocks(
            extracted["blocks"], body_id=document["body_id"], meeting_id=document["meeting_id"],
            document_url=document["url"], document_sha=sha, decision_date=meeting_date,
        )
        for decision in screened.decisions:
            _store_decisions(conn, decision, meeting_date, extracted["status"], source["source_id"])
            decision_count += 1
        _store_officials(conn, screened.decisions)
        for mention in screened.mentions:
            _store_mentions(conn, mention)
    conn.execute(
        """UPDATE documents SET extract_version=?, extract_status=?, extract_error=?,
             text_sha256=?, failure_reason=?, next_retry_at=NULL WHERE body_id=? AND url=?""",
        (EXTRACT_VERSION, extracted.get("status"), extracted.get("error"),
         digest(extracted.get("text", "")) if extracted.get("text") else None,
         extracted.get("error") if extracted.get("status") == "error" else None,
         document["body_id"], document["url"]),
    )
    return decision_count


def reprocess(conn: sqlite3.Connection, root: Path, config: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    """Re-run extraction on preserved captures (for OCR or parser upgrades)."""
    selected = {source["source_id"]: source for source in configured_sources(config, args.source)}
    counts = {"documents": 0, "screened": 0, "decisions": 0, "ocr_required": 0, "errors": 0}
    rows = list(conn.execute(
        """SELECT d.*, m.date AS meeting_date FROM documents d JOIN meetings m ON d.meeting_id=m.id
           WHERE d.sha256 IS NOT NULL AND d.source_id IN (%s)
           ORDER BY m.date, d.url""" % ",".join("?" for _ in selected),
        list(selected),
    ))
    for document in rows:
        capture = conn.execute(
            "SELECT * FROM captures WHERE body_id=? AND url=? ORDER BY captured_at DESC LIMIT 1",
            (document["body_id"], document["url"]),
        ).fetchone()
        if not capture:
            continue
        body = (root / "artifacts" / capture["sha256"]).read_bytes()
        extracted = extract_document(body, capture["content_type"] or "", document["url"])
        source = selected[document["source_id"]]
        decisions = _screen_extracted(conn, root, source, document, capture["sha256"], extracted)
        counts["documents"] += 1
        counts["decisions"] += decisions
        if extracted.get("status") == "text_extracted":
            counts["screened"] += 1
        elif extracted.get("status") in ("ocr_required", "ocr_limit_or_failure"):
            counts["ocr_required"] += 1
        elif extracted.get("status") == "error":
            counts["errors"] += 1
        print(f"reprocessed {counts['documents']}/{len(rows)}: {document['url']} -> {extracted.get('status')} ({decisions} decisions)", flush=True)
    for source in selected.values():
        source = dict(source)
        source.setdefault("target_start", config["target_window"]["start"])
        source.setdefault("target_end", config["target_window"]["end"])
        source["target_months"] = config.get("target_window", {}).get("months", 24)
        _update_coverage(conn, source)
    return counts


def _due_documents(conn: sqlite3.Connection, source: dict[str, Any], month: str | None,
                   limit: int | None) -> list[sqlite3.Row]:
    clauses = ["d.source_id=?"]
    params: list[Any] = [source["source_id"]]
    if month:
        clauses.append("substr(m.date,1,7)=?")
        params.append(month)
    time_filter = "substr(m.date,1,10)>=? AND substr(m.date,1,10)<=?"
    params.extend([source["target_start"], source["target_end"]])
    clauses.append(time_filter)
    clauses.append("((d.sha256 IS NULL AND d.last_attempt_at IS NULL) OR (d.extract_status IN ('error','fetch_error') AND d.next_retry_at IS NOT NULL AND d.next_retry_at <= ?))")
    params.append(utcnow())
    query = f"""SELECT d.*, m.date AS meeting_date, m.meeting_type FROM documents d
                JOIN meetings m ON d.meeting_id=m.id
                WHERE {' AND '.join(clauses)}
                ORDER BY m.date ASC,
                  CASE d.kind WHEN 'minutes' THEN 0 WHEN 'agenda' THEN 1 WHEN 'packet' THEN 2 ELSE 3 END,
                  d.url ASC"""
    if limit is not None:
        query += " LIMIT ?"
        params.append(limit)
    return list(conn.execute(query, params))


def _update_coverage(conn: sqlite3.Connection, source: dict[str, Any]) -> None:
    start = date.fromisoformat(source["target_start"])
    months: list[str] = []
    cursor = date(start.year, start.month, 1)
    for _ in range(int(source.get("target_months", 24))):
        months.append(cursor.strftime("%Y-%m"))
        cursor = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
    # Do not count a target endpoint month as an empty month when the declared
    # window ends on its first day; 24 complete calendar months end at the
    # configured endpoint month minus one month.
    end_month = date.fromisoformat(source["target_end"]).strftime("%Y-%m")
    if months and months[-1] >= end_month:
        months = months[:-1]
    now = utcnow()
    for month in months:
        meetings = list(conn.execute(
            "SELECT * FROM meetings WHERE body_id=? AND source_id=? AND substr(date,1,7)=?",
            (source["body_id"], source["source_id"], month),
        ))
        gaps: list[str] = []
        agenda = minutes = packets = 0
        captured = screened = failed = 0
        if not meetings:
            gaps.append("no meeting indexed in this month; absence of a meeting is not established")
        for meeting in meetings:
            docs = list(conn.execute(
                "SELECT * FROM documents WHERE meeting_id=? AND source_id=?",
                (meeting["id"], source["source_id"]),
            ))
            kinds = {doc["kind"] for doc in docs}
            if not ({"agenda", "minutes"} & kinds):
                gaps.append(f"{meeting['date']} {meeting['meeting_type']}: no agenda or minutes indexed")
            elif "minutes" not in kinds:
                gaps.append(f"{meeting['date']} {meeting['meeting_type']}: minutes not indexed")
            elif "agenda" not in kinds:
                gaps.append(f"{meeting['date']} {meeting['meeting_type']}: agenda not indexed")
            agenda += int(bool(meeting["agenda_url"] or "agenda" in kinds))
            minutes += int(bool(meeting["minutes_url"] or "minutes" in kinds))
            packets += int(bool(meeting["packet_url"] or "packet" in kinds))
            for doc in docs:
                if doc["sha256"]:
                    captured += 1
                if doc["extract_status"] == "text_extracted":
                    screened += 1
                elif doc["extract_status"] in ("error", "fetch_error", "ocr_required", "ocr_limit_or_failure", "unsupported_content", "blocked"):
                    failed += 1
                elif doc["extract_status"] == "partial_text":
                    gaps.append(f"partial text extraction for {doc['url']}")
                elif doc["sha256"] is None:
                    gaps.append(f"document not yet captured: {doc['url']}")
        complete = bool(meetings) and not any(
            g.startswith("no ") or "not indexed" in g or "not yet captured" in g or "partial text" in g
            for g in gaps)
        conn.execute(
            """INSERT INTO coverage_months(body_id,source_id,month,indexed_meetings,agendas,minutes,packets,
                   documents_captured,documents_screened,documents_failed,complete,gaps_json,checked_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(body_id,source_id,month) DO UPDATE SET indexed_meetings=excluded.indexed_meetings,
                 agendas=excluded.agendas, minutes=excluded.minutes, packets=excluded.packets,
                 documents_captured=excluded.documents_captured, documents_screened=excluded.documents_screened,
                 documents_failed=excluded.documents_failed, complete=excluded.complete,
                 gaps_json=excluded.gaps_json, checked_at=excluded.checked_at""",
            (source["body_id"], source["source_id"], month, len(meetings), agenda, minutes, packets,
             captured, screened, failed, int(complete), json_dump(gaps), now),
        )


def collect(conn: sqlite3.Connection, root: Path, config: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    selected = configured_sources(config, args.source, discovered_sources(conn))
    counts = {"sources": len(selected), "documents_attempted": 0, "decisions": 0}
    for source in selected:
        source = dict(source)
        source.setdefault("target_start", config["target_window"]["start"])
        source.setdefault("target_end", config["target_window"]["end"])
        source["target_months"] = config.get("target_window", {}).get("months", 24)
        ensure_body(conn, {"body_id": source["body_id"], "name": source["name"], "kind": source.get("kind"),
                           "website": source["pages"][0],
                           "provenance": {"coverage_source": source["source_id"],
                                          "basis": "official source matrix"}})
        ensure_source(conn, source)
        fetcher = Fetcher(conn, root, interval=args.interval, budget_bytes=args.budget_mb * 1024 * 1024)
        print(f"source {source['source_id']}: automated policy check", flush=True)
        try:
            check_id, enumeration = _record_source_index(conn, source, fetcher, config, args.max_media_pages)
        except BudgetExhausted:
            print(f"source {source['source_id']}: run byte budget exhausted", flush=True)
            counts["budget_exhausted"] = True
            _update_coverage(conn, source)
            continue
        except PolicyBlocked as error:
            print(f"source {source['source_id']}: blocked: {error}", flush=True)
            record_blocked_policy_check(conn, source, str(error))
            add_failure(conn, source_id=source["source_id"], body_id=source["body_id"],
                        stage="policy_or_index", target=source["pages"][0], error=str(error),
                        retryable=True)
            counts.setdefault("blocked_sources", []).append(source["source_id"])
            _update_coverage(conn, source)
            continue
        except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
            print(f"source {source['source_id']}: index error: {error}", flush=True)
            add_failure(conn, source_id=source["source_id"], body_id=source["body_id"],
                        stage="index", target=source["pages"][0], error=str(error), retryable=True)
            counts.setdefault("index_errors", []).append(source["source_id"])
            _update_coverage(conn, source)
            continue
        counts["meetings"] = counts.get("meetings", 0) + len(enumeration.meetings)
        counts["documents_discovered"] = counts.get("documents_discovered", 0) + len(enumeration.documents)
        pending = _due_documents(conn, source, args.month, args.per_source)
        print(f"source {source['source_id']}: {len(enumeration.meetings)} meetings, "
              f"{len(enumeration.documents)} documents discovered, {len(pending)} due", flush=True)
        for index, document in enumerate(pending, 1):
            if args.limit and counts["documents_attempted"] >= args.limit:
                break
            try:
                outcome = _process_document(conn, root, fetcher, source, document)
            except BudgetExhausted:
                print(f"source {source['source_id']}: run byte budget exhausted", flush=True)
                counts["budget_exhausted"] = True
                break
            counts["documents_attempted"] += 1
            counts[outcome] = counts.get(outcome, 0) + 1
            if index % 10 == 0 or index == len(pending):
                print(f"  {source['source_id']} {index}/{len(pending)} attempted; "
                      f"requests {fetcher.stats['requests']} bytes {fetcher.stats['bytes']}", flush=True)
            if args.limit and counts["documents_attempted"] >= args.limit:
                break
        _update_coverage(conn, source)
        counts["documents_captured"] = counts.get("documents_captured", 0) + 0
    return counts


def _history_entry(row: sqlite3.Row) -> dict[str, Any]:
    payload = json.loads(row["extraction_json"] or "{}")
    return {
        "id": row["id"], "state": "current" if row["current"] else "superseded_or_withdrawn",
        "body_id": row["body_id"], "meeting_id": row["meeting_id"], "decision_date": row["decision_date"],
        "title": row["title"], "signals": json.loads(row["technology_json"] or "[]"),
        "action": row["action"], "outcome": row["outcome"], "vote_scope": row["vote_scope"],
        "aggregate_outcome": row["aggregate_outcome"], "contract_link": row["contract_link"],
        "evidence": {
            "source_url": row["document_url"], "sha256": row["document_sha256"],
            "locator": row["evidence_locator"], "quote": row["evidence_quote"],
            "quote_sha256": digest(row["evidence_quote"]) if row["evidence_quote"] else None,
        },
        "context_evidence": {
            "item_quote": payload.get("item_context_quote"),
            "item_locator": payload.get("item_context_locator"),
            "signal_quotes": payload.get("signal_contexts", []),
        },
        "evidence_chain": payload.get("evidence_chain", []),
        "gaps": json.loads(row["gaps_json"] or "[]"),
        "privacy_state": row["privacy_state"],
        "review_state": "automated_checks_passed_not_human_reviewed",
        "extraction_version": row["extraction_version"],
    }


def rescreen(conn: sqlite3.Connection, root: Path, config: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    """Apply current screening rules to preserved text without re-fetching or OCR."""
    selected = {source["source_id"]: source for source in configured_sources(
        config, args.source, discovered_sources(conn))}
    counts = {"documents": 0, "screened": 0, "decisions": 0, "skipped_no_text": 0}
    rows = list(conn.execute(
        """SELECT d.*, m.date AS meeting_date FROM documents d JOIN meetings m ON d.meeting_id=m.id
           WHERE d.sha256 IS NOT NULL AND d.extract_status IN ('text_extracted','partial_text')
             AND d.source_id IN (%s) ORDER BY m.date, d.url""" % ",".join("?" for _ in selected),
        list(selected),
    ))
    for document in rows:
        text_row = conn.execute(
            """SELECT * FROM texts WHERE body_id=? AND url=? AND sha256=? AND extract_version=?
               ORDER BY extracted_at DESC LIMIT 1""",
            (document["body_id"], document["url"], document["sha256"], EXTRACT_VERSION),
        ).fetchone()
        if not text_row:
            counts["skipped_no_text"] += 1
            continue
        blocks = json.loads(text_row["locators_json"])
        extracted = {"status": document["extract_status"], "blocks": blocks,
                     "text": "\n\n".join(block["text"] for block in blocks),
                     "page_count": document["content_length"], "error": None}
        decision_count = _screen_extracted(conn, root, selected[document["source_id"]], document,
                                           document["sha256"], extracted)
        counts["documents"] += 1
        counts["screened"] += 1
        counts["decisions"] += decision_count
        print(f"rescreened {counts['documents']}/{len(rows)}: {document['url']} ({decision_count} decisions)", flush=True)
    for source in selected.values():
        source = dict(source)
        source.setdefault("target_start", config["target_window"]["start"])
        source.setdefault("target_end", config["target_window"]["end"])
        source["target_months"] = config.get("target_window", {}).get("months", 24)
        _update_coverage(conn, source)
    return counts

def export_dataset(conn: sqlite3.Connection, target_months: int = 24) -> dict[str, Any]:
    """Build the sanitized public dataset from the private store."""
    bodies = list(conn.execute("SELECT * FROM bodies ORDER BY name"))
    sources = list(conn.execute("SELECT * FROM sources ORDER BY id"))
    meetings = list(conn.execute("SELECT * FROM meetings ORDER BY date, id"))
    docs = list(conn.execute("SELECT * FROM documents"))
    decisions = list(conn.execute("SELECT * FROM decisions ORDER BY decision_date, id"))
    votes = list(conn.execute("SELECT * FROM votes"))
    officials = list(conn.execute("SELECT * FROM officials"))
    mentions = list(conn.execute("SELECT * FROM mentions"))
    coverage_rows = list(conn.execute("SELECT * FROM coverage_months"))
    checks = list(conn.execute(
        """SELECT * FROM policy_checks p WHERE checked_at=(SELECT max(checked_at) FROM policy_checks q WHERE q.source_id=p.source_id)"""
    ))
    index_checked_sources = {row[0] for row in conn.execute(
        "SELECT DISTINCT source_id FROM index_checks WHERE outcome='fetched'")}
    # Join source ids by body for body-level counts.
    source_by_id = {row["id"]: row for row in sources}
    body_by_id = {row["id"]: row for row in bodies}
    coverage_by_body: dict[str, list[sqlite3.Row]] = {}
    for row in coverage_rows:
        coverage_by_body.setdefault(row["body_id"], []).append(row)
    docs_by_source: dict[str, list[sqlite3.Row]] = {}
    for row in docs:
        docs_by_source.setdefault(row["source_id"], []).append(row)
    decisions_by_body: dict[str, list[sqlite3.Row]] = {}
    for row in decisions:
        decisions_by_body.setdefault(row["body_id"], []).append(row)
    votes_by_decision: dict[str, list[sqlite3.Row]] = {}
    for row in votes:
        votes_by_decision.setdefault(row["decision_id"], []).append(row)
    meetings_by_source: dict[str, list[sqlite3.Row]] = {}
    for row in meetings:
        meetings_by_source.setdefault(row["source_id"], []).append(row)
    # Latest policy check per source
    latest_checks: dict[str, sqlite3.Row] = {}
    for row in checks:
        latest_checks[row["source_id"]] = row

    def source_months(source: sqlite3.Row) -> list[str]:
        config = json.loads(source["config_json"])
        return [row["month"] for row in coverage_rows if row["source_id"] == source["id"]]

    body_views: list[dict[str, Any]] = []
    totals = {
        "bodies": 0, "source_views": len(body_views), "sources": len(sources), "policy_checks_allowed": 0,
        "body_months_checked": 0, "body_months_with_indexed_meeting": 0,
        "body_months_with_screened_documents": 0, "complete_24_month_lookbacks": 0,
        "meetings": len(meetings), "documents_discovered": len(docs),
        "documents_captured": sum(1 for d in docs if d["sha256"]), "documents_screened": 0,
        "documents_partial": 0, "documents_unscreened": 0, "documents_failed": 0,
        "decisions_current": 0, "decisions_superseded": 0, "decisions_withheld_privacy": 0,
        "decisions_evidence_backed": 0, "named_votes_direct": 0,
        "named_votes_consent_block": 0, "aggregate_outcomes": 0, "named_votes_not_established": 0,
        "mentions": 0, "portraits_sourced": 0, "portraits_not_established": 0,
    }
    for source in sources:
        body = body_by_id.get(source["body_id"])
        if body is None:
            continue
        config = json.loads(source["config_json"])
        month_rows = sorted(coverage_by_body.get(body["id"], []), key=lambda row: row["month"])
        month_docs = docs_by_source.get(source["id"], [])
        source_meetings = meetings_by_source.get(source["id"], [])
        allowed = latest_checks.get(source["id"]) is not None and latest_checks[source["id"]]["decision"] == "allowed"
        body_decisions = decisions_by_body.get(body["id"], [])
        current_decisions = [d for d in body_decisions if d["current"]]
        source_doc_ids = {d["url"] for d in month_docs}
        # New records carry an explicit source identity. Older rows fall back
        # to the source of the document URL.
        source_decisions = [
            d for d in body_decisions
            if (d["source_id"] == source["id"] if d["source_id"] else d["document_url"] in source_doc_ids)
        ]
        direct_votes = sum(1 for d in source_decisions if d["current"] for v in votes_by_decision.get(d["id"], [])
                           if v["scope"] == "item")
        consent_votes = sum(1 for d in source_decisions if d["current"] for v in votes_by_decision.get(d["id"], [])
                            if v["scope"] == "consent_block")
        aggregate = sum(1 for d in source_decisions if d["current"] and d["vote_scope"] == "aggregate_only")
        no_votes = sum(1 for d in source_decisions if d["current"] and d["vote_scope"] in ("not_established", "aggregate_only"))
        screened_docs = [d for d in month_docs if d["extract_status"] == "text_extracted"]
        partial_docs = [d for d in month_docs if d["extract_status"] == "partial_text"]
        failed_docs = [d for d in month_docs if d["extract_status"] in
                       ("error", "fetch_error", "ocr_required", "ocr_limit_or_failure", "unsupported_content", "blocked")]
        index_checked = allowed and source["id"] in index_checked_sources
        metric_months = month_rows if index_checked else []
        view = {
            "body_id": body["id"], "body_name": body["name"], "body_kind": body["kind"],
            "source_id": source["id"], "source_adapter": source["adapter"],
            "official_pages": json.loads(source["page_urls_json"]),
            "policy": {
                "decision": latest_checks[source["id"]]["decision"] if latest_checks.get(source["id"]) else "not_checked",
                "checked_at": latest_checks[source["id"]]["checked_at"] if latest_checks.get(source["id"]) else None,
                "actor": latest_checks[source["id"]]["actor"] if latest_checks.get(source["id"]) else None,
                "actor_kind": "automated", "note": "Automated technical and privacy policy checks; no human reviewer was created or implied.",
            },
            "target_window": {"start": config.get("target_start"), "end": config.get("target_end"), "months": target_months},
            "index_checked": index_checked,
            "meetings_enumerated": len(source_meetings),
            "meetings_in_target": sum(1 for m in source_meetings if config.get("target_start") and m["date"] <= config.get("target_end")),
            "months_with_indexed_meeting": sum(1 for row in month_rows if row["indexed_meetings"] > 0),
            "months_with_screened_documents": sum(1 for row in month_rows if row["documents_screened"] > 0),
            "months_assessed": len(month_rows),
            "complete_months": sum(1 for row in month_rows if row["complete"]),
            "documents_discovered": len(month_docs),
            "documents_captured": sum(1 for d in month_docs if d["sha256"]),
            "documents_screened": len(screened_docs), "documents_partial": len(partial_docs),
            "documents_failed": len(failed_docs),
            "decisions_published": sum(1 for d in source_decisions if d["current"] and d["published"]),
            "decisions_withheld_privacy": sum(1 for d in source_decisions if d["current"] and not d["published"]),
            "decisions_superseded": sum(1 for d in source_decisions if not d["current"]),
            "named_votes_direct": direct_votes, "named_votes_consent_block": consent_votes,
            "aggregate_outcomes": aggregate, "votes_not_established": no_votes,
            "portraits_sourced": 0, "portraits_not_established": 0,
            "complete_24_month_lookback": False,
            "gaps": sorted({gap for row in month_rows for gap in json.loads(row["gaps_json"])})[:80],
            "months": [
                {"month": row["month"], "meetings": row["indexed_meetings"], "agendas": row["agendas"],
                 "minutes": row["minutes"], "packets": row["packets"],
                 "documents_captured": row["documents_captured"], "documents_screened": row["documents_screened"],
                 "documents_failed": row["documents_failed"], "documents_complete": bool(row["complete"]),
                 "gaps": json.loads(row["gaps_json"])}
                for row in month_rows
            ],
            "lookback_note": "Index and document coverage is partial unless complete_months is 24 and a separate index-completeness proof exists; no body currently has such a proof.",
        }
        body_views.append(view)
        totals["policy_checks_allowed"] += int(allowed)
        totals["body_months_checked"] += len(metric_months)
        totals["body_months_with_indexed_meeting"] += view["months_with_indexed_meeting"]
        totals["body_months_with_screened_documents"] += view["months_with_screened_documents"]
        totals["documents_screened"] += view["documents_screened"]
        totals["documents_partial"] += view["documents_partial"]
        totals["documents_failed"] += view["documents_failed"]
        totals["documents_unscreened"] += max(0, view["documents_captured"] - view["documents_screened"] - view["documents_partial"])
        totals["decisions_current"] += sum(1 for d in source_decisions if d["current"])
        totals["decisions_superseded"] += sum(1 for d in source_decisions if not d["current"])
        totals["decisions_withheld_privacy"] += sum(1 for d in source_decisions if d["current"] and not d["published"])
        totals["decisions_evidence_backed"] += sum(1 for d in source_decisions if d["current"] and d["published"])
        totals["named_votes_direct"] += direct_votes
        totals["named_votes_consent_block"] += consent_votes
        totals["aggregate_outcomes"] += aggregate
        totals["named_votes_not_established"] += no_votes
    totals["bodies"] = len({view["body_id"] for view in body_views})
    totals["source_views"] = len(body_views)
    totals["decisions_evidence_backed"] = sum(1 for d in decisions if d["current"] and d["published"])
    totals["decisions_current"] = sum(1 for d in decisions if d["current"])
    totals["decisions_superseded"] = sum(1 for d in decisions if not d["current"])
    totals["decisions_withheld_privacy"] = sum(1 for d in decisions if d["current"] and not d["published"])
    totals["named_votes_direct"] = sum(1 for v in votes if v["scope"] == "item" and any(d["id"] == v["decision_id"] and d["current"] and d["published"] for d in decisions))
    totals["named_votes_consent_block"] = sum(1 for v in votes if v["scope"] == "consent_block" and any(d["id"] == v["decision_id"] and d["current"] and d["published"] for d in decisions))
    totals["aggregate_outcomes"] = sum(1 for d in decisions if d["current"] and d["published"] and d["vote_scope"] == "aggregate_only")
    totals["mentions"] = sum(1 for m in mentions if m["current"] and m["privacy_state"] == "clear")
    attempts = list(conn.execute("SELECT state,count(*) AS n FROM discovery_attempts GROUP BY state"))
    attempt_states = {row["state"]: row["n"] for row in attempts}
    totals["bodies_with_discovery_attempt"] = sum(attempt_states.values())
    totals["discovery_sources_created"] = sum(
        1 for source in sources if json.loads(source["config_json"]).get("discovered")
    )
    totals["discovery_no_meeting_index"] = attempt_states.get("no_meeting_index", 0)
    totals["discovery_identity_unconfirmed"] = attempt_states.get("identity_unconfirmed", 0)
    totals["discovery_blocked"] = attempt_states.get("blocked", 0)
    totals["discovery_failed"] = attempt_states.get("failed", 0)
    # Any published decision with a vote_scope of not_established/aggregate is
    # counted as not established, separately from named positions.
    totals["named_votes_not_established"] = sum(
        1 for d in decisions if d["current"] and d["published"] and d["vote_scope"] in ("not_established", "aggregate_only")
    )
    public_decisions = []
    for row in decisions:
        if not (row["current"] and row["published"]):
            continue
        body = body_by_id.get(row["body_id"])
        entry = _history_entry(row)
        entry["body_name"] = body["name"] if body else None
        entry["body_kind"] = body["kind"] if body else None
        entry["meeting_id"] = row["meeting_id"]
        entry["officials"] = [
            {"name": v["name"], "value": v["value"], "scope": v["scope"], "role": v["role"],
             "official_id": v["official_id"]}
            for v in votes_by_decision.get(row["id"], [])
        ]
        entry["stage"] = "automated_published"
        public_decisions.append(entry)
    public_mentions = [
        {
            "id": row["id"], "body_id": row["body_id"], "document_url": row["document_url"],
            "document_sha256": row["document_sha256"], "signals": json.loads(row["signals_json"] or "[]"),
            "evidence": {"locator": row["locator"], "quote": row["quote"]},
            "review_state": "automated_checks_passed_not_human_reviewed",
            "state": "context_mention_not_decision",
        }
        for row in mentions if row["current"] and row["privacy_state"] == "clear"
    ]
    report = {
        "schema_version": "pnull-automated-coverage-v1",
        "state": "automated_checks_passed_not_human_reviewed",
        "generated_at": utcnow(),
        "notice": ("Automated extraction from official public records. No human reviewer, attestation, or source approval is created or implied. "
                   "A decision is shown only when the recorded passage supplies a surveillance technology and a recorded action. "
                   "Meeting minutes may be preliminary or later approved; a recorded approval does not establish payment, contract execution, or deployment."),
        "target_window": {"start": "2024-12-01", "end": "2026-12-01", "months": target_months,
                          "basis": "24-month meeting window ending at the December 1, 2026 coverage date"},
        "policy": {
            "version": "automated-source-policy-v1",
            "actor": "automated-source-policy-v1",
            "summary": "Check official HTTPS host and robots policy, fetch public pages without authentication, preserve bytes and receipts, run conservative text and privacy checks. No human approval is required for each record.",
            "limitations": ["robots.txt absence is recorded as a limitation, not as permission from a person",
                            "terms were not attested by a human reviewer",
                            "image-only PDF pages require OCR and are counted as unscreened"] ,
        },
        "counts": totals,
        "bodies": body_views,
        "decisions": public_decisions,
        "mentions": public_mentions,
        "portraits": [],
        "method": {
            "decisions_rule": "A passage must contain a surveillance-technology signal and recorded action wording; agenda titles alone are not decisions.",
            "vote_rule": "Only named roll-call or recorded position labels are individual votes. Aggregate wording and consent-block votes never become an individual item vote.",
            "privacy_rule": "Passages containing email, phone, SSN, date of birth, or street-address data are withheld from public copy while remaining in private evidence.",
            "correction_rule": "A changed source capture retires prior automated extracts (state superseded_or_withdrawn) without deleting them; no human correction is implied.",
        },
    }
    return report


def write_public_report(report: dict[str, Any], output: Path) -> None:
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    encoded = (json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
    if len(encoded) > 16 * 1024 * 1024:
        raise ValueError("public automated coverage report exceeds 16 MiB")
    tmp = output.with_name(f".{output.name}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as handle:
        handle.write(encoded)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, output)


def backup(conn: sqlite3.Connection, root: Path, target: Path) -> Path:
    """Checkpoint the SQLite store; the content archive is already immutable."""
    target = Path(target)
    if target.is_dir():
        target = target / ("coverage-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ".sqlite3")
    path = sqlite_backup(conn, target)
    manifest = {
        "schema_version": "pnull-coverage-backup-v1", "created_at": utcnow(),
        "database": str(path), "content_archive": str(root / "artifacts"),
        "note": "Copy this database plus the immutable artifacts directory to off-host storage to preserve the evidence archive.",
    }
    manifest_path = path.with_suffix(".manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    return path


def status(conn: sqlite3.Connection) -> dict[str, Any]:
    report = export_dataset(conn)
    return {
        "schema_version": report["schema_version"], "counts": report["counts"],
        "bodies": [
            {"body_id": body["body_id"], "name": body["body_name"],
             "months_checked": body["months_assessed"], "months_with_meetings": body["months_with_indexed_meeting"],
             "docs_screened": body["documents_screened"], "decisions": body["decisions_published"]}
            for body in report["bodies"]
        ],
    }
