"""Re-verify official Legistar API action and roll-call evidence.

The public research snapshot is used only as a lead list. Every action, meeting
item, roll call, and consent block is re-fetched from the official Legistar API,
digest-bound, and reclassified. It is not copied from the lead record. The
adapter captures only public JSON API responses and writes no human authority.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import AUTOMATION_ACTOR, EXTRACT_VERSION, POLICY_VERSION
from .fetching import Fetcher, PolicyBlocked
from .screen import privacy_flags, signals_in
from .store import (
    add_failure, digest, ensure_body, ensure_source, json_dump, put_artifact,
    stable_id, utcnow,
)

LEGISTAR_HOST = "webapi.legistar.com"
ACTION_KEYS = (
    "MatterHistoryId", "MatterHistoryEventId", "MatterHistoryActionDate",
    "MatterHistoryActionDateString", "MatterHistoryActionName",
    "MatterHistoryPassedFlag", "MatterHistoryPassedFlagName",
    "MatterHistoryConsent", "MatterHistoryActionBodyName",
)
VOTE_VALUES = {
    "aye": "Aye", "ayes": "Aye", "yes": "Yes", "no": "No", "noes": "No",
    "nay": "Nay", "nays": "Nay", "abstain": "Abstain", "abstained": "Abstain",
    "absent": "Absent", "recused": "Recused",
}


def _kind(body_id: str) -> str:
    if body_id.startswith("us-co-county-"):
        return "county"
    if body_id.startswith("us-co-place-"):
        return "municipality"
    if body_id.startswith("us-co-school-"):
        return "school_district"
    return "public_body"


def _api_url(url: str, client: str, pattern: str) -> bool:
    if not isinstance(url, str) or any(ord(c) < 32 for c in url) or len(url) > 4000:
        return False
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    return (parsed.scheme == "https" and parsed.hostname == LEGISTAR_HOST
            and parsed.port in (None, 443) and not parsed.username and not parsed.password
            and re.fullmatch(pattern.format(client=re.escape(client)), parsed.path) is not None)


def _client(url: str) -> str | None:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    if parsed.scheme != "https" or parsed.hostname != LEGISTAR_HOST:
        return None
    match = re.fullmatch(r"/v1/([A-Za-z0-9_-]{1,80})/(?:Matters|Events|EventItems)(?:/.*)?", parsed.path)
    return match.group(1).lower() if match else None


def _record_failure(conn, *, client, body_id, target, error, retryable=True):
    add_failure(conn, source_id=f"legistar-api-{client}", body_id=body_id, stage="legistar_api",
                target=target, error=error[:800], retryable=retryable)


def _policy(conn: sqlite3.Connection, fetcher: Fetcher, client: str, body_id: str, body_name: str,
            records: list[dict[str, Any]]) -> bool:
    """Record an automated source-policy check for the official API endpoints."""
    source_id = f"legistar-api-{client}"
    api_base = f"https://{LEGISTAR_HOST}/v1/{client}/"
    source = {
        "source_id": source_id, "body_id": body_id, "name": f"{body_name} Legistar public API",
        "adapter": "legistar_api", "pages": [api_base], "doc_prefixes": [],
        "target_start": "2024-12-01", "target_end": "2026-12-01",
        "basis": "Official Legistar public API endpoints that the existing public research snapshot already links to each named body.",
    }
    ensure_body(conn, {"body_id": body_id, "name": body_name, "kind": _kind(body_id),
                       "website": api_base,
                       "provenance": {"coverage_source": source_id,
                                      "basis": "public research snapshot action URLs; refetched here"}})
    ensure_source(conn, source)
    try:
        robots = fetcher.robots(LEGISTAR_HOST)
        if robots.status not in (200, 404):
            raise PolicyBlocked(f"robots.txt returned HTTP {robots.status}")
        if not fetcher.allowed(api_base):
            raise PolicyBlocked("robots.txt disallows the official API base path")
    except PolicyBlocked as error:
        _record_failure(conn, client=client, body_id=body_id, target=api_base, error=str(error),
                        retryable=True)
        ident = stable_id("policy", source_id, utcnow(), "blocked")
        conn.execute(
            """INSERT INTO policy_checks(id,source_id,checked_at,actor,policy_version,decision,reasons_json,
                   limitations_json,checks_json,config_digest) VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (ident, source_id, utcnow(), AUTOMATION_ACTOR, POLICY_VERSION, "blocked",
             json_dump([str(error)]), json_dump(["the official API host did not permit retrieval under the recorded automated check"]),
             json_dump({"api_base": api_base, "client": client}), digest(json_dump(source))),
        )
        return False
    reasons = [
        "official public Legistar API URLs re-fetched from the published research lead list",
        "HTTPS host and client path scope checked",
        "robots.txt absent (HTTP 404); no robots restriction was available" if robots.status == 404
        else "preserved robots.txt allows the API base path",
    ]
    limitations = [
        "robots.txt was absent; the automated policy records the limitation rather than inventing human permission" if robots.status == 404
        else "robots.txt rules were applied",
        "Legistar is a vendor-hosted official service; the client code is pinned to the named public body and the API is public",
        "no human terms review was performed",
    ]
    ident = stable_id("policy", source_id, utcnow(), "allowed")
    checks = {
        "robots": {"host": LEGISTAR_HOST, "url": robots.url, "status": robots.status,
                   "sha256": digest(robots.body)},
        "api_base": api_base,
        "client": client,
        "official_lead_count": len(records),
    }
    conn.execute(
        """INSERT INTO policy_checks(id,source_id,checked_at,actor,policy_version,decision,reasons_json,
               limitations_json,checks_json,config_digest) VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (ident, source_id, utcnow(), AUTOMATION_ACTOR, POLICY_VERSION, "allowed",
         json_dump(reasons), json_dump(limitations), json_dump(checks), digest(json_dump(source))),
    )
    return True


def _fetch_json(conn: sqlite3.Connection, root: Path, fetcher: Fetcher, client: str, body_id: str,
                url: str, pattern: str) -> tuple[Any, dict[str, Any]]:
    if not _api_url(url, client, pattern):
        raise ValueError("URL is outside the official client API path")
    body, receipt, _ = fetcher.fetch(url, maximum=4 * 1024 * 1024, kind="legistar_api",
                                     allowed_hosts={LEGISTAR_HOST})
    if int(receipt.get("status", 0)) != 200:
        raise ValueError(f"official API returned HTTP {receipt.get('status')}")
    try:
        data = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("official API returned invalid JSON") from error
    sha = put_artifact(conn, root, body, receipt)
    return data, {"url": url, "sha256": sha, "retrieved_at": receipt.get("retrieved_at")}


def _history_locator(locator: str) -> int:
    match = re.fullmatch(r"\$\[(\d+)\]", locator or "")
    if not match:
        raise ValueError("history locator is not an exact array index")
    return int(match.group(1))


def _scope_and_votes(conn, root, fetcher, client, body_id, histories, index, history, event,
                     history_id, item, votes, action) -> tuple[str, dict | None]:
    ids = {row.get("VoteEventItemId") for row in votes if isinstance(row, dict)
           and type(row.get("VoteEventItemId")) is int}
    if ids == {history_id}:
        scope = "consent_designated_item" if history.get("MatterHistoryConsent") == 1 else "item"
        if history.get("MatterHistoryConsent") not in (0, 1):
            scope = "not_established"
        return scope, None
    if len(ids) == 1 and history.get("MatterHistoryConsent") == 1:
        block = next(iter(ids))
        block_url = f"https://{LEGISTAR_HOST}/v1/{client}/Events/{event}/EventItems/{block}"
        lead_url = action.get("block_url")
        if lead_url:
            if lead_url != block_url:
                raise ValueError("lead consent-block URL does not match fresh vote rows")
            block_url = lead_url
        item_data, receipt = _fetch_json(conn, root, fetcher, client, body_id, block_url,
                                         r"/v1/(?P<client>.+)/Events/\d+/EventItems/\d+")
        if (not isinstance(item_data, dict) or item_data.get("EventItemId") != block
                or item_data.get("EventItemEventId") != event
                or item_data.get("EventItemMatterId") is not None):
            raise ValueError("consent-block item does not match fresh vote rows")
        label = str(item_data.get("EventItemTitle") or "") + " " + str(item_data.get("EventItemActionName") or "")
        if not re.search(r"\bconsent\b", label, re.I):
            raise ValueError("block vote is not on a labelled consent item")
        return "consent_block", {"url": block_url, **receipt}
    return "not_established", None


def _decision_for_action(conn, root, fetcher, client, body_id, record, action, history,
                         index, history_meta, item, item_meta, votes, votes_meta, scope, block) -> dict | None:
    history_id = history.get("MatterHistoryId")
    date = str(history.get("MatterHistoryActionDate") or "")[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        date = None
    action_name = str(history.get("MatterHistoryActionName") or action.get("action") or "").strip()
    outcome_raw = str(history.get("MatterHistoryPassedFlagName") or "").strip()
    outcome = "failed" if "fail" in outcome_raw.lower() else (
        "passed" if "pass" in outcome_raw.lower() else "not_established")
    title = str(record.get("title") or "").strip()
    signals = signals_in(title)
    if not signals:
        signals = [str(signal) for signal in record.get("signals", [])][:8]
    if not signals:
        return None
    public_votes = []
    for vote_index, vote in enumerate(votes if scope != "not_established" else []):
        if not isinstance(vote, dict):
            continue
        name, value, person, vote_id = (vote.get("VotePersonName"), vote.get("VoteValueName"),
                                        vote.get("VotePersonId"), vote.get("VoteId"))
        normalized = str(value or "").strip().casefold()
        if (not isinstance(name, str) or not name.strip() or len(name) > 100
                or normalized not in VOTE_VALUES or type(person) is not int or person <= 0
                or type(vote_id) is not int or vote_id <= 0):
            continue
        public_votes.append({
            "name": name.strip(), "normalized_name": name.strip().lower(),
            "value": VOTE_VALUES[normalized], "scope": scope,
            "locator": f"$[{vote_index}]", "person_id": person, "vote_id": vote_id,
            "title": "recorded vote", "recorded": str(vote.get("VoteValueName") or ""),
        })
    if len({vote["normalized_name"] for vote in public_votes}) != len(public_votes):
        raise ValueError("duplicate recorded person in vote list")
    quote_obj = {key: history.get(key) for key in ACTION_KEYS if key in history}
    quote = json.dumps(quote_obj, sort_keys=True, ensure_ascii=False)
    evidence_chain = [
        {"role": "matter action history", **history_meta, "locator": f"$[{index}]"},
        {"role": "meeting item", **item_meta, "locator": "$"},
        {"role": "roll call", **votes_meta, "locator": "$"},
    ]
    if block:
        evidence_chain.append({"role": "consent-block item", **block, "locator": "$"})
    contract_link = "not_established"
    if outcome == "passed" and re.search(r"\b(contract|agreement|purchase|award|renewal|lease)\b", title, re.I):
        contract_link = "recorded action and matter title name a contract, agreement, purchase, award, renewal, or lease; execution is not established"
    gaps = ["structured official API record; the corresponding meeting minutes/agenda file was not captured by this adapter"]
    if scope == "not_established":
        gaps.append("individual vote not established by this API response")
    if scope == "consent_block":
        gaps.append("consent-block roll call; individual item vote is not established")
    if scope == "consent_designated_item":
        gaps.append("the source marks this item as consent; exact vote scope needs confirmation")
    if outcome == "failed":
        gaps.append("motion failed; this is not an approval")
    elif outcome == "passed":
        gaps.append("approval recorded; payment, execution, and deployment are not established")
    elif outcome == "not_established":
        gaps.append("outcome not established by the fresh API response")
    if not public_votes and scope in ("item", "consent_block", "consent_designated_item"):
        gaps.append("roll call contains no usable named positions")
    decision_id = stable_id("legistar-action", body_id, client, str(history_id), str(index),
                            record.get("file") or "", action_name)
    return {
        "id": decision_id, "body_id": body_id, "source_id": f"legistar-api-{client}",
        "meeting_id": None, "document_url": history_meta["url"],
        "document_sha256": history_meta["sha256"], "decision_date": date,
        "title": f"{action_name or 'Recorded action'}: {title}",
        "signals": signals, "action": action_name or "recorded_action", "outcome": outcome,
        "vote_scope": scope, "aggregate_outcome": None, "contract_link": contract_link,
        "matter_id": str(record.get("file") or "") or None,
        "evidence_quote": quote, "quote_sha256": None,
        "item_context_quote": None, "item_context_locator": None, "signal_contexts": [],
        "evidence_locator": f"$[{index}]", "evidence_page": None, "evidence_block": None,
        "privacy_state": "withheld_personal_information" if privacy_flags(quote) else "clear",
        "votes": public_votes, "extraction_version": EXTRACT_VERSION,
        "gaps": gaps, "evidence_chain": evidence_chain,
        "official_legistar": {
            "client": client, "matter_id": None, "history_id": history_id,
            "outcome_raw": outcome_raw, "scope_from_fresh_votes": scope,
            "lead_scope": action.get("vote_scope"),
        },
    }


def import_snapshot(conn: sqlite3.Connection, root: Path, fetcher: Fetcher,
                    snapshot_path: Path, limit: int = 200) -> dict[str, Any]:
    """Refetch and verify action/vote rows from the public research lead snapshot."""
    snapshot = json.loads(Path(snapshot_path).read_text(encoding="utf-8"))
    records = snapshot.get("records", [])
    if not isinstance(records, list):
        raise ValueError("research snapshot has no records array")
    grouped: dict[str, dict[str, Any]] = {}
    for record in records:
        actions = record.get("actions") or []
        if not actions:
            continue
        ref = record.get("jurisdiction_ref")
        if not isinstance(ref, str) or not ref:
            continue
        for action in actions:
            url = action.get("history_url")
            client = _client(url) if isinstance(url, str) else None
            if not client:
                continue
            group = grouped.setdefault(client, {"body_id": ref, "body_name": record.get("jurisdiction") or ref,
                                                "records": [], "actions": {}})
            if group["body_id"] != ref:
                raise ValueError(f"one Legistar client maps to multiple public bodies: {client}")
            group["records"].append(record)
            key = (url, action.get("history_locator"))
            group["actions"].setdefault(key, (record, action))
    counts = {"clients": len(grouped), "actions_seen": 0, "actions_verified": 0,
              "decisions": 0, "votes": 0, "failures": 0, "skipped_clients": []}
    remaining = limit
    from .commands import _store_decisions  # local import avoids a module cycle
    for client, group in sorted(grouped.items()):
        if remaining <= 0:
            break
        if not _policy(conn, fetcher, client, group["body_id"], group["body_name"], group["records"]):
            counts["skipped_clients"].append(client)
            continue
        for key, (record, action) in sorted(group["actions"].items()):
            if remaining <= 0:
                break
            remaining -= 1
            counts["actions_seen"] += 1
            history_url, history_locator = key
            try:
                if not _api_url(history_url, client, r"/v1/(?P<client>.+)/Matters/\d+/Histories"):
                    raise ValueError("history URL is outside the official client API path")
                histories, history_meta = _fetch_json(
                    conn, root, fetcher, client, group["body_id"], history_url,
                    r"/v1/(?P<client>.+)/Matters/\d+/Histories",
                )
                if not isinstance(histories, list):
                    raise ValueError("history response is not an array")
                index = _history_locator(history_locator)
                if index >= len(histories):
                    raise ValueError("history locator is outside the response array")
                history = histories[index]
                if not isinstance(history, dict):
                    raise ValueError("history row is not an object")
                # The lead locator can shift as a matter gains history rows.
                # Accept it only when the fresh row still matches the lead's
                # recorded action, date, and outcome; otherwise search for one
                # unambiguous equivalent row.
                def matches(row):
                    return (
                        isinstance(row, dict)
                        and str(row.get("MatterHistoryActionName") or "").strip().casefold()
                        == str(action.get("action") or "").strip().casefold()
                        and str(row.get("MatterHistoryPassedFlagName") or "").strip().casefold()
                        == str(action.get("outcome") or "").strip().casefold()
                        and str(row.get("MatterHistoryActionDate") or "")[:10] == str(action.get("date") or "")
                    )
                if not matches(history):
                    alternatives = [(number, row) for number, row in enumerate(histories) if matches(row)]
                    if len(alternatives) != 1:
                        raise ValueError("fresh history no longer matches the lead action")
                    index, history = alternatives[0]
                history_id = history.get("MatterHistoryId")
                event = history.get("MatterHistoryEventId")
                if type(history_id) is not int or type(event) is not int:
                    raise ValueError("history row does not identify a meeting item")
                item_url = action.get("item_url") or f"https://{LEGISTAR_HOST}/v1/{client}/Events/{event}/EventItems/{history_id}"
                item_data, item_meta = _fetch_json(
                    conn, root, fetcher, client, group["body_id"], item_url,
                    r"/v1/(?P<client>.+)/Events/\d+/EventItems/\d+",
                )
                if (not isinstance(item_data, dict) or item_data.get("EventItemId") != history_id
                        or item_data.get("EventItemEventId") != event
                        or item_data.get("EventItemMatterId") != history.get("MatterHistoryId")
                        or item_data.get("EventItemActionName") != history.get("MatterHistoryActionName")
                        or item_data.get("EventItemPassedFlag") != history.get("MatterHistoryPassedFlag")
                        or item_data.get("EventItemConsent") != history.get("MatterHistoryConsent")):
                    raise ValueError("meeting item and matter action are inconsistent")
                votes_url = action.get("votes_url") or f"https://{LEGISTAR_HOST}/v1/{client}/EventItems/{history_id}/Votes"
                votes_data, votes_meta = _fetch_json(
                    conn, root, fetcher, client, group["body_id"], votes_url,
                    r"/v1/(?P<client>.+)/EventItems/\d+/Votes",
                )
                if not isinstance(votes_data, list):
                    raise ValueError("votes response is not an array")
                scope, block = _scope_and_votes(
                    conn, root, fetcher, client, group["body_id"], histories, index, history,
                    event, history_id, item_data, votes_data, action,
                )
                decision = _decision_for_action(
                    conn, root, fetcher, client, group["body_id"], record, action, history, index,
                    history_meta, item_data, item_meta, votes_data, votes_meta, scope, block,
                )
                if decision is None:
                    continue
                _store_decisions(conn, decision, decision["decision_date"], "structured_api",
                                 decision["source_id"])
                counts["actions_verified"] += 1
                counts["decisions"] += 1
                counts["votes"] += len(decision["votes"])
            except (ValueError, PolicyBlocked, OSError, RuntimeError, KeyError, json.JSONDecodeError) as error:
                counts["failures"] += 1
                _record_failure(conn, client=client, body_id=group["body_id"],
                                target=key[0] or "legistar action", error=str(error), retryable=True)
                print(f"legistar {client}: skipped {key[0]} ({str(error)[:140]})", flush=True)
    return counts
