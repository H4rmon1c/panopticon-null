# Colorado launch — public atlas staging report (2026-12-01)

Owner: Chat 2 (public UI / API / staging). Integration lead: Chat 1.
Coordination issue: `H4rmon1c/panopticon-null#67` — *Colorado launch coordination*.

> **Correction (2026-12-01, lead):** known gap 6 below (stale four-case
> `docs/atlas-export.md`) has been corrected, along with the same stale claim in
> `web/panopticon-terminal/README.md` and dated correction banners in the
> historical four-case records. Test results in this report are unchanged; the
> candidate advanced by a docs-only commit after this report was written.

## Verdict

- **Exact integration artifact `ae3044976b82b83a13c08c2e795cd22d18bdb2ef`: PASS with caveats.**
  Build, staged routes, three jurisdiction journeys, public/private separation, count parity,
  rollback and restore all pass against the checked-in release. Caveat: `ae30449` contains
  `co-launch@99a80f2`, not the later consumer hardening described below, so its released-place
  view does not yet show the preliminary screening counts required by the launch brief.
- **Recommended integration of `co-launch`: PASS.** Merging `co-launch` into `ae30449` is
  clean; the merged tree passes the full suite, including the screening legibility check, the
  production-route browser checks, the staged parity script, withdrawal and restore.
- **Live production: NOT TESTED.** No VPS, DNS, TLS, systemd sandbox, Caddy on the real host,
  firewall, live collection, or off-site backup restore was available in this checkout.

Nothing here authorizes a production cutover or public announcement. Those remain owner actions.

## Commits tested

| Ref | SHA | Notes |
| --- | --- | --- |
| Base handoff | `ddadf89c926b3390123976c6c74d040eae3aa00c` | agreed starting SHA |
| Public UI branch | `co-launch` @ `a2a23c7` (at test time) | pushed to `origin` |
| Inventory head | `co-inventory` @ `33f0dc5` | merged by lead |
| Integration artifact | `co-launch-integration` @ `ae3044976b82b83a13c08c2e795cd22d18bdb2ef` | exact SHA supplied by lead |
| Tested merge | `co-launch-integration-tested` @ `fe4a4c7` | `ae30449` + `co-launch@a2a23c7`; the only later commit is this report (docs only) |

Public snapshot digest is unchanged in every tree: `sha256:81f59407f7d97c9be6ec309491b9164d3e0bdf4a3c5ec0153436dbc0e12e3a69`
(schema `pnull-public-snapshot-v1`, 54 entities / 246 evidence / 15 sources / 5 case releases /
47 recorded vote rows). The exporter was not run: the private receipt and source-review store is
not in this checkout. See “What requires the owner host”.

## Environment and tooling

- Linux (Debian 13), Node v24.22.3, Python 3.13.5, Rust 1.89.0 (`cargo build --locked` succeeded
  for `pnull-cli`; binary reports `pnull 0.0.4`), Caddy v2.10.2 (downloaded for local route
  rehearsal), Playwright Chromium 159.0.8154.6.
- No system Chrome/Chromium and no root were available, so the repository’s Chrome
  `--dump-dom` browser step was reproduced with Playwright Chromium against the same URLs and
  assertions. CI’s system Chrome path remains the authoritative browser runner.
- `pnull atlas requirements` returns one PENDING release requirement for the Colorado Springs
  manifest; a real `atlas export` still needs private receipts, source-policy reviews and the
  `atlas_release` allowlist.

## Build and staging commands

```sh
# release build (documented publisher path; a stand-in exporter copies the checked-in,
# digest-bound snapshot because the private receipt store is absent)
STAGE=/tmp/co-merged-stage
# copy repo/web/panopticon-terminal and fixtures/atlas/* into $STAGE/source (see test-publish.sh)
PNUL_REPO_DIR=$STAGE/source PNUL_DATA_DIR=$STAGE/private PNUL_SITE_URL=https://panopticon.fail \
PNUL_RELEASE_ROOT=$STAGE/site/releases PNUL_CURRENT_LINK=$STAGE/site/current \
PNUL_BIN=$STAGE/fake-pnull \
PNUL_TEST_SNAPSHOT=<repo>/web/panopticon-terminal/public/public-snapshot.json \
bash deploy/selfhost/publish.sh

node web/panopticon-terminal/scripts/check-staged-public-parity.mjs "$STAGE/site/current"
```

