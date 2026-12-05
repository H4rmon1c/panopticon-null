#!/usr/bin/env python3
"""Two-hop independent-source finder for robots-blocked board register pages.

For each blocked board: fetch its register page (accessible despite the robots
marker), extract internal links, fetch the first meeting/agenda/board/minutes
link, and verify the register name tokens there. Records evidence for every
fetch; the verifier decides which row is the independent source.
"""
from __future__ import annotations
import json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.co_inventory_statewide.authority_fetch_b2_pass2 import fetch, significant_tokens, token_regex  # noqa

UA = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
LINK_HINTS = ("meeting", "agenda", "minutes", "board", "commission", "council", "hearings", "notice")


def internal_links(html: str, base_host: str):
    links = []
    for href in re.findall(r'href="([^"]+)"', html):
        h = href.strip()
        if h.startswith(("http:", "https:")) and base_host in h and not h.startswith("#"):
            links.append(h)
        elif h.startswith("/") and not h.startswith("//"):
            links.append(f"https://{base_host}{h}")
        elif not h.startswith(("mailto:", "tel:", "javascript:", "#")) and "/" in h:
            links.append(f"https://{base_host}/{h}")
    # dedupe, keep order
    seen = set(); out = []
    for l in links:
        if l not in seen:
            seen.add(l); out.append(l)
    return out


def main():
    spec = json.loads(Path(__file__).with_name("blocked_42_spec.json").read_text())
    results = []
    for row in spec:
        name, reg_url = row["name"], row["register_url"]
        host = reg_url.split("/")[2]
        entry = {"board_id": row["board_id"], "register_name": name, "register_url": reg_url}
        # hop 1: register page
        reg = fetch(reg_url, UA); reg.pop("_body", None)
        entry["register"] = {k: reg.get(k) for k in ("http", "final_url", "sha256", "bytes")}
        candidates = []
        if reg.get("http") == 200 and reg.get("body_file"):
            html = Path(reg["body_file"]).read_text(errors="replace")
            links = internal_links(html, host)
            candidates = [l for l in links if any(h in l.lower() for h in LINK_HINTS)
                          and l.lower() != reg.get("final_url", reg_url).lower()][:6]
            entry["candidate_links"] = candidates
        # hop 2: best candidate
        verified = None
        for cand in candidates:
            v = fetch(cand, UA); v.pop("_body", None)
            if v.get("http") != 200 or not v.get("body_file"):
                continue
            data = Path(v["body_file"]).read_bytes()
            if data[:5] == b"%PDF-":
                text = data.decode("latin-1", "replace").lower()
            else:
                text = re.sub(rb"<[^>]+>", b" ", data).decode("utf-8", "replace").lower()
            toks = significant_tokens(name)
            matches = [t for t in toks if token_regex(t).search(text)]
            if len(matches) == len(toks):
                verified = {k: v.get(k) for k in ("requested_url", "final_url", "http", "content_type", "sha256", "bytes", "user_agent", "body_file")}
                break
        entry["verified_source"] = verified
        entry["state"] = "verified" if verified else "unresolved"
        results.append(entry)
        print(f'{name[:48]:50} reg={entry["register"].get("http")} links={len(candidates)} -> {entry["state"]}')
    out = {"pass": "blocked42", "results": results}
    Path(__file__).with_name("blocked-42-verify.json").write_text(json.dumps(out, indent=1) + "\n")
    print("wrote blocked-42-verify.json")


if __name__ == "__main__":
    main()
