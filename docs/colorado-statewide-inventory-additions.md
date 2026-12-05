# Statewide inventory additions — December 1, 2026

Follow-up to [the 34-body institutional inventory](colorado-institutional-inventory.md).
Branch: `co-inventory-statewide`, cut from the five-case candidate.
Artifact: [`data/colorado-inventory/statewide-additions.json`](../data/colorado-inventory/statewide-additions.json)
Schema: `pnull-statewide-additions-v1`

**76 bodies added**, bringing the institutional record to **110** (34 prior + 76).
These are separate from the 4,111 geography rows.

## Accounting by class

Unit counted, raw input rows, in-scope rows, matches, exclusions, unresolved.

| Class | Register | Unit counted | Raw rows | In scope | Matched | Excluded | Unresolved |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Executive offices | Colo. Const. art. IV; official pages | elected offices | 2 | 2 | 2 | 0 | 0 |
| Legislative branch | [leg.colorado.gov/committees/2026A](https://leg.colorado.gov/committees/2026A) + Const. art. V | General Assembly + chambers + committees | 56 | 45 | 45 | 11 | **0** |
| Judicial branch | C.R.S. 13-5-101…13-5-123.1 (2024) | branch + appellate courts + districts | 26 | 26 | 26 | 0 | 0 |
| DORA boards | [DORA divisions/boards page](https://dora.colorado.gov/dora-divisions-programs-boards) | named subset only | 3 | 3 | 3 | 0 | n/a |
| Authorities / intergovernmental | **none found** | — | 0 | 0 | 0 | 0 | **no denominator** |

### What changed

- **Executive:** Governor and Lieutenant Governor offices are now separate
  bodies. They are constitutional offices, not principal departments. The
  Secretary of State, Treasurer, and Attorney General were already represented
  as departments under C.R.S. 24-1-110.
- **Legislative:** the General Assembly, House, Senate, and **42 current-session
  committees** are represented. The 2026A index lists 53 committees: 10 House,
  10 Senate, 13 year-round, 9 interim, and 11 internal “other”. The 11 internal
  entries (caucus/leadership elections, workplace-harassment, ethics) are
  excluded as internal chamber governance; the 42 others are all matched.
  **Unresolved is now 0.** The parent page’s “Show all” counts include entries
  from other sessions and do not add current-session bodies.
- **Judicial:** the branch, Supreme Court, Court of Appeals, and **23 judicial
  districts**. C.R.S. 13-5-101 was amended by HB 20-1026 (effective January 7,
  2025) to create a **23rd district** (Douglas, Elbert, Lincoln). County courts,
  water courts, probate, and juvenile courts are subunits and are not separately
  counted.
- **DORA boards:** Public Utilities Commission, Colorado Civil Rights
  Commission, and Conservation Easement Oversight Commission are a **named
  subset only**. No reliable statewide denominator exists.

## Reverse-unmatched and overlaps

- **0** of the 76 new bodies has a Census/DOLA geography ID.
- **0** of the 4,111 geography rows has an institutional ID.
- The single `us-co` geography row is a statewide selector, not an agency.
- Three board records are children of the Department of Regulatory Agencies;
  the legislative and judicial records are children of their branch records.
  Parent/child links are explicit; counts are not double-counted in the 76.

Overlaps are therefore by hierarchy, not by identity. The 110 institutional
records and 4,111 geography rows are additive sets with no shared IDs.

## Authorities: what can and cannot be closed

Still **no reliable denominator**. Subsets that could be closed with more work:

1. **DOLA special-district type classes** — the register has `lgTypeId` values
   (e.g. 6.0 metropolitan, 8.0, 12.0, 11.0), but the pinned metadata does not
   define the codes. A sourced code table would let us close “authorities” that
   DOLA already enumerates.
2. **Councils of governments** — an official membership list, not the current
   association page, is needed before counting.
3. **Statutory authorities** — each enabling act names a body; a statute index
   would be a register, but it is not assembled here.

Four examples (RTD, DRCOG, SIPA, CNEID) are listed for orientation only and are
**not counted**.

## Reproduce

```sh
python3 scripts/co_inventory_statewide/build.py
python3 scripts/co_inventory_statewide/build.py --check
```

Register sources and digests: `fixtures/co-inventory/statewide/manifest.json`.
The 5.6 MB C.R.S. Title 13 PDF is hashed but not committed; the exact section
extract is committed. Committee and DORA extracts are committed.

## Gaps that remain

- The parent `/committees` page still hides 18 entries behind “Show all”; the
  2026A index shows they are not current-session bodies, so they are excluded
  from the current denominator rather than left unresolved.
- No exhaustive register for sub-department boards (only the DORA subset).
- No authoritative register for authorities/intergovernmental bodies.
- Boards and commissions created under departments other than DORA are not
  enumerated.
- The 12 source-policy reviews still expire **2026-12-09T22:30:23Z**; this
  inventory work does not renew them.