`publish.sh` generated five case-specific decision pages, the alerts/feed/research/coverage APIs,
the portrait set, and switched one symlink. Observed:

```
generated 5 case-specific decision page(s)
generated alerts API with 5 current records/withdrawals
Coverage: 5 decisions / 4 jurisdictions; 4107 roster entries without indexed records.
published /tmp/co-merged-stage/site/releases/release-20261201T190527Z-ln8wKMOC
Staged public parity passed: 5 decisions, 47 direct vote rows, 289 preliminary references, 4111 directory entries.
```

## Automated verification (merged tree)

| Check | Command | Result |
| --- | --- | --- |
| Public terminal validation | `node web/panopticon-terminal/scripts/validate.mjs` | PASS |
| Staged publication, withdrawal, rollback, parity | `bash deploy/selfhost/test-publish.sh` | PASS (`self-host publication test passed`) |
| Consumer contract / coverage API | `node --test scripts/test-coverage-api.mjs` | 12 pass |
| Alerts API revisions/withdrawals | `node --test scripts/test-alert-api.mjs` | 12 pass |
| Hostile vote data / live refresh | `node --test scripts/test-production-security.mjs` | 3 pass |
| Decision cards | `node --test scripts/test-decision-cards.mjs` | 7 pass |
| Research API/provenance | `node --test scripts/test-research-api.mjs` | 16 pass |
| Client contract | `node --test scripts/test-client.mjs` | 19 pass |
| Commerce City launch card | `node web/panopticon-terminal/scripts/check-commerce-launch-card.mjs` | PASS |
| Castle Rock preserved revision | `python3 web/panopticon-terminal/scripts/check-castle-rock-revision.py` | PASS |
| Health, stale expiry, privacy | `python3 deploy/selfhost/test-health.py` | PASS |
| Locks / directory symlinks | `python3 deploy/selfhost/test-locks.py` | PASS |
| Coherent SQLite backup | `python3 deploy/selfhost/test-backup.py` | PASS |
| Inventory builders reproduce | six `python3 scripts/… --check` commands | 6/6 PASS |

On the exact integration SHA `ae30449`, the same publisher build, the staged parity script, the
Caddy route matrix, the three journeys and rollback/restore also pass. The full browser suite
run against `ae30449` reports one expected mismatch: the assertion
`Recorded vote rows: 9 direct` belongs to the unmerged hardening commit.

## Production-style routes (local Caddy, adapted roots only)

`web/panopticon-terminal/deploy/Caddyfile.example` was validated (`caddy validate … Valid
configuration`) and served the staged release with only the site/status roots and the listen
address changed. The source-controlled Caddyfile itself still hardcodes `/srv/panopticon/...`.

| Route | Result |
| --- | --- |
| `/` | 200, serves `home.html` (`Power leaves a record`) |
| `/index.html?ci=1`, `/index.html?place=<id>` | 200, atlas + place journeys |
| `/home.html`, `/research.html`, `/decisions/<slug>.html` | 200 |
| `/api/v1/{coverage,alerts,feed,research}.json`, `/api/v1/health.json` | 200 JSON |
| `POST /` | 405 |
| `/preview-snapshot.json`, `/.env`, `/pnull.db`, `/fixtures/…`, `/evidence/…`, `/records/…` | 404 |
| Security headers | CSP, HSTS, nosniff, `Referrer-Policy: no-referrer`, Permissions-Policy present |
| API | `Access-Control-Allow-Origin: *`, `Cache-Control: public, max-age=60, must-revalidate` |
| Health | `Cache-Control: no-store` (fixture served with `state: degraded`) |

CSP is strict (`script-src 'self'; style-src 'self'`). The atlas loads and renders with **no
console errors** under it. The only inline style found in shipped HTML was in the `index.html`
`<noscript>` fallback and was moved into `styles.css` by `co-launch@28b4660`; `ae30449` still has
that inline style (cosmetic noscript-only issue, not launch-blocking).

