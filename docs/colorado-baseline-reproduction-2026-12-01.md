# Colorado baseline reproduction — December 1, 2026

This records the launch baseline. It is a reproduction of checked-in artifacts,
not a new collection run. Everything below was recomputed on
`ddadf89c926b3390123976c6c74d040eae3aa00c` (branch `main`, commit
`Make Colorado research easier to find`) at 2026-12-01T18:35Z.

## Artifact digests at baseline

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| `web/panopticon-terminal/public/public-snapshot.json` | 315,500 | `6a38088516f23c9b57e949caeca6b52140bd679d2e9a76e4daeab015b07b2fd5` |
| `web/panopticon-terminal/public/research-signals.json` | 1,092,225 | `47a417579d611d2ba33a40c3636687cd63cfbb08be28b389d059ceab897afb08` |
| `web/panopticon-terminal/geography/colorado-jurisdictions.json` | 1,481,901 | `cc662d4d6fa62039a9c84942a75837a2b7b40aa94deab293163e8ed8789bebc3` |

These are the artifacts Chat 2 consumes. The public snapshot's internal
`status.dataset_version` is `sha256:81f59407f7d97c9be6ec309491b9164d3e0bdf4a3c5ec0153436dbc0e12e3a69`.

## Commands

```sh
python3 web/panopticon-terminal/scripts/build-colorado-worklist.py --output /tmp/colorado-worklist.csv
mkdir -p /tmp/co-site/public /tmp/co-site/geography
cp web/panopticon-terminal/public/public-snapshot.json /tmp/co-site/public/
cp web/panopticon-terminal/geography/colorado-jurisdictions.json /tmp/co-site/geography/
node web/panopticon-terminal/scripts/build-coverage-api.mjs /tmp/co-site
```

Output:

```
Wrote 4111 geography worklist rows: {'calendar_configured': 2, 'document_index_configured': 5, 'not_started': 4099, 'pending_manifest': 1, 'published_case': 4}
Coverage: 5 decisions / 4 jurisdictions; 4107 roster entries without indexed records.
```

## Prior audit vs recomputed

| Measure | Prior audit (`ddadf89`) | Recomputed 2026-12-01 | Match |
| --- | ---: | ---: | --- |
| Worklist rows | 4,111 | 4,111 | yes |
| Provisional special-district rows | 3,595 | 3,595 | yes |
| Roster: state / county / municipality / school | 1 / 64 / 273 / 178 | 1 / 64 / 273 / 178 | yes |
| `not_started` rows | 4,099 | 4,099 | yes |
| Released decisions | 5 | 5 | yes |
| Municipalities with a released decision | 4 | 4 | yes |
| Entities in public snapshot | 54 | 54 | yes |
| Evidence entries | 246 | 246 | yes |
| Cited sources | 15 | 15 | yes |
| Recorded vote rows | 47 | 47 | yes |
| Research preliminary references | 289 | 289 | yes |
| Jurisdictions with preliminary references | 61 | 61 | yes |
| Roster entries with no published decision | 4,107 | 4,107 | yes |

The counts reproduce. Discrepancies are in dating, scope, and internal
consistency, not in the headline totals.

## Discrepancies

1. **Snapshot date/scope mismatch.** `docs/colorado-coverage-metrics-2026-11-11.md`
   attributes "289 preliminary references across 61 mapped jurisdictions" to a
   *private* snapshot at `2026-11-12 01:33 UTC`. The checked-in public
   `research-signals.json` that actually contains 289/61 is dated
   `generated_at: 2026-11-11T23:05:18.081259+00:00`. Counts agree; the cited
   artifact, date, and public/private scope do not. Treat the checked-in export
   as the 23:05Z public snapshot.
2. **Metrics table does not sum to its own total.** The
   "Preliminary reference" column in the November 11 table gives counties 12,
   municipalities 31, school districts 0, provisional districts 13, state 0 —
   **56**, not the 61 stated in the same section. Recomputed from the checked-in
   snapshot, distinct jurisdictions with references are counties **12**,
   municipalities **36**, provisional districts **13** = **61**. The table is
   internally undercounted by five municipalities and belongs to the earlier
   21:47Z partial-screen measure, not the 289/61 snapshot it sits beside.
3. **The 545 partial-screen measure cannot be recomputed from the public
   artifact.** The checked-in snapshot reports `documents_screened` = 0 for
   every one of its 1,580 search attempts, while `documents_failed` totals
   28,884 (558 entries) and `documents_redirected` totals 1,836 (10 entries).
   The historical 545 figure depends on private capture state that is not in
   the repository. It must not be presented as current public coverage.
4. **Search coverage is not established anywhere.** All 1,580 attempts have
   `lookback_period: null`, and `/api/v1/coverage.json` reports
   `jurisdictions_with_established_search_coverage: null`. "Website reached"
   (967 entries, 23.5%) and "portal/agenda page retrieved" (7 entries, 0.17%)
   are collection-activity measures, not search coverage.
5. **Two count families are easy to conflate.** 4,107 is *roster entries with
   no published decision*; 4,099 is *worklist rows at `not_started`*. They are
   different measures with different scopes and must be labeled separately.

6. **`docs/atlas-export.md` is stale about the released set.** It says Castle
   Rock "remains outside the public snapshot" and describes a four-case release.
   The checked-in `public-snapshot.json` contains **five** `case_releases`,
   including `co-castle-rock-res-2025-071-2025-06-03` with
   `state: SOURCE_VERIFIED`. The five-case description in
   `docs/colorado-production-release.md` is the current one. Consumer and test
   work must follow the artifact, not the four-case paragraph.

## Public export contract (shared format)

- Published decisions: `web/panopticon-terminal/public/public-snapshot.json`,
  schema `pnull-public-snapshot-v1`, reader `web/panopticon-terminal/api.js::validateSnapshot`.
- Geography roster: `web/panopticon-terminal/geography/colorado-jurisdictions.json`,
  `schema_version: 1`, `source_archived_on: 2026-11-10`.
- Coverage API: `api/v1/coverage.json`, schema `pnull-coverage-v1`, generated by
  `node web/panopticon-terminal/scripts/build-coverage-api.mjs <site>`.
- Generation of the public snapshot requires private receipts and the
  `atlas_release` allowlist (`cargo run --locked -p pnull-cli -- --site-url
  "$PNUL_SITE_URL" atlas export`); the checked-in file is immutable input for
  this launch, not a reproducible-from-clone artifact.

## What this does not establish

The reproduction does not establish that any additional jurisdiction was
searched, that the 3,595 provisional districts are legally distinct active
bodies, or that the roster is a complete universe of Colorado public bodies.
Those are the subjects of the inventory reconciliation and collection-coverage
work.
