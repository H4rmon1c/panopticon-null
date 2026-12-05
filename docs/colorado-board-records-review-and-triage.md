# Board records sources — owner review packet and failure triage

Date: 2026-12-02. Derived from the Governor's Boards and Commissions reconciliation
([boards directory](colorado-boards-directory.md)) and the bounded records-index
verification. Machine-readable packet:
[`data/colorado-inventory/board-records-review-packet.json`](../data/colorado-inventory/board-records-review-packet.json)
(schema `pnull-board-review-packet-v1`, built by
`scripts/co_inventory_statewide/build_board_review_packet.py`).

**Nothing in this packet is an approval.** `content_verified` means an official
page was fetched and looked like a meeting/records index. It is not a source-policy
review, not a licence to crawl, and establishes no search coverage.

## 1. Verified indexes deduplicated for review

| Measure | Count |
|---|---:|
| Bodies with a content-verified candidate | 40 |
| Unique sources after dedupe by scheme/host/exact path | **36** |
| Duplicate body bindings retained on shared sources | 4 |
| Official government hosts (`.gov`/`.us`) | 16 |
| Non-government/tenant identity requires review | 20 |
| HTTP-only candidate URLs requiring an HTTPS check | 6 |
| Existing release-review overlaps | **0** |
| Policy-reviewed sources | **0** |
| Owner decisions needed | **36** |

Shape classification of the 36 stored destinations: **23 likely index**, 6 single
meeting-record pages, 2 single documents, 2 third-party meeting registrations,
1 non-record page, 2 requiring a live shape review. Shape is inferred from the
stored URL/title/meeting-link evidence only; the owner review must confirm it.

The one shared source is `ccdhhdb.colorado.gov` (five bodies: Commission on the
Aging, Traumatic Brain Injury Board, Child Support Commission, Communication
Services for People with Disabilities Enterprise, State Board of Human Services).
Its body bindings are retained instead of collapsing the bodies; whether one
review may cover the shared tenant is an owner decision.

## 2. What a real source review requires

From [the source-review operator guide](operator-guide-source-review.md):

1. `pnull source review capture <source_id>` — preserve current robots bytes and a
   fetch receipt (must be within 24 hours of recording).
2. `pnull source review record <source_id> --reviewer <name> --note <text> --expires <date>`
   — a **human reviewer** attests robots and terms, exact hosts/endpoints, limits,
   and expiry.
3. `pnull source review show <source_id>` / `verify <source_id>` — verify the review
   is current and bound to the exact bytes before live retrieval.

- **Who may attest:** the project owner/operator acting as the human reviewer.
  An agent may prepare evidence but must not manufacture an attestation.
- **Existing reviews:** the 12 release-endpoint reviews expire
  **`2026-12-09T22:30:23Z`**; none of their exact host/path scopes overlap these 36
  board sources. Their private store is absent in this checkout, so current validity
  cannot be verified here.
- **A robots check or HTTP 200 is not approval.** A robots `Disallow` would block
  recording/verification even with a reviewer note; seek an official alternate or
  owner decision instead.

## 3. Failure triage — measured at different stages, never summed

| Stage group | Bodies |
|---|---:|
| Homepage skipped by robots (`Disallow`/403 for the collector UA) | 88 |
| Candidate link robots-blocked | 25 |
| Candidate link unreachable | 14 |
| Candidate fetched but no index signals | 3 |
| Audited page with no meeting link or non-HTML | 42 |
| Bodies with no official link at all | 23 |
| **Homepage-blocked ∩ candidate-blocked** | **0** |
| **No-link page ∩ no-signal candidate** | **0** |

The 88 homepage blocks and 25 candidate-link blocks were measured at different
stages, so no body is counted twice; ids for every group are in the packet.
Parent-agency route candidates (to be verified, not attributed): DORA 25
affected bodies, CDPHE 8, DNR 7, CDE 4, DOLA 3, CDHE 3, CDHS and others. These
are routes to investigate, not coverage.

A bounded one-request-per-host audit of six parent landing pages found **0
accessible shared board/meeting calendars**: DORA, CDPHE, DNR and CDHS return
robots HTTP 403 to the collector; CDE's homepage path is disallowed; DOLA's
landing redirect leaves the permitted host scope. All six are preserved as
blockers in the packet (`parent_agency_route_audit`), not as no-record findings.

## 4. Owner decisions required

1. Attest (or decline) review scope/terms for the 36 exact unique sources.
2. Choose review expiry and minimum interval for board records indexes.
3. Decide whether one review may cover the shared `ccdhhdb.colorado.gov` tenant
   with explicit five-body bindings.
4. Decide the route for the 88 robots-blocked pages: request permission, manual
   review outside automation, or leave not established.
5. Decide whether any non-government host (20 sources) can be attributed to the
   public body by official page evidence; otherwise they remain tenant-unverified.

## 5. Reproduce

```sh
python3 scripts/co_inventory_statewide/build_board_review_packet.py
python3 scripts/co_inventory_statewide/build_board_review_packet.py --check
python3 scripts/co_inventory_statewide/test_board_review_packet.py
```

## 6. Addendum (2026-12-04)

The 23 `unlinked_bodies` were investigated against independent official sources:
**22 resolved** (19 exact-name, 3 documented name variants), **1 unresolved**
(Colorado River Adaptive Management Work Group). See
[colorado-unlinked-boards-sources.md](colorado-unlinked-boards-sources.md) and
`fixtures/co-inventory/statewide/board-official-sources.json`. These sources are
content-verified, not policy-reviewed; the owner-attestation workflow above still
governs capture.

