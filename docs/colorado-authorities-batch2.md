# Authority / intergovernmental batch 2 — December 4, 2026

Supersedes the unresolved set of
[batch 1](colorado-authorities-batch.md) (2026-12-02). Source: the 20
unresolved candidate rows from
`data/colorado-inventory/dola-type-reconciliation.json`
(`authority_and_intergovernmental.candidate_rows`, 27 rows / 26 unique LGIDs —
the duplicate is Aerotropolis RTA `66863`, counted once in batch 1).

**Reconciliation of 27 → 20 → 1:** 27 candidate rows = 26 unique LGIDs (Aerotropolis
appears twice in the DOLA extract). Batch 1 added 6 verified bodies → 20 unresolved.
Batch 2 individually verifies **19** of those 20 against official pages or official
records; **1** remains unresolved (Poudre Fire Authority, HTTP 403). The two type
codes **81** (Confluence Early Childhood Development Special District, LGID 68260)
and **85** (Front Range Passenger Rail District, LGID 67661) remain unresolved —
they are candidate *codes*, not LGID rows, and were never part of the 20.

## Method (unchanged from batch 1)

- Identity: HTTP 200 on the official page or official record **and** every
  significant name token present (stop-words excluded), matched space-tolerantly
  for kerned PDF text.
- Official sources used: the authority's own official site, or an official
  county/city/town record (establishing resolution, intergovernmental agreement,
  audited financial statement, board agenda, or department page) that names the
  body.
- robots.txt fetched per host and preserved (a `404` or `403` robots is recorded,
  not treated as permission).
- No body added from a type code, catalog page, or parent-host inference.
- Raw fetch evidence (exact bytes, SHA-256, titles, redirects, robots bodies) is
  in `fixtures/co-inventory/statewide/authority-verify-b2-pass2.json`,
  `authority-verify-b2-pass3.json`, and `authority-b2-bodies/`.

## Accounting

| Measure | Count |
|---|---:|
| Unresolved candidates entering batch 2 | 20 |
| **Added with official-page/record identity evidence** | **19** |
| Unresolved after batch 2 | 1 (Poudre Fire Authority, HTTP 403) |
| Codes 81 / 85 | 2 explicitly unresolved (unchanged) |
| Verified record endpoints carried (`records_source`) | 8 |

## Bodies added (19)

