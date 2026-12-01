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
| Parent department not established | 160 |
| Records endpoints verified | 0 |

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
official page links for 212 of them; stable IDs; **75 parent-department links**
derived from the official link host (DORA, CDHS, CDPHE, CDLE, CDHE, CDE, CDOT,
DNR, DOLA, Treasury, Law, Agriculture, Public Safety); and a clear residual gap.

**Does not establish:**

- that these 258 entries are the complete universe of Colorado boards and
  commissions (the page itself says “almost 300”; elected boards are absent);
- a parent department for **160** bodies (the directory does not supply one;
  75 are linked only where the official link host is owned by a known department);
- that an official page is a meeting-records endpoint. The link is an official
  page, not a verified agenda/minutes index;
- that any board has a met or screened records window.

## Bounded records-index audit (110 pages)

Three bounded batches fetched 110 official pages, one request each after a robots
check. Result: **56 pages expose at least one meeting/agenda/minutes link**
(candidate index), **24 expose no such link** (6 unreachable or blocked),
**30 were skipped by robots**, **0 are verified records indexes**, and **102
linked pages plus 23 unlinked bodies are not audited**.

A keyword link is a **candidate**, not a verified endpoint. No page was archived,
no source policy was recorded for a collector run, and no meeting was screened.
The audit rows are in
[`fixtures/co-inventory/statewide/records-audit.json`](../fixtures/co-inventory/statewide/records-audit.json).

## Next executable batch

1. **Department linkage:** 75 are linked by official host; the remaining 160 need
   a departmental source (enabling act or department board list).
2. **Records endpoints:** audit the remaining 212 linked pages in bounded
   batches; verify candidate indexes, then bind the exact index URL with a
   tenant-safe policy; record `records_endpoint: not_established` otherwise.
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
