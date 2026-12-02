# First measured lookback — tractable-source shortlist and blockers

Date: 2026-12-02. Artifact:
[`data/colorado-inventory/lookback-shortlist.json`](../data/colorado-inventory/lookback-shortlist.json)
(schema `pnull-lookback-shortlist-v1`), built by
`scripts/co_inventory_statewide/build_lookback_shortlist.py` from already-collected
evidence. No new fetch, archive, screening or coverage claim is made here.

## Result

| Measure | Value |
|---|---:|
| Candidate record sources (board likely-index + school verified) | **28** |
| Board candidates | 23 |
| School candidates | 5 |
| **Permitted sources** | **0** |
| Owner reviews needed for all | 28 |
| Bodies one shared-tenant review could unlock | 5 (`ccdhhdb.colorado.gov`) |
| Already-reviewed release endpoints (not meeting indexes) | 12 |
| Measured body-months | **0** |
| Completed body lookbacks | **0** |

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
[board review packet](colorado-board-records-review-and-triage.md) and the five
verified school sources from the [school audit](colorado-school-records-audit.md).
Each row keeps its body bindings, evidence digest, shape and the exact blocker.

## Owner actions that unlock the most work

1. Record **one** source review for the shared `ccdhhdb.colorado.gov` tenant
   (five bodies) or the three-source CODOT group; this starts the first measured
   interval.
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
