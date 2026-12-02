# School-board official records endpoint audit — December 1, 2026

> **Correction (2026-12-01):** the five entries below recorded as
> `verified_index` / `verified_record_page` are **four district-year calendars
> and one blocked board page**, not board-meeting indexes. The truthful count of
> verified school **board-meeting** indexes is **0**. A later enumeration of
> Dolores RE-4a (53 meetings) and a partial Steamboat BoardBook list (27
> meetings) are index-level only and unscreened. See
> [school review packets](colorado-school-review-packets.md).


Partition: school-district meeting/records indexes, using the existing
reconciled roster in
[`configs/states/co-school-websites.v1.json`](../configs/states/co-school-websites.v1.json)
(178 mapped geography districts; 177 website leads; 1 without a lead).

Auditor: [`scripts/co_inventory_statewide/schools_records_audit.py`](../scripts/co_inventory_statewide/schools_records_audit.py).
Evidence: [`fixtures/co-inventory/statewide/school-records-audit.json`](../fixtures/co-inventory/statewide/school-records-audit.json).

## Method

Each district page is fetched once, after a robots check, under a per-page
(1.5 MiB), per-host (1 second), and batch (64 MiB) budget. Meeting/agenda/
minutes/calendar links are recorded as **candidates**. At most one strongest
official `.gov`/`.us` destination is fetched; a page is marked
`verified_index`/`verified_record_page` only when the fetched official HTML
shows meeting or dated-record evidence. A keyword link alone stays
`index_candidate` with an explicit cause.

`http://` leads from the older directory are tried once over the same host's
HTTPS origin; a failed upgrade is recorded as `skipped_http_only`. No different
host is substituted, no page is archived, no source review is recorded, and no
screening or coverage is claimed.

## All five bounded batches (177 districts)

| Outcome | Count |
| --- | ---: |
| Pages audited | **177 / 177** |
| Verified meeting/records index | **4** |
| Verified single meeting/record page | **1** |
| Unverified candidates | 7 |
| Robots-skipped | 11 |
| HTTP-only lead (no verified HTTPS page) | 53 |
| No meeting/records link or non-HTML | 82 |
| Unreachable | 19 |
| Remaining leads | 0 |

Verified index/record pages (HTTP 200, official HTML, meeting/calendar terms):
- Gilpin County RE-1 — [calendar](https://www.gilpin.k12.co.us/351560_2)
- South Routt RE 3 — [calendar](https://www.southroutt.k12.co.us/calendar)
- Peyton 23 JT — [district calendar](https://www.peyton.k12.co.us/page/district-calendar)
- Ridgway R-2 — [district calendar](https://www.ridgway.k12.co.us/page/district-calendar)
- Meeker RE1 — [board agenda page](https://www.meeker.k12.co.us/o/msdr/page/board-agenda) (single record page)

The dominant gaps are (a) 53 of 177 leads are still published only over
`http://` and the collector will not substitute a host, and (b) 82 official pages
expose no meeting/agenda/minutes link. Seven candidates could not be verified
(robots/HTTP context). No school-district date window is measured.

## Reproduce

```sh
python3 scripts/co_inventory_statewide/schools_records_audit.py --limit 30
python3 scripts/co_inventory_statewide/schools_records_audit.py --check
python3 scripts/co_inventory_statewide/test_schools_records_audit.py
```

No school district has a measured date window; the 24-month target is not
established and is not claimed.
