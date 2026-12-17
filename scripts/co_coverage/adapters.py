"""Reusable meeting-index adapters.

Supported today:
* ``html_index``: official HTML indexes linking agenda, packet, and minutes
  documents (including WordPress upload paths).
* ``wordpress_media``: official WordPress media API endpoints plus the public
  board page; documents are filtered by meeting title/date and kept on the
  official host.

Adapters only parse already-fetched official responses. Network policy is
enforced by ``fetching.py`` before these functions run.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit

from .store import stable_id

MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_MONTH_RE = "|".join(sorted(MONTHS, key=len, reverse=True))
_MEETING_WORD = re.compile(r"meeting|agenda|minutes|packet|board\s+(?:of|meeting|packet|minutes)|boe|work\s*session|study\s*session", re.I)
_MINUTES = re.compile(r"minutes?", re.I)
_PACKET = re.compile(r"packet", re.I)
_AGENDA = re.compile(r"agenda|posting|meeting", re.I)
_IGNORE_DOC = re.compile(
    r"handbook|salary|scholarship|newsletter|cub\s+reporter|flyer|menu|calendar|"
    r"policy\s+(?:book|manual)|parent[- ]student|pay\s+rate|budget\s+book|"
    r"right\s+to\s+know|volunteer|facilities\s+use", re.I)
_DOC_EXT = re.compile(r"\.(?:pdf|docx?)(?:$|\?)", re.I)
_DOC_ENDPOINT = re.compile(
    r"(?:/documentcenter/(?:view|download)/|/view\.ashx(?:$|\?)|/getfile(?:$|/|\?)|"
    r"/downloadfile(?:$|/|\?)|/agendacenter/viewfile/|/webLink/|/media/|/files/|/attachment/)", re.I)


def is_document_link(url: str) -> bool:
    """Whether a link is plausibly an official meeting-document endpoint.

    CivicPlus commonly serves PDFs as extensionless DocumentCenter or
    AgendaCenter URLs. The collector still verifies the real content type and
    preserves the bytes; this only lets such links enter the bounded queue.
    """
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        return False
    if _DOC_EXT.search(parsed.path):
        return True
    return bool(_DOC_ENDPOINT.search(parsed.path + "?" + parsed.query))


@dataclass
class Link:
    url: str
    label: str
    anchor: int
    base: str


class _Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.href: str | None = None
        self.label: list[str] = []
        self.links: list[Link] = []
        self.base = ""
        self.counter = 0

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "base" and values.get("href"):
            self.base = values["href"]
        if tag == "a" and values.get("href"):
            self.href = values["href"]
            self.label = []

    def handle_data(self, data):
        if self.href is not None:
            self.label.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.href is not None:
            self.counter += 1
            self.links.append(Link(self.href, " ".join("".join(self.label).split()),
                                   self.counter, self.base))
            self.href = None
            self.label = []


def parse_links(html: str, page_url: str) -> list[Link]:
    parser = _Links()
    parser.feed(html)
    if parser.base:
        # <base> is relative to the document; resolve it once before joins.
        base = urljoin(page_url, parser.base)
    else:
        base = page_url
    links = []
    for link in parser.links:
        link.base = base
        link.url = urljoin(base, link.url)
        links.append(link)
    return links


def parse_date(text: str) -> str | None:
    """Parse the first plausible meeting date from a title, filename, or label."""
    text = text.replace("\u00a0", " ")
    patterns = [
        rf"(?i)\b({_MONTH_RE})\.?[\s,_-]+(\d{{1,2}})(?:st|nd|rd|th)?[\s,_-]+(20\d{{2}})\b",
        rf"(?i)\b(\d{{1,2}})(?:st|nd|rd|th)?[\s,_-]+({_MONTH_RE})\.?[\s,_-]+(20\d{{2}})\b",
        r"(?i)\b(1[0-2]|0?[1-9])[./-](\d{1,2})[./-](20\d{2})\b",
        r"(?i)\b(1[0-2]|0?[1-9])[./-](\d{1,2})[./-](\d{2})\b",
    ]
    for index, pattern in enumerate(patterns):
        for match in re.finditer(pattern, text):
            try:
                if index in (0, 1):
                    mon = MONTHS[match.group(1).lower()]
                    day, year = int(match.group(2)), int(match.group(3))
                else:
                    mon, day = int(match.group(1)), int(match.group(2))
                    year = int(match.group(3))
                    if year < 100:
                        year += 2000
                return date(year, mon, day).isoformat()
            except (KeyError, ValueError):
                continue
    # CivicPlus often encodes dates as 6 digits without separators, either
    # YYMMDD or MMDDYY. Accept only a plausible 2020-2035 year and a real day.
    for match in re.finditer(r"(?<!\d)(\d{2})(\d{2})(\d{2})(?!\d)", text):
        first, second, third = int(match.group(1)), int(match.group(2)), int(match.group(3))
        for year, mon, day in ((2000 + first, second, third), (2000 + third, first, second)):
            if 2020 <= year <= 2035:
                try:
                    return date(year, mon, day).isoformat()
                except ValueError:
                    continue
    return None


def meeting_type(text: str) -> str:
    text = text.lower()
    for pattern, label in [
        (r"emergency", "Emergency"),
        (r"public\s+hearing", "Public Hearing"),
        (r"work\s+session|workshop|study\s+session", "Workshop"),
        (r"special", "Special"),
        (r"budget", "Budget"),
        (r"regular|business", "Regular"),
    ]:
        if re.search(pattern, text):
            return label
    return "Meeting"


def _kind(text: str) -> str:
    if _MINUTES.search(text):
        return "minutes"
    if _PACKET.search(text):
        return "packet"
    return "agenda"


def _in_window(value: str, start: str, end: str) -> bool:
    return start <= value < end


def _official_url(url: str, hosts: set[str], prefixes: list[str]) -> bool:
    if any(ord(c) < 32 or ord(c) == 127 for c in url) or len(url) > 4000:
        return False
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    if parsed.scheme != "https" or not parsed.hostname or parsed.hostname.lower() not in hosts:
        return False
    if parsed.username or parsed.password or parsed.port not in (None, 443) or parsed.fragment:
        return False
    if not is_document_link(url):
        return False
    path = parsed.path
    return any(path.startswith(prefix) for prefix in prefixes)


@dataclass
class Enumeration:
    meetings: list[dict] = field(default_factory=list)
    documents: list[dict] = field(default_factory=list)
    rejected: list[dict] = field(default_factory=list)
    page_evidence: list[dict] = field(default_factory=list)


def _document_rows(source: dict[str, Any], pages: list[dict[str, Any]], rows: list[dict[str, Any]]) -> Enumeration:
    """Group dated official documents into meetings and stable document links."""
    hosts = {urlsplit(page["url"]).hostname.lower() for page in pages if urlsplit(page["url"]).hostname}
    for prefix in source.get("doc_prefixes", []):
        host = urlsplit(prefix).hostname
        if host:
            hosts.add(host.lower())
    prefixes = [urlsplit(prefix).path or "/" for prefix in source.get("doc_prefixes", [])]
    start, end = source["target_start"], source["target_end"]
    result = Enumeration(page_evidence=pages)
    # Dedupe by URL, retaining the first index anchor that establishes it.
    docs: dict[str, dict[str, Any]] = {}
    for row in rows:
        url = row.get("url", "")
        if not url or url in docs:
            continue
        if not _in_window(row["date"], start, end):
            continue
        if _IGNORE_DOC.search(row.get("label", "") + " " + urlsplit(url).path):
            result.rejected.append({"url": url, "reason": "non-meeting document filtered"})
            continue
        if not _official_url(url, hosts, prefixes):
            result.rejected.append({"url": url, "reason": "document outside scoped HTTPS prefix"})
            continue
        docs[url] = row
    # Documents without an explicit meeting type inherit the day's dominant
    # explicit type, avoiding a spurious split between an agenda and minutes.
    by_date: dict[str, list[dict[str, Any]]] = {}
    for row in docs.values():
        by_date.setdefault(row["date"], []).append(row)
    for same_day in by_date.values():
        explicit = [row["type"] for row in same_day if row["type"] != "Meeting"]
        if not explicit:
            continue
        dominant = max(sorted(set(explicit)), key=explicit.count)
        for row in same_day:
            if row["type"] == "Meeting":
                row["type"] = dominant
    generated: dict[tuple[str, str], dict[str, Any]] = {}
    for row in sorted(docs.values(), key=lambda item: (item["date"], item["anchor"], item["url"])):
        key = (row["date"], row["type"])
        if key not in generated:
            generated[key] = {
                "source_id": source["source_id"], "body_id": source["body_id"],
                "date": row["date"], "meeting_type": row["type"],
                "title": f"{row['type']} meeting, {row['date']}", "basis": row.get("basis", "official index"),
                "enumeration_version": source.get("adapter", "index") + "-v1",
                "index_urls": sorted({page["url"] for page in pages if page.get("url")}),
                "documents": [],
            }
        meeting = generated[key]
        meeting["documents"].append(row)
        if row["kind"] == "agenda" and not meeting.get("agenda_url"):
            meeting["agenda_url"] = row["url"]
        elif row["kind"] == "minutes" and not meeting.get("minutes_url"):
            meeting["minutes_url"] = row["url"]
        elif row["kind"] == "packet" and not meeting.get("packet_url"):
            meeting["packet_url"] = row["url"]
    for meeting in generated.values():
        meeting["id"] = stable_id("meeting", meeting["source_id"], meeting["date"], meeting["meeting_type"])
        docs_for_meeting = meeting.pop("documents")
        known = {meeting.get(k) for k in ("agenda_url", "minutes_url", "packet_url")} - {None}
        meeting["other_urls"] = [row["url"] for row in docs_for_meeting if row["url"] not in known]
        result.meetings.append(meeting)
        for row in docs_for_meeting:
            result.documents.append({
                "body_id": source["body_id"], "source_id": source["source_id"],
                "meeting_id": meeting["id"], "url": row["url"], "kind": row["kind"],
                "date": row["date"],
                "index_url": row.get("index_url"), "index_sha256": row.get("index_sha256"),
                "anchor_index": row.get("anchor"), "label": row.get("label"),
            })
    result.rejected = result.rejected[:200]
    return result


def enumerate_html_index(source: dict[str, Any], pages: list[dict[str, Any]]) -> Enumeration:
    rows: list[dict[str, Any]] = []
    for page in pages:
        html = page["body"].decode("utf-8", "replace")
        for link in parse_links(html, page["url"]):
            if not is_document_link(link.url):
                continue
            label = link.label
            combined = f"{label} {urlsplit(link.url).path}"
            if not _MEETING_WORD.search(combined):
                continue
            parsed_date = parse_date(combined)
            if not parsed_date:
                continue
            rows.append({
                "url": link.url, "label": label[:300], "date": parsed_date,
                "type": meeting_type(combined), "kind": _kind(combined),
                "index_url": page["url"], "index_sha256": page["sha256"],
                "anchor": link.anchor, "basis": "official HTML meeting index",
            })
    return _document_rows(source, pages, rows)


def enumerate_wordpress_media(source: dict[str, Any], pages: list[dict[str, Any]],
                              api_items: list[dict[str, Any]]) -> Enumeration:
    rows: list[dict[str, Any]] = []
    for item in api_items:
        title = item.get("title", {})
        if isinstance(title, dict):
            title = title.get("rendered", "")
        url = item.get("source_url", "")
        combined = f"{title} {url}"
        if not _MEETING_WORD.search(combined):
            continue
        parsed_date = parse_date(combined)
        if not parsed_date:
            continue
        rows.append({
            "url": url, "label": title[:300], "date": parsed_date,
            "type": meeting_type(combined), "kind": _kind(combined),
            "index_url": source.get("media_api_url", pages[0]["url"] if pages else source.get("url")),
            "index_sha256": None, "anchor": 0, "basis": "official WordPress media API",
        })
    return _document_rows(source, pages, rows)


def load_seed(source: dict[str, Any]) -> list[dict[str, Any]]:
    """Read a previously prepared official enumeration only as a lead list."""
    path = source.get("seed_fixture")
    if not path:
        return []
    data = json.loads(open(path, encoding="utf-8").read())
    if "districts" in data:
        data = next((row for row in data["districts"] if row.get("body_id") == source["body_id"]), {})
    rows = []
    for meeting in data.get("meetings", []):
        for kind in ("agenda", "minutes", "packet"):
            url = meeting.get(kind)
            if url:
                rows.append({
                    "url": url, "label": meeting.get("type", "meeting"), "date": meeting["date"],
                    "type": meeting.get("type", "Meeting"), "kind": kind,
                    "anchor": 0, "basis": "historical official enumeration lead",
                })
    return rows


def enumerate_seed(source: dict[str, Any], pages: list[dict[str, Any]]) -> Enumeration:
    return _document_rows(source, pages, load_seed(source))


def meetings_in_window(meetings: list[dict[str, Any]]) -> bool:
    return all("date" in m for m in meetings)
