"""Conservative, evidence-bound screening of Colorado public records.

The screener publishes a decision only when a passage both identifies a
surveillance technology and records an action. An agenda title such as
"Approval of Flock cameras" is a proposal, not evidence of approval. Named
votes are recorded only when the document itself names the voter and position;
aggregate phrases ("all in favor") never become individual votes, and a
consent-block roll call is labelled as block context.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from . import EXTRACT_VERSION
from .store import stable_id

# Longer, more specific phrases come first. Patterns use IGNORECASE.
TECH_PATTERNS: list[tuple[str, str]] = [
    ("Flock Safety", r"\bflock\s+safety\b"),
    ("Axon", r"\baxon(?:\s+public\s+safety)?\b"),
    ("TASER", r"\btasers?\b"),
    ("Body-worn camera", r"\bbody[\s-]+(?:worn\s+)?cameras?\b"),
    ("License plate reader", r"\b(?:license\s+plate\s+(?:reader|recognition|camera)|automatic\s+license\s+plate\s+recognition|alpr|lpr)\b"),
    ("ShotSpotter", r"\b(?:shotspotte?r|gunshot\s+detection)\b"),
    ("SoundThinking", r"\bsoundthinking\b"),
    ("Clearview AI", r"\bclearview\s+ai\b"),
    ("Cellebrite", r"\bcellebrite\b"),
    ("Palantir", r"\bpalantir\b"),
    ("Vigilant Solutions", r"\bvigilant\s+(?:solutions|learn)\b"),
    ("Motorola Solutions", r"\bmotorola\s+solutions\b"),
    ("Real-time crime center", r"\breal[\s-]+time\s+crime\s+center\b|\brtcc\b"),
    ("Predictive policing", r"\bpredictive\s+policing\b"),
    ("Social media monitoring", r"\bsocial\s+media\s+(?:monitoring|intelligence)\b"),
    ("Drone as first responder", r"\bdrone\s+as\s+first\s+responder\b|\bdfr\b"),
    ("Drone", r"\b(?:police\s+)?drones?\b"),
    ("Facial recognition", r"\bfacial\s+recognition\b"),
    ("Biometric surveillance", r"\bbiometric\s+(?:surveillance|identification)\b"),
    ("Cell-site simulator", r"\bcell[\s-]+site\s+simulator\b|\bstingray\b|\bimsi\s+catcher\b"),
    ("Geofence warrant", r"\bgeofence\s+warrant\b"),
    ("Surveillance camera", r"\b(?:surveillance|security|traffic|pole|parking|red[\s-]+light)\s+cameras?\b"),
    ("Camera system", r"\bcamera\s+(?:system|network|program|pilot)\b"),
    ("Surveillance", r"\bsurveillance\b"),
    ("Flock", r"\bflock\b"),
]
_TECH_COMPILED = [(label, re.compile(pattern, re.I)) for label, pattern in TECH_PATTERNS]
_FLOCK_CONTEXT = re.compile(r"camera|license\s*plate|plate\s*reader|alpr|surveillance|police|safety|automated|data", re.I)

APPROVAL_VERBS = {
    "approved": "approved", "authorized": "authorized", "awarded": "awarded",
    "ratified": "ratified", "renewed": "renewed", "accepted": "accepted",
    "entered into": "entered_into", "executed": "executed",
}
_FAILURE = re.compile(
    r"\b(?:motion|proposal|item|request|resolution|ordinance|contract|agreement)\b[^.]{0,90}"
    r"\b(?:failed|does not pass|did not pass|did not carry|was denied|denied|was not approved|not approved|died for lack)\b"
    r"|\b(?:motion|proposal)\b[^.]{0,60}\bfailed\b"
    r"|\bfailed\s+(?:by|on|with)\s+(?:a\s+)?\d"
    r"|^\s*(?:the\s+)?(?:motion\s+)?(?:does\s+not\s+pass|did\s+not\s+pass|failed|denied)\.?\s*$", re.I)
_TABLE = re.compile(r"\b(?:tabled|postponed|deferred|withdrawn|continued)\b", re.I)
_TABLE_MOTION = re.compile(r"\bmotion\s+to\s+(table|postpone|defer|withdraw|continue)\b[^.]{0,100}\b(?:carried|passed|approved)\b", re.I)
_APPROVED = re.compile(
    r"\b(approved|authorized|awarded|ratified|renewed|accepted|entered\s+into|executed)\b", re.I)
_MOTION_RESULT = re.compile(
    r"\bmotion\b[^.]{0,140}\b(?:to\s+(?:approve|authorize|award|ratify|renew|accept|enter\s+into|execute)|"
    r"(?:approve|authorize|award|ratify|renew|accept|enter\s+into|execute))\b[^.]{0,120}\b(?:carried|passed|approved|adopted)\b"
    r"|\bmotion\s+(?:carried|passed|approved|adopted)\b", re.I)
_MINUTES_APPROVAL = re.compile(r"\b(?:approved|approval)\s+(?:of\s+)?(?:the\s+)?(?:minutes|agenda)\b", re.I)
_GENERIC_AGENDA = re.compile(r"^\s*(?:approval\s+of\s+(?:the\s+)?(?:agenda|minutes)|consent\s+agenda)\s*$", re.I)
_CONTRACT = re.compile(r"\b(contract|agreement|purchase\s+order|award|quote|proposal|invoice)\b", re.I)
_MOVED_BY = [
    re.compile(r"\b(?:moved|motion)\s+(?:by|from)\s+((?:[A-Z][A-Za-z'’-]+\.?\s+){1,4}[A-Z][A-Za-z'’-]+)", re.I),
    re.compile(r"\bmotion\s+was\s+made\s+by\s+((?:[A-Z][A-Za-z'’-]+\.?\s+){1,4}[A-Z][A-Za-z'’-]+)", re.I),
    re.compile(r"\b((?:[A-Z][A-Za-z'’-]+\.?\s+){1,4}[A-Z][A-Za-z'’-]+)\s+moved\b"),
]
_SECONDED = [
    re.compile(r"\bseconded\s+by\s+((?:[A-Z][A-Za-z'’-]+\.?\s+){1,4}[A-Z][A-Za-z'’-]+)", re.I),
    re.compile(r"\b((?:[A-Z][A-Za-z'’-]+\.?\s+){1,4}[A-Z][A-Za-z'’-]+)\s+seconded\b"),
]
_VOTE_LABELS = r"(?:AYES?|YES(?:ES)?|NAYS?|NO(?:ES)?|ABSTAIN(?:S|ED)?|ABSENT(?:S|EES?)?|RECUSED|EXCUSED)"
_VOTE_CATEGORY = re.compile(r"\b(" + _VOTE_LABELS + r")\s*[:\-–]\s*", re.I)
_AGGREGATE = re.compile(
    r"\b(?:unanimous(?:ly)?|all\s+(?:in\s+favor|ayes?|yes|present\s+voted\s+aye)|"
    r"(?:motion\s+)?(?:carried|passed|approved|adopted)\s+(?:unanimously\s+)?\d+\s*[-–]\s*\d+)\b", re.I)
_PRIVACY = {
    "email": re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I),
    "phone": re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]\d{3}[\s.-]\d{4}(?!\d)"),
    "ssn": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "street_address": re.compile(
        r"\b\d{1,5}\s+[A-Z][A-Za-z0-9.'-]*(?:\s+[A-Z][A-Za-z0-9.'-]*){0,4}\s+"
        r"(?:Street|St\.?|Avenue|Ave\.?|Road|Rd\.?|Drive|Dr\.?|Lane|Ln\.?|Boulevard|Blvd\.?|Way|Court|Ct\.?)\b", re.I),
    "date_of_birth": re.compile(r"\b(?:DOB|date\s+of\s+birth)\s*[:\-]?\s*\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b", re.I),
}
_TITLE_PREFIX = re.compile(
    r"^(?:(?:Mayor\s+Pro\s+Tem|Mayor|Vice[\s-]+Mayor|Chair(?:person)?\s+Pro\s+Tem|Pro\s+Tem|Trustee|Councilmember|Councilor|Council\s+Member|"
    r"Commissioner|Supervisor|Director|President|Vice[\s-]+President|Chair(?:person)?|Vice[\s-]+Chair(?:person)?|"
    r"Secretary|Treasurer|Clerk|Superintendent|Board\s+Member|Member|Mr\.?|Ms\.?|Mrs\.?|Dr\.?)\s+)+", re.I)


def split_sentences(text: str) -> list[str]:
    pieces = re.split(r"(?<=[.!?;])\s+(?=[A-Z0-9(\"'])|\n+", text)
    return [piece.strip() for piece in pieces if piece.strip()]


def signals_in(text: str) -> list[str]:
    found: list[str] = []
    for label, regex in _TECH_COMPILED:
        if not regex.search(text):
            continue
        if label == "Flock":
            # A bare "flock" is only a surveillance signal when this passage
            # supplies camera/plate/police context. A flock of birds is not.
            if "Flock Safety" in found:
                continue
            if not _FLOCK_CONTEXT.search(text):
                continue
        if label == "Drone" and "Drone as first responder" in found:
            continue
        if label == "Flock Safety" and "Flock" in found:
            found.remove("Flock")
        if label == "Surveillance" and any(x in found for x in ("Surveillance camera",)):
            # Retain the broad signal only when it is not part of a more
            # specific already-recorded phrase.
            if len(re.findall(r"\bsurveillance\b", text, re.I)) <= len(re.findall(r"\bsurveillance\s+cameras?\b", text, re.I)):
                continue
        found.append(label)
    # Keep canonical order and uniqueness.
    order = {label: i for i, (label, _) in enumerate(TECH_PATTERNS)}
    return sorted(set(found), key=lambda x: order.get(x, 999))


def privacy_flags(text: str) -> list[str]:
    return [name for name, regex in _PRIVACY.items() if regex.search(text)]


def _clean_name(raw: str) -> tuple[str, str]:
    raw = re.sub(r"\s+", " ", raw).strip(" ,;.()[]")
    title = ""
    match = _TITLE_PREFIX.match(raw)
    if match:
        title = match.group(0).strip()
        raw = raw[match.end():].strip(" ,;.")
    # Strip trailing punctuation introduced by a sentence.
    raw = raw.strip(" ,;.")
    return title, raw


def _looks_like_name(value: str) -> bool:
    if not value or len(value) > 70 or any(ch.isdigit() for ch in value):
        return False
    words = value.replace(".", "").replace("'", "").split()
    if not 1 <= len(words) <= 5:
        return False
    stop = {"none", "all", "unanimous", "motion", "second", "seconded", "carried", "passed", "absent",
            "aye", "nay", "yes", "no", "abstain", "recused", "present", "member", "members"}
    if any(word.lower().strip(",") in stop for word in words):
        return False
    return all(re.fullmatch(r"[A-Za-z][A-Za-z'’.-]*", word) for word in words)


def _split_names(segment: str) -> list[str]:
    segment = re.sub(r"\d+\s*[-–]\s*$", "", segment).strip(" ,;:–-\n")
    if not segment or re.search(r"\b(?:none|all\s+in\s+favor|unanimous|N/A)\b", segment, re.I):
        return []
    return [part.strip() for part in re.split(r"\s*(?:,|;|&|\band\b)\s*", segment, flags=re.I) if part.strip()]


def _vote_value(label: str) -> str:
    label = label.lower()
    if label.startswith(("aye", "yes")):
        return "Aye"
    if label.startswith(("nay", "no")):
        return "Nay"
    if label.startswith("abstain"):
        return "Abstain"
    if label.startswith("absent"):
        return "Absent"
    if label.startswith(("recus", "excus")):
        return "Recused"
    return label.capitalize()


def _add_votes(target: list[dict], names: list[str], value: str) -> None:
    for raw in names:
        raw = raw.strip()
        if not raw:
            continue
        title, name = _clean_name(raw)
        if not _looks_like_name(name):
            continue
        if any(v["normalized_name"] == name.lower() and v["value"] == value for v in target):
            continue
        target.append({"name": name, "normalized_name": name.lower(), "value": value,
                       "title": title, "recorded": raw})


def parse_votes(text: str) -> tuple[list[dict], list[str]]:
    """Extract named roll-call positions and aggregate-only phrases.

    Supports both common minute layouts:
    * ``Aye: Trustee Smith, Trustee Jones; Nay: Trustee Brown`` (label first)
    * a names line followed by a standalone ``Aye:`` label (name first)
    Counts such as ``7 - Aye`` or ``2 - Nay`` without names remain aggregate
    context and are never expanded to people.
    """
    votes: list[dict] = []
    aggregates: list[str] = []
    if not re.search(r"\b(?:roll\s*call|vote|voted|motion|aye|yes|nay|unanimous)\b", text, re.I):
        return votes, aggregates
    labels = r"AYES?|YES(?:ES)?|NAYS?|NO(?:ES)?|ABSTAIN(?:S|ED)?|ABSENT(?:S|EES?)?|RECUSED|EXCUSED"
    # Label-first layout. Restrict to labels with a colon or dash so actual
    # names are never harvested from a motion's prose.
    inline = re.compile(r"\b(" + labels + r")\s*[:\-–]\s*", re.I)
    matches = list(inline.finditer(text))
    for index, match in enumerate(matches):
        segment = text[match.end(): matches[index + 1].start() if index + 1 < len(matches) else len(text)]
        segment = re.split(r"[.;]\s", segment, maxsplit=1)[0]
        names = _split_names(segment)
        if names:
            _add_votes(votes, names, _vote_value(match.group(1)))
        else:
            cleaned = segment.strip(" ,;:-\n")
            if re.search(r"\b(?:none|all\s+in\s+favor|unanimous|N/A)\b", cleaned, re.I):
                aggregates.append(f"{match.group(1)}: {cleaned}"[:200])
    # Names-first layout: a standalone label line follows the voting names.
    lines = [line.strip() for line in text.split("\n")]
    for number, line in enumerate(lines):
        standalone = re.fullmatch(r"(?i)(?:" + labels + r")\s*:?", line)
        if not standalone:
            continue
        previous_parts: list[str] = []
        for candidate in range(number - 1, max(-1, number - 5), -1):
            value = lines[candidate].strip()
            if not value:
                if previous_parts:
                    break
                continue
            if re.search(r"(?i)^(?:the\s+)?motion\s+(?:was\s+made|carried|passed|approved|adopted)\b", value):
                break
            if re.search(r"(?i)^approval\s+of\s+", value) or re.search(r"(?i)^\s*\d+(?:\.\w+)?\.?\s", value):
                break
            if re.search(r"(?i)\b(?:roll\s*call|vote)\b", value) and len(value) < 80:
                break
            previous_parts.insert(0, value)
        if previous_parts:
            _add_votes(votes, _split_names(" ".join(previous_parts)), _vote_value(line.rstrip(":")))
    # Tally-plus-parenthetical-names layout:
    # "VOTE: 2 - Aye, 7 - Nay (Guardiola, Teter, ...)".
    for match in re.finditer(r"(?i)\b(\d+)\s*[-–]\s*(AYE|NAY)S?\s*\(([^)]{2,300})\)", text):
        value = "Aye" if match.group(2).lower().startswith("aye") else "Nay"
        _add_votes(votes, _split_names(match.group(3)), value)
    for match in re.finditer(r"(?i)\b(\d+)\s*[-–]\s*(AYE|NAY)S?\b", text):
        aggregates.append(f"{match.group(1)} {match.group(2).capitalize()}")
    for match in _AGGREGATE.finditer(text):
        aggregates.append(match.group(0))
    # De-duplicate while preserving order.
    seen = set()
    unique = []
    for vote in votes:
        key = (vote["normalized_name"], vote["value"])
        if key not in seen:
            seen.add(key)
            unique.append(vote)
    return unique, list(dict.fromkeys(aggregates))[:10]

def _action_for(text: str) -> tuple[str | None, str | None]:
    """Return (action, outcome) only from recorded action wording."""
    if _MINUTES_APPROVAL.search(text) and not re.search(r"camera|flock|axon|surveillance|drone|alpr|facial|shotspotter", text, re.I):
        return None, None
    if _FAILURE.search(text) or re.search(r"\b(?:does\s+not\s+pass|did\s+not\s+pass|motion\s+fails?|failed\s+for\s+lack)\b", text, re.I):
        return "failed", "failed"
    table_motion = _TABLE_MOTION.search(text)
    if table_motion:
        return "tabled", "tabled"
    if _TABLE.search(text):
        return "tabled", "tabled"
    if _MOTION_RESULT.search(text):
        verb = re.search(r"\b(approve|authorize|award|ratify|renew|accept|enter\s+into|execute)\b", text, re.I)
        return (verb.group(1).lower().replace(" ", "_") if verb else "approved"), "approved"
    match = _APPROVED.search(text)
    if match:
        value = re.sub(r"\s+", "_", match.group(1).lower())
        return value, "approved"
    return None, None


def _mover(text: str, patterns: list[re.Pattern]) -> str | None:
    for pattern in patterns:
        match = pattern.search(text)
        if match:
            _, name = _clean_name(match.group(1))
            if _looks_like_name(name):
                return name
    return None


def _is_consent_context(blocks: list[dict], index: int) -> bool:
    """Find the most recent agenda heading and whether it is consent."""
    headings = re.compile(
        r"^(?:[A-Z0-9]+[.)]\s*)?(consent\s+agenda|consent\s+items|approval\s+of\s+consent\s+agenda|"
        r"action\s+items|new\s+business|old\s+business|unfinished\s+business|regular\s+agenda|"
        r"discussion\s+items|public\s+comment|reports?|personnel|adjournment|approval\s+of\s+(?:the\s+)?agenda|approval\s+of\s+(?:the\s+)?minutes)\b", re.I)
    for block in reversed(blocks[max(0, index - 30): index + 1]):
        text = block["text"].strip()
        if headings.search(text) and len(text) <= 160:
            return bool(re.search(r"consent", text, re.I))
    return False


_ITEM_HEADING = re.compile(
    r"^\s*(?:(?:Ord|Res|Resolution|Ordinance|NCB|Pres|Item|Z)\s*[A-Z]?\d[\w.-]*|"
    r"\d+(?:\.[A-Za-z0-9]+)+\.?\s*\S|\d+[a-z]?\.\s*\S|\d+\)\s*\S|[A-Z]\.\s*\S|\d+\.\s*\S|"
    r"(?:consent\s+agenda|action\s+items|new\s+business|old\s+business|unfinished\s+business|"
    r"regular\s+agenda|discussion\s+items|public\s+comment|reports?|personnel|adjournment|"
    r"approval\s+of\s+(?:the\s+)?(?:agenda|minutes|consent\s+agenda)))\b", re.I)
_SECTION_HEADING = re.compile(
    r"^\s*(?:(?:[A-Z0-9]+[.)]\s*)?(?:consent\s+agenda|consent\s+items|action\s+items|"
    r"new\s+business|old\s+business|unfinished\s+business|regular\s+agenda|discussion\s+items|"
    r"public\s+comment|reports?|personnel|adjournment|approval\s+of\s+(?:the\s+)?(?:agenda|minutes)))\b", re.I)


def _is_item_heading(text: str) -> bool:
    value = text.strip()
    if len(value) > 220:
        return False
    if not _ITEM_HEADING.match(value):
        return False
    # A line of ordinary prose that happens to be uppercase or starts with a
    # number is not useful as an item boundary unless it is short and heading-like.
    return not value.endswith((",", "or", "and", "the", "of", "to"))


def _window_bounds(blocks: list[dict], index: int) -> tuple[int, int]:
    start = max(0, index - 4)
    heading_start = None
    for candidate in range(index, max(-1, index - 25), -1):
        if _is_item_heading(blocks[candidate]["text"]):
            heading_start = candidate
            break
    if heading_start is not None:
        start = heading_start
    # Locate an enclosing consent section and include its block motion/vote
    # when that vote appears before the individual consent items.
    consent_heading = None
    for candidate in range(index, max(-1, index - 90), -1):
        text = blocks[candidate]["text"]
        if re.search(r"\b(?:action\s+items|new\s+business|old\s+business|unfinished\s+business|regular\s+agenda)\b",
                     text, re.I) and _is_item_heading(text) and candidate < index:
            break
        if re.search(r"\bconsent\s+(?:agenda|items)\b", text, re.I):
            consent_heading = candidate
            break
    if consent_heading is not None:
        start = min(start, consent_heading)
        for candidate in range(consent_heading, index + 1):
            if re.search(r"\bapproval\s+of\s+(?:the\s+)?consent\s+agenda\b", blocks[candidate]["text"], re.I):
                start = candidate
    end = min(len(blocks), index + 15)
    for candidate in range(index + 1, min(len(blocks), index + 80)):
        if _is_item_heading(blocks[candidate]["text"]):
            end = candidate
            break
    return start, max(end, index + 1)


def _window(blocks: list[dict], index: int) -> list[dict]:
    start, end = _window_bounds(blocks, index)
    return blocks[start:end]


def _window_key(blocks: list[dict], index: int) -> tuple[int, int]:
    return _window_bounds(blocks, index)


def _window_locator(window: list[dict]) -> str:
    if not window:
        return "document"
    first, last = window[0], window[-1]
    if first is last:
        return first.get("locator", "document")
    if first.get("locator") == last.get("locator"):
        return first.get("locator", "document")
    return f"{first.get('locator', 'document')} to {last.get('locator', 'document')}"


@dataclass
class ScreeningResult:
    decisions: list[dict] = field(default_factory=list)
    mentions: list[dict] = field(default_factory=list)
    document_signals: list[str] = field(default_factory=list)
    pages_with_text: list[int] = field(default_factory=list)


def _window(blocks: list[dict], index: int) -> list[dict]:
    start = max(0, index - 1)
    stop = _block_boundary(blocks, index, min(len(blocks), index + 4))
    # Also honor a boundary immediately before the term block.
    return blocks[start:stop]


_MOTION_START = re.compile(
    r"^\s*(?:a\s+)?motion\s+(?:was\s+made|by|to)\b|^\s*motion\s*[:\-]|^\s*moved\s+by\b", re.I)


def _motion_segments(window: list[dict]) -> list[tuple[int, int]]:
    starts = [index for index, block in enumerate(window) if _MOTION_START.search(block["text"])]
    return [(start, starts[pos + 1] if pos + 1 < len(starts) else len(window))
            for pos, start in enumerate(starts)]


def _segment_quote(window: list[dict], start: int, end: int, prefix_end: int | None = None) -> tuple[str, str, str]:
    quote = " ".join(block["text"] for block in window[start:end]).strip()
    locator = _window_locator(window[start:end])
    if prefix_end is None or prefix_end <= 0:
        context_quote, context_locator = "", ""
    else:
        context_quote = " ".join(block["text"] for block in window[:prefix_end]).strip()
        context_locator = _window_locator(window[:prefix_end])
    return quote, locator, context_quote, context_locator


def _decision_from_segment(window: list[dict], start: int, end: int, prefix_end: int,
                           signals: list[str], signal_contexts: list[dict], body_id: str,
                           meeting_id: str, document_url: str, document_sha: str,
                           decision_date: str | None, is_consent: bool,
                           action_override: tuple[str, str] | None = None) -> dict | None:
    quote, locator, context_quote, context_locator = _segment_quote(window, start, end, prefix_end)
    if not quote:
        return None
    context_text = " ".join(block["text"] for block in window[:prefix_end]) if prefix_end else ""
    action, outcome = action_override or _action_for(quote)
    if action is None:
        return None
    signals_key = ",".join(signals)
    # Vote labels in a consent block are block context, not the item's vote.
    vote_text = "\n".join(block["text"] for block in window[start:end])
    votes, aggregates = parse_votes(vote_text)
    scope = "not_established"
    if votes:
        scope = "consent_block" if is_consent else "item"
    elif aggregates:
        scope = "aggregate_only"
    if outcome == "failed" and votes:
        scope = "consent_block" if is_consent else "item"
    # Technology and action must be bound at the item/motion level. A random
    # security clause inside an unrelated contract must stay a mention. The one
    # exception is a genuine consent-block approval of a list of items, where
    # the block motion precedes the item that names the technology.
    if not signals_in(quote) and not signals_in(context_text):
        if not (is_consent and scope == "consent_block" and re.search(r"\bconsent\b", quote, re.I)):
            return None
    title_verb = {
        "approved": "Approved", "authorized": "Authorized", "awarded": "Awarded",
        "ratified": "Ratified", "renewed": "Renewed", "accepted": "Accepted",
        "entered_into": "Entered into agreement", "executed": "Executed",
        "failed": "Failed motion", "tabled": "Tabled", "denied": "Denied",
    }.get(action, "Recorded action")
    title = f"{title_verb}: {', '.join(signals)}"
    moved_by = _mover(quote, _MOVED_BY)
    seconded_by = _mover(quote, _SECONDED)
    contract_link = "not_established"
    if _CONTRACT.search(quote + " " + context_text) and outcome == "approved":
        contract_link = "source_states_contract_or_award_with_approved_action"
    elif _CONTRACT.search(quote + " " + context_text):
        contract_link = "contract_mentioned; action_not_established"
    signal_text = " ".join(item.get("quote", "") for item in signal_contexts)
    flags = privacy_flags(quote + " " + context_quote + " " + signal_text)
    ident = stable_id("decision", body_id, document_sha, decision_date or "", action, signals_key,
                      re.sub(r"\s+", " ", quote).strip()[:150],
                      re.sub(r"\s+", " ", context_quote).strip()[:100])
    return {
        "id": ident, "body_id": body_id, "meeting_id": meeting_id,
        "document_url": document_url, "document_sha256": document_sha,
        "decision_date": decision_date, "title": title,
        "signals": signals, "action": action, "outcome": outcome,
        "vote_scope": scope, "aggregate_outcome": "; ".join(aggregates)[:300] or None,
        "contract_link": contract_link,
        "moved_by": moved_by, "seconded_by": seconded_by,
        "evidence_quote": None if flags else quote, "quote_sha256": None,
        "item_context_quote": None if flags else context_quote,
        "item_context_locator": context_locator or None,
        "signal_contexts": [] if flags else signal_contexts,
        "evidence_locator": locator,
        "evidence_page": window[start].get("page"),
        "evidence_block": window[start].get("block"),
        "privacy_state": "withheld_personal_information" if flags else "clear",
        "privacy_flags": flags,
        "votes": [dict(vote, scope=scope) for vote in votes],
        "extraction_version": EXTRACT_VERSION,
        "gaps": _gaps(action, outcome, scope, votes, aggregates, contract_link, flags),
    }


def screen_blocks(blocks: list[dict], *, body_id: str, meeting_id: str, document_url: str,
                  document_sha: str, decision_date: str | None) -> ScreeningResult:
    result = ScreeningResult()
    seen_decisions: dict[str, dict] = {}
    seen_mentions: dict[str, dict] = {}
    groups: dict[tuple[int, int], dict[str, Any]] = {}
    for index, block in enumerate(blocks):
        signals = signals_in(block["text"])
        if not signals:
            continue
        result.document_signals = sorted(set(result.document_signals + signals))
        if block.get("page") is not None:
            result.pages_with_text.append(block["page"])
        key = _window_key(blocks, index)
        group = groups.setdefault(key, {"signals": set(), "anchor": index, "signal_blocks": []})
        group["signals"].update(signals)
        group["signal_blocks"].append({"quote": block["text"], "locator": block.get("locator", "document"),
                                       "page": block.get("page"), "block": block.get("block")})
    for (start_index, end_index), group in groups.items():
        window = blocks[start_index:end_index]
        if not window:
            continue
        signals = sorted(group["signals"])
        signal_contexts = group["signal_blocks"][:4]
        anchor = blocks[group["anchor"]]
        is_consent = _is_consent_context(blocks, group["anchor"]) or any(
            re.search(r"\bconsent\s+agenda\b", block["text"], re.I) for block in window)
        decisions: list[dict] = []
        segments = _motion_segments(window)
        if segments:
            first_motion = segments[0][0]
            for seg_start, seg_end in segments:
                decision = _decision_from_segment(
                    window, seg_start, seg_end, first_motion, signals, signal_contexts,
                    body_id, meeting_id, document_url, document_sha, decision_date, is_consent,
                )
                if decision:
                    decisions.append(decision)
        if not decisions:
            fallback_text = " ".join(block["text"] for block in window)
            bound_action = None
            for sentence in split_sentences(fallback_text):
                if signals_in(sentence):
                    candidate = _action_for(sentence)
                    if candidate[0] is not None:
                        bound_action = candidate
                        break
            if bound_action is not None:
                decision = _decision_from_segment(
                    window, 0, len(window), 0, signals, signal_contexts, body_id, meeting_id,
                    document_url, document_sha, decision_date, is_consent,
                    action_override=bound_action,
                )
                if decision:
                    decisions.append(decision)
        if not decisions:
            quote = " ".join(block["text"] for block in window).strip()
            if len(quote) > 4000:
                quote = quote[:4000].rsplit(" ", 1)[0]
            flags = privacy_flags(quote)
            key = stable_id("mention", body_id, document_sha, str(anchor.get("page")),
                            str(anchor.get("block")), ",".join(signals))
            if key not in seen_mentions:
                seen_mentions[key] = {
                    "id": key, "body_id": body_id, "meeting_id": meeting_id,
                    "document_url": document_url, "document_sha256": document_sha,
                    "quote": None if flags else quote,
                    "signals": signals, "locator": _window_locator(window),
                    "page": anchor.get("page"), "block": anchor.get("block"),
                    "privacy_state": "withheld_personal_information" if flags else "clear",
                    "privacy_flags": flags,
                }
            continue
        for entry in decisions:
            seen_decisions[entry["id"]] = entry
    result.decisions = list(seen_decisions.values())
    result.mentions = list(seen_mentions.values())
    return result

def _gaps(action: str | None, outcome: str | None, scope: str, votes: list[dict],
          aggregates: list[str], contract_link: str, flags: list[str]) -> list[str]:
    gaps: list[str] = []
    if scope == "not_established":
        gaps.append("individual vote not established by this passage")
    if scope == "consent_block":
        gaps.append("consent-block roll call; individual item vote is not established")
    if scope == "aggregate_only":
        gaps.append("aggregate outcome only; no named individual positions")
    if not votes and not aggregates:
        gaps.append("roll-call or aggregate outcome not established")
    if contract_link == "not_established":
        gaps.append("contract or award execution not established")
    if outcome == "approved":
        gaps.append("approval recorded; payment, execution and deployment are not established")
    if flags:
        gaps.append("passage contains personal contact or address data and was withheld from public copy")
    return gaps


def attach_official_records(decisions: list[dict], body_id: str) -> list[dict]:
    """Build stable jurisdiction-specific official records for named roles."""
    officials: dict[tuple[str, str], dict] = {}
    for decision in decisions:
        for role, name in (("moved motion", decision.get("moved_by")), ("seconded motion", decision.get("seconded_by"))):
            if not name:
                continue
            _, clean = _clean_name(name)
            normalized = clean.lower()
            ident = stable_id("official", body_id, normalized)
            key = (normalized, role)
            officials.setdefault(key, {
                "id": ident, "body_id": body_id, "name": clean, "normalized_name": normalized,
                "role": role, "role_basis": "role recorded in the same source passage",
                "source_url": decision["document_url"], "source_sha256": decision["document_sha256"],
                "evidence_locator": decision["evidence_locator"], "term": "not_established",
            })
        for vote in decision.get("votes", []):
            key = (vote["normalized_name"], "recorded vote")
            officials.setdefault(key, {
                "id": stable_id("official", body_id, vote["normalized_name"]),
                "body_id": body_id, "name": vote["name"], "normalized_name": vote["normalized_name"],
                "role": f"recorded vote: {vote['value']}",
                "role_basis": "position recorded in the same source passage",
                "source_url": decision["document_url"], "source_sha256": decision["document_sha256"],
                "evidence_locator": decision["evidence_locator"], "term": "not_established",
            })
    return list(officials.values())
