"""Private, resumable SQLite store and content-addressed source archive."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def digest(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def stable_id(prefix: str, *parts: str) -> str:
    return f"{prefix}-{digest(chr(0).join(parts))[:24]}"


def json_dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def open_store(data_dir: Path | str) -> tuple[sqlite3.Connection, Path]:
    """Open a private SQLite store outside the public web root.

    The caller supplies an absolute directory. Existing files are never
    replaced. Schema creation is additive; all captures and extractions remain
    in this private directory.
    """
    root = Path(data_dir).expanduser().resolve()
    public = Path(__file__).resolve().parents[2] / "web" / "panopticon-terminal"
    if root == public or public in root.parents:
        raise ValueError("private coverage store cannot be inside the public web root")
    if root.exists() and (root.is_symlink() or not root.is_dir()):
        raise ValueError("private coverage store must be a real directory")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    for child in ("artifacts", "receipts", "texts"):
        p = root / child
        if p.exists() and (p.is_symlink() or not p.is_dir()):
            raise ValueError(f"private coverage {child} path is unsafe")
        p.mkdir(mode=0o700, exist_ok=True)
        os.chmod(p, 0o700)
    db = root / "coverage.sqlite3"
    if db.is_symlink():
        raise ValueError("coverage database cannot be a symlink")
    conn = sqlite3.connect(db, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    os.chmod(db, 0o600)
    conn.executescript(
        """
        PRAGMA journal_mode=WAL;
        PRAGMA synchronous=FULL;
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS bodies (
          id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT, parent_id TEXT,
          website TEXT, status TEXT, source_json TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sources (
          id TEXT PRIMARY KEY, body_id TEXT NOT NULL, name TEXT NOT NULL,
          adapter TEXT NOT NULL, page_urls_json TEXT NOT NULL,
          doc_prefixes_json TEXT NOT NULL, config_json TEXT NOT NULL,
          active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS policy_checks (
          id TEXT PRIMARY KEY, source_id TEXT NOT NULL, checked_at TEXT NOT NULL,
          actor TEXT NOT NULL, policy_version TEXT NOT NULL, decision TEXT NOT NULL,
          reasons_json TEXT NOT NULL, limitations_json TEXT NOT NULL,
          checks_json TEXT NOT NULL, config_digest TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_policy_source ON policy_checks(source_id, checked_at);
        CREATE TABLE IF NOT EXISTS runs (
          id TEXT PRIMARY KEY, started_at TEXT NOT NULL, finished_at TEXT,
          command TEXT NOT NULL, args_json TEXT NOT NULL, state TEXT NOT NULL,
          counts_json TEXT NOT NULL DEFAULT '{}'
        );
        CREATE TABLE IF NOT EXISTS meetings (
          id TEXT PRIMARY KEY, body_id TEXT NOT NULL, source_id TEXT NOT NULL,
          date TEXT NOT NULL, meeting_type TEXT NOT NULL DEFAULT 'Meeting',
          title TEXT, cancelled INTEGER NOT NULL DEFAULT 0, basis TEXT,
          agenda_url TEXT, minutes_url TEXT, packet_url TEXT,
          other_urls_json TEXT NOT NULL DEFAULT '[]', index_urls_json TEXT NOT NULL,
          enumeration_version TEXT NOT NULL, first_seen_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          UNIQUE(body_id, source_id, date, meeting_type)
        );
        CREATE INDEX IF NOT EXISTS idx_meetings_body ON meetings(body_id, date);
        CREATE TABLE IF NOT EXISTS documents (
          body_id TEXT NOT NULL, url TEXT NOT NULL, meeting_id TEXT, kind TEXT NOT NULL,
          source_id TEXT NOT NULL, index_url TEXT, index_sha256 TEXT, anchor_index INTEGER,
          first_seen_at TEXT NOT NULL, last_attempt_at TEXT, last_fetched_at TEXT,
          http_status INTEGER, content_type TEXT, content_length INTEGER, sha256 TEXT,
          current_capture_at TEXT, extract_version TEXT, extract_status TEXT,
          extract_error TEXT, text_sha256 TEXT, attempts INTEGER NOT NULL DEFAULT 0,
          next_retry_at TEXT, failure_reason TEXT, PRIMARY KEY(body_id,url)
        );
        CREATE INDEX IF NOT EXISTS idx_documents_state ON documents(extract_status, next_retry_at);
        CREATE TABLE IF NOT EXISTS captures (
          body_id TEXT NOT NULL, url TEXT NOT NULL, sha256 TEXT NOT NULL,
          captured_at TEXT NOT NULL, content_type TEXT, content_length INTEGER,
          receipt_json TEXT NOT NULL, first_seen_at TEXT NOT NULL,
          PRIMARY KEY(body_id,url,sha256)
        );
        CREATE TABLE IF NOT EXISTS texts (
          body_id TEXT NOT NULL, url TEXT NOT NULL, sha256 TEXT NOT NULL,
          extract_version TEXT NOT NULL, extracted_at TEXT NOT NULL,
          status TEXT NOT NULL, text_sha256 TEXT, error TEXT, page_count INTEGER,
          locators_json TEXT NOT NULL, PRIMARY KEY(body_id,url,sha256,extract_version)
        );
        CREATE TABLE IF NOT EXISTS decisions (
          id TEXT PRIMARY KEY, body_id TEXT NOT NULL, source_id TEXT, meeting_id TEXT,
          document_url TEXT NOT NULL, document_sha256 TEXT NOT NULL,
          decision_date TEXT, title TEXT, technology_json TEXT,
          action TEXT, outcome TEXT, vote_scope TEXT, aggregate_outcome TEXT,
          contract_link TEXT, matter_id TEXT, evidence_quote TEXT,
          evidence_page INTEGER, evidence_block INTEGER, evidence_locator TEXT,
          extraction_version TEXT, extraction_json TEXT, first_seen_at TEXT,
          updated_at TEXT, current INTEGER NOT NULL DEFAULT 1,
          published INTEGER NOT NULL DEFAULT 1, privacy_state TEXT,
          gaps_json TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_decisions_body_date ON decisions(body_id, decision_date);
        CREATE TABLE IF NOT EXISTS mentions (
          id TEXT PRIMARY KEY, body_id TEXT NOT NULL, meeting_id TEXT,
          document_url TEXT NOT NULL, document_sha256 TEXT NOT NULL,
          quote TEXT, signals_json TEXT NOT NULL, locator TEXT,
          page INTEGER, block INTEGER, extraction_version TEXT,
          extraction_json TEXT, first_seen_at TEXT, updated_at TEXT,
          current INTEGER NOT NULL DEFAULT 1, privacy_state TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_mentions_body ON mentions(body_id, document_sha256);
        CREATE TABLE IF NOT EXISTS votes (
          id TEXT PRIMARY KEY, decision_id TEXT NOT NULL, body_id TEXT NOT NULL,
          name TEXT, normalized_name TEXT, role TEXT, value TEXT, scope TEXT,
          evidence_locator TEXT, evidence_quote TEXT, document_sha256 TEXT,
          official_id TEXT, first_seen_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS officials (
          id TEXT PRIMARY KEY, body_id TEXT NOT NULL, name TEXT NOT NULL,
          normalized_name TEXT NOT NULL, role TEXT, role_basis TEXT,
          source_url TEXT, source_sha256 TEXT, evidence_locator TEXT,
          first_seen_at TEXT NOT NULL, updated_at TEXT NOT NULL,
          UNIQUE(body_id, normalized_name)
        );
        CREATE TABLE IF NOT EXISTS portraits (
          id TEXT PRIMARY KEY, official_id TEXT NOT NULL, body_id TEXT NOT NULL,
          name TEXT, image_url TEXT, image_sha256 TEXT, source_url TEXT,
          source_sha256 TEXT, attribution TEXT, identity_basis TEXT,
          fetched_at TEXT, content_type TEXT, status TEXT, gap TEXT,
          UNIQUE(official_id, image_sha256)
        );
        CREATE TABLE IF NOT EXISTS coverage_months (
          body_id TEXT NOT NULL, source_id TEXT NOT NULL, month TEXT NOT NULL,
          indexed_meetings INTEGER NOT NULL DEFAULT 0, agendas INTEGER NOT NULL DEFAULT 0,
          minutes INTEGER NOT NULL DEFAULT 0, packets INTEGER NOT NULL DEFAULT 0,
          documents_captured INTEGER NOT NULL DEFAULT 0, documents_screened INTEGER NOT NULL DEFAULT 0,
          documents_failed INTEGER NOT NULL DEFAULT 0, complete INTEGER NOT NULL DEFAULT 0,
          gaps_json TEXT NOT NULL DEFAULT '[]', checked_at TEXT NOT NULL,
          PRIMARY KEY(body_id, source_id, month)
        );
        CREATE TABLE IF NOT EXISTS failures (
          id TEXT PRIMARY KEY, occurred_at TEXT NOT NULL, body_id TEXT,
          source_id TEXT, stage TEXT NOT NULL, target TEXT NOT NULL,
          error TEXT NOT NULL, retryable INTEGER NOT NULL, attempts INTEGER NOT NULL,
          next_retry_at TEXT
        );
        CREATE TABLE IF NOT EXISTS discovery_attempts (
          body_id TEXT PRIMARY KEY, attempted_at TEXT NOT NULL, state TEXT NOT NULL,
          homepage_url TEXT, pages_checked INTEGER NOT NULL DEFAULT 0,
          documents_found INTEGER NOT NULL DEFAULT 0, source_id TEXT, detail TEXT
        );
        CREATE TABLE IF NOT EXISTS index_checks (
          source_id TEXT NOT NULL, page_url TEXT NOT NULL, checked_at TEXT NOT NULL,
          http_status INTEGER, sha256 TEXT, outcome TEXT NOT NULL, detail TEXT,
          PRIMARY KEY(source_id, page_url, checked_at)
        );
        """
    )
    decision_columns = {row[1] for row in conn.execute("PRAGMA table_info(decisions)")}
    if "source_id" not in decision_columns:
        conn.execute("ALTER TABLE decisions ADD COLUMN source_id TEXT")
    return conn, root


def put_artifact(conn: sqlite3.Connection, root: Path, body: bytes, receipt: dict[str, Any]) -> str:
    """Store bytes immutably and write the fetch receipt next to them."""
    sha = digest(body)
    target = root / "artifacts" / sha
    if target.exists():
        if target.is_symlink() or not target.is_file():
            raise ValueError("artifact path is unsafe")
        if target.read_bytes() != body:
            raise ValueError("content-addressed artifact digest mismatch")
    else:
        tmp = root / "artifacts" / f".{sha}.{os.getpid()}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(body)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, target)
        os.chmod(target, 0o600)
    receipt_digest = digest(json_dump(receipt))
    receipt_path = root / "receipts" / f"{sha}.json"
    if not receipt_path.exists():
        tmp = root / "receipts" / f".{sha}.{os.getpid()}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(receipt, handle, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, receipt_path)
    return sha


def ensure_body(conn: sqlite3.Connection, body: dict[str, Any]) -> None:
    now = utcnow()
    conn.execute(
        """INSERT INTO bodies(id,name,kind,parent_id,website,status,source_json,updated_at)
           VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
             name=excluded.name, kind=COALESCE(excluded.kind,bodies.kind),
             parent_id=COALESCE(excluded.parent_id,bodies.parent_id),
             website=COALESCE(excluded.website,bodies.website),
             status=COALESCE(excluded.status,bodies.status),
             source_json=excluded.source_json, updated_at=excluded.updated_at""",
        (
            body["body_id"], body["name"], body.get("kind"), body.get("parent_id"),
            body.get("website"), body.get("status", "active"), json_dump(body.get("provenance", {})), now,
        ),
    )


def ensure_source(conn: sqlite3.Connection, source: dict[str, Any]) -> None:
    now = utcnow()
    conn.execute(
        """INSERT INTO sources(id,body_id,name,adapter,page_urls_json,doc_prefixes_json,config_json,active,created_at,updated_at)
           VALUES(?,?,?,?,?,?,?,1,?,?) ON CONFLICT(id) DO UPDATE SET
             body_id=excluded.body_id, name=excluded.name, adapter=excluded.adapter,
             page_urls_json=excluded.page_urls_json, doc_prefixes_json=excluded.doc_prefixes_json,
             config_json=excluded.config_json, active=1, updated_at=excluded.updated_at""",
        (
            source["source_id"], source["body_id"], source.get("name", source["source_id"]),
            source["adapter"], json_dump(source.get("pages", [])), json_dump(source.get("doc_prefixes", [])),
            json_dump(source), now, now,
        ),
    )


def upsert_meeting(conn: sqlite3.Connection, meeting: dict[str, Any]) -> None:
    now = utcnow()
    conn.execute(
        """INSERT INTO meetings(id,body_id,source_id,date,meeting_type,title,cancelled,basis,agenda_url,minutes_url,packet_url,other_urls_json,index_urls_json,enumeration_version,first_seen_at,updated_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(body_id,source_id,date,meeting_type) DO UPDATE SET
             title=excluded.title, cancelled=excluded.cancelled, basis=excluded.basis,
             agenda_url=COALESCE(excluded.agenda_url,meetings.agenda_url),
             minutes_url=COALESCE(excluded.minutes_url,meetings.minutes_url),
             packet_url=COALESCE(excluded.packet_url,meetings.packet_url),
             other_urls_json=excluded.other_urls_json, index_urls_json=excluded.index_urls_json,
             enumeration_version=excluded.enumeration_version, updated_at=excluded.updated_at""",
        (
            meeting["id"], meeting["body_id"], meeting["source_id"], meeting["date"],
            meeting.get("meeting_type", "Meeting"), meeting.get("title"),
            int(bool(meeting.get("cancelled", False))), meeting.get("basis"),
            meeting.get("agenda_url"), meeting.get("minutes_url"), meeting.get("packet_url"),
            json_dump(meeting.get("other_urls", [])), json_dump(meeting.get("index_urls", [])),
            meeting.get("enumeration_version", ""), now, now,
        ),
    )


def upsert_document(conn: sqlite3.Connection, doc: dict[str, Any]) -> None:
    now = utcnow()
    conn.execute(
        """INSERT INTO documents(body_id,url,meeting_id,kind,source_id,index_url,index_sha256,anchor_index,first_seen_at)
           VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(body_id,url) DO UPDATE SET
             meeting_id=COALESCE(excluded.meeting_id,documents.meeting_id),
             kind=excluded.kind, source_id=excluded.source_id,
             index_url=COALESCE(excluded.index_url,documents.index_url),
             index_sha256=COALESCE(excluded.index_sha256,documents.index_sha256),
             anchor_index=COALESCE(excluded.anchor_index,documents.anchor_index)""",
        (
            doc["body_id"], doc["url"], doc.get("meeting_id"), doc.get("kind", "document"),
            doc["source_id"], doc.get("index_url"), doc.get("index_sha256"),
            doc.get("anchor_index"), now,
        ),
    )


def write_text(conn: sqlite3.Connection, root: Path, body_id: str, url: str, sha: str,
               version: str, extracted: dict[str, Any]) -> None:
    now = utcnow()
    text = extracted.get("text", "")
    text_sha = digest(text) if text else None
    text_path = root / "texts" / f"{sha}.{version}.txt"
    if extracted.get("status") == "text_extracted":
        if text_path.exists():
            if digest(text_path.read_text(encoding="utf-8", errors="replace")) != text_sha:
                raise ValueError("extracted text path does not match its digest")
        else:
            tmp = root / "texts" / f".{sha}.{version}.{os.getpid()}.tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, text_path)
            os.chmod(text_path, 0o600)
    conn.execute(
        """INSERT INTO texts(body_id,url,sha256,extract_version,extracted_at,status,text_sha256,error,page_count,locators_json)
           VALUES(?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(body_id,url,sha256,extract_version) DO UPDATE SET
             extracted_at=excluded.extracted_at, status=excluded.status,
             text_sha256=excluded.text_sha256, error=excluded.error,
             page_count=excluded.page_count, locators_json=excluded.locators_json""",
        (
            body_id, url, sha, version, now, extracted.get("status", "error"), text_sha,
            extracted.get("error"), extracted.get("page_count"), json_dump(extracted.get("blocks", [])),
        ),
    )


def record_capture(conn: sqlite3.Connection, root: Path, doc: dict[str, Any], body: bytes,
                   receipt: dict[str, Any]) -> str:
    now = utcnow()
    sha = put_artifact(conn, root, body, receipt)
    conn.execute(
        """INSERT OR IGNORE INTO captures(body_id,url,sha256,captured_at,content_type,content_length,receipt_json,first_seen_at)
           VALUES(?,?,?,?,?,?,?,?)""",
        (
            doc["body_id"], doc["url"], sha, receipt.get("retrieved_at", now),
            receipt.get("content_type"), receipt.get("bytes"), json_dump(receipt), now,
        ),
    )
    return sha


def add_failure(conn: sqlite3.Connection, *, source_id: str | None, body_id: str | None,
                stage: str, target: str, error: str, retryable: bool,
                attempts: int = 1, next_retry_at: str | None = None) -> None:
    ident = stable_id("failure", source_id or "", body_id or "", stage, target, utcnow())
    conn.execute(
        """INSERT INTO failures(id,occurred_at,body_id,source_id,stage,target,error,retryable,attempts,next_retry_at)
           VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (ident, utcnow(), body_id, source_id, stage, target, error[:1000], int(retryable), attempts, next_retry_at),
    )


def begin_run(conn: sqlite3.Connection, command: str, args: dict[str, Any]) -> str:
    run_id = stable_id("run", command, utcnow(), os.urandom(8).hex())
    conn.execute(
        "INSERT INTO runs(id,started_at,command,args_json,state,counts_json) VALUES(?,?,?,?,?,?)",
        (run_id, utcnow(), command, json_dump(args), "running", "{}"),
    )
    return run_id


def finish_run(conn: sqlite3.Connection, run_id: str, state: str, counts: dict[str, Any]) -> None:
    conn.execute(
        "UPDATE runs SET finished_at=?, state=?, counts_json=? WHERE id=?",
        (utcnow(), state, json_dump(counts), run_id),
    )


def sqlite_backup(conn: sqlite3.Connection, target: Path) -> Path:
    """Write a coherent copy without replacing an existing backup."""
    target = target.expanduser().resolve()
    if target.exists():
        raise ValueError("backup target already exists")
    if target.is_symlink():
        raise ValueError("backup target is a symlink")
    target.parent.mkdir(parents=True, exist_ok=True)
    dest = sqlite3.connect(target)
    try:
        conn.backup(dest)
    finally:
        dest.close()
    os.chmod(target, 0o600)
    return target
