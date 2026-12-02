# Colorado institutional-body inventory — December 1, 2026

The 4,111-row geography roster covers counties, incorporated municipalities,
unified school districts, and DOLA special districts. It does **not** cover
state agencies, higher-education governing boards, authorities/intergovernmental
bodies, or tribal governments. This inventory adds the classes that have a
reliable official register, and states plainly where no denominator exists.

Artifact: [`data/colorado-inventory/institutional-bodies.json`](../data/colorado-inventory/institutional-bodies.json)
Schema: `pnull-institutional-bodies-v1`

## Summary by class

| Class | Register | Register date/version | Denominator | Represented | Unresolved | In roster? |
| --- | --- | --- | ---: | ---: | ---: | --- |
| State agencies (principal departments) | C.R.S. 24-1-110 | C.R.S. 2024 | 20 | 20 | 0 | no |
| Higher-education governing boards | C.R.S. 23-5-124(6)(c) + 23-71-301 | C.R.S. 2024 | 12 | 12 | 0 | no |
| Sovereign tribal governments | official tribal sites | retrieved 2026-12-01 | 2 | 2 | 0 | no |
| Authorities / intergovernmental | **none found** | — | **no reliable denominator** | 0 counted | — | partly, via DOLA |

**Total registered institutional bodies: 34.** Four authority examples are
listed for orientation and are explicitly **not counted**.

## What the registers account for

**State agencies.** C.R.S. 24-1-110 lists 25 lettered clauses. Twenty create
principal departments; five are repealed or deleted and are accounted for as
excluded, not dropped:
`(f)` repealed, `(h)` deleted, `(j)` deleted, `(p)` deleted, `(s)` repealed.
The register therefore closes exactly: 20 + 5 = 25.

The inventory records the department, not its divisions, boards, or offices.
The Office of the Governor, Office of the Lieutenant Governor, General Assembly,
and Judicial Branch are **outside** this register; they are public bodies but not
principal departments, and are recorded as a known gap rather than folded in.

**Higher-education governing boards.** C.R.S. 23-5-124(6)(c) lists twelve
clauses; clause `(V)` is deleted, leaving eleven active entries. Clause `(VII)`
is the class "board of any local college district"; C.R.S. 23-71-301(1) names
the two districts — **Aims Community College** and **Colorado Mountain College**.
The denominator is therefore 10 named boards + 2 local district boards = **12**.
Campuses are governed by their board and are not separate bodies. The Department
of Higher Education is a coordinating department (already counted above), not a
governing board.

**Tribal governments.** Two sovereign tribal governments have reservations in
Colorado: the **Southern Ute Indian Tribe** and the **Ute Mountain Ute Tribe**.
Their official sites are pinned by digest. Sovereignty matters: Colorado's
public-records regime does not govern them, and this atlas does not claim
coverage of tribal records.

## What has no reliable denominator

**Authorities, intergovernmental bodies, and overlapping bodies.** No
authoritative exhaustive register was found. DOLA's special-district layer
contains some authorities, but it is explicitly provisional and does not
enumerate every intergovernmental body. Four examples are listed
(RTD, DRCOG, SIPA, CNEID) with sources; they are **not** a denominator and
cannot support a completeness claim. This class is a launch gap.

## Completeness claims this supports

- "All 20 principal departments in C.R.S. 24-1-110 (2024) are represented; 0
  unresolved; 5 repealed/deleted clauses excluded by definition."
- "All 12 higher-education governing boards enumerated by C.R.S. 23-5-124 and
  23-71-301 (2024) are represented; 0 unresolved."
- "Both Colorado-resident sovereign tribal governments are represented; 0
  unresolved; records coverage is not claimed."

It does **not** support "every Colorado public body is inventoried." The
authority/intergovernmental class has no denominator, and sub-department boards,
the legislative and judicial branches, and special-purpose bodies remain outside.

## Known gaps

- **Colorado Office of Economic Development** (C.R.S. 24-48.5-101) is a state
  agency outside the 24-1-110 principal-department register; it is not one of the
  20. DOLA's Division of Housing is a division, not a department. Both are
  outside this register and are not counted here.
- Governor/Lieutenant Governor offices, General Assembly, Judicial Branch.
- Boards, commissions, and divisions inside the 20 departments.
- Authorities and intergovernmental bodies (no register).
- School district governing boards are represented only indirectly through the
  178 unified school district rows; the roster is a geography list, not a board
  roster.
- Homepage reachability: two department sites (`cdps.colorado.gov`,
  `earlychildhood.colorado.gov`) did not resolve from the agent host on
  2026-12-01; two higher-ed board pages were not resolved and the institution
  homepage is recorded instead. Identity comes from the statute, not the URL.
- Tribal raw captures are not committed (`file` pointer absent). Southern Ute's
  dynamic homepage digest can no longer be re-verified; Ute Mountain Ute's
  re-verified exactly. Identity comes from the official site and the stated
  scope, not from byte re-verification.

## Reproduce

```sh
python3 scripts/co_inventory_institutions/build.py
python3 scripts/co_inventory_institutions/build.py --check
```

Pinned-source manifest: `fixtures/co-inventory/institutions/manifest.json`.
The two C.R.S. PDFs (25 MB and 4 MB) were fetched and hashed; the exact section
extracts are committed, the raw PDFs are not (size). This is recorded as a
preservation gap for the operator.
