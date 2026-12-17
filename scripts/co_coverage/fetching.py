"""Bounded public HTTPS fetching and automated source-policy decisions.

The low-level client is the repository's existing DNS-pinned HTTPS reader. This
module adds robots policy reuse, a per-run byte budget, immutable receipts, and
source-level automated policy records. It never authenticates, sends credentials,
or follows a redirect to a host outside the explicitly scoped source hosts.
"""
from __future__ import annotations

import re
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit

from public_http import USER_AGENT, BudgetExhausted, get
from vendor.protego import Protego

from . import AUTOMATION_ACTOR, POLICY_VERSION
from .store import digest, json_dump, put_artifact, stable_id, utcnow


class PolicyBlocked(ValueError):
    """A source is not eligible for automatic retrieval."""


class DownloadBudget:
    def __init__(self, maximum: int):
        self.remaining = maximum
        self.lock = threading.Lock()

    def reserve(self, maximum: int = 20 * 1024 * 1024) -> int:
        with self.lock:
            if self.remaining < 1_048_576:
                return 0
            amount = min(self.remaining, maximum)
            self.remaining -= amount
            return amount

    def release_unused(self, amount: int) -> None:
        with self.lock:
            self.remaining += amount


@dataclass
class RobotsResult:
    host: str
    url: str
    status: int
    body: bytes
    policy: Any | None
    receipts: list[dict[str, Any]]
    final_url: str


def _checked_https(url: str) -> str:
    value = urlsplit(url)
    if (value.scheme != "https" or not value.hostname or value.username or value.password
            or value.port not in (None, 443) or value.fragment or value.query
            and any(key.lower() in {"token", "key", "auth", "password", "session"} for key in
                    (part.split("=", 1)[0] for part in value.query.split("&")))):
        raise PolicyBlocked("source URL must be an uncredentialed HTTPS URL")
    if len(url) > 4000 or any(ord(c) < 32 or ord(c) == 127 for c in url):
        raise PolicyBlocked("source URL is not bounded printable text")
    return value.hostname.lower()


