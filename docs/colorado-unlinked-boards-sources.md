# Independent official sources — 23 unlinked board bodies (December 4, 2026)

The board review packet (2026-12-01) triaged **23 board bodies with no official
link** in the Governor's Boards and Commissions Directory
(`board-records-review-packet.json`, `triage.unlinked_bodies`). Rather than treat
them as part of the robots-blocked group, each was investigated against
**independent official sources**: the board's own official site, or an official
state record (enabling statute/slated bill, executive order, audited statement,
board agenda, appointment announcement, or department page) that names the body.

Artifact: `fixtures/co-inventory/statewide/board-official-sources.json`
(schema `pnull-board-official-sources-v1`), with raw fetch evidence in
`board-sources-verify.json`, `board-sources-verify-B.json`,
`board-sources-verify-C.json` and body bytes in `board-sources-bodies/`.

## Result

| State | Count |
|---|---:|
| Exact-name verified (HTTP 200, every significant register-name token) | **19** |
| Verified with a documented name variant (one token) | **3** |
| Unresolved (official record naming the body not located) | **1** |
| Total | 23 |

## Exact-name verified (19)

| Body | Official source (HTTP 200) |
|---|---|
| 911 Services Enterprise | PUC-hosted 911SE bylaws (SB 24-139; puc.colorado.gov) |
| Advisory Committee on Governmental Accounting | Governor's appointment announcement (colorado.gov) |
| Black Historical and Cultural Studies Advisory Committee | Governor's appointment announcement (colorado.gov) |
| Colorado Sexual Assault Forensic Medical Evidence Review Board | SB25-304 bill page (leg.colorado.gov) |
| Commission on Property Tax | Year-round committee page (leg.colorado.gov) |
| Community Rail Safety Advisory Committee | Committee meeting agenda (puc.colorado.gov) |
| Coordinating Council for the Interstate Compact on Educational Opportunity for Military Children | Governor's appointment announcement (colorado.gov) |
| Energy Research Authority, Colorado | Summary of 2014 Energy Legislation (leg.colorado.gov) |
| Ethics, Governor's Board of | 1994 SL 216 (leg.colorado.gov), C.R.S. 24-18-112 “board of ethics for the executive branch … office of the governor” |
| Geologic Storage Stewardship Enterprise | HB25-1165 (leg.colorado.gov) |
| Independent Judicial Discipline Adjudicative Board | HCR23-1001 bill page (leg.colorado.gov) |
| Independent State Elected Official Pay Commission | 2025 pay report (dhr.colorado.gov) |
| Public Guardianship Commission | OPG commission meeting notice (colorado-opg.org) |
| Regional Planning Roundtable Commission | DOLA regional roundtables page (dlg.colorado.gov) |
| Rocky Mountain Low-Level Radioactive Waste Compact | Compact board site (rmllwb.us) |
| Rural and Frontier Hospital Capital Needs Task Force | HB25-1223 bill page (leg.colorado.gov) |
| Small Business Recovery Loan Program Oversight Board | HB20-1413 bill page (leg.colorado.gov); CLIMBER Act, C.R.S. 24-36-204 |
| Uninsured Employer Board | CDLE fund page (cdle.colorado.gov) — the link the register itself carries on the “The Uninsured Employer Board” duplicate row |
| Workers’ Compensation Cost Containment Board | CDLE 7 CCR 1101-6 rules (cdle.colorado.gov) |

## Name variants (3) — documented, not guessed

| Body (register name) | Official name | Source |
|---|---|---|
| Examiners of Water Well and Ground **Heath** Exchanger Contractors | “Ground **Heat** Exchanger” — register typo | DWR boards & commissions page (dwr.colorado.gov); C.R.S. 37-91-103 |
| School Safety **Research** Center Advisory Board | “School Safety **Resource** Center” | oss.colorado.gov advisory board page; C.R.S. 24-33.5-1801 |
| Colorado Bureau of Investigation, Forensic Services **Commission** | “Forensic Services **Committee**” | Executive Order B 2024 002 (governor serials); cbi.colorado.gov committee page |

## Unresolved (1)

| Body | Why |
|---|---|
| Colorado River Adaptive Management Work Group | No official record naming the body located 2026-12-04. The federal **Glen Canyon Dam Adaptive Management Work Group** (USBR) is a distinct entity and was deliberately not conflated with this state work group. |

## What this does and does not establish

It links 22 of the 23 register rows to an independent official source with
preserved bytes and digests. The bodies were already in
`boards-directory.json`; no body is added or removed, and no meeting, document,
interval, or decision is claimed. These sources are **content-verified, not
policy-reviewed**: owner source-policy attestation (packet workflow) still
governs capture.
