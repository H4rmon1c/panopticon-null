# Unattended Colorado coverage pipeline

Date: 2026-12-16. This pipeline exists to remove the per-source human review gate while keeping every publication auditable. It collects official meeting indexes and documents, applies conservative decision and vote extraction, records gaps, and publishes records labelled **automated checks passed · not human reviewed**. It does not impersonate a reviewer or relabel the five existing human-reviewed cases.

## One-command workflow

```console
# Private state outside the public web root
.venv/bin/python scripts/co_inventory_statewide/collect_meeting_month.py \
  --data-dir /private/panopticon-coverage bootstrap

# Continue a bounded, resumable batch; raw bytes/receipts stay private
PNUL_OCR_IMAGE=panopticon-ocr:local .venv/bin/python \
  scripts/co_inventory_statewide/collect_meeting_month.py \
  --data-dir /private/panopticon-coverage collect --limit 200 --per-source 40

# Re-run extraction after installing/enabling OCR (no new HTTP requests)
.venv/bin/python scripts/co_inventory_statewide/collect_meeting_month.py \
  --data-dir /private/panopticon-coverage reprocess

# Sanitized public output
.venv/bin/python scripts/co_inventory_statewide/collect_meeting_month.py \
  --data-dir /private/panopticon-coverage export \
  --output web/panopticon-terminal/public/automated-coverage.v1.json \
  --inventory-output data/colorado-inventory/automated-coverage.v1.json

# Consistent SQLite checkpoint
.venv/bin/python scripts/co_inventory_statewide/collect_meeting_month.py \
  --data-dir /private/panopticon-coverage backup --output /backup/coverage
```

`--month YYYY-MM` limits one invocation to a meeting month. `--source` limits to configured source ids. A batch may end with documents still pending; rerun it, because the SQLite queue is the checkpoint. `status` prints a compact summary. `reprocess` retries extraction on preserved bytes without refetching. The collector never stops a whole run when one document fails.

The native extractor uses `pypdf` for text PDFs, Python for DOCX/HTML, and optional Poppler/Tesseract OCR when installed. If native tools are absent, `PNUL_OCR_IMAGE` may name a local container image with those tools. OCR runs with `--network=none`, a read-only root, bounded tmpfs, memory and pids limits. Without either option image-only pages stay `ocr_required` and are never counted as no-match. The current pipeline does not execute document JavaScript or follow links from documents.

## Source policy without a human reviewer

`configs/states/co-meeting-coverage-sources.v1.json` is the initial official source matrix. It contains:

- school-board official HTML pages and official WordPress media APIs for Dolores, Lake County, Cripple Creek-Victor, St. Vrain, and Big Sandy;
- official town minutes/agenda indexes for Del Norte, Silver Plume, Moffat, Simla, and Saguache;
- 17 single-body official board indexes onboarded from the content-verified, single-body entries in the 2026-12-02 lookback shortlist.

Shared-tenant indexes, http-only calendar leads, blocked pages, and calendar-only school pages were not converted into attributed single-body sources. They remain explicit queue gaps.

Before any source is used, `automated_policy_check` records:

- configured HTTPS page and document-prefix hosts;
- `robots.txt` response status, preserved bytes digest, final URL and request receipts;
- that the official HTML page returned public HTTP 200 HTML and was preserved;
- that robots rules do not disallow the page or document paths;
- applicable byte and interval limits, including an explicit limitation when `robots.txt` returns HTTP 404.

The policy check is stored with actor `automated-source-policy-v1`, policy version `automated-source-policy-v1`, and authority kind `automated` in public output. It is a technical eligibility check, not a human legal review. A source that denies access, returns login/CAPTCHA/challenge content, or disallows the path is blocked and recorded; the collector does not retry around it. Legistar's official API is currently a concrete example: `webapi.legistar.com` returns HTTP 403 for the repository's declared user agent, so the adapter records the six lead clients as blocked instead of changing identity to evade the block.

The Rust CLI now has the matching path:

```console
pnull --config configs/states/co.toml --data-dir /private/state \
  source review auto <source-id> [--expires YYYY-MM-DD]
```

It captures current robots, requires the same preserved-bytes and receipt proof as a manual review, records `reviewer_kind: "automated"` and reviewer `automated-source-policy-v1`, and leaves a current human review in place until it expires. New manual records carry `reviewer_kind: "human"`; legacy records with no authority field deserialize as `legacy_unspecified`. `source review show` prints the authority.

## Decision, vote, and privacy rules

The workflow never treats an agenda title as an approval. Findings move through three distinct layers:

1. **Indexed meeting** — a dated official entry from a live official HTML index or official WordPress media API. Meetings are reconciled by date, type, and source. An empty month is a gap, not evidence that no meeting occurred.
2. **Screened document** — bytes were fetched, digest-bound and extracted. A document with unexamined image-only pages is `partial_text` or `ocr_required`, never complete. A changed source capture preserves both versions and retires the older automated extracts without deleting them.
3. **Evidence-backed action** — a passage must contain a surveillance-technology signal and recorded action wording. Motion segments are evaluated separately so a failed pilot and a later approved ordinance remain distinct. A failed motion is never rewritten as an approval.

Vote extraction distinguishes:

