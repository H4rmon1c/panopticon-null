# Colorado evidence review — December 1, 2026

Scope: the 11 public motion sidecars (`web/panopticon-terminal/public/*-motion-v1.json`)
and the 289 preliminary research references in
`web/panopticon-terminal/public/research-signals.json`.

Artifact: [`data/colorado-inventory/evidence-review.json`](../data/colorado-inventory/evidence-review.json)
Schema: `pnull-evidence-review-v1`

**Bottom line:** all 11 sidecars are public, source-located, digest-bearing
research exhibits, and **none is an atlas release candidate**. The checked-in
public snapshot still contains exactly the same five released decisions. Nothing
in this review was promoted.

## Sidecar triage

| Sidecar | Jurisdiction | Date | Vote record state | Direct rows | Gate decision |
| --- | --- | --- | --- | ---: | --- |
| buenavista | Buena Vista | 2025-01-28 | direct | 6 | standalone sidecar only |
| clearcreek | Clear Creek County | 2025-12-16 | consent_block | 0 (block context) | standalone sidecar only |
| columbine | Columbine Valley | 2025-05-20 | not_established | 0 | standalone sidecar only |
| cortez | Cortez | 2021-03-23 | direct | 7 | standalone sidecar only |
| garden-city | Garden City | 2026-08-03 | direct | 6 | standalone sidecar only |
| georgetown | Georgetown | 2026-09-22 | direct | 7 | standalone sidecar only |
| gunnison | Gunnison County | 2026-09-15 | not_established | 0 | standalone sidecar only |
| hudson | Hudson | 2026-09-16 | direct | 6 | standalone sidecar only |
| keenesburg | Keenesburg | 2022-04-04 | direct | 7 | standalone sidecar only |
| ouray | Ouray County | 2024-11-19 | not_established | 0 | standalone sidecar only |
| yuma | Yuma County | 2025-06-30 | not_established | 0 | standalone sidecar only |

Totals: **6 direct / 1 consent-block / 4 not-established**, 39 direct vote rows,
0 release candidates, 0 withheld, 0 needing review.

- The **consent-block** record (Clear Creek) carries a block motion and an
  attendance list with `individual_vote: "Not individually recorded"`. Its block
  roll call is never assigned to the Axon item.
- The four **not-established** records (Columbine Valley, Gunnison, Ouray,
  Yuma) have unanimous outcomes but no named individual positions. They stay
  gaps; the sidecars do not invent names from attendance.
- Georgetown's 3–3 tie plus the Police Judge's aye is preserved as recorded; it
  is not simplified to "passed unanimously."
- Hudson preserves one councilmember present with no recorded vote on the
  motion. That gap remains visible.
- All sidecars state that **execution, payment, and deployment are not
  established**. The review records authorization vs execution separately and
  keeps the sidecar notice as the authority for the gap.

## Why none is a release candidate

The existing gate is not "a document mentions a vote." A released atlas decision
requires, in order:

1. a `fixtures/atlas/cases/<case>.v2.json` manifest citing the exact source and
   locator;
2. a current source-policy review for the exact endpoint;
3. a private HTTPS fetch receipt whose SHA-256 matches the cited bytes;
4. the case-level release binding from `cargo run --locked -p pnull-cli -- atlas requirements`;
5. the case decision / `atlas_release` allowlist entry;
6. `cargo run --locked -p pnull-cli -- --site-url "$PNUL_SITE_URL" atlas export`
   with format, locator, vote-scope, identity, and privacy validation.

The sidecars have (1)'s source material and (3)'s public digests, but no manifest,
no case-level binding, and no allowlist entry. Promoting them by hand-editing
`public-snapshot.json` would break the exporter-bound release digest. The correct
path is a case manifest per sidecar, run through the Rust exporter when the
private receipt store is available.

## Preliminary references

289 records: **226 meeting-document references**, **57 Legistar matter
references**, **6 official-page context references**. They carry 78 recorded
action rows and 491 recorded vote-entry rows as *preliminary metadata only*.

The source statuses found in the records (Adopted 26, Passed 20, Agenda Ready 6,
Filed 2, Public Hearing 1, Failed 1, Presentation 1, blank 232) describe the
portal's matter status. They are **not** evidence-backed decisions: the record
kind, vote-scope uncertainty, and missing locator/digest review keep every one
of them preliminary. 36 non-surveillance mentions were withheld; no failed
provenance was omitted.

The public export is explicit: every record is
`unconfirmed_source_reference`. A mention does not become an approval, award, or
vote, and a county-linked document does not establish the responsible body.

## Gaps

- Source bytes for the motion sidecars are in the **private** research archive,
  not in this checkout. Public JSON carries the digests, so a holder of the
  archive can re-verify; this review cannot re-hash the originals.
- No sidecar has a signed/delivered notice, contract execution, payment, or
  deployment record. All such facts are "not established."
- Promotion to the atlas remains an operator action with the private store and
  the Rust exporter. This review does not claim otherwise.

## Reproduce

```sh
python3 scripts/co_evidence/build_evidence_review.py
python3 scripts/co_evidence/build_evidence_review.py --check
```
