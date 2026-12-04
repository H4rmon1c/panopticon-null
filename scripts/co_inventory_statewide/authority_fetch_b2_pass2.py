#!/usr/bin/env python3
"""Second-pass bounded fetch + text extraction for authority candidate evidence.

Fetches each spec entry (identity / records / robots) with the stated User-Agent,
follows redirects within the same registrable domain, stores the exact body
bytes in a sidecar file, extracts text (HTML / DOCX / PDF flate streams), and
records name-token matches against the extracted text. Writes
fixtures/co-inventory/statewide/authority-verify-b2-pass2.json.
"""
from __future__ import annotations
import hashlib
import html as _html
import io
import json
import re
import ssl
import socket
import time
import zlib
from datetime import datetime, timezone
from urllib.parse import urlsplit, urljoin

UA_REPO = "PanopticonNull/0.0.4 (+https://github.com/H4rmon1c/panopticon-null)"
UA_BROWSER = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
MAX_BYTES = 4 * 1024 * 1024
MAX_REDIRECTS = 5
HOST_INTERVAL = 3.0
BODIES_DIR = "fixtures/co-inventory/statewide/authority-b2-bodies"

_last: dict[str, float] = {}


def wait_host(host: str) -> None:
    now = time.monotonic()
    gap = now - _last.get(host, 0.0)
    if gap < HOST_INTERVAL:
        time.sleep(HOST_INTERVAL - gap)
    _last[host] = time.monotonic()


def same_reg_domain(a: str, b: str) -> bool:
    a, b = a.lower(), b.lower()
    return a == b or a.endswith("." + b) or b.endswith("." + a)


MAX_BYTES_OVERRIDE = 30 * 1024 * 1024


def fetch(url: str, ua: str) -> dict:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    port = parts.port or 443
    path = parts.path or "/"
    if parts.query:
        path = f"{path}?{parts.query}"
    wait_host(host)
    ctx = ssl.create_default_context()
    result: dict = {"requested_url": url, "final_url": url, "redirects": [], "user_agent": ua}
    for _ in range(MAX_REDIRECTS + 1):
        body = b""
        headers: dict[str, str] = {}
        status = 0
        try:
            with socket.create_connection((host, port), timeout=25) as sock:
                with ctx.wrap_socket(sock, server_hostname=host) as tls:
                    req = (f"GET {path} HTTP/1.1\r\nHost: {host}\r\n"
                           f"User-Agent: {ua}\r\n"
                           "Accept: text/html,application/xhtml+xml,application/pdf,*/*;q=0.8\r\n"
                           "Accept-Language: en-US,en;q=0.8\r\n"
                           "Accept-Encoding: identity\r\nConnection: close\r\n\r\n")
                    tls.sendall(req.encode("ascii"))
                    buf = b""
                    while True:
                        chunk = tls.recv(65536)
                        if not chunk:
                            break
                        buf += chunk
        except (socket.timeout, ssl.SSLError, ConnectionError, OSError) as exc:
            result.update({"error": str(exc), "http": None})
            return result
        head, _, body = buf.partition(b"\r\n\r\n")
        for line in head.decode("latin-1", "replace").splitlines():
            if ":" in line:
                k, _, v = line.partition(":")
                headers[k.strip().lower()] = v.strip()
        try:
            status = int(head.split(b"\r\n", 1)[0].split()[1])
        except (IndexError, ValueError):
            result.update({"error": f"unparseable status line: {head[:80]!r}", "http": None})
            return result
        if status in (301, 302, 307, 308):
            loc = headers.get("location", "")
            nxt = urljoin(url, loc)
            np_ = urlsplit(nxt)
            if np_.scheme != "https" or not same_reg_domain(np_.hostname or "", host):
                result.update({"error": f"redirect left registrable domain: {loc}", "http": status})
                return result
            result["redirects"].append({"status": status, "to": nxt})
            result["final_url"] = nxt
            url, parts = nxt, urlsplit(nxt)
            path = parts.path or "/"
            if parts.query:
                path = f"{path}?{parts.query}"
            host = (parts.hostname or "").lower()
            port = parts.port or 443
            wait_host(host)
            continue
        break
    cap = MAX_BYTES_OVERRIDE
    if len(body) > cap:
        body = body[:cap]
        result["truncated"] = True
    result.update({
        "http": status,
        "content_type": headers.get("content-type", ""),
        "bytes": len(body),
        "sha256": "sha256:" + hashlib.sha256(body).hexdigest(),
        "server": headers.get("server", ""),
        "date": headers.get("date", ""),
    })
    if body:
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", url)[:120]
        d = __import__("pathlib").Path(BODIES_DIR)
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{safe}.bin").write_bytes(body)
        result["body_file"] = str(d / f"{safe}.bin")
    return result


