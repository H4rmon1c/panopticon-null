# Owner source-review request — smallest executable unlock

Date: 2026-12-02. One decision requested. A chat message or silence is **not** a
source-policy attestation; the review must be recorded in the private store with
`pnull source review record`.

## Recommendation: Dolores RE-4a board scope

Dolores is closer to capture than the shared `ccdhhdb.colorado.gov` tenant: the
meetings are already enumerated, the host is official, robots allows the board
paths, and only the source review is missing.

| Item | Value |
| --- | --- |
| Body | Dolores RE-4a |
| Body ID | `us-co-school-0803390` |
| Current page | `https://doloresschools.org/school-board/` |
| Archive page | `https://doloresschools.org/board-agenda-minutes/` |
| Document prefix | `https://doloresschools.org/wp-content/uploads/` (only agenda/minute PDFs linked from the two pages) |
| Evidence | Both pages HTTP 200; robots allows the board paths (it disallows only `/calendar/action~*`); 120 document links, 45 meetings, 41 agendas, 18 minutes, 14 with both |
| Enumerated interval | 2024-12-04…2026-11-09 |
| Missing | 2024-12-01…12-03 and 2026-11-10…12-01 not exposed; January 2025 is present (Jan 13 Regular); 2025-09-08 Regular is cancelled; no Regular document for 2025-09, 2025-11, 2026-08 |
| Proposed limits | HTML 2 MiB, PDF 20 MiB, ≥120 s between PDF requests, one document per invocation; expiry is the owner’s choice |
| Remaining uncertainty | Whether every special meeting is listed; whether any PDF is scanned (unknown until capture); no proof of continuous coverage |

## Why not ccdhhdb first

`ccdhhdb.colorado.gov` redirects to a SENSE Colorado page. The packet binds five
body IDs (`Colorado Commission on the Aging`, `Colorado Traumatic Brain Injury
Board`, `Child Support Commission`, `Communication Services for People with
Disabilities Enterprise`, `State Board of Human Services`), but the page does not
prove five separate meeting indexes. Each binding must be established
separately, and no meeting has been enumerated. It is a larger unlock only after
that work.

## Repository procedure to record the review

1. Add the exact source to a state config (e.g. `configs/states/co-schools.toml`)
   with `id`, `url`, `source_type = "html_page"`, `official_discovery_url`,
   `minimum_interval_seconds`, `maximum_bytes`, `robots_status`, `terms_note`.
2. Capture robots through the DNS-safe layer:
   `pnull source review capture <source_id>`
3. Record the human review:
   `pnull source review record <source_id> --reviewer <name> --note "<terms checked; 404/paths noted>" --expires <YYYY-MM-DD>`
4. The record refuses without a capture in the last 24 hours. It binds the source
   config digest, hosts, endpoint patterns, robots digest/receipt, reviewer,
   note, expiry, interval, and restrictions.

## Bounded first run after the review

Config shape mirrors `configs/states/co-silver-plume.toml`: one `html_page`
index source each for the current and archive pages, plus one
`candidate_index_pdf` path policy for `https://doloresschools.org/wp-content/uploads/`.

```sh
pnull --config configs/states/co-schools.toml --data-dir /private/panopticon source review capture dolores-board-index
pnull --config configs/states/co-schools.toml --data-dir /private/panopticon source review record dolores-board-index --reviewer <name> --note "<terms/robots checked>" --expires <date>
pnull --config configs/states/co-schools.toml --data-dir /private/panopticon source discover-index dolores-board-index
pnull --config configs/states/co-schools.toml --data-dir /private/panopticon source archive-queue dolores-board-index --max-fetches 2 --dry-run
```

Remove `--dry-run` only after the queue shows the expected digest-bound candidates. Repeat `review capture/record` for `dolores-board-pdf-documents` before any PDF fetch.

## Prerequisite check (this environment)

| Prerequisite | State |
|---|---|
| `pnull` binary | **missing** in this checkout (`target/debug/pnull` absent) |
| Bubblewrap / Poppler / Tesseract | **all missing** |
| Private data store (`/var/lib/panopticon`, `/private`) | **missing** |
| Source review for Dolores | **not recorded** |

So even with a recorded review, the first real capture cannot run here until the
binary, sandbox/tools, and private store exist.

## What still blocks a first capture run

- **Private store:** required to persist receipts, canonical records, and any
  promotion. A review alone permits retrieval; it does not provide storage.
- **OCR:** not required to enumerate or capture text PDFs. It becomes necessary
  only if captured packets are scanned/mixed and must be screened completely.
- **Release export:** separate scope; the 12 release-endpoint reviews cover the
  five-case snapshot, not this school source.

## Addendum (2026-12-04) — independent sources for the ccdhhdb tenant boards

Each of the five boards bound to the `ccdhhdb.colorado.gov` tenant now has an
independent official source (HTTP 200, full register-name match, preserved
bytes + SHA-256) in
`fixtures/co-inventory/statewide/ccdhhdb-tenant-sources.json`:

| Board | Independent source |
|---|---|
| Aging, Colorado Commission on the | cdhs.colorado.gov commission page |
| Brain Injury Board, Colorado Traumatic | SL 02-324 (leg.colorado.gov) |
| Child Support Commission | cdhs.colorado.gov commission page (monthly meetings, member list) |
| Communication Services for People with Disabilities Enterprise | sensecolorado.gov about-us + /enterprise-board |
| Human Services, State Board of | cdhs.colorado.gov department page |

**Owner choice:** the single `ccdhhdb.colorado.gov` review (one scope, five
bindings) remains the smallest unlock; alternatively, one `cdhs.colorado.gov`
tenant review now covers **three** of the five boards, with the other two on
leg.colorado.gov and sensecolorado.gov. Both routes are fully specified in the
evidence file; either may be recorded with `pnull source review record`.

## Addendum (2026-12-16) — automated path supersedes per-source owner review

The per-source human review described above is no longer required for unattended coverage. The repository now has an automated source policy (`source review auto` in the Rust CLI and `automated-source-policy-v1` in the Python collector) that records technical eligibility, robots responses, request bounds, and public HTTPS access while recording its authority as `automated` rather than a person. The automated coverage pipeline uses this path for official public sources and labels resulting records `automated_checks_passed_not_human_reviewed`. The historical observations and owner-review request above remain for the record, but no owner action is needed to start the automated collection matrix.
