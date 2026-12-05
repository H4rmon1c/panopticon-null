# Authority / intergovernmental batch — December 2, 2026

> **Superseded accounting (2026-12-04):** batch 2
> ([colorado-authorities-batch2.md](colorado-authorities-batch2.md)) verified 19 of the
> 20 unresolved candidates listed below. The only remaining unresolved candidate is
> Poudre Fire Authority (HTTP 403). This document is preserved as the dated batch-1
> record.

Source: the 27 authority/intergovernmental candidate rows from the
[DOLA type reconciliation](co-dola-lgtype-classification.md), deduplicated to
**26 unique LGIDs**. DOLA is not an authority register and has no statewide
denominator; this batch adds only individually verified bodies.

Artifact: [`data/colorado-inventory/authorities.json`](../data/colorado-inventory/authorities.json)
(schema `pnull-authorities-v1`).

## Accounting

| Measure | Count |
|---|---:|
| Candidate rows | 27 |
| Unique LGIDs | 26 |
| With an official link in the DOLA website extract | 9 |
| **Added with official-page identity evidence** | **6** |
| Unresolved candidates | 20 |
| Codes 81 / 85 | 2 explicitly unresolved |

## Bodies added (6)

| Body ID | Name | DOLA LGID | Statute |
|---|---|---|---|
| `us-co-authority-aerotropolis-regional-transportation-authority` | Aerotropolis Regional Transportation Authority | 66863 | C.R.S. 43-4-601 |
| `us-co-authority-arapahoe-county-water-and-wastewater-authority` | Arapahoe County Water and Wastewater Authority | 64247 | C.R.S. 29-1-204.2 |
| `us-co-authority-castle-rock-downtown-development-authority` | Castle Rock Downtown Development Authority | 66061 | C.R.S. 31-25-801 |
| `us-co-authority-colorado-springs-downtown-development-authority` | Colorado Springs Downtown Development Authority | 65958 | C.R.S. 31-25-801 |
| `us-co-authority-rtd` | Regional Transportation District | 64116 | C.R.S. 32-9-101 et seq. (district type) |
| `us-co-authority-roaring-fork-fire-rescue-authority` | Roaring Fork Fire Rescue Authority | 66857 | intergovernmental authority |

Each body records the official URL, HTTP 200, page title, page SHA-256, and the
DOLA type/statute/last-update locator. Identity requires **every significant name
token** on the official page; a keyword match is not enough.

## Unresolved (20)

- **17** have no official link in the DOLA website extract.
- Beebe Draw Farms Authority — official link HTTP 403.
- Brighton Crossings Operations Board — official link HTTP 410.
- Poudre Fire Authority — official link HTTP 403 and only a partial name match.

No body was added from a type code alone.

## Codes 81 and 85

| Code | Entity | State |
|---:|---|---|
| 81 | Confluence Early Childhood Development Special District | **unresolved** — absent from the reproduced DOLA type table; live dictionary not located |
| 85 | Front Range Passenger Rail District | **unresolved** — same |

These are recorded, not guessed.

## What this does and does not establish

It establishes six individually sourced authority identities with provenance.
It does **not** establish an authority denominator, current operating status
beyond DOLA's active flag and last update, or records-source coverage for any of
the six. No meeting index, meeting, document, interval, or decision is claimed.

## Reproduce

```sh
python3 scripts/co_inventory_statewide/authorities.py
python3 scripts/co_inventory_statewide/authorities.py --check
```