class Fetcher:
    """Fetch only scoped HTTPS hosts, preserving every response body and receipt."""

    def __init__(self, conn: sqlite3.Connection, root: Path, *, interval: float = 1.5,
                 budget_bytes: int = 200 * 1024 * 1024):
        self.conn = conn
        self.root = root
        self.interval = interval
        self.budget = DownloadBudget(budget_bytes)
        self._robots: dict[str, RobotsResult] = {}
        self.stats = {"requests": 0, "bytes": 0, "robots_requests": 0, "artifacts": 0}

    def _record_artifact(self, body: bytes, receipt: dict[str, Any]) -> str:
        sha = put_artifact(self.conn, self.root, body, receipt)
        self.stats["artifacts"] += 1
        return sha

    def robots(self, host: str) -> RobotsResult:
        host = host.lower()
        if host in self._robots:
            return self._robots[host]
        robots_url = f"https://{host}/robots.txt"
        if not host or any(c.isspace() or c in "/\\" for c in host):
            raise PolicyBlocked("robots host is invalid")
        current = robots_url
        current_host = host
        receipts: list[dict[str, Any]] = []
        meta: dict[str, Any] | None = None
        body = b""
        status = 0
        for _hop in range(3):
            rows = get(current, {current_host}, maximum=1_048_576, redirects=0,
                       interval=self.interval, stop_at_redirect=True, budget=self.budget)
            self.stats["robots_requests"] += len(rows)
            meta, body = rows[-1]
            receipts.extend(row[0] for row in rows)
            status = int(meta["status"])
            if status not in (301, 302, 303, 307, 308):
                break
            target = urljoin(current, meta.get("redirect_target") or "")
            try:
                parsed = urlsplit(target)
                target_host = parsed.hostname.lower() if parsed.hostname else ""
            except (ValueError, AttributeError):
                raise PolicyBlocked(f"robots.txt on {host} redirected to an invalid URL") from None
            same_site = host.removeprefix("www.") == target_host.removeprefix("www.")
            if (parsed.scheme != "https" or not same_site or parsed.port not in (None, 443)
                    or parsed.username or parsed.password or parsed.query or parsed.fragment
                    or not parsed.path.lower().endswith("/robots.txt")):
                raise PolicyBlocked(
                    f"robots.txt on {host} redirected outside its same-site HTTPS robots path"
                )
            current, current_host = target, target_host
        else:
            raise PolicyBlocked(f"robots.txt on {host} exceeded the redirect limit")
        assert meta is not None
        self._record_artifact(body, dict(meta))
        if status == 404:
            result = RobotsResult(host, current, status, body, None, receipts, meta["url"])
        elif status == 200:
            content_type = (meta.get("content_type") or "").lower()
            if "html" in content_type or re.match(rb"\s*<(?:!doctype\s+html|html)\b", body, re.I):
                raise PolicyBlocked(f"robots.txt on {host} returned HTML")
            try:
                rules = Protego.parse(body.decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as error:
                raise PolicyBlocked(f"robots.txt on {host} could not be parsed") from error
            result = RobotsResult(host, current, status, body, rules, receipts, meta["url"])
        elif status in (401, 403):
            raise PolicyBlocked(f"robots.txt on {host} refused access (HTTP {status})")
        else:
            raise PolicyBlocked(f"robots.txt on {host} is unavailable (HTTP {status})")
        self._robots[host] = result
        return result

    def allowed(self, url: str) -> bool:
        host = _checked_https(url)
        result = self.robots(host)
        return result.policy is None or result.policy.can_fetch(USER_AGENT, url)

    def probe(self, url: str, *, maximum: int, allowed_hosts: set[str] | None = None
              ) -> tuple[bytes, dict[str, Any]]:
        """Fetch one bounded response without following a redirect.

        Discovery uses this to inspect and validate a canonical official
        redirect before admitting the destination host.
        """
        host = _checked_https(url)
        scope = {h.lower() for h in (allowed_hosts or {host})}
        if host not in scope:
            raise PolicyBlocked("URL host is outside the source scope")
        if not self.allowed(url):
            raise PolicyBlocked("robots.txt disallows this path")
        rows = get(url, scope, maximum=maximum, interval=self.interval, redirects=0,
                   stop_at_redirect=True, budget=self.budget)
        self.stats["requests"] += len(rows)
        if not rows:
            raise RuntimeError("HTTPS probe returned no receipt")
        meta, body = rows[-1]
        receipt = dict(meta)
        receipt["chain"] = [dict(row[0]) for row in rows]
        self._record_artifact(body, receipt)
        self.stats["bytes"] += len(body)
        return body, receipt

    def fetch(self, url: str, *, maximum: int, kind: str = "document",
              allowed_hosts: set[str] | None = None) -> tuple[bytes, dict[str, Any], list[dict[str, Any]]]:
        """Fetch one public resource after rechecking robots and host scope."""
        host = _checked_https(url)
        scope = {h.lower() for h in (allowed_hosts or {host})}
        if host not in scope:
            raise PolicyBlocked("URL host is outside the source scope")
        if not self.allowed(url):
            raise PolicyBlocked("robots.txt disallows this path")
        rows = get(url, scope, maximum=maximum, interval=self.interval,
                   redirects=2, budget=self.budget,
                   redirect_guard=lambda target: self.allowed(target))
        self.stats["requests"] += len(rows)
        if not rows:
            raise RuntimeError("HTTPS fetch returned no receipt")
        meta, body = rows[-1]
        self.stats["bytes"] += len(body)
        # Preserve intermediate redirect evidence when present. Their bodies are
        # empty here; the final response is the source bytes used for extraction.
        for receipt in [row[0] for row in rows[:-1]]:
            self._record_artifact(b"", receipt)
        receipt = dict(meta)
        receipt["chain"] = [dict(row[0]) for row in rows]
        receipt["kind"] = kind
        receipt["scope_hosts"] = sorted(scope)
        sha = self._record_artifact(body, receipt)
        if sha != receipt["sha256"]:
            raise ValueError("fetched body digest does not match receipt")
        return body, receipt, [row[0] for row in rows]


def robots_policy_summary(result: RobotsResult) -> dict[str, Any]:
    return {
        "host": result.host,
        "url": result.url,
        "status": result.status,
        "sha256": digest(result.body),
        "final_url": result.final_url,
        "receipts": result.receipts,
    }


def _source_endpoint_paths(source: dict[str, Any], extra_urls: list[str] | None = None) -> list[str]:
    paths: list[str] = []
    for url in source.get("pages", []) + [source.get("url", "")] + list(extra_urls or []):
        if not url:
            continue
        value = urlsplit(url)
        if value.scheme != "https":
            raise PolicyBlocked("only HTTPS source endpoints can be checked automatically")
        paths.append(value.path or "/")
    for prefix in source.get("doc_prefixes", []):
        value = urlsplit(prefix)
        if value.scheme != "https":
            raise PolicyBlocked("only HTTPS document prefixes can be checked automatically")
        paths.append(value.path or "/")
    return sorted(set(paths))


def automated_policy_check(conn: sqlite3.Connection, root: Path, fetcher: Fetcher,
                           source: dict[str, Any], extra_urls: list[str] | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Record a dated automated source-policy decision; never invent a reviewer.

    Checks are limited to technical eligibility: configured HTTPS endpoint scope,
    preserved robots.txt behaviour, successful public HTML access, and absence of
    authentication challenges. Terms of use are not impersonated as a human
    reading; the limitation is recorded explicitly in the output.
    """
    checks: dict[str, Any] = {"pages": [], "robots": [], "doc_prefixes": []}
    fetched_pages: list[dict[str, Any]] = []
    reasons: list[str] = []
    limitations: list[str] = []
    pages = list(source.get("pages") or [])
    if source.get("url") and source["url"] not in pages:
        pages.append(source["url"])
    if not pages:
        raise PolicyBlocked("source has no official page")
    hosts = set()
    for url in pages:
        hosts.add(_checked_https(url))
    for prefix in source.get("doc_prefixes", []):
        hosts.add(_checked_https(prefix))
    for url in extra_urls or []:
        hosts.add(_checked_https(url))
    for host in sorted(hosts):
        result = fetcher.robots(host)
        checks["robots"].append(robots_policy_summary(result))
        if result.status == 404:
            limitations.append(f"{host} has no robots.txt (HTTP 404); no robots restriction could be applied")
        elif result.status == 200 and result.body.strip() == b"":
            limitations.append(f"{host} publishes an empty robots.txt")
    for prefix in source.get("doc_prefixes", []):
        checks["doc_prefixes"].append({
            "url": prefix,
            "allowed": fetcher.allowed(prefix),
        })
    for url in pages:
        if not fetcher.allowed(url):
            reasons.append(f"robots disallows {url}")
            continue
        try:
            body, receipt, _ = fetcher.fetch(
                url, maximum=min(int(source.get("maximum_bytes", 2 * 1024 * 1024)), 2 * 1024 * 1024),
                kind="index", allowed_hosts={urlsplit(url).hostname},
            )
        except (PolicyBlocked, ValueError, RuntimeError, OSError) as error:
            reasons.append(f"{url}: {error}")
            checks["pages"].append({"url": url, "error": str(error)[:300]})
            continue
        checks["pages"].append({
            "url": url, "final_url": receipt.get("url"), "http": receipt.get("status"),
            "content_type": receipt.get("content_type"), "sha256": digest(body),
            "bytes": len(body), "receipt": receipt,
        })
        fetched_pages.append({"url": url, "body": body, "sha256": digest(body),
                              "receipt": receipt})
        if receipt.get("status") != 200:
            reasons.append(f"{url} returned HTTP {receipt.get('status')}")
        elif "html" not in str(receipt.get("content_type") or "").lower():
            reasons.append(f"{url} did not return HTML")
    decision = "allowed" if not reasons else "blocked"
    if not reasons:
        reasons.append("official HTTPS page and robots checks passed")
        limitations.append("automated technical check; terms of use were not attested by a human reviewer")
    check = {
        "source_id": source["source_id"],
        "checked_at": utcnow(),
        "actor": AUTOMATION_ACTOR,
        "policy_version": POLICY_VERSION,
        "decision": decision,
        "reasons": reasons,
        "limitations": limitations,
        "checks": checks,
        "config_digest": digest(json_dump(source)),
    }
    ident = stable_id("policy", source["source_id"], check["checked_at"], decision)
    conn.execute(
        """INSERT INTO policy_checks(id,source_id,checked_at,actor,policy_version,decision,reasons_json,limitations_json,checks_json,config_digest)
           VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (ident, source["source_id"], check["checked_at"], AUTOMATION_ACTOR, POLICY_VERSION,
         decision, json_dump(reasons), json_dump(limitations), json_dump(checks), check["config_digest"]),
    )
    check["id"] = ident
    return check, fetched_pages


def record_blocked_policy_check(conn: sqlite3.Connection, source: dict[str, Any],
                                reason: str) -> None:
    """Preserve a blocked automated policy outcome when a robots/page fetch refuses."""
    ident = stable_id("policy", source["source_id"], utcnow(), "blocked")
    conn.execute(
        """INSERT INTO policy_checks(id,source_id,checked_at,actor,policy_version,decision,reasons_json,
               limitations_json,checks_json,config_digest) VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (ident, source["source_id"], utcnow(), AUTOMATION_ACTOR, POLICY_VERSION, "blocked",
         json_dump([reason[:1000]]),
         json_dump(["the source refused access or could not be fetched under the recorded automated check"]),
         json_dump({"source_pages": source.get("pages", [])}), digest(json_dump(source))),
    )


def parse_iso(value: str) -> float:
    return __import__("datetime").datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def retry_after(attempts: int) -> str:
    from datetime import datetime, timedelta, timezone
    delay = min(24 * 60 * 60, 300 * (2 ** max(0, min(attempts, 6))))
    return (datetime.now(timezone.utc) + timedelta(seconds=delay)).isoformat().replace("+00:00", "Z")
