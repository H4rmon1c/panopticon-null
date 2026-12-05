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

## Records-index audit (all 212 linked pages)

Four bounded batches fetched all 212 linked board pages, one request each after a
per-user-agent robots check:

| Result | Count |
|---|---:|
| Linked pages audited | 212 |
| Pages with meeting/agenda/minutes link **candidates** | **82** |
| Pages with no such link (13 unreachable/blocked) | 42 |
| Pages skipped by robots (`Disallow: /` for `*`) | **88** |
| **Verified records indexes** | **0** |
| Unlinked bodies still without any page | 23 |

The robots result is itself a finding: **88 of 212 official board pages disallow
crawling for the general user agent**, so they cannot be screened automatically
without an owner/legal decision. Candidate links are not verified indexes: no
page was archived, no source policy was recorded for a collector run, and no
meeting was screened. Audit rows:
[`fixtures/co-inventory/statewide/records-audit.json`](../fixtures/co-inventory/statewide/records-audit.json).

## Candidate index verification (82)

Each candidate's first meeting link was fetched once after a robots check and
inspected for meeting/agenda/minutes signals:

| Result | Count |
|---|---:|
| Content-verified index (HTTP 200 + meeting signals) | **40** |
| Robots-blocked on the candidate link | 25 |
| Unreachable | 14 |
| No index signals | 3 |
| **Source-policy reviewed** | **0** |

`content_verified` is not a source-policy approval: the page was not archived,
no collector policy was recorded, and no meeting was screened. It means the
official page really does look like a meeting index. Rows are in
[`fixtures/co-inventory/statewide/records-index-verification.json`](../fixtures/co-inventory/statewide/records-index-verification.json).

## Owner review packet and failure triage

The 40 content-verified bodies dedupe to **36 exact sources** (scheme/host/path):
23 likely meeting indexes, 6 single meeting-record pages, 2 single documents,
2 third-party meeting registrations, 1 non-record page, 2 requiring a live shape
review; 16 are on official `.gov`/`.us` hosts, 20 need tenant/identity review, 6
are HTTP-only, and **0 overlap the 12 already reviewed release endpoints**.
**Policy-reviewed sources: 0.** One shared tenant (`ccdhhdb.colorado.gov`) binds
five bodies and keeps all five bindings.

The failure groups are preserved by identity instead of summed: 88 homepage
robots blocks, 25 candidate-link robots blocks (intersection 0), 14 unreachable
candidates, 3 no-signal candidates, 42 no-link/non-HTML pages, and 23 bodies
without an official link. Candidate parent-agency routes (DORA 25 affected,
CDPHE 8, DNR 7, CDE 4, DOLA 3, CDHE 3, CDHS …) are routes to verify, not coverage.

Details, required human-attestation workflow, owner decisions and reproduce
commands:
[board records review and triage](colorado-board-records-review-and-triage.md).
Packet: [`data/colorado-inventory/board-records-review-packet.json`](../data/colorado-inventory/board-records-review-packet.json).

## Next executable batch

1. **Department linkage:** 75 are linked by official host; the remaining 160 need
   a departmental source (enabling act or department board list).
2. **Records endpoints:** owner attestation for the 36 deduped board source scopes
   (then record/verify reviews and bind tenant-safe URLs); owner decision for the
   88 robots-blocked pages; verify candidate parent-agency calendars (DORA, CDPHE,
   DNR …) for the blocked/no-link bodies instead of bypassing robots.
3. **Legislative committees:** resolved — the current-session 2026A index gives
   42/42 in-scope committees, 11 internal exclusions, 0 unresolved.
4. **Authorities subset:** the DOLA extract is now classified with an official
   property-tax report table (34/36 present codes; 27 authority/intergovernmental
   candidates; 0 bodies added) — see
   [DOLA type classification](co-dola-lgtype-classification.md). The live DOLA
   dictionary is still needed for current codes 81/85 and status meanings, and an
   independent authority register is still needed before adding bodies.

## Reproduce

```sh
python3 scripts/co_inventory_statewide/boards_directory.py
python3 scripts/co_inventory_statewide/boards_directory.py --check
python3 scripts/co_inventory_statewide/build_board_review_packet.py
python3 scripts/co_inventory_statewide/build_board_review_packet.py --check
python3 scripts/co_inventory_statewide/test_board_review_packet.py
python3 scripts/co_inventory_export/build_launch_inventory.py --check
```