| Body ID | Name | DOLA LGID | Statute | Identity evidence (HTTP 200) |
|---|---|---|---|---|
| `us-co-authority-longmont-downtown-development-authority` | Longmont Downtown Development Authority | 07053 | 31-25-801 | downtownlongmont.com board-meetings page (4/4) |
| `us-co-authority-clear-creek-fire-authority` | Clear Creek Fire Authority | 10014 | 29-1-201 to 203 | Clear Creek County 2024 amended IGA (4/4) |
| `us-co-authority-douglas-county-law-enforcement-authority` | Douglas County Law Enforcement Authority | 18009 | 30-11-401 | Douglas County FY2025 LEA budget resolution (5/5) |
| `us-co-authority-rifle-downtown-development-district` | Rifle Downtown Development District | 23028 | 31-25-801 | rifleco.org DDA meeting minutes record (4/4) |
| `us-co-authority-glenwood-springs-downtown-development-authority` | Glenwood Springs Downtown Development Authority | 23039 | 31-25-801 | cogs.us official site (5/5); DDA board meetings on the city calendar |
| `us-co-authority-mt-crested-butte-colorado-downtown-development-authority` | Mt. Crested Butte DDA | 26019 | 31-25-801 | mtcb.colorado.gov DDA page (7/7); meeting events page |
| `us-co-authority-jefferson-county-law-enforcement-authority` | Jefferson County Law Enforcement Authority | 30045 | 30-11-401 | jeffcosheriffco.gov LEA reports page (5/5) |
| `us-co-authority-fort-collins-downtown-development-authority` | Fort Collins Downtown Development Authority | 35010 | 31-25-801 | downtownfortcollins.org About the DDA (5/5) |
| `us-co-authority-grand-junction-downtown-development-authority` | Grand Junction Downtown Development Authority | 39016 | 31-25-801 | downtowngj.org partnership page (5/5) |
| `us-co-authority-beebe-draw-law-enforcement-authority` | Beebe Draw Law Enforcement Authority | 62083 | 30-11-401 | Weld County BCC 2024-12-02 agenda, LEA budget hearing (5/5); weld.gov mill-levy report abbreviates “LAW ENF” (4/5, secondary) |
| `us-co-authority-yampa-valley-housing-authority` | Yampa Valley Housing Authority | 65807 | 29-1-204.5 | yvha.org (4/4); board agendas/minutes page |
| `us-co-authority-southwestern-weld-county-law-enforcement-authority` | Southwestern Weld County Law Enforcement Authority | 65853 | 30-11-401 | Weld County BCC 2024-12-16 agenda, annual meeting + budget hearing (6/6) |
| `us-co-authority-lake-durango-water-authority` | Lake Durango Water Authority | 65962 | 29-1-204.2 | lakedurango.org (4/4); minutes pages |
| `us-co-authority-regional-hazardous-materials-association-of-eagle-county` | Regional Hazardous Materials Association of Eagle County | 66189 | 29-1-201 to 203 | Eagle River Fire PD 2024 ACFR: RHMAEC formed by IGA 2002-10-21, member entities named (6/6) |
| `us-co-authority-beebe-draw-farms-authority` | Beebe Draw Farms Authority | 66383 | 29-1-201 to 203 | beebedrawfarmsauthority.colorado.gov (4/4); colorado.gov/beebedrawfarms |
| `us-co-authority-brighton-crossings-operations-board` | Brighton Crossings Operations Board | 67212 | 29-1-201 to 203 | brightoncrossingsmd.live /about (4/4); board agendas on same host |
| `us-co-authority-city-of-central-downtown-development-authority` | City of Central Downtown Development Authority | 68025 | 31-25-801 | centralcity.colorado.gov DDA page, board + meeting packets (5/5) |
| `us-co-authority-fraser-downtown-development-authority` | Fraser Downtown Development Authority | 68033 | 31-25-801 | Town of Fraser establishing ordinance 514-2024 record (4/4) |
| `us-co-authority-ignacio-housing-authority` | Ignacio Housing Authority | 68042 | 29-4-204 | townofignacio.colorado.gov department page (3/3); first IHA board packet 09-09-2024; creation resolution 11-2024 (08-26-2024 TB packet, indexed) |

## Unresolved (1)

| LGID | Name | State |
|---|---|---|
| 64204 | Poudre Fire Authority | official site `poudre-fire.org` answers **HTTP 403 on every path** (root, /about-us/, board folder, document view, robots.txt) from this egress, re-verified 2026-12-04 with three User-Agents; Google-indexed pages confirm the site is live, so this is an egress/CDN restriction, recorded not guessed. The enabling IGA (Second Amended and Restated IGA, City of Fort Collins + PVFPD) is published on that same host. |

## Codes 81 and 85 (unchanged, naming corrected)

| Code | Entity (LGID) | State |
|---:|---|---|
| 81 | Confluence Early Childhood Development Special District (68260) | unresolved — absent from the reproduced DOLA type table; live dictionary not located |
| 85 | Front Range Passenger Rail District (67661) | unresolved — same |

Batch-1 `work-queue.json` notes had the two codes' names swapped; the raw DOLA
extract (`dola_districts.json` rows 67661/68260) is the tie-breaker and is
reflected in `authorities.json` and the launch inventory.

## What this does and does not establish

Nineteen more individually sourced authority identities, each with an official
record and, where separate, a verified record endpoint. It does **not**
establish an authority denominator, operating status beyond DOLA's active flag,
or meeting-index coverage: most identity evidence is an establishing record
(resolution/IGA/ACFR), not a recurring meeting index. No meeting, document,
interval, or decision is claimed.

## Reproduce

```sh
python3 scripts/co_inventory_statewide/authorities.py            # regenerate authorities.json
python3 scripts/co_inventory_statewide/authorities.py --check
python3 scripts/co_inventory_export/build_launch_inventory.py --check
```