- `item` — the source attaches named positions to that motion;
- `consent_block` — the source recorded a roll call on a consent agenda containing the item; the item has no individual vote established;
- `consent_designated_item` — the source marks an item as consent and attaches the vote there; exact scope needs confirmation;
- `aggregate_only` — "all in favor", unanimous or a tally without names;
- `not_established` — no individual positions established.

Votes for absent, abstaining and recused members are preserved when the roll call names them. A tally never expands into inferred individual votes. Officials receive stable IDs scoped to the public body (`stable_id("official", body_id, normalized_name)`); role/term evidence remains separate. Current automated sources do not claim any portrait. A portrait may exist only when original bytes, source URL, identity support, attribution, and digest are present; absence is "not established."

Public excerpts containing email addresses, phone numbers, SSNs, dates of birth or street-address text are withheld from public output while the private decision record and source digest remain available. Public copies contain no raw archive paths, reviewer notes, credentials, or private-store paths.

## Coverage accounting

The generated report records, per body/source:

- official policy decision and index-check state;
- target months checked, months with indexed meetings, months with screened documents;
- meetings in target, documents discovered/captured/screened/partial/failed;
- current automated decisions, direct named positions, consent-block positions, and votes not established;
- every month's gaps and a `documents_complete` flag meaning only that every indexed meeting document in that month was screened.

`index_checked` means the official index was read, not that the index covers every meeting. A **complete 24-month lookback** additionally requires an index-completeness proof or an official meeting schedule reconciled against the index, all listed meetings accounted for, and all discovered documents screened or explicitly failed. The current report deliberately keeps `complete_24_month_lookbacks` at zero rather than treating 24 months of index reading as complete coverage. A no-meeting month remains a gap. Statewide totals are never projected from the queue.

The durable queue is built separately:

```console
python3 scripts/co_inventory_statewide/build_public_body_queue.py \
  --coverage web/panopticon-terminal/public/automated-coverage.v1.json
```

It merges 4,111 geography rows and 370 institutional/board additions into 4,481 unique public-body IDs. Each row says whether its website is missing, whether a shared host requires tenant attribution, whether DOLA status/duplicate/rename evidence is unresolved, and which coverage layer currently applies. Bodies with automated sources carry measured automated counts; directory presence alone never does. `data/colorado-inventory/public-body-work-queue.v1.json` is the checked-in queue, with the separate measured report at `data/colorado-inventory/automated-coverage.v1.json`.

## Publication and APIs

`export` writes:

- `web/panopticon-terminal/public/automated-coverage.v1.json` — sanitized records, decision evidence, signal context, recognized officials, votes, gaps and measured coverage;
- `data/colorado-inventory/automated-coverage.v1.json` — the same public report for repository consumers.

The atlas page `automated.html` renders those records with the label `AUTOMATED CHECKS PASSED · NOT HUMAN REVIEWED`, shows the source URL, SHA-256, locator, quote, item context, votes, and gaps, and separates consent-block and aggregate votes. Research pages link to it. The deployment manifest includes it and the public-data file; `publish.sh` copies the report to `/api/v1/automated-coverage.json` and optionally regenerates it from a private `PNUL_COVERAGE_DIR` under `PNUL_DATA_DIR`.

`build-alert-api.mjs` remains the verified-case alerts generator. It adds an `automated_coverage_url` link to the alerts API, and current automated decisions are appended to `/api/v1/feed.json` with `_panopticon.kind = "automated_decision"`, `record_kind = "automated_checks_passed_not_human_reviewed"` and `human_reviewed = false`. They never enter `alerts.json` records and never carry a release digest. Existing human-reviewed cases remain intact in the alerts records.

## Operations and recovery

- Raw bytes live under `<data-dir>/artifacts/<sha256>`; fetch receipts under `receipts/`; extracted texts under `texts/`; the queue is `<data-dir>/coverage.sqlite3` in WAL mode.
- The collector refuses a private store inside the public web root and rejects symlink paths. SQLite transactions and an atomic backup command create consistent checkpoints. Copy a backup plus the immutable artifacts/receipts to off-host storage to preserve the evidence archive.
- There are no human approval gates for a source, record, citation, decision, or routine export. A failed or privacy-withheld record is stored and reported, while other records continue. A failed batch keeps its checkpoint and process exit status.
- `scripts/test-colorado-automated-coverage.py` covers adapters, source-policy authority, direct/consent/aggregate/failed votes, privacy withholding, exact locators, idempotence, and publication exclusion of withheld records. `scripts/co_inventory_statewide/test_public_body_queue.py` covers queue merging, missing websites, shared hosts, inactive/duplicate flags, and separation of verified vs automated decisions.
- `cargo test -p pnull-cli automatic_review` exercises the Rust automated policy and manual-review precedence. The full CLI suite requires Bubblewrap for the pre-existing offline demo test; that environment dependency is not caused by this pipeline.

## Known limits at this checkpoint

Initial configured sources are a small, high-confidence slice of the 4,481-body queue. Website discovery for the thousands of bodies with a known site but no meeting index is still a queue action, not an accomplished result. The automatic HTML adapter handles direct HTML-linked PDFs/DOCX and WordPress media APIs; Legistar/CivicPlus/BoardBook need hosted-platform adapters or accessible official mirrors. As of this checkpoint the Legistar API host blocks the declared automated user agent, many board pages contain no direct meeting documents, and scanned documents require OCR. Portraits are not sourced for the automated records. These are real gaps, not no-match findings.
