# Colorado register reconciliation — December 1, 2026

This reconciles the four named registers behind the 4,111-row Colorado
geography roster. It is a **register accounting**, not a claim that every
Colorado public body is represented. State agencies, public higher-education
governing bodies, authorities/intergovernmental bodies, and tribal governments
are outside these four registers; see
[the institutional inventory](colorado-institutional-inventory.md).

Artifact: [`data/colorado-inventory/register-reconciliation.json`](../data/colorado-inventory/register-reconciliation.json)
Schema: `pnull-register-reconciliation-v1`

## Registers and dispositions

Every register row has exactly one disposition. Counts sum to the register
denominator.

| Register | Publisher | Register date / as-of | Denominator (scope) | Matched | Newly represented | Excluded | Unresolved |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Census 2025 county cartographic boundary | U.S. Census Bureau | archived 2026-11-10; as-of 2025-01-01 | 64 (Colorado rows) | 64 | 0 | 3,171 | 0 |
| Census 2025 Colorado place cartographic boundary | U.S. Census Bureau | archived 2026-11-10; as-of 2025-01-01 | 273 (incorporated: LSAD 25 city + 43 town) | 273 | 0 | 209 | 0 |
| Census 2025 Colorado unified school districts | U.S. Census Bureau | archived 2026-11-10; as-of 2025-01-01 | 178 | 178 | 0 | 0 | 0 |
| DOLA All Special Districts (7rar-v5z8) | Colorado Department of Local Affairs | archived 2026-11-10 | 3,595 (non-blank LGID, excluding type 99) | 3,595 | 0 | 218 | 0 |
| **Total** | | | **4,110** | **4,110** | **0** | **3,598** | **0** |

Reverse reconciliation: **4,111 geography rows stay visible** — 4,110 matched
to their register and 1 excluded with reason (`us-co`, the statewide row, which
is not a body from these registers). No geography row disappears.

## What the exclusions are

- **3,171 out-of-state counties.** The county file is national (3,235 rows);
  only the 64 `STATEFP=08` rows are the Colorado register. This is a state
  filter, not a completeness claim about other states.
- **209 Census-designated places (LSAD 57).** A CDP is a statistical area, not
  an incorporated municipality with a governing body. The 482-row place file is
  therefore 273 incorporated places + 209 CDPs. **The 273 figure is correct for
  municipalities, but the register denominator is 482, not 273.** Any future
  statement that "273 of 273 municipalities are covered" must also say 209 CDPs
  were excluded by definition.
- **178 DOLA type-99 rows.** The DOLA extract contains a school-district layer
  (`lgtype_id 99.0`) that duplicates the Census unified school district
  register. Counting it again would double-count 178 bodies.
- **40 blank DOLA rows.** No LGID and no name. They cannot be assigned a stable
  identity and are excluded, not silently dropped.

## Findings that matter for launch claims

1. **No newly represented bodies in the four registers.** Every register body
   is already in the geography roster. The roster is complete *with respect to
   these four registers*, and only with respect to them.
2. **Ten matched DOLA rows carry a non-active source status** (`lgstatus_i` not
   `1.0`). They remain in the roster and are labeled provisional. A body with a
   non-active status must not be described as currently operating without a
   legal-status source.
3. **Fifteen district names occur twice** (fifteen extra rows). They are kept
   as distinct LGIDs. Name equality is not identity; no merge is justified
   without a legal-status or boundary source.
4. **Fifty-five root hosts serve more than one district** (largest: eight
   districts on one host). A shared host does not establish which district owns
   a document, despite the roster carrying a website lead.
5. **Renamed bodies are not established.** No historical register version is
   pinned for this launch, so rename detection cannot be claimed.
6. **Provisional is not verified.** The DOLA layer disclaims boundary accuracy
   and legal completeness. `district_provisional` rows are discovery leads, not
   confirmed legal bodies.

## Reproduce

```sh
python3 scripts/co_inventory_export/reconcile_registers.py
python3 scripts/co_inventory_export/reconcile_registers.py --check
```

## Completeness claims this supports

- "The 64 Colorado counties in the Census 2025 county boundary file (archived
  2026-11-10) are all represented in the roster; 0 unresolved."
- "The 178 Colorado unified school districts in the Census 2025 file are all
  represented; 0 unresolved."
- "The 273 incorporated Colorado municipalities in the Census 2025 place file
  are all represented; 209 CDPs excluded by definition; 0 unresolved."
- "All 3,595 identity-bearing non-school rows of the pinned DOLA extract are
  represented as provisional; 40 blank rows and 178 duplicate school-layer rows
  excluded; 0 unresolved."

It does **not** support "every Colorado public body is in the roster." That
requires the institutional registers and remains incomplete.
