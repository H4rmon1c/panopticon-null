#!/usr/bin/env python3
"""Bounded HTTPS fetcher for authority candidate verification (batch 2).

Fetches robots.txt and candidate identity/records pages for the 20 unresolved
authority candidates, records HTTP status, final URL, content type, title,
SHA-256 of the exact body bytes, and name-token matches. Writes raw evidence
to fixtures/co-inventory/statewide/authority-verify-b2-raw.json.

Conventions mirror scripts/public_http.py: explicit User-Agent, HTTPS,
bounded redirects (same host), identity encoding, connection close.
"""
from __future__ import annotations
import hashlib
import html
import json
import re
import ssl
import socket
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit, urljoin

USER_AGENT = "PanopticonNull/0.0.4 (+https://github.com/H4rmon1c/panopticon-null)"
MAX_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 4
HOST_INTERVAL = 3.0

_last: dict[str, float] = {}


def wait_host(host: str) -> None:
    now = time.monotonic()
    gap = now - _last.get(host, 0.0)
    if gap < HOST_INTERVAL:
        time.sleep(HOST_INTERVAL - gap)
    _last[host] = time.monotonic()


def fetch(url: str) -> dict:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    port = parts.port or 443
    path = parts.path or "/"
    if parts.query:
        path = f"{path}?{parts.query}"
    wait_host(host)
    ctx = ssl.create_default_context()
    result = {"requested_url": url, "final_url": url, "redirects": []}
    for _ in range(MAX_REDIRECTS + 1):
        body = b""
        headers: dict[str, str] = {}
        status = 0
        try:
            with socket.create_connection((host, port), timeout=20) as sock:
                with ctx.wrap_socket(sock, server_hostname=host) as tls:
                    req = (f"GET {path} HTTP/1.1\r\nHost: {host}\r\n"
                           f"User-Agent: {USER_AGENT}\r\n"
                           "Accept: text/html,application/xhtml+xml,application/pdf,*/*;q=0.8\r\n"
                           "Accept-Encoding: identity\r\nConnection: close\r\n\r\n")
                    tls.sendall(req.encode("ascii"))
                    buf = b""
                    while True:
                        chunk = tls.recv(65536)
                        if not chunk:
                            break
                        buf += chunk
            head, _, body = buf.partition(b"\r\n\r\n")
            for line in head.decode("latin-1", "replace").splitlines():
                if ":" in line:
                    k, _, v = line.partition(":")
                    headers[k.strip().lower()] = v.strip()
            status = int(head.split(b"\r\n", 1)[0].split()[1])
        except (socket.timeout, ssl.SSLError, ConnectionError, OSError) as exc:
            result.update({"error": str(exc), "http": None})
            return result
        if status in (301, 302, 307, 308):
            loc = headers.get("location", "")
            nxt = urljoin(url, loc)
            np_ = urlsplit(nxt)
            if np_.scheme != "https" or (np_.hostname or "").lower() != host:
                result.update({"error": f"redirect left host: {loc}", "http": status})
                return result
            result["redirects"].append({"status": status, "to": nxt})
            url, parts = nxt, urlsplit(nxt)
            path = parts.path or "/"
            if parts.query:
                path = f"{path}?{parts.query}"
            host = (parts.hostname or "").lower()
            port = parts.port or 443
            wait_host(host)
            continue
        break
    truncated = len(body) > MAX_BYTES
    if truncated:
        body = body[:MAX_BYTES]
        result["truncated"] = True
    result["_body"] = body
    ctype = headers.get("content-type", "")
    title = None
    if "html" in ctype or (title is None and body.lstrip()[:1].lower() == b"<"):
        m = re.search(rb"<title[^>]*>(.*?)</title>", body, re.I | re.S)
        if m:
            title = html.unescape(m.group(1).decode("utf-8", "replace")).strip()
    result.update({
        "http": status,
        "content_type": ctype,
        "title": title,
        "bytes": len(body),
        "sha256": "sha256:" + hashlib.sha256(body).hexdigest(),
        "server": headers.get("server", ""),
        "body_snippet": body[:4000].decode("utf-8", "replace"),
    })
    return result


def significant_tokens(name: str) -> list[str]:
    stop = {"and", "of", "the", "a", "an", "for", "in", "to", "with"}
    words = re.findall(r"[A-Za-z0-9.]+", name)
    return [w for w in words if w.lower() not in stop]


def main() -> None:
    spec_path = "scripts/co_inventory_statewide/authority_b2_spec.json"
    spec = json.loads(open(spec_path, encoding="utf-8").read())
    out = {"fetched_at_utc": datetime.now(timezone.utc).isoformat(),
           "user_agent": USER_AGENT, "entries": []}
    for cand in spec:
        name = cand["name"]
        tokens = significant_tokens(name)
        entry = {"lgid": cand["lgid"], "name": name, "name_tokens": tokens,
                 "robots": {}, "identity": {}, "records": {}}
        robots_urls = cand.get("robots_urls") or ([cand["robots_url"]] if cand.get("robots_url") else [])
        for ru in robots_urls:
            fetched = fetch(ru)
            fetched.pop("_body", None)
            entry["robots"].setdefault("by_url", {})[ru] = fetched
        if cand.get("identity_url"):
            ident = fetch(cand["identity_url"])
            raw = (ident.pop("_body", b"") or b"").lower()
            matches = [t for t in tokens if t.lower().rstrip(".").encode("latin-1", "replace") in raw]
            ident["name_token_matches"] = len(matches)
            ident["name_tokens"] = len(tokens)
            ident["matched"] = matches
            ident["missing"] = [t for t in tokens if t not in matches]
            entry["identity"] = ident
        if cand.get("records_url"):
            entry["records"] = fetch(cand["records_url"])
            entry["records"].pop("_body", None)
        out["entries"].append(entry)
        print(json.dumps({"lgid": entry["lgid"],
                          "ident_http": entry["identity"].get("http"),
                          "ident_title": entry["identity"].get("title"),
                          "tokens": f'{entry["identity"].get("name_token_matches")}/{entry["identity"].get("name_tokens")}',
                          "records_http": entry["records"].get("http")}))
    out_path = "fixtures/co-inventory/statewide/authority-verify-b2-raw.json"
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("wrote", out_path)


if __name__ == "__main__":
    main()
