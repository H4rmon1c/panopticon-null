# First measured lookback — tractable-source shortlist and blockers

> **Automated successor (2026-12-16):** the blockers below record the state at 2026-12-02. The repository now uses an unattended, source-bound coverage pipeline (`scripts/co_inventory_statewide/collect_meeting_month.py`) with automated source-policy checks; no owner attestation is required. The historical shortlist is retained as a lead map, not as the current permission or coverage status. See `docs/colorado-automated-coverage.md`.

> **Update (2026-12-04):** the shortlist now includes all six enumerated school
> archives: Dolores RE-4a (45), Steamboat RE-2 (27, unbound tenant), Lake County R-1
> (35), Cripple Creek-Victor RE-1 (32), St Vrain Valley RE 1J (58), Big Sandy 100J
> (33) — **203 meetings enumerated, 0 captured, 0 screened**. Candidate sources rose
> 30 → 34 (23 board + 11 school: 4 calendars, 1 blocked page, 6 enumerations).
> The Steamboat row shares body id `us-co-school-0806210` with the Ridgway R-2
> calendar row; its binding is annotated as pending collector reconciliation.
> The table below is the dated 2026-12-02 record.

Date: 2026-12-02. Artifact:
[`data/colorado-inventory/lookback-shortlist.json`](../data/colorado-inventory/lookback-shortlist.json)
(schema `pnull-lookback-shortlist-v1`), built by
`scripts/co_inventory_statewide/build_lookback_shortlist.py` from already-collected
evidence. No new fetch, archive, screening or coverage claim is made here.

## Result

| Measure | Value |
|---|---:|
| Candidate record sources | **30** |
| Board content-verified indexes (not policy-reviewed) | 23 |
| School candidates | 7 |
| — school **board-meeting indexes** | **0** |
| — district-year calendars (not board indexes) | 4 |
| — blocked board pages | 1 |
| — bodies with meetings **enumerated** (not screened) | **2** (Dolores 45, Steamboat 27) |
| **Permitted sources** | **0** |
| Owner reviews needed for all | 30 |
| Bodies one shared-tenant review could unlock | 5 (`ccdhhdb.colorado.gov`) |
| Already-reviewed release endpoints (not meeting indexes) | 12 |
| Documents completely screened | **0** |
| Measured body-months / completed lookbacks | **0 / 0** |

**Correction:** the prior “5 verified school sources” figure conflated four
district-year calendars and one blocked board page with board-meeting indexes.
The four calendars are not meeting indexes; Meeker’s board page is a client
challenge. The first real school index enumeration is Dolores RE-4a (45 meetings,
2024-12-04…2026-11-09), followed by the partial Steamboat BoardBook list (27
meetings, 2025-11-03…2026-11-09). Neither is screened.

The target window is 2024-12-01 through 2026-12-01 (24 months). **No source may be
enumerated yet**: the 12 existing reviews cover exact release endpoints, not
meeting indexes, and every board/school index is content-verified only. The
largest single unlock is one review of the shared `ccdhhdb.colorado.gov` tenant
(five body bindings); the next is the CODOT group (Transportation Commission,
Transportation Investment Office, Aeronautical Board).

## Measurement protocol (ready to run after the first verified review)

For each permitted source: enumerate every meeting/entry date in the window;
reconcile cancellations, special meetings, missing packets, archived periods and
inaccessible attachments; record `body_months_covered`, the shortest
substantiated interval, `complete_interval`, and whether the result is a
qualifying decision, no qualifying decision, or incomplete. Motion, vote,
contract, spending and deployment stay distinct; screening only under the
evidence rules with the private capture store/OCR sandbox.

Artifact fields: `body_id`, `source_id`, `permitted_scope`, `observed_meetings`,
`meetings_in_window`, `cancelled_or_special`, `missing_packets`,
`inaccessible_attachments`, `earliest_meeting`, `latest_meeting`,
`body_months_covered`, `complete_interval`, `notes`.

## Candidates (ranked, all blocked on owner attestation)

The shortlist orders by official HTTPS host, likely-index shape, body count and
observed meeting links. It includes the 23 board likely-index sources from the
[board review packet](colorado-board-records-review-and-triage.md) and the seven
school entries (four calendars, one blocked page, two enumerations) from the
[school packets](colorado-school-review-packets.md).
Each row keeps its body bindings, evidence digest, shape and the exact blocker.

## Owner actions that unlock the most work

1. Record **one** source review for the enumerated **Dolores RE-4a** board
   scope first: 45 meetings are already enumerated, the host is official, robots
   allows the paths, and only the review blocks capture. The shared
   `ccdhhdb.colorado.gov` tenant (five bodies) is the next multi-body unlock, but
   each binding must be proven separately.
2. Provide the private capture store and OCR sandbox for document screening;
   without it a permitted index can be measured but not promoted.
3. Renew the 12 release-endpoint reviews before `2026-12-09T22:30:23Z`; that store
   is also needed to verify current validity.

## Reproduce

```sh
python3 scripts/co_inventory_statewide/build_lookback_shortlist.py
python3 scripts/co_inventory_statewide/build_lookback_shortlist.py --check
python3 scripts/co_inventory_statewide/test_lookback_shortlist.py
```
