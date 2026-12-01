# Governor’s Boards and Commissions Directory — reconciliation

Batch 4 of the statewide inventory. Follows the 34-body institutional inventory
and the 76-body executive/legislative/judicial additions.

Artifact: [`data/colorado-inventory/boards-directory.json`](../data/colorado-inventory/boards-directory.json)
Schema: `pnull-boards-directory-v1`
Register: [Governor’s Boards and Commissions Directory](https://www.colorado.gov/governor/boards-and-commissions-directory),
Office of the Governor, retrieved **2026-12-01**, page SHA-256
`sha256:1dad4834…fcf38` (full digest in the artifact), 88,108 bytes.

## Accounting — every listed row

| Measure | Count |
|---|---:|
| Raw directory rows | 258 |
| Repeated entries (article/word-order) | 3 |
| Excluded, non-state public bodies | 6 |
| **In-scope unique bodies** | **249** |
| Already represented in another class | 14 |
| **Newly represented bodies** | **235** |
| Unresolved rows | 0 |
| With an official link | 212 |
| Without an official link | 23 |
| Interstate/regional bodies | 8 |
| Parent department linked by official link host | 75 |
| Parent department linked by official page title | 5 |
| Parent department not established | 155 |
| Records indexes verified | 0 |
| Verified single meeting/record pages | 4 |
| Candidate meeting/records links (unverified) | 42 |
| Document candidates (not indexes) | 1 |
| Pages skipped by robots | 112 |
| Linked pages not audited | 0 |

The register is not a legal enumeration. It lists boards and commissions
requiring **gubernatorial appointment**, so elected boards are outside it:
CU Board of Regents, State Board of Education, Aims and Colorado Mountain
College district boards. Those are already documented elsewhere where known.

## Exclusions (6)

| Entry | Reason |
| --- | --- |
| Caring For Colorado Foundation Board of Directors | private foundation board |
| Humanities, Board of Directors | Colorado Humanities is a nonprofit corporation |
| Pinnacol Assurance | state-chartered workers’ compensation insurer; not established as a state public body by this register |
| FAIR Plan Association Board of Directors | private insurance association board |
| Selective Service System Local Boards | federal Selective Service System |
| Education Commission of the States | interstate nonprofit compact organization |

These are excluded with reasons, not silently dropped. If an owner decision
later establishes one as a Colorado public body, it can be re-admitted.

## Repeated entries (3)

- `Statewide Independent Living Council` vs `Independent Living Council, Statewide`
- `The Uninsured Employer Board` vs `Uninsured Employer Board`
- `State Veterinary Education Loan Repayment Council` vs `Veterinary Education Loan Repayment Council`

Each pair is one body. The second row is recorded as a duplicate, not a second
body.

## Overlaps with existing records (14)

Twelve higher-education governing boards, the Public Utilities Commission, the
Colorado Civil Rights Commission, and the Conservation Easement Oversight
Commission already have records; the directory rows are matched to their stable
IDs rather than duplicated. The remaining 235 bodies are new
`us-co-board-*` records.

## What this batch establishes — and what it does not

**Establishes:** an authoritative, dated, reproducible reconciliation of every
row in the Governor’s appointment directory; 235 new public-body identities;
official page links for 212 of them; stable IDs; **80 parent-department links**
— 75 derived from the official link host (DORA, CDHS, CDPHE, CDLE, CDHE, CDE, CDOT,


**Does not establish:**

- that these 258 entries are the complete universe of Colorado boards and
  commissions (the page itself says “almost 300”; elected boards are absent);
- a parent department for **155** bodies (the directory does not supply one;
  75 are linked only where the official link host is owned by a known department,
  and 5 only where the audited official page title names the department);
- that an official page is a meeting-records endpoint. The link is an official
  page, not a verified agenda/minutes index;
- that any board has a met or screened records window.

## Bounded records-index audit (212 pages, all linked pages audited)

Bounded batches fetched all **212 linked official board pages**, one request each
after a robots check. Result: **42 pages expose at least one
meeting/agenda/minutes link** (candidate index), **1 exposes only a meeting
document**, **53 expose no such link or were unreachable/non-HTML**, and
**112 were skipped by robots policy**. **0 linked pages remain unaudited**; 23
bodies have no official link in the register.

Each candidate was verified with one strongest official `.gov`/`.us` destination
fetch under the same robots, rate, and byte limits (64 MiB total, 1.5 MiB per
page, one second per host).

| Verification outcome | Count |
| --- | ---: |
| Verified meeting/records index | **0** |
| Verified single meeting/record page | **4** |
| Document candidate (meeting agenda PDF, not an index) | **1** |
| Index candidate could not be verified | **42** |
| — blocked by robots (fail closed) | 20 |
| — no official `.gov`/`.us` destination | 10 |
| — destination returned HTTP 403 | 4 |
| — page fetched but only keyword context | 8 |

Verified pages: the Colorado Aeronautical Board
[meeting minutes](https://www.codot.gov/programs/aeronautics/colorado-aeronautical-board/cab-meeting-minutes-1),
the Colorado Transportation Investment Office
[board agenda](https://www.codot.gov/programs/ctio/board-meetings/agenda), the
Colorado Natural Areas Council
[meeting page](https://cpw.state.co.us/committees/colorado-natural-areas-council/meetings/colorado-natural-areas-council-meeting-0),
and the Colorado Transportation Commission
[meeting materials](https://www.codot.gov/about/transportation-commission/meeting-agenda)
(HTTP 200, official HTML). They are single-record pages, not complete indexes, so
no date-window traversal is claimed.

The dominant blocker is robots policy: **112 of the 212** pages and 20 of the 42
candidate destinations returned a robots response the collector must not
override (mostly 403 to the collector's user agent, plus explicit disallow
rules). Those bodies currently have **no permitted automated records endpoint**
from this register; this is a source access limitation, not a no-record finding.
Twenty-six audited homepages were unreachable, two returned 404, and four
candidate destinations returned HTTP 403; eight fetched pages were keyword-only.

A keyword link is a **candidate**, not a verified endpoint. No page was archived,
no source policy was recorded for a collector run, and no meeting was screened.
The audit rows, endpoint URLs, HTTP results, page digests and redirect chains are
in [`fixtures/co-inventory/statewide/records-audit.json`](../fixtures/co-inventory/statewide/records-audit.json).

## Next executable batch

1. **Department linkage:** 75 are linked by official host and 5 by official page
   title; the remaining 155 need a departmental source (enabling act or
   department board list).
2. **Records endpoints:** every linked page is now audited; no permitted
   automated index was verified. Where robots policy blocks the collector, the
   block is recorded and the endpoint is left not established rather than
   bypassed. 23 bodies have no official link in this register and cannot be
   audited until a sourced link exists.
3. **Legislative hidden committees:** resolve the 18 names the committees page
   hides behind “Show all”, using an official per-session source.
4. **Authorities subset:** close DOLA `lgTypeId` classes once a code table is
   sourced, starting with regional transportation and intergovernmental bodies.

## Reproduce

```sh
python3 scripts/co_inventory_statewide/boards_directory.py
python3 scripts/co_inventory_statewide/boards_directory.py --check
python3 scripts/co_inventory_export/build_launch_inventory.py --check
```
