"""Bounded document text extraction with page/paragraph locators.

PDF text extraction uses pypdf. Optional OCR is attempted only when both
Poppler's pdftoppm and Tesseract are installed; otherwise scans remain
explicitly unscreened rather than becoming no-match results.
"""
from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

from .store import digest


class ExtractionError(ValueError):
    pass


def _normalize(text: str) -> str:
    return re.sub(r"[ \t\r\f\v]+", " ", text.replace("\u00a0", " ")).strip()


def _paragraphs(text: str) -> list[str]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    chunks = re.split(r"\n\s*\n+", text)
    output: list[str] = []
    for chunk in chunks:
        lines = [_normalize(line) for line in chunk.split("\n") if line.strip()]
        if not lines:
            continue
        # PDF text extraction often inserts a newline per visual line. Preserve
        # paragraph boundaries while joining obvious wrapped lines.
        joined = " ".join(lines)
        output.append(re.sub(r"\s+", " ", joined).strip())
    return [p for p in output if p]


def _blocks_from_pages(pages: list[tuple[int, str]]) -> list[dict]:
    blocks: list[dict] = []
    for page, text in pages:
        for number, paragraph in enumerate(_paragraphs(text), 1):
            if paragraph:
                blocks.append({
                    "page": page, "block": number, "text": paragraph,
                    "locator": f"page {page} paragraph {number}",
                })
    return blocks


def _line_blocks(pages: list[tuple[int, str]]) -> list[dict]:
    """Represent each non-empty physical line with an exact page/line locator.

    Meeting minutes typically have no blank-line paragraph breaks, so line-level
    blocks are necessary to preserve item boundaries and vote context.
    """
    page_lines: list[tuple[int, int, str]] = []
    page_sets: dict[str, set[int]] = {}
    for page, text in pages:
        for number, line in enumerate(text.replace("\r\n", "\n").replace("\r", "\n").split("\n"), 1):
            line = _normalize(line)
            if line:
                page_lines.append((page, number, line))
                page_sets.setdefault(line, set()).add(page)
    repeated_headers = {
        line for line, pages_seen in page_sets.items()
        if len(pages_seen) >= 2 and len(line) > 20
        and re.search(r"\b(?:minutes|meeting|agenda)\b", line, re.I)
        and re.search(r"(?<!\d)20\d{2}(?!\d)|\bPage\s+\d+", line, re.I)
        and not re.search(r"\b(?:motion|vote|aye|nay|approved|failed|consent|contract|flock|axon|surveillance|camera|member|mayor|trustee|commissioner)\b", line, re.I)
    }
    blocks: list[dict] = []
    for page, number, line in page_lines:
        # Running pagination and repeated authority headers otherwise split
        # roll-call name lists across pages and corrupt vote extraction.
        if re.match(r"^Page\s+\d+", line) or line in repeated_headers:
            continue
        blocks.append({"page": page, "block": number, "text": line,
                       "locator": f"page {page} line {number}"})
    return blocks


def _pdf_text(body: bytes) -> tuple[list[dict], dict]:
    try:
        from pypdf import PdfReader
    except ImportError as error:
        raise ExtractionError("pypdf is required for PDF extraction") from error
    try:
        reader = PdfReader(io.BytesIO(body), strict=False)
        if reader.is_encrypted:
            raise ExtractionError("PDF is encrypted")
        pages: list[tuple[int, str]] = []
        for number, page in enumerate(reader.pages, 1):
            text = page.extract_text() or ""
            pages.append((number, text))
    except ExtractionError:
        raise
    except Exception as error:
        raise ExtractionError(f"PDF extraction failed: {type(error).__name__}") from error
    page_count = len(pages)
    blank = [number for number, text in pages if len(_normalize(text)) < 10]
    blocks = _line_blocks(pages)
    info = {
        "page_count": page_count, "blank_pages": blank,
        "text_pages": page_count - len(blank), "ocr": False,
    }
    return blocks, info


