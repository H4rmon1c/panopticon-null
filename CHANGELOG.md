# Changelog

## Unreleased — Unattended Colorado coverage

Adds a resumable, source-bound automated coverage pipeline in `scripts/co_coverage/` and `scripts/co_inventory_statewide/collect_meeting_month.py`: official HTML/CivicPlus/WordPress-media adapters, bounded same-site discovery, content-addressed raw bytes and receipts, PDF/DOCX/HTML extraction with optional OCR, conservative decision and vote screening, privacy withholding, measured body-month coverage, and idempotent publication. Adds a 4,481-body public-body work queue, the `automated.html` atlas view, `/api/v1/automated-coverage.json`, clearly labelled automated feed items, and a Node validator. The Rust CLI gains `source review auto` with an explicit `reviewer_kind` (`human`, `automated`, or legacy unspecified); automated checks never certify human review. Site-policy permissions and the existing five human-reviewed cases remain distinct. 13 Python tests, 15 affected Node tests and 6 focused Rust tests cover the new path.

All notable changes to Panopticon Null are documented here. This project adheres to semantic versioning.

## 0.0.4c — "Snapshot Row Persistence" (Phase 1: Make Main Trustworthy)

Hardens the 0.0.4 procurement change-detection path so it compares immutable data stored for
the exact previous snapshot, never reconstructed history from fixtures or files on disk.
Remains correct across process restarts, fixture deletion, upgrades, and repeated ingestion.

1. **Snapshot-row storage.** Every immutable procurement snapshot now persists the exact
   parsed row set it captured: `snapshot_rows` (`snapshot_id`, `seq`, stable `row_key`,
   normalized `canonical` fields, deterministic per-row `row_digest`, original `raw_json`) and
   `snapshot_row_sets` (`expected_count`, `row_set_digest`, `parser_version`, `schema_version`)
   to distinguish a valid zero-row capture from a legacy snapshot whose rows were never
   preserved. `SCHEMA_VERSION = 4`; the transactional migration preserves every 0.0.1–0.0.4
   row byte-for-byte and never fabricates rows for legacy snapshots.
2. **Eliminated filesystem-derived history.** `refresh_live_with` no longer reads
   `prior_rows_from_disk` from preserved fixtures. Change detection loads the exact previous
   snapshot's rows from the database via a metadata-verified loader that checks per-row
   digests, expected count, and the row-set digest, and fails closed on any mismatch. A
   restart-and-delete test proves a second snapshot is still compared correctly after the
   source fixture is gone.
3. **Evidence integrity preserved.** Every change remains bound to the exact old and new
   snapshots with both digests; alerts stay bound to the snapshots they were created against
   even after a later snapshot is ingested. Legacy snapshots with no preserved rows degrade to
   no reported diff (a documented evidence limitation), never a reconstruction. Row-set
   conflicts on repersist fail closed.
4. **CI repair.** The `nix flake check` step wraps in `.github/scripts/retry-nix-flake-check.sh`,
   which retries only transient crates.io `.crate` download failures (HTTP 403/5xx from
   `static.crates.io` on a fresh Nix store) and fails immediately on genuine source-code/eval
   errors, so real defects are never masked and the check stays required.

Honest limitation resolved: 0.0.4's refresh read prior rows from the preserved fixture on
disk; 0.0.4c removes that path entirely. Remaining limitation: legacy snapshots captured
before 0.0.4c have no stored rows and produce no diff until their rows are next captured;
`processing_runs.completed_at` remains a wall-clock, non-deterministic field.

## 0.0.4 — "The Public Ledger"

Closes the four gaps left when 0.0.3's procurement chain ended in local state: the chain
becomes public, changes to official records become alerts, and the records-request loop
closes — all behind the existing human review and privacy gates, under the rule
**"follow the money without inventing the links."**