def extract_text(data: bytes, ctype: str) -> str:
    if "html" in ctype or data.lstrip()[:1].lower() == b"<":
        text = re.sub(rb"<(script|style)[^>]*>.*?</\1>", b" ", data, flags=re.I | re.S)
        text = re.sub(rb"<[^>]+>", b" ", text)
        return _html.unescape(text.decode("utf-8", "replace"))
    if "wordprocessingml" in ctype or data[:2] == b"PK":
        try:
            import zipfile
            z = zipfile.ZipFile(io.BytesIO(data))
            xml = z.read("word/document.xml")
            text = re.sub(rb"<w:p[ >]", b"\n<", xml)
            text = re.sub(rb"<[^>]+>", b"", text)
            return _html.unescape(text.decode("utf-8", "replace"))
        except Exception:
            pass
    if "pdf" in ctype or data[:5] == b"%PDF-":
        out: list[bytes] = []
        for m in re.finditer(rb"stream\r?\n", data):
            start = m.end()
            end = data.find(b"endstream", start)
            if end == -1:
                continue
            chunk = data[start:end]
            try:
                out.append(zlib.decompress(chunk))
            except zlib.error:
                out.append(chunk)
        return b" ".join(out).decode("latin-1", "replace")
    return data.decode("latin-1", "replace")


def token_regex(token: str) -> re.Pattern:
    # allow whitespace / punctuation / kerning splits between characters
    parts = []
    for ch in token.lower().rstrip("."):
        parts.append(re.escape(ch))
    return re.compile(r"[\s\W_]*".join(parts), re.I)


def significant_tokens(name: str) -> list[str]:
    stop = {"and", "of", "the", "a", "an", "for", "in", "to", "with"}
    words = re.findall(r"[A-Za-z0-9.]+", name)
    return [w for w in words if w.lower() not in stop]


def main() -> None:
    spec = json.loads(open("scripts/co_inventory_statewide/authority_b2_pass2_spec.json", encoding="utf-8").read())
    out = {"pass": 2, "fetched_at_utc": datetime.now(timezone.utc).isoformat(), "entries": []}
    for cand in spec:
        name = cand["name"]
        tokens = significant_tokens(name)
        entry: dict = {"lgid": cand["lgid"], "name": name, "name_tokens": tokens, "roles": {}}
        for role in ("identity", "records"):
            if cand.get(f"{role}_url") is None:
                continue
            ua = UA_BROWSER if cand.get("ua") == "browser" else UA_REPO
            fetched = fetch(cand[f"{role}_url"], ua)
            ctype = fetched.get("content_type", "")
            if fetched.get("http") == 200 and fetched.get("body_file"):
                data = open(fetched["body_file"], "rb").read()
                text = extract_text(data, ctype)
                matches, missing = [], []
                for t in tokens:
                    (matches if token_regex(t).search(text) else missing).append(t)
                fetched.update({"text_length": len(text),
                                "name_tokens": len(tokens),
                                "name_token_matches": len(matches),
                                "matched": matches, "missing": missing})
            elif fetched.get("http") == 200:
                fetched.update({"name_tokens": len(tokens), "name_token_matches": 0,
                                "matched": [], "missing": tokens})
            entry["roles"][role] = fetched
        if cand.get("robots_url"):
            entry["roles"]["robots"] = fetch(cand["robots_url"], UA_REPO)
            entry["roles"]["robots"].pop("body_file", None)
        out["entries"].append(entry)
        idf = entry["roles"].get("identity", {})
        print(json.dumps({"lgid": entry["lgid"], "http": idf.get("http"),
                          "title": idf.get("content_type"),
                          "tokens": f'{idf.get("name_token_matches")}/{idf.get("name_tokens")}',
                          "missing": idf.get("missing")}))
    with open("fixtures/co-inventory/statewide/authority-verify-b2-pass2.json", "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("wrote fixtures/co-inventory/statewide/authority-verify-b2-pass2.json")


if __name__ == "__main__":
    main()