def _ocr_pdf_docker(body: bytes, maximum_pages: int = 20) -> tuple[list[dict], dict] | None:
    """Run bounded OCR in a network-isolated container when configured.

    Set PNUL_OCR_IMAGE to an image containing pdftoppm and tesseract. The PDF is
    passed on stdin; the container has no network, a read-only root, a bounded
    tmpfs and pids/memory limits. A missing setting or failure leaves the
    document explicitly unscreened instead of creating a no-match result.
    """
    image = os.environ.get("PNUL_OCR_IMAGE", "").strip()
    docker = shutil.which("docker")
    if not image or docker is None:
        return None
    script = (
        "set -eu; "
        "cat > /tmp/source.pdf; "
        "pages=$(pdfinfo /tmp/source.pdf | awk '/^Pages:/ {print $2}'); "
        f"if [ \"$pages\" -gt {int(maximum_pages)} ]; then echo TOO_MANY_PAGES; exit 3; fi; "
        "pdftoppm -r 200 -png /tmp/source.pdf /tmp/page >/dev/null 2>&1; "
        "for f in $(ls /tmp/page-*.png | sort -V); do echo '===PAGE==='; "
        "tesseract \"$f\" stdout -l eng 2>/dev/null; done"
    )
    command = [
        docker, "run", "--rm", "-i", "--network=none", "--read-only",
        "--security-opt", "no-new-privileges", "--cap-drop", "ALL",
        "--pids-limit", "64", "--memory", "512m", "--tmpfs", "/tmp:rw,size=256m",
        image, "sh", "-c", script,
    ]
    try:
        completed = subprocess.run(
            command, input=body, capture_output=True, timeout=300,
            env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")},
        )
    except (subprocess.SubprocessError, OSError):
        return None
    if completed.returncode != 0 or not completed.stdout:
        return None
    pages: list[tuple[int, str]] = []
    parts = completed.stdout.decode("utf-8", "replace").split("===PAGE===")
    for index, text in enumerate(parts[1:], 1):
        pages.append((index, text))
    if not pages:
        return None
    return _line_blocks(pages), {
        "page_count": len(pages), "blank_pages": [], "text_pages": len(pages),
        "ocr": True, "ocr_method": "docker:" + image,
    }


def _ocr_pdf(body: bytes, maximum_pages: int = 20) -> tuple[list[dict], dict] | None:
    """Optional bounded OCR. Returns None when the host lacks the tools."""
    if shutil.which("pdftoppm") is None or shutil.which("tesseract") is None:
        return _ocr_pdf_docker(body, maximum_pages)
    try:
        from pypdf import PdfReader
        page_count = len(PdfReader(io.BytesIO(body), strict=False).pages)
    except Exception:
        return None
    if page_count > maximum_pages:
        return None
    scratch = Path(tempfile.mkdtemp(prefix="pnull-ocr-"))
    try:
        pdf = scratch / "source.pdf"
        pdf.write_bytes(body)
        prefix = scratch / "page"
        subprocess.run(
            ["pdftoppm", "-r", "200", "-png", "-f", "1", "-l", str(page_count), str(pdf), str(prefix)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=120, env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "TMPDIR": str(scratch)},
        )
        images = sorted(scratch.glob("page-*.png"))
        if len(images) < page_count:
            return None
        pages: list[tuple[int, str]] = []
        for number, image in enumerate(images[:page_count], 1):
            output = subprocess.run(
                ["tesseract", str(image), "stdout", "-l", "eng"],
                check=True, capture_output=True, text=True, timeout=120,
                env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "TMPDIR": str(scratch)},
            )
            pages.append((number, output.stdout))
        return _blocks_from_pages(pages), {"page_count": page_count, "blank_pages": [], "text_pages": page_count, "ocr": True}
    except (subprocess.SubprocessError, OSError, ValueError):
        return None
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


