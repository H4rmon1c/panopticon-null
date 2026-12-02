# DOLA local-government type classification — reconciliation

Date: 2026-12-02. Artifacts:
[`data/colorado-inventory/dola-type-reconciliation.json`](../data/colorado-inventory/dola-type-reconciliation.json)
(schema `pnull-dola-type-reconciliation-v1`) and the extracted classification
fixture
[`fixtures/co-inventory/statewide/dola-lgtype-classification.json`](../fixtures/co-inventory/statewide/dola-lgtype-classification.json).

## Source and provenance

The pinned DOLA district extract
(`web/panopticon-terminal/geography/source-archives/dola_districts.json`, 3,813
rows, `lastupdate` through August 2026) carries `lg_type_id` values but **no code
dictionary**. No versioned live DOLA dictionary was located in this environment.

An official **Colorado Division of Property Taxation** annual-report table
(“Colorado Local Government by Type”, Section XII, p. 793, reproduced in the
court exhibit `gov.uscourts.cod.200029.38.1`, pp. 362–363, Bates
BLM 0039103–104) supplies the code → entity type/statute mapping. It is a
**secondary reproduction of an official state table**, not the live DOLA data
dictionary. Its historical 2010 counts are recorded in the fixture but **not used
as current coverage or body counts**.

Extracted table: 69 codes, historical counts sum to 4,109 (the report's own
“Total Active Local Governments 4109”), which validates the extraction. Every
code in the current extract's classification set was mapped; codes present in the
current data but absent from the 2010 table are left **unclassified, not guessed**.

## Current extract, classified

| Measure | Count |
|---|---:|
| DOLA rows | 3,813 |
| Named rows | 3,773 (40 blank-name rows preserved, not dropped) |
| Active rows (`lgstatus_i = 1.0`) | **3,763** |
| Non-active named rows | 10 |
| Present type codes | 36 |
| Classified type codes | 34 |
| Unclassified rows | **2** |
| Authority/intergovernmental candidates | **27** |
| Bodies added | **0** |

Unclassified current types: `lg_type_id 85` — *Front Range Passenger Rail
District*; `lg_type_id 81` — *Confluence Early Childhood Development Special
District*. These are newer than the reproduced table and require the live DOLA
dictionary; they are not guessed.

## Authority/intergovernmental candidates (not bodies)

27 active rows across codes present in this district extract:
Downtown Development Authorities (10), Authorities–Intergovernmental Contract
(6), Law Enforcement Authorities (4), Water Authorities (2), Regional
Transportation Authorities (2), Regional Transportation District (1), Housing
Authorities–Municipal (1), Multijurisdictional Housing Authorities (1). Each row
keeps lgid, name, type code/entity/statute, status and last-update. They are
**candidates only**: no body was added, no denominator was adopted, and the
district extract is not an exhaustive authority register (e.g. types absent from
this layer may still exist).

## Non-active, repeated, shared-host and geography relations

- Non-active named rows (10) are preserved with identities and statuses; the
  district-exception reconciliation is referenced rather than overwritten
  (9 statuses resolved, 1 unresolved Twin Mesa, 1 rename, 1 succession, 1
  possible duplicate, 12 provisional identity groups).
- 56 hosts carry multiple district names; shared hosts do **not** attribute
  records to a district. Tenant binding must be verified per body.
- Population relation: 4,111 geography rows, of which 3,595 are DOLA provisional
  rows (218 source rows excluded: 178 school-layer and 40 blank identities);
  345 institutional body records; **0 identity-ID overlap** between institutional
  records and geography rows. They are additive sets; counts must not be summed
  as disjoint populations, and any authority candidate added later would overlap
  an existing geography/provisional row and must be reconciled first.

## What remains

1. Obtain/version the live DOLA `lgTypeId` data dictionary (codes 81/85+, current
   status-code meanings) to supersede the secondary reproduction.
2. Reconcile the 27 authority/intergovernmental candidate identities against
   independently named authority registers (statutory enabling acts, official
   departmental lists) before adding any body.
3. Verify tenant bindings on the 56 shared hosts before attribution.

## Reproduce

```sh
python3 scripts/co_inventory_statewide/dola_type_reconcile.py
python3 scripts/co_inventory_statewide/dola_type_reconcile.py --check
python3 scripts/co_inventory_statewide/test_dola_type_reconcile.py
```
