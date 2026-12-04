#!/usr/bin/env python3
"""PDF/DOCX text extraction tuned for county agenda PDFs (kerned TJ arrays).

Extracts literal strings from Tj/TJ/' operators in content streams, in order.
Used to verify name tokens in official record PDFs.
"""
from __future__ import annotations
import io
import re
import sys
import zlib


def _streams(data: bytes):
    for m in re.finditer(rb"stream\r?\n", data):
        s = m.end()
        e = data.find(b"endstream", s)
        if e == -1:
            continue
        chunk = data[s:e]
        try:
            yield zlib.decompress(chunk)
        except zlib.error:
            yield chunk


def _literal_strings(stream: bytes) -> list[bytes]:
    out = []
    i = 0
    n = len(stream)
    while i < n:
        c = stream[i:i + 1]
        if c == b"(":
            depth = 1
            j = i + 1
            buf = bytearray()
            while j < n and depth:
                ch = stream[j:j + 1]
                if ch == b"\\":
                    nxt = stream[j + 1:j + 2]
                    if nxt in (b"n",):
                        buf += b" "
                    elif nxt in (b"(", b")", b"\\"):
                        buf += nxt
                    elif nxt in (b"r", b"t", b"b", b"f", b"v"):
                        buf += b" "
                    elif nxt.isdigit():
                        # octal
                        k = j + 1
                        digits = b""
                        while k < n and len(digits) < 3 and stream[k:k + 1].isdigit():
                            digits += stream[k:k + 1]
                            k += 1
                        try:
                            buf += bytes([int(digits, 8)])
                        except ValueError:
                            pass
                        j = k
                        continue
                    else:
                        buf += b" "
                    j += 2
                    continue
                if ch == b"(":
                    depth += 1
                    buf += ch
                elif ch == b")":
                    depth -= 1
                    if depth:
                        buf += ch
                else:
                    buf += ch
                j += 1
            out.append(bytes(buf))
            i = j
        else:
            i += 1
    return out


def pdf_text(data: bytes) -> str:
    pieces: list[str] = []
    for stream in _streams(data):
        # capture show-text operators in order
        for m in re.finditer(
                rb"\[((?:\([^()]*(?:\\.[^()]*)*\)|<[0-9A-Fa-f\s]*>|[^[\]])*)\]\s*TJ|\(([^()\\]*(?:\\.[^()\\]*)*)\)\s*(?:Tj|')",
                stream):
            if m.group(1) is not None:
                parts = _literal_strings(m.group(1))
                pieces.append(b"".join(parts).decode("latin-1", "replace"))
            else:
                pieces.append(m.group(2).decode("latin-1", "replace"))
        # also grab simple Tj without array (covered above); skip hex strings (CID)
    text = " ".join(pieces)
    text = re.sub(r"\s+", " ", text)
    return text


def docx_text(data: bytes) -> str:
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(data))
    xml = z.read("word/document.xml")
    text = re.sub(rb"<w:p[ >]", b"\n<", xml)
    text = re.sub(rb"<[^>]+>", b"", text)
    import html
    return html.unescape(text.decode("utf-8", "replace"))


def main() -> int:
    path = sys.argv[1]
    data = open(path, "rb").read()
    ctype = sys.argv[2] if len(sys.argv) > 2 else ""
    if "pdf" in ctype or data[:5] == b"%PDF-":
        text = pdf_text(data)
    else:
        text = docx_text(data)
    print(f"extracted {len(text)} chars from {path}")
    print(text[:1200])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
