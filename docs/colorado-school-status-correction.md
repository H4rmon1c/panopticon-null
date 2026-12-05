# School status correction — integration-ready table

Date: 2026-12-02. Corrects the 2026-12-01 audit where four district-year
calendars and one blocked board page were described as “verified” school
records indexes.

## Previously “verified” entries

| Body ID | District | Source type | Official binding evidence | Meeting-index status | Observation date |
|---|---|---|---|---|---|
| `us-co-school-0804230` | Gilpin County RE-1 | district-year calendar (`/351560_2`) | official district host, HTTP 200, page digest in audit | **none** — calendar, not board index | 2026-12-01 |
| `us-co-school-0806060` | Peyton 23 JT | district calendar (`/page/district-calendar`) | official district host, HTTP 200, page digest | **none** — calendar, not board index | 2026-12-01 |
| `us-co-school-0806210` | Ridgway R-2 | district calendar (`/page/district-calendar`) | official district host, HTTP 200, page digest | **none** — calendar, not board index | 2026-12-01 |
| `us-co-school-0805910` | South Routt RE 3 | events calendar (`/calendar`) | official district host, HTTP 200, page digest | **none** — calendar, not board index | 2026-12-01 |
| `us-co-school-0805610` | Meeker RE1 | board-agenda page | official host returned a **client challenge** (3 KB) | **blocked** — no index observed | 2026-12-01 |

No body in this table has a captured document or a screened interval.

## Dolores RE-4a advances beyond the zero-index baseline

| Item | Value |
|---|---|
| Body | `us-co-school-0803390` |
| Source type | official board archive (current + prior-year archive pages) |
| Binding | both pages on `doloresschools.org`, HTTP 200, robots allows the board paths |
| Meeting-index status | **enumerated, unscreened** |
| Indexed meetings | **45** (prior 53-meeting parse corrected) |
| Interval | 2024-12-04 … 2026-11-09 |
| Documents observed | 41 agendas, 18 minutes, 14 with both |
| Cancellation | 2025-09-08 Regular, struck through on archive |
| Missing regular months | 2025-09, 2025-11, 2026-08 (not July-excluded) |
| Window edges | 2024-12-01…12-03 and 2026-11-10…12-01 not indexed |
| Capture / screening | **0 / 0** — source review not recorded |

**January 2025 is not a gap.** January 13, 2025 is a Regular meeting; the earlier
parser misclassified it as “Other” because the archive text says “Board
Meeting”. The November 20, 2026 entry is a holiday party, not a meeting, and is
now excluded. September 8, 2025 is a scheduled Regular meeting marked cancelled.
The corrected fixture is `fixtures/co-inventory/statewide/school-enumeration-dolores.json`.

## Batch 2 — four districts

| Body ID | District | Status | Observed in window | Limit / gap |
|---|---|---|---|---|
| `us-co-school-0805190` | Lake County R-1 | **enumerated partial** | 35 meetings, 2025-07-21…2026-11-30; 17 agendas, 34 packets, 18 minutes | page has no prior-year archive; official media API recovers 2025-07-21 onward; 2024-12-01…2025-07-20 missing |
| `us-co-school-0803180` | Cripple Creek-Victor RE-1 | **enumerated, edges missing** | 32 meetings 2024-12-02…2026-11-02; 19 agendas, 21 minutes, 20 packets | official media API recovered 77 PDFs; edges 2024-12-01 and 2026-11-03…12-01 missing |
| `us-co-school-0804650` | Hoehne Reorganized 3 | **blocked external robots** | 61 agenda links observed on the official page | `files.smartsites.parentsquare.com` disallows `/`; no document fetched |
| `us-co-school-0802310` | Ault-Highland RE-9 | **events only, no archive** | 5 board-event listings Jul–Nov 2026 on `https://weldre9.org/` | www board pages 403; no agenda/minutes archive; events are not records |

Lake’s 35 meetings are index-level only; no document was captured or screened.

## Steamboat RE-2 — unbound lead

BoardBook tenant **1737** lists 27 meetings (2025-11-03…2026-11-09), but the
official district site returns **HTTP 403** and the `.k12.co.us` alternates do
not resolve, so the district-to-tenant binding is not established. It remains an
**unbound lead**, not a verified source.

## Stage distinctions

- **Observed link** — a URL appears on an official page (Lake, Hoehne, CCV).
- **Enumerated meeting** — a dated meeting is identified from an official index (Dolores, Lake, Steamboat).
- **Captured document** — bytes preserved with a receipt (none).
- **Screened document** — complete page/attachment coverage (none).

## Batch 3 — WordPress media adapter

Two more districts expose meeting archives through the same official WordPress media endpoint. Index-level only; none captured or screened.

| Body ID | District | Status | Meetings / interval | Documents |
|---|---|---|---|---|
| `us-co-school-0805370` | St Vrain Valley RE 1J | **enumerated, edges missing** | 58; 2024-12-11…2026-11-18 | 34 agendas, 55 minutes (112 PDFs in window) |
| `us-co-school-0806600` | Big Sandy 100J | **enumerated, edges missing** | 33; 2024-12-13…2026-08-05 | 33 minutes only |

Missing edges: St Vrain `2024-12-01…12-10`, `2026-11-19…12-01`; Big Sandy `2024-12-01…12-12`, `2026-08-06…12-01`. Both use official board pages plus same-host `wp-json/wp/v2/media`; no source review, no capture.