Because Caddy rewrites `/` to `home.html`, the atlas is `/index.html` in production. The public
browser workflow now tests `/index.html?ci=1` (plus `/home.html`) and the journey URLs use
`/index.html?ci=1&place=<id>`, so CI no longer passes only because the dev static server happens
to serve `index.html` at `/`.

## Count parity (all values read from generated artifacts)

| Measure | Snapshot / research | Coverage API | UI | Inventory artifact | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| Released decisions | 5 | 5 | 5 | 5 | agree |
| Jurisdictions with published records | — | 4 | 4 | 4 | agree |
| Roster entries without indexed records | — | 4,107 | 4,107 | 4,107 | agree |
| Direct vote rows | 47 | 47 | 47 | 47 | agree |
| Consent-block rows | 0 | 0 | 0 | 0 | agree |
| Geography entries | 4,111 | 4,111 | 4,111 | 4,111 | agree |
| Preliminary references / jurisdictions | 289 / 61 | — | 289 / 61 | 289 / 61 | agree |
| Decision share pages + withdrawals | 5 | — | 5 | — | agree |

`data/colorado-inventory/atlas-coverage.v1.json` (lead artifact) was compared with
`api/v1/coverage.json` and the public research snapshot for **all 4,111 bodies**:
0 publication-state mismatches, 0 preliminary-state/reference-count mismatches, and 0 bodies
claiming an established search or lookback. Search labels in the artifact are
`not_attempted` 2,530 / `attempted_not_established` 1,577 / `not_established` 4; every one is
rendered as “search coverage not established” with the attempt facts shown separately.

## Three jurisdiction journeys (browser, production routes)

1. **Released decision** — `index.html?place=us-co-place-0816000` (Colorado Springs):
   “Released decision”; 1 decision linked; `Recorded vote rows: 9 direct · 0 consent-block rows`;
   `Read Ordinance 25-93 and its sources`; `Source check date: not published in this release`;
   preliminary screening block with recorded date, incomplete/redirected counts, snapshot date
   and `lookback period not established`; `Search coverage: not established`.
2. **Preliminary reference only** — `index.html?place=us-co-county-08005` (Arapahoe):
   `Preliminary references only`; `8 preliminary source references`; reference kinds; latest
   recorded source check; `Incomplete screening is expected…`; `Search coverage: not
   established`; link to `research.html?jurisdiction=us-co-county-08005` (browser check:
   “8 matches linked to this jurisdiction”).
3. **No indexed records** — `index.html?place=us-co-county-08001` (Adams):
   `Records not indexed`; `A directory website check was recorded on …` (site reached,
   9 incomplete); `not proof that no relevant record exists`; `Lookback period: not
   established`. The browser suite fails if the page contains “no surveillance”, “no matches”
   or “nothing found”.

Also verified in the browser: `research.html` states the snapshot date, `(not live)`,
`N document checks incomplete`, redirects and unknown lookback; decision pages state
`Recorded outcome: Failed` for Denver and the check-date gap; Castle Rock shows the named
`ABSTAINED` position and the unresolved execution/payments gap; Commerce City 2755 and 2756 are
separate pages with separate 7–2 roll calls and distinct vote sources; all 11 motion sidecars
render their “currently unavailable” empty state in a bare build; 390×844 viewports show no
horizontal overflow; keyboard-only flow opens the place dialog, searches across all jurisdiction
kinds, selects by Enter, closes with Escape and returns focus; the homepage renders at `/`.

## Privacy and public/private separation

- Staged release contains no `fixtures/`, `preview-snapshot.json`, `pnull.db`, `.env`,
  `scripts/validate.mjs`, `scripts/build-decision-pages.mjs`, `geography/source-archives` or
  `.git`; tested by `check-staged-public-parity.mjs`.
- `api/v1/research.json` is byte-identical to `public/research-signals.json`.
- The coverage API contains publication states only; search coverage and lookback are `null`
  everywhere. No reviewer notes, receipts, private paths or raw captures are published.
- Server-side, the Caddy private-path rules return 404 (see route table). Host firewall,
  systemd sandboxing and real filesystem ownership remain owner checks.