## 7. Addendum (2026-12-04)

The shared `ccdhhdb.colorado.gov` tenant (five body bindings, `likely_index`)
now has an independent official source recorded for **every** bound board
(3 of 5 on cdhs.colorado.gov, 1 on leg.colorado.gov, 1 on sensecolorado.gov) —
see `fixtures/co-inventory/statewide/ccdhhdb-tenant-sources.json`. The owner
may review either the ccdhhdb scope or the per-board scopes; the ccdhhdb
tenant row itself remains unverified (redirects to SENSE Colorado; the page
does not prove five separate meeting indexes).

## 8. Addendum (2026-12-04) — oedit family (robots-blocked register pages)

Four of the six oedit-hosted boards now have independent official sources
(HTTP 200, full register-name match, preserved bytes + SHA-256):

- Economic Development Commission — official OEDIT/EDC page (advancecolorado.com), EDC agenda/minutes
- Venture Capital Authority — Governor's Office 2026 announcement
- Creative Industries Council — official OEDIT council page
- Employee Ownership Commission — official OEDIT commission meeting minutes

Unresolved: Tourism Office Board of Directors (OEDIT 2020 board minutes are
CID-encoded without OCR; 2025 Senate confirmation summary on legacy
leg.state.co.us, NXDOMAIN from this egress) and Minority Business Advisory
Council (official agendas CID-encoded or off-host; annual-report page 404).
Evidence: `fixtures/co-inventory/statewide/robots-blocked-oedit-sources.json`
+ `board-sources-bodies/`.

## 9. Addendum (2026-12-04) — cdphe family (robots-blocked register pages)

**All 7** cdphe-hosted boards now have accessible official CDPHE pages (HTTP 200,
full register-name match, preserved bytes + SHA-256):

- Health, State Board of — /board-of-health/meetings (current agenda posted)
- Water Quality Control Commission — /wqcc-meetings
- Solid and Hazardous Waste Commission — /shwc-meeting-information
- Water and Wastewater Facility Operators Certification Board — /wwfocb-meeting-information
- Radiation Advisory Committee — /hm/radregs (redirect target)
- Nursing Homes Innovation Grant Board — health-facilities grant-board page (redirect target)
- Environmental Justice Advisory Board — /ej/advisory-board

The register pages remain robots-blocked; these are the official same-host
board/meeting pages. Evidence:
`fixtures/co-inventory/statewide/robots-blocked-cdphe-sources.json` +
`board-sources-bodies/`.

## 10. Addendum (2026-12-04) — dpo family (robots-blocked DORA licensing boards)

**All 19** dpo-hosted boards now have independent official sources:

- 17 exact-name + NPATCH: named in the official SOS CCR numerical agency list
  (Code of Colorado Regulations, Department of Regulatory Agencies —
  sos.state.co.us/CCR) or the official DORA divisions/programs/boards listing.
- 1 documented name variant: "Board of Registered Psychotherapists" (register)
  vs "State Board of Unlicensed Psychotherapists" (SOS list; C.R.S. 12-125).

The dpo register pages remain robots-blocked; these are separate official
records. Evidence: `fixtures/co-inventory/statewide/robots-blocked-dpo-sources.json`
+ `board-sources-bodies/` (SOS CCR list, DORA listing).

## 11. Addendum (2026-12-04) — mixed batch (9 boards across 9 hosts)

Nine more robots-blocked register pages have independent official records
(HTTP 200, full register-name match, preserved bytes + SHA-256):

- Colorado Charitable Gaming Board — official SOS CCGB meeting agenda (Nov 10, 2026)
- Colorado Commission on Higher Education — official CCHE December 2026 commission agenda
- Real Estate Commission — official DRE CREC meeting minutes (Oct 7, 2025)
- Medical Services Board — official HCPF public-rule-review page
- Colorado Commission on Family Medicine — official governor serial (2012)
- Utility Consumers' Board — official UCB meeting minutes (Apr 13, 2026)
- Colorado Board of Veterans Affairs — official CBVA board-meetings page
- Juvenile Parole Board — official CDHS Division of Community Programs page
- State Board of Equalization — official DOLA SBOE meeting-notice press release

Evidence: `fixtures/co-inventory/statewide/robots-blocked-mixed-sources.json` +
`board-sources-bodies/`.

## 12. Addendum (2026-12-05) — sweep of the remaining blocked pages

The remaining 49 robots-blocked register pages were swept (register page
fetched for its own internal links; first second-official page naming the
board verified). **35 more verified, 14 unresolved with demonstrated
blockers.** Notable: several register URLs 301-redirect to the board's
current official page on a new host (CDE → ed.cde.state.co.us; State
Housing Board → doh.colorado.gov), recorded as the independent source.

**Global position: 74 of 88 robots-blocked boards now have independent
official sources.** The 14 unresolved each carry a demonstrated blocker
(no second official page with the full register name located in the sweep;
Tourism Board additionally blocked by CID-encoded official minutes and the
legacy leg.state.co.us host being NXDOMAIN from this egress). Evidence:
`fixtures/co-inventory/statewide/robots-blocked-sweep-sources.json` +
`board-sources-bodies/`.
