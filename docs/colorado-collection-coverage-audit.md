# Colorado collection coverage audit — December 1, 2026

Bound artifact: `web/panopticon-terminal/public/research-signals.json`
`generated_at 2026-11-11T23:05:18.081259+00:00`, SHA-256
`47a417579d611d2ba33a40c3636687cd63cfbb08be28b389d059ceab897afb08`.

Artifact: [`data/colorado-inventory/collection-coverage.json`](../data/colorado-inventory/collection-coverage.json)
Schema: `pnull-collection-coverage-v1`

This is an audit of a dated export, not a collection run. The private capture
store, OCR sandbox, and `bwrap` are absent in this checkout, so no new fetch was
performed and no partial screen was upgraded to a match.

## Target lookback vs achieved coverage

**Target:** 24 months, 2024-12-01 to 2026-12-01 (two annual meeting cycles).
This is a lead-chosen aspiration.

**Achieved:** **0 bodies** with a measured interval. Every one of the 1,580
search attempts reports `lookback_period: null`. **0 bodies** have complete
screening. The target is not coverage.

## Measured activity (not coverage)

| Measure | Value | What it means |
| --- | ---: | --- |
| Roster rows | 4,111 | directory entries, not investigations |
| Search attempts | 1,580 (38.4%) | an attempted website check |
| Website reached | 967 (23.5%) | a homepage answered; no search asserted |
| Website unavailable | 613 | failure, redirect, or block |
| Portal or agenda page retrieved | 7 (0.17%) | 6 portal pages + 1 agenda meeting page |
| Document screens failed / incomplete | 28,884 across 558 attempts | preserved as errors, never no-match |
| Document screens redirected | 1,836 across 10 attempts | counted separately from failures |
| Documents screened (reported) | 0 | the historical 545 partial screens are not recomputable |
| Preliminary references | 289 across 61 jurisdictions | leads, not decisions |
| Complete screenings | 0 | no body has a complete no-match or complete match |

The last row is the one that matters for advertising: **no jurisdiction has a
complete screened date window**, so no "we searched X and found nothing" claim is
supportable for any body.

## Discrepancies against the November 11 metrics

1. The documented **545 partial screens at 21:47Z** cannot be recomputed: the
   checked-in export reports `documents_screened: 0` on all attempts while
   `documents_failed` totals 28,884. The figure depends on private state that was
   reclassified, not removed. Do not present 545 as current public coverage.
2. The metrics table's preliminary-reference column sums to **56** (counties 12,
   municipalities 31, provisional 13); the checked-in snapshot has **61**
   distinct jurisdictions (counties 12, municipalities **36**, provisional 13).
3. The 289/61 figure is attributed to a private `2026-11-12T01:33Z` snapshot; the
   public artifact is `2026-11-11T23:05:18Z`. Counts agree; the citation does not.

## Backlog grouping

| Cause | Count | Notes |
| --- | ---: | --- |
| Website unavailable | 613 | includes unreachable, blocked, and redirect-only attempts |
| Document failure / incomplete page or part | 28,884 (558 attempts) | **largest group**, 94.0% of document screen outcomes, 35.3% of attempts |
| Document redirected | 1,836 (10 attempts) | all 10 attempts also carry failure counts |
| Portal/agenda retrieved | 7 | the only positive portal evidence |
| Queued documents reported | 0 | the public export does not expose the queue |

By source family, the 289 references are: direct government/municipal sites 210,
Legistar 57, Revize 21, TownCloud 1. Only 57 references came through a platform
API; the rest are document screens on individual government sites.

**Overlap warning:** all 10 redirected attempts also have failed screens. Redirect
and failure totals are not disjoint work and must not be added.

## Largest verifiable repair

The largest group is **document failure / incomplete page or part (28,884)**.
Repairing it requires the private archive plus the OCR/Tesseract sandbox, which
are not present. A bounded repair cannot be fabricated from public JSON.

What can be verified offline, and is fixed here, is the **accounting defect**:
activity was being read as coverage. This audit adds a snapshot guard that binds
the dated export digest and six expected counts; a silent regeneration now fails
until the numbers are deliberately updated. The guard is the regression test for
the 545-to-0 disappearance.

The exact operator rerun is documented, not executed:

```sh
python3 scripts/colorado-research.py --data-dir /private/panopticon-research \
  screen-documents --pnull-bin /absolute/path/to/pnull --retry-errors --ocr --limit 300
python3 scripts/colorado-research.py --data-dir /private/panopticon-research \
  ocr-saved --pnull-bin /absolute/path/to/pnull --limit 30 --workers 2
python3 scripts/colorado-research.py --data-dir /private/panopticon-research \
  export --output /absolute/staging/public/research-signals.json \
  --assets-dir /absolute/staging/research-portraits
```

Interruption and retry semantics are covered by the existing Rust suites
(queue dedup/resume, failed-attempt interval consumption, refresh idempotence),
which pass in this checkout. A failed capture is never converted into a no-match.

## What can be advertised

- "289 preliminary references across 61 of 4,111 roster entries, from a dated
  November 11, 2026 export; every one is an unconfirmed lead."
- "1,580 website checks were attempted; 967 homepages were reached; 7
  portal/agenda pages were retrieved."
- "No jurisdiction has a complete screened date window, and no lookback is
  established."

What cannot be advertised: statewide search coverage, a percentage of Colorado
decisions found, "no surveillance" for any body, or a completed lookback.