class _TextHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "svg"):
            self.skip += 1
        elif tag in ("p", "br", "li", "tr", "h1", "h2", "h3", "h4", "div", "section"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg") and self.skip:
            self.skip -= 1
        elif tag in ("p", "li", "tr", "h1", "h2", "h3", "h4"):
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def _html_blocks(body: bytes) -> tuple[list[dict], dict]:
    parser = _TextHTML()
    parser.feed(body.decode("utf-8", "replace"))
    parser.close()
    blocks = _blocks_from_pages([(1, "".join(parser.parts))])
    return blocks, {"page_count": 1, "blank_pages": [], "text_pages": 1, "ocr": False}


def _docx_blocks(body: bytes) -> tuple[list[dict], dict]:
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            infos = archive.infolist()
            if len(infos) > 200 or sum(info.file_size for info in infos) > 30 * 1024 * 1024:
                raise ExtractionError("DOCX exceeds bounded archive limits")
            if "word/document.xml" not in archive.namelist():
                raise ExtractionError("DOCX does not contain word/document.xml")
            xml = archive.read("word/document.xml")
    except zipfile.BadZipFile as error:
        raise ExtractionError("invalid DOCX archive") from error
    blocks = []
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError as error:
        raise ExtractionError("invalid DOCX XML") from error
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    number = 0
    for paragraph in root.iter(ns + "p"):
        parts = []
        for node in paragraph.iter():
            if node.tag == ns + "t" and node.text:
                parts.append(node.text)
            elif node.tag == ns + "tab":
                parts.append(" ")
        text = re.sub(r"\s+", " ", "".join(parts)).strip()
        if text:
            number += 1
            blocks.append({"page": 1, "block": number, "text": text,
                           "locator": f"paragraph {number}"})
    return blocks, {"page_count": 1, "blank_pages": [], "text_pages": 1 if blocks else 0, "ocr": False}


def extract_document(body: bytes, content_type: str = "", url: str = "") -> dict:
    """Return status, blocks, page metadata, and a combined text rendering."""
    content_type = (content_type or "").lower()
    try:
        if body.startswith(b"%PDF") or "pdf" in content_type or url.lower().split("?", 1)[0].endswith(".pdf"):
            blocks, info = _pdf_text(body)
            if not blocks:
                ocr = _ocr_pdf(body)
                if ocr is not None:
                    blocks, info = ocr
                    status = "text_extracted"
                else:
                    status = "ocr_required" if shutil.which("tesseract") is None or shutil.which("pdftoppm") is None else "ocr_limit_or_failure"
            elif info["blank_pages"]:
                # Attempt full bounded OCR only for small documents with blank
                # pages; otherwise preserve the partial result and its gap.
                if info["page_count"] <= 20:
                    ocr = _ocr_pdf(body)
                    if ocr is not None:
                        blocks, info = ocr
                        status = "text_extracted"
                    else:
                        status = "partial_text"
                else:
                    status = "partial_text"
            else:
                status = "text_extracted"
        elif content_type.startswith("text/html") or body.lstrip().startswith(b"<"):
            blocks, info = _html_blocks(body)
            status = "text_extracted" if blocks else "unsupported_or_empty"
        elif "wordprocessingml" in content_type or body.startswith(b"PK\x03\x04"):
            blocks, info = _docx_blocks(body)
            status = "text_extracted" if blocks else "unsupported_or_empty"
        else:
            blocks, info, status = [], {}, "unsupported_content"
    except ExtractionError as error:
        return {"status": "error", "error": str(error)[:500], "blocks": [], "page_count": 0, "ocr": False}
    except Exception as error:
        return {"status": "error", "error": f"{type(error).__name__}: {error}"[:500],
                "blocks": [], "page_count": 0, "ocr": False}
    text = "\n\n".join(block["text"] for block in blocks)
    return {"status": status, "blocks": blocks, "text": text, **info,
            "extractor": "pypdf+html+xml", "extract_digest": digest(text) if text else None}
