# School-district review packets — December 1, 2026

No school-district source currently has a recorded source review covering an
exact acquisition scope. Under the collection policy this blocks document
capture and screening, but not official index discovery. This note groups the
tractable school records sources and states exactly what is missing for each.

Branch: `co-school-collection`, based on `54dd883` (177/177 lead audit).

## Correction to the prior school audit

The four pages described as “verified meeting/records indexes” are **district or
school-year calendars**, not board-meeting indexes. Meeker RE1’s board page is a
client challenge. The truthful count is:

| Measure | Value |
|---|---:|
| Verified school **board-meeting** indexes | **0** |
| District-year calendar pages | 4 |
| Blocked single board page | 1 |
| School records source reviews | 0 |
| School documents captured / screened | 0 / 0 |
| School intervals measured | 0 |

## Packet A — Steamboat Springs RE-2 (BoardBook tenant 1737)

- Platform: BoardBook Premier, public organisation **1737**.
- Index: `https://meetings.boardbook.org/Public/Organization/1737`
  (HTTP 200, page SHA-256 in the fixture).
- Enumerated: **27 meetings** from **2025-11-03** to **2026-11-09**, including
  business, work-session, special, retreat, and convention entries.
- **Missing interval:** `2024-12-01` … `2025-11-02` is not exposed by the public
  list. That is an unavailable period, not “no meetings”.
- Binding gap: the district’s official website `https://www.steamboatschools.net/`
  is unreachable from this host, so there is no archived government link binding
  the vendor tenant.
- Missing prerequisite: a source review for the exact BoardBook paths and an
  official binding. With those, the collector can enumerate the missing months
  (if BoardBook exposes an archive view) and capture agendas/minutes/packets.

Fixture: `fixtures/co-inventory/statewide/school-enumeration-steamboat.json`
Validator: `python3 scripts/co_inventory_statewide/school_enumerate.py --check`.

## Packet B — Gilpin County RE-1 (official Google Drive archive)

- Official board page: `https://www.gilpin.k12.co.us/boardofeducation` (HTTP 200).
- Agendas: `https://www.gilpin.k12.co.us/85045_3` (HTTP 200), embedded folder
  `1ZmjDzszy-G6ULx-WwROauKbV8jEB7YgP`.
- Minutes: `https://www.gilpin.k12.co.us/85043_3` (HTTP 200), embedded folder
  `1O6oaaRzBF0UOlgcqH4qe0NlKJwbgzZV_`.
- **Blocker:** `https://drive.google.com/robots.txt` disallows `/` for `*`.
  Automated Drive access is not permitted under the repository policy.
- Missing prerequisite: owner-approved access method or an alternate official
  archive. Without it, even meeting enumeration is blocked.

## Packet C — Cloudflare / client-challenge group

Official pages currently return bot challenges or 403, so no index can be bound:

| District | Page | Result |
| --- | --- | --- |
| Boulder Valley | `bvsd.org/about/board-of-education/board-meetings` | 403 Cloudflare |
| Montrose County RE-1J | `mcsd.org/BoardMeetings.aspx` | 403 Cloudflare |
| Custer County C-1 | BOE agendas page | client challenge (3 KB) |
| Meeker RE1 | `/o/msdr/page/board-agenda` | client challenge (3 KB) |
| Peyton 23 JT | district calendar | client challenge (3 KB) |
| Ridgway R-2 | district calendar | client challenge (3 KB) |

Missing prerequisite: a browser-capable or owner-approved access path, plus a
source review. No host substitution is used.

## Packet D — 53 HTTP-only leads

53 of 177 leads publish only `http://`; the collector tried the same host’s
HTTPS origin once and recorded the failure. Missing prerequisite: a published
HTTPS endpoint or an owner decision to allow cleartext for that exact host.
No different host is substituted.

## Packet E — Dolores RE-4a (full 24-month index enumeration)

Official board pages, both 200, robots allows the paths:
- Current: `https://doloresschools.org/school-board/`
- Archive: `https://doloresschools.org/board-agenda-minutes/`

Enumerated **53 meetings** in 2024-12-01…2026-12-01: **41 agendas, 20 minutes,
18 with both**. Listed interval **2024-12-04…2026-11-20**. Missing intervals:
`2024-12-01…2024-12-03` and `2026-11-21…2026-12-01` (not exposed). The page
states regular meetings are the 2nd Monday excluding July; **2025-01 has no
regular meeting document** — a gap to investigate, not a no-meeting finding.

**Only the source review is missing.** Robots allows the board pages; the 120
document links are on the official district host. Once a review covers the
exact scope, capture/screening can proceed. Fixture:
`fixtures/co-inventory/statewide/school-enumeration-dolores.json`;
validator: `python3 scripts/co_inventory_statewide/school_enumerate.py --fixture fixtures/co-inventory/statewide/school-enumeration-dolores.json --check`.

## Platform and board-link scan

94 reachable school homepages were scanned once for platform links:

| Result | Count |
|---|---:|
| Google Drive links (robots `Disallow: /`) | 16 districts |
| Diligent Community portal (robots `Disallow: /`) | 1 district (Durango 9-R) |
| Board page links (non-platform) | 21 districts |
| No platform/board link | 56 districts |

Of the 21 linked board pages: 7 expose direct PDFs on an accessible district
host (Dolores 67 links, Hoehne 69, Big Sandy 14, Ault-Highland 4,
Cripple Creek-Victor 3, Lake County 1, Mountain Valley 1), 4 are platforms,
1 is blocked, and 9 expose no documents. These are the next enumeration
candidates; none has a source review.

## What the lead/operator must do

1. Record source reviews for the exact scopes above (Steamboat BoardBook first;
   Gilpin Drive only if an approved access method exists).
2. Provide an archived official link binding the Steamboat BoardBook tenant.
3. Decide the Cloudflare/Drive access path. Engineering cannot bypass either.
4. After review, the collector can enumerate the full 24-month window, capture
   documents with receipts, and screen pages. Until then no capture, no
   no-match, no interval is claimed.

## Next batch

BoardBook/BoardDocs tenant discovery among the 177 leads, prioritizing districts
whose official sites are reachable and whose tenant is bound by an official
page. Advance one district to document capture as soon as a review exists.