1. **Procurement change alerts.** Re-ingesting a reviewed surface that differs from the
   latest snapshot produces deterministic, idempotent alerts `record_added`/`record_modified`/
   `record_removed`. Award-row `record_modified` carries a field-level diff (field name, old
   raw value, new raw value). Row identity is a stable key (official identifier where present;
   otherwise a digest over the row's normalized field values). Removals are phrased as
   comparisons, never legal conclusions. Alerts flow into the existing Alert store; `pnull
   alerts` lists both the v0.0.1 taxonomy alerts and the procurement change alerts. X drafts
   reuse the existing pipeline verbatim (dry-run default, exact-digest approval, canonical-URL
   check, credentials gate, reconciliation). No surveillance labeling: taxonomy matches appear
   only as optional metadata "surveillance-related terminology observed, rule `<rule-id>`".
2. **Publish the procurement chain.** `pnull build-site` publishes from the SAME deterministic
   case-file JSON as `case build` (one source of truth): a matter list at
   `/co/procurement/index.html` plus a per-matter page with timeline, roles, raw/parsed money,
   citations, contradictions, coverage gaps, a "what changed" section from supersessions,
   provenance, a SHA-256 manifest, and a limitations block. Gates fail closed: every citation
   needs an Approved citation-review bound to exact digests; a `procurement_casefile`
   publication-allowlist category is required; the privacy backstop runs over all rendered text
   incl. vendor names and raw money. Pending/rejected/stale/mismatched pages are withheld with
   a "publication withheld pending review" note. The Atom feed runs under identical gates.
   `pnull procurement publish-ready <matter-id>` reports gate state without publishing.
3. **CORA request ledger.** Append-only, fully local, never sends. States
   `drafted`/`submitted`/`response_received`/`gap_resolved`/`still_unresolved`. No transition
   is reversed or edited; corrections are new events. The tool never guesses a recipient and
   never claims a legal deadline. Commands: `pnull cora list [--matter <id>]`,
   `pnull cora show <request-id>`, `pnull cora submit <request-id> --operator NAME --date
   YYYY-MM-DD --tracking REF [--recipient-note TEXT]`, `pnull cora response <request-id>
   --evidence-id EID [--note TEXT]`.
4. **Second snapshot in-place-edit demonstration.** `fixtures/procurement/contract-awards-2.html`
   is a labeled SYNTHETIC demonstration fixture derived from the preserved official snapshot
   (not an official record): it edits one amount + one vendor name + adds notes on `Q25-130ZM`
   (record_modified), removes `R24-T114JD` (record_removed), and adds `R25-044AB`
   (record_added). The demo re-ingests it and shows supersession + diff + alerts +
   RecordCorrected/RecordRemoved events + "what changed".
5. **Explicit official-relationship links ("who authorized it").** Source adapters may declare
   reference fields; a link (kind `official_relationship`) is recorded only when a declared
   reference field of one preserved record contains an exact match of an identifier stored for
   another record AND both endpoints resolve to stored snapshots with valid SHA-256 digests.
   Near-miss identifiers become candidates in the reconciliation review queue, never auto-links.
   The demo records ZERO such links (absence proven, not fabricated).
6. **`pnull procurement refresh`.** `pnull procurement refresh <source-id> [--live]`.
   `--dry-run` is the default and prints the planned fetch with zero network. `--live` requires
   the persistent source-review gate (refuse on no review, expired review, config change, host
   change, out-of-scope endpoint), one request at a time, DNS-safe HTTPS, conditional request
   where an ETag exists, and aggregate budgets. Live path: fetch → new snapshot (or 304
   provenance) → change detection → alert count + matter ids → coverage-ledger entry. Fails
   closed on refusal/failure. The demo never invokes this command.
7. **Schema v3 + real 0.0.3 upgrade fixture.** `SCHEMA_VERSION = 3`; transactional migration
   preserves every 0.0.1/0.0.2/0.0.3 row byte-for-byte. New tables: `procurement_alerts`,
   `cora_requests`, `official_relationships`, `supplied_records`. Upgrade test loads the real
   0.0.3 fixture `fixtures/migration/v0.0.3-minimal.sql`; failure-injection tests prove atomic
   rollback.

Also in 0.0.4: the workspace version bumped to 0.0.4 everywhere; the offline demo extended
(re-ingests the second contract-award snapshot, publishes procurement pages + Atom entries,
produces one dry-run X draft for a procurement change alert, and registers a transit-fare CORA
request in `drafted` state); documentation updates (`docs/validation-0.0.4.md` and the roadmap).

Honest limitations: there is no live second snapshot — the second contract-award surface is a
synthetic, labeled demonstration fixture derived from the preserved official snapshot; the demo
records zero official-relationship links (absence proven, not fabricated); and refresh change
detection reads prior rows from the preserved fixture on disk because snapshots store metadata
not raw bytes.

## 0.0.3 — "The Procurement Chain"

Turns isolated evidence receipts into a verifiable institutional money trail
(solicitation → amendment → award → contract → expenditure). Governed by the rule
**"follow the money without inventing the links"**: records are connected only when the
evidence supports the connection.

1. **Source-authority model and persistent coverage ledger.** Every procurement source
   carries an authority classification (authoritative, official informational mirror,
   official financial export, official meeting/legislative record, operator-supplied,
   unreviewed, restricted/inaccessible). Every acquisition records source identity,
   retrieval timestamp, persisted-byte SHA-256, HTTP provenance, parser/schema version,
   date range, record count, completion state, authority, failures, completeness, and
   review state. Coverage states include `complete`, `partial`, `informational_only`,
   `access_blocked`, `terms_unreviewed`, `schema_changed`, and `unknown` (default
   `unknown`/`partial`). Absence from a partial source is phrased "Not observed in the
   checked sources," never "No contract exists."
2. **Immutable source snapshots + change detection.** Every fetched page/export/document is
   an immutable snapshot. Changed official bytes produce a second snapshot linked by
   revision/supersession with a deterministic record-level diff; old artifacts and derived
   observations are never rewritten. A `304` records provenance without duplicating the
   artifact. Embedded links are never auto-followed.
3. **Procurement domain model.** Matters, events (solicitation published, amendment,
   award announced, contract executed, expenditure reported, record corrected/removed),
   identifiers (never merged across differing formats without a deterministic rule +
   tests), money (never floating point; raw strings preserved; exact/zero/N/A/various/
   IDIQ/unknown/unparseable kept distinct), and organizations (source spelling preserved;
   non-exact matches to human review; no auto-merging of subsidiaries/joint ventures/
   similarly named firms).
4. **Bounded ingestion adapters.** Contract-award table with row-level provenance;
   solicitation mirror carrying its incompleteness warning; documented negative capability
   finding for OpenBook COS (budget-level only, no vendor-level expenditure linkage); safe
   operator-supplied public-record import path treating supplied files as hostile.
5. **Reconciliation.** Automatic connections only via exact normalized identifiers,
   explicit official relationships, or existing evidence-backed relationships. A
   reconciliation-review queue holds candidate matches, vendor aliases, conflicting
   amounts/dates, duplicate/revised rows, missing documents, and vanished records; every
   decision is immutable and auditable.
6. **Case files.** Deterministic JSON + Markdown case files with a chronological timeline,
   organizations in documented roles, raw and parsed money, exact citations, source-authority
   labels, contradictions, missing documents, coverage, provenance, a SHA-256 manifest, and
   a limitations section. Files stay drafts until the citation-review and publication
   allowlists pass.
7. **Gap-driven CORA drafts.** A command generates a local, unsent Colorado Open Records Act
   draft from unresolved gaps. It never sends, never guesses an email recipient, and states
   that operator/legal review is required.
8. **Real case study + benign control.** The Next-Generation Transit Fare Collection System
   RFI (R26-023AB) is ingested as an RFI (not an award or contract) with no mass-surveillance
   labeling and an explicit gap where no executed contract or payment was located. A benign
   control matter (Crack Seal Materials award) proves ingestion does not automatically turn
   every purchase into a surveillance accusation.
9. **Hostile-input tests + CSV safety.** Malformed/deeply nested HTML, unexpected columns,
   duplicate/reordered rows, Unicode and hostile vendor names, huge numbers, currency
   ambiguity, broken CSV quoting, and source schema drift are exercised. CSV exports
   neutralize spreadsheet-formula injection.
10. **Schema v2 + real 0.0.2 upgrade fixture.** `SCHEMA_VERSION = 2`; transactional
   migration preserves all 0.0.1/0.0.2 rows byte-for-byte; upgrade test loads a real 0.0.2
   database fixture; failure-injection tests prove atomic rollback.

Also in 0.0.3: the nine-crate layout (added `pnull-procurement`); expanded documentation
(`docs/procurement-methodology.md`, `docs/migration-v0.0.3.md`, `docs/validation-0.0.3.md`,
`docs/0.0.3-source-survey.md`).

The offline demo's taxonomy step for the supporting presentation (a PowerPoint-derived PDF)
is environment-robust: where a constrained build sandbox cannot reliably extract that PDF's
text layer, the demo falls back to a deterministic finding referencing the same verified
fixture rather than failing the whole offline demo. The taxonomy link is established by the
preserved presentation itself, never invented; where extraction succeeds the live scan path
is used unchanged.

## 0.0.2 — "The Verifiable Receipt"

Deliverables added in this release:

1. **Page-accurate PDF citation geometry.** Immutable text maps (evidence ID, page, page width/height, rotation, coordinate system `pdf_user_space_points_bottom_left_y_up`, extracted words, word bounding boxes, extractor + version, text-map digest, relation to source digest). Bounding rectangles are validated (negative coordinates, inverted rects, out-of-bounds, missing pages, quote mismatch all rejected). New commands: `pnull citation show <id>`, `pnull citation render <id> --output review.png`. OCR uses deterministic Tesseract TSV with a pixel-to-page transform; OCR confidence is metadata, never proof.
2. **Immutable processing-run provenance.** Every ingestion/reprocessing job records schema version, Panopticon Null version, source revision, rules digest, state-config digest, input evidence IDs, native tool names + versions (Poppler, Tesseract, bubblewrap, prlimit), sandbox backend + version, configured budgets, actual aggregate resource consumption, start/end timestamps, outcome, structured errors, and output artifact IDs + digests. Stored as supplemental records; v0.0.1 records are not rewritten. Offline tests inject clocks and build metadata.
3. **Real extraction sandbox + aggregate job budgets.** Linux bubblewrap sandbox (no network namespace, no inherited secrets, no writable access outside a dedicated temp output dir, read-only exact inputs, new process/session boundaries, CPU/memory/file-size/output-size/wall-time limits via prlimit, cleanup on success/failure/timeout/interrupt). Live PDF/OCR ingestion fails closed when the sandbox cannot be established. Aggregate budgets bound downloaded bytes, attachments, PDF pages, OCR pages, extracted bytes, child processes, CPU, and wall clock.
4. **DNS-safe HTTP provenance + conditional retrieval.** Per-request/redirect provenance; never persists cookies/authorization headers/bearer tokens; rejects non-public addresses; fails closed on mixed public + prohibited DNS answers; HTTPS required with no cert-validation disabling; conditional requests via `If-None-Match`/`If-Modified-Since` (a 304 references prior evidence, never a new blob); resolver/transport abstractions keep CI offline.
5. **Persistent robots/terms review.** `pnull source review capture/record/show/verify`. Immutable review artifacts; live retrieval refuses on no review, expiration, config change, host change, out-of-scope endpoint, or prior restriction. The ephemeral `--robots-reviewed` flag is deprecated.
6. **Bounded Legistar pagination + attachment discovery.** One request at a time, configurable page size, hard max pages/events/matters/attachments, aggregate budgets, dedup by official identifiers, repeated-page detection, deterministic ordering, conditional requests, fail-closed on malformed identifiers/unknown hosts. Discovery only through documented official fields + reviewed hosts. Commands: `pnull ingest`, `pnull matter list/show/attachments`.
7. **Explicit subjects/actions/document roles.** Versioned domain types (Subject, Action, DocumentRole). Every action identifies its exact subject + citations; no action transfer between subjects in the same matter. A regression test proves Ordinance 25-93 approval cannot become an Axon/Flock purchase assertion.
8. **Human citation-review queue.** Append-only Pending/Approved/Rejected/NeedsContext/Superseded; each decision binds exact digests; changing any bound value invalidates approval; structured publication allowlists. Commands: `pnull review list/show/approve/reject/supersede`. Site/Atom/X fail closed on pending/rejected/stale/mismatched decisions.
9. **Safe reconciliation of uncertain X threads.** Dry-run default; `pnull x attempts/status/reconcile`; append-only operator decisions; no blind retry; no audit-history deletion; no live X transport in tests/demos.
10. **Second genuine Colorado Springs matter.** Ordinance No. 15-84 (2015), matter 15-00663, preserved at `fixtures/co2/`. The surveillance-technology link is documented via the preserved 2025 presentation as supporting evidence, not asserted by the 2015 action itself.

Also in 0.0.2: SQLite schema versioning (`PRAGMA user_version`, `SCHEMA_VERSION = 1`) with transactional v0.0.1 upgrade, committed migration fixture, and rollback on failure; the eight-crate layout (added `pnull-geometry`, `pnull-http`); expanded documentation.

## 0.0.1

Initial release: one Colorado Springs vertical slice with official Legistar ingestion, preserved evidence, deterministic taxonomy, cautious classifications, meaningful version changes, SQLite, static publication, Atom feed, and citation-bound dry-run X drafts.
