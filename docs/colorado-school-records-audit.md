# School-board official records endpoint audit — December 1, 2026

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

## First two bounded batches (60 districts)

| Outcome | Count |
| --- | ---: |
| Pages audited | **60** |
| Verified meeting/records index | 0 |
| Verified single meeting/record page | 0 |
| Unverified candidates | 2 |
| Robots-skipped | 2 |
| HTTP-only lead (no verified HTTPS page) | 31 |
| No meeting/records link or non-HTML | 23 |
| Unreachable | 2 |
| Remaining leads | 117 |

The dominant gaps are (a) 31/60 leads are still published only over `http://`
and the collector will not substitute a host, and (b) 23 official pages expose
no meeting/agenda/minutes link at all. The two candidates could not be verified
(robots/HTTP context), so no school-district records endpoint is bound yet.

## Reproduce

```sh
python3 scripts/co_inventory_statewide/schools_records_audit.py --limit 30
python3 scripts/co_inventory_statewide/schools_records_audit.py --check
python3 scripts/co_inventory_statewide/test_schools_records_audit.py
```

No school district has a measured date window; the 24-month target is not
established and is not claimed.