## Stale, degraded and correction behavior

- The research page is explicitly dated and marked not live; released source check dates are
  labeled “not published in this release”; lookback is null/unknown everywhere.
- `test-health.py` passes failed-stage, stale-timestamp, clock, missing/expired review and
  private-data checks. A degraded `health.json` fixture is served with `Cache-Control: no-store`.
- Withdrawal rehearsal on the built release: a reviewed withdrawn case produces a `noindex`
  “Record withdrawn pending correction” page, an alerts tombstone
  (`state: withdrawn`, `verification_state: WITHDRAWN`, `change: withdrawn`), coverage
  **4 / 3 / 4,108**, and parity still passes. A silently disappearing case fails publication
  (`test-publish.sh`). No public correction fixture exists in the current release; revision and
  withdrawal state transitions are covered by `test-alert-api.mjs`.
- Rollback rehearsal: a failing exporter exits nonzero, the `current` symlink still points at
  the prior release, and `test-publish.sh` leaves no candidate directory behind. Restore: a copy
  of the prior release was served from a disposable location and reported **5 / 4 / 4,107**;
  the live symlink was unaffected.

### Rollback procedure (same as `test-publish.sh` verifies)

```sh
readlink -f /srv/panopticon/site/current           # record the current release
# a failed export never replaces it; investigate /srv/panopticon/status/health.json
ln -s -- /srv/panopticon/site/releases/<prior> /srv/panopticon/site/current.next
mv -Tf -- /srv/panopticon/site/current.next /srv/panopticon/site/current
```

The private collector state is never modified by publish/rollback. Do not delete the previous
release directory until the new one is verified; keep the append-only review/withdrawal history.

## Outstanding issues and gaps

1. **Source check dates are not published.** `sources[].retrieved_at`, `evidence[].retrieved_at`
   and `status.last_publish` are `null` in the exporter output; UI says “Source check date: not
   published in this release”. The exporter already verifies the receipt `retrieved_at` in
   `crates/pnull-publish/src/atlas/v2.rs`; emitting a sanitized `checked_at` (and using the
   alerts API’s existing `source_last_checked_at`) is the agreed post-launch fix.
2. **Preliminary snapshot is dated 2026-11-11** (289 references / 61 jurisdictions) and is not
   live. If the owner host regenerates `research-signals.json` from the private research store
   during the real publish, counts and dates will change; rerun journey 2 and the parity table
   against the generated file.
3. **Motion sidecars are host-dependent.** A bare-build publish writes 11 `not_available`
   stubs (UI total “0 available / 11 not available in this build”); the owner host with the
   research store regenerates 11 available transcripts. Local staging cannot prove the host
   state.
4. **Review expiry:** selected 12-endpoint release matrix records expiry
   `2026-12-09T22:30:23Z`; current validity cannot be checked without the private review store.
5. **No live production verification:** VPS, DNS, TLS/HTTPS, firewall, systemd sandbox, live
   collection, alert delivery and off-site backup restore are untested. `bwrap`-dependent Rust
   tests pass in `ci.yml` on the candidate (run 46723240769, step “Real sandbox extraction
   (Bubblewrap + Poppler)”); this checkout still cannot run them locally because `bwrap` is absent.
6. **Corrected 2026-12-01:** `docs/atlas-export.md` and `web/panopticon-terminal/README.md` now
   describe the five-case release; the historical four-case records carry dated correction banners.
7. **Corrected 2026-12-01:** the apparent `scripts/test-proposal-bridge.mjs` failure was `cargo`
   not being on `PATH`; with `~/.cargo/bin` on `PATH` it passes (173/173 JS tests). It is also in
   CI.

## Checks to rerun if the export changes

`bash deploy/selfhost/publish.sh` → `check-staged-public-parity.mjs` → the three journey browser
assertions (released / preliminary / no-record) → `research.html?jurisdiction=us-co-county-08005`
→ decision pages for the five slugs (outcome + check-date labels) → Caddy route/header matrix and
private-path 404s → `test-publish.sh` withdrawal/rollback. If only `research-signals.json`
changes, rerun journeys 2–3, the research page and the research rows of the parity table.
