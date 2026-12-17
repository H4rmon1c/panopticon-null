"""Bounded, identity-preserving discovery of official meeting indexes.

Discovery follows only same-site HTTPS links from an inventory-bound official
website, under the same robots/rate/byte policy as collection. A source is
created only when a live official page yields dated meeting documents within the
queue's target window. No source is inferred from a homepage or a single search
result, and failures remain body-level queue attempts.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit

from .adapters import enumerate_html_index, is_document_link, parse_links
from .fetching import Fetcher, PolicyBlocked
from .store import ensure_body, ensure_source, stable_id, utcnow

GENERIC_TOKENS = {
    "town", "city", "county", "school", "district", "board", "commission",
    "authority", "metro", "metropolitan", "the", "of", "and", "for", "public",
    "colorado", "re", "re1j", "r", "countywide",
}
PAGE_WORDS = re.compile(
    r"meeting|agenda|minutes|council|trustee|board|commission|legislat|"
    r"public[\s-]+body|elected|government|governance", re.I)
DOC_EXT = re.compile(r"\.(?:pdf|docx?)(?:$|\?)", re.I)
SKIP = re.compile(r"\b(login|sign in|calendar\?|ical|rss|facebook|twitter|x\.com|youtube|linkedin)\b", re.I)


def _host(value: str) -> str:
    try:
        return (urlsplit(value).hostname or "").lower().removeprefix("www.")
    except ValueError:
        return ""


def _name_tokens(name: str) -> list[str]:
    tokens = [token for token in re.findall(r"[a-z0-9]+", name.lower())
              if len(token) >= 4 and token not in GENERIC_TOKENS]
    return sorted(set(tokens), key=len, reverse=True)[:5]


def _https(url: str) -> str | None:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    if not parsed.hostname or parsed.username or parsed.password or parsed.port not in (None, 80, 443):
        return None
    if parsed.scheme not in ("http", "https"):
        return None
    return urlunsplit(("https", parsed.hostname, parsed.path or "/", parsed.query, ""))


def _candidate_pages(html: bytes, page_url: str, home_host: str, limit: int = 4) -> list[str]:
    scored: list[tuple[int, int, str]] = []
    seen = set()
    for ordinal, link in enumerate(parse_links(html.decode("utf-8", "replace"), page_url)):
        try:
            target = urljoin(page_url, link.url)
            parsed = urlsplit(target)
        except ValueError:
            continue
        if parsed.scheme != "https" or _host(target) != home_host or parsed.username or parsed.password or parsed.query:
            continue
        if is_document_link(target) or SKIP.search(f"{link.label} {parsed.path}"):
            continue
        context = f"{link.label} {parsed.path}"
        if not PAGE_WORDS.search(link.label):
            # Fall back to a strong path clue only when the label does not point
            # at an obviously different kind of page such as contact/staff.
            if not (re.search(r"agenda|minutes|meeting", parsed.path, re.I)
                    and not re.search(r"contact|staff|directory|login", link.label, re.I)):
                continue
        score = 5 if re.search(r"agenda|minutes", context, re.I) else (
            4 if re.search(r"meeting", context, re.I) else (
                3 if re.search(r"council|trustee|board", context, re.I) else 2))
        if target in seen or target.rstrip("/") == page_url.rstrip("/"):
            continue
        seen.add(target)
        scored.append((-score, ordinal, target))
    result: list[str] = []
    for _score, _ordinal, target in sorted(scored):
        if target.rstrip("/") in {item.rstrip("/") for item in result}:
            continue
        result.append(target)
        if len(result) >= limit:
            break
    return result


def _attempt(conn: sqlite3.Connection, body: dict[str, Any], state: str, pages: int = 0,
             docs: int = 0, source_id: str | None = None, detail: str = "") -> None:
    conn.execute(
        """INSERT INTO discovery_attempts(body_id,attempted_at,state,homepage_url,pages_checked,documents_found,source_id,detail)
           VALUES(?,?,?,?,?,?,?,?)
           ON CONFLICT(body_id) DO UPDATE SET attempted_at=excluded.attempted_at,state=excluded.state,
             homepage_url=excluded.homepage_url,pages_checked=excluded.pages_checked,
             documents_found=excluded.documents_found,source_id=excluded.source_id,detail=excluded.detail""",
        (body["id"], utcnow(), state, body.get("website"), pages, docs, source_id, detail[:1000]),
    )


def _eligible(queue_path: Path, conn: sqlite3.Connection, kinds: set[str], cooldown_days: int,
              body_ids: set[str] | None = None) -> list[dict[str, Any]]:
    queue = json.loads(queue_path.read_text(encoding="utf-8"))
    bodies = queue.get("bodies", [])
    if not isinstance(bodies, list):
        raise ValueError("public-body queue has no bodies array")
    # A body with an allowed source is already being collected. A body with
    # only blocked/refused sources can still have an accessible official site,
    # so do not let one vendor-API denial suppress same-site discovery forever.
    known = {row[0] for row in conn.execute(
        """SELECT DISTINCT s.body_id FROM sources s
           WHERE EXISTS (SELECT 1 FROM policy_checks p WHERE p.source_id=s.id AND p.decision='allowed')"""
    )}
    attempts = {row["body_id"]: row["attempted_at"] for row in conn.execute(
        "SELECT body_id,attempted_at FROM discovery_attempts")}
    now = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    cutoff = now - __import__("datetime").timedelta(days=cooldown_days)
    eligible = []
    for body in bodies:
        if body.get("id") in known or body.get("status") != "active" or not body.get("website"):
            continue
        if body.get("kind") not in kinds or body.get("shared_host"):
            continue
        if body_ids is not None and body["id"] not in body_ids:
            continue
        attempted = attempts.get(body["id"])
        if attempted:
            try:
                from datetime import datetime
                if datetime.fromisoformat(attempted.replace("Z", "+00:00")) > cutoff:
                    continue
            except ValueError:
                pass
        eligible.append(body)
    # Rotate never-attempted and stale bodies by last attempt; stable body id
    # within each class so repeated bounded runs do not starve later entries.
    eligible.sort(key=lambda body: (attempts.get(body["id"], ""), body["id"]))
    return eligible


def discover(conn: sqlite3.Connection, root: Path, fetcher: Fetcher, queue_path: Path,
             kinds: set[str], limit: int, cooldown_days: int = 30,
             body_ids: set[str] | None = None) -> dict[str, Any]:
    counts = {"bodies_considered": 0, "sources_created": 0, "no_index": 0, "blocked": 0,
              "failures": 0, "index_pages_checked": 0, "documents_found": 0}
    candidates = _eligible(queue_path, conn, kinds, cooldown_days, body_ids)
    for body in candidates[:limit]:
        counts["bodies_considered"] += 1
        home = _https(body["website"])
        if not home:
            _attempt(conn, body, "blocked", detail="website URL cannot be normalised to HTTPS")
            counts["blocked"] += 1
            continue
        host = _host(home)
        parsed_home = urlsplit(home)
        home = urlunsplit(("https", host, parsed_home.path or "/", parsed_home.query, ""))
        if not host or "." not in host:
            _attempt(conn, body, "blocked", detail="website host is invalid")
            counts["blocked"] += 1
            continue
        site_hosts = {host, "www." + host}
        tokens = _name_tokens(str(body.get("name", "")))
        pages: list[dict[str, Any]] = []
        source_id = stable_id("co-auto", body["id"])
        try:
            robots = fetcher.robots(host)
            if robots.status not in (200, 404):
                raise PolicyBlocked(f"robots.txt returned HTTP {robots.status}")
            home_body, home_receipt = fetcher.probe(home, maximum=2 * 1024 * 1024,
                                                     allowed_hosts=site_hosts)
            status = int(home_receipt.get("status", 0))
            if status in (301, 302, 303, 307, 308):
                target = home_receipt.get("redirect_target") or ""
                target_host = _host(target)
                target_parsed = urlsplit(target)
                public_sector = target_host.endswith((".gov", ".us", ".edu"))
                if (target_parsed.scheme != "https" or not target_host or target_parsed.username
                        or target_parsed.password or target_parsed.port not in (None, 443)
                        or not (target_host == host or public_sector)):
                    raise PolicyBlocked("official website redirect leaves the same-site or public-sector HTTPS scope")
                target_hosts = {target_host, "www." + target_host}
                if not fetcher.allowed(target):
                    raise PolicyBlocked("robots.txt disallows the redirected official website")
                home_body, home_receipt, _ = fetcher.fetch(target, maximum=2 * 1024 * 1024,
                                                           kind="discovery-home",
                                                           allowed_hosts=target_hosts)
                if int(home_receipt.get("status", 0)) != 200 or "html" not in str(home_receipt.get("content_type") or "").lower():
                    raise PolicyBlocked("redirected official website did not return public HTML")
                home = target
                host = target_host
                site_hosts = target_hosts
            elif status != 200 or "html" not in str(home_receipt.get("content_type") or "").lower():
                raise PolicyBlocked("official website did not return public HTML")
            home_text = home_body.decode("utf-8", "replace").lower()
            if tokens and not any(token in home_text for token in tokens):
                _attempt(conn, body, "identity_unconfirmed", pages=1, detail="inventory name tokens were not found on the homepage")
                counts["blocked"] += 1
                continue
            home_page = {"url": home, "body": home_body, "sha256": home_receipt["sha256"]}
            pages.append(home_page)
            counts["index_pages_checked"] += 1
            targets = _candidate_pages(home_body, home, host)
            for target in targets:
                try:
                    page_body, receipt, _ = fetcher.fetch(target, maximum=2 * 1024 * 1024,
                                                          kind="discovery-page", allowed_hosts=site_hosts)
                except (PolicyBlocked, OSError, RuntimeError, ValueError):
                    continue
                if receipt.get("status") != 200 or "html" not in str(receipt.get("content_type") or "").lower():
                    continue
                pages.append({"url": target, "body": page_body, "sha256": receipt["sha256"]})
                counts["index_pages_checked"] += 1
            # Build one candidate source, then keep only pages with meeting docs.
            source = {
                "source_id": source_id, "body_id": body["id"], "name": body["name"],
                "kind": body.get("kind"), "adapter": "html_index",
                "pages": [page["url"] for page in pages], "doc_prefixes": [f"https://{host}/"],
                "target_start": "2024-12-01", "target_end": "2026-12-01",
                "maximum_bytes": 20 * 1024 * 1024, "discovered": True,
                "basis": "bounded same-site discovery from the inventory-bound official website; source policy is checked fresh before retrieval",
            }
            useful = []
            total_docs = 0
            for page in pages:
                one = dict(source, pages=[page["url"]])
                result = enumerate_html_index(one, [page])
                if result.documents:
                    useful.append(page)
                    total_docs += len(result.documents)
            if not useful or not total_docs:
                _attempt(conn, body, "no_meeting_index", pages=len(pages),
                         detail="no official page yielded dated meeting documents in the target window")
                counts["no_index"] += 1
                continue
            source["pages"] = [page["url"] for page in useful]
            ensure_body(conn, {"body_id": body["id"], "name": body["name"], "kind": body.get("kind"),
                               "website": home, "provenance": {"coverage_source": source_id,
                                                                "basis": "inventory website lead; bounded same-site discovery"}})
            ensure_source(conn, source)
            # Enumerate and record the automated policy check in one place.
            from .commands import _record_source_index
            _record_source_index(conn, source, fetcher, {"sources": [source]}, 4)
            _attempt(conn, body, "source_created", pages=len(useful), docs=total_docs, source_id=source_id,
                     detail=f"created source with {len(useful)} official meeting pages")
            counts["sources_created"] += 1
            counts["documents_found"] += total_docs
            print(f"discovered {body['id']} -> {source_id}: {len(useful)} pages, {total_docs} documents", flush=True)
        except (PolicyBlocked, OSError, RuntimeError, ValueError) as error:
            counts["blocked"] += 1 if isinstance(error, PolicyBlocked) else 0
            counts["failures"] += 0 if isinstance(error, PolicyBlocked) else 1
            _attempt(conn, body, "blocked" if isinstance(error, PolicyBlocked) else "failed",
                     pages=len(pages), detail=str(error)[:500])
            print(f"discovery {body['id']}: {type(error).__name__}: {str(error)[:140]}", flush=True)
    return counts
