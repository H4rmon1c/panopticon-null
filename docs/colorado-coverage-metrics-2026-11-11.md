# Colorado coverage measures — November 11, 2026

> **Correction (2026-12-01):** the checked-in public artifact containing the
> 289 references / 61 jurisdictions is `research-signals.json` with
> `generated_at 2026-11-11T23:05:18Z`, not the private 2026-11-12T01:33Z
> snapshot. The table's preliminary-reference column sums to **56**, not 61;
> recomputed distinct jurisdictions are counties 12, municipalities **36**,
> provisional 13. The **545** partial-screen measure cannot be recomputed from
> the public export, where `documents_screened` is 0. These are dated measures,
> preserved as recorded; see `docs/colorado-baseline-reproduction-2026-12-01.md`.


The later private snapshot at 2026-11-12 01:33 UTC contains **289 preliminary
references across 61 mapped jurisdictions**. Those references are leads with
varying evidence, not a count of approvals or independently established cases.
No complete inventory of relevant Colorado decisions exists here, so their
percentage covered cannot be calculated.

Of 4,111 mapped entries, 967 (23.5%) had a website reached. Seven (0.17%)
had at least one retrieved portal or agenda meeting page recorded by the
collector. These are different measures of collection activity, not estimates
of complete jurisdiction coverage. The roster includes 3,595 provisional
special-district entries and is not an inventory of every public body. The
snapshot's document screening states were 28,884 `error` and 1,836
`redirected`; the `error` category includes screens reclassified as incomplete
because their full image, page, or document-part coverage was not established,
not just technical fetch or parser errors. Existing positive references were
retained and remain preliminary.

## Historical partial-screen measure

At 21:47 UTC on November 11, the private collector snapshot recorded at least one document-text
or portal screen for **545 of 4,111 mapped entries (13.3%)**. Document screens in
this historical count lack validated image, page, and document-part coverage;
they have since been reclassified as incomplete and do not establish complete
document screening. This was
an activity measure, not the percentage of Colorado decisions or records
covered. Neither a complete statewide universe of relevant decisions nor a
complete lookback window has been established. The geography includes 3,595
provisional special-district entries and does not represent every public body.

| Mapped government type | Entries | Website reached | At least one document or portal screen | Preliminary reference |
| --- | ---: | ---: | ---: | ---: |
| Counties | 64 | 39 | 23 | 12 |
| Municipalities | 273 | 114 | 56 | 31 |
| School districts | 178 | 153 | 9 | 0 |
| Provisional special districts | 3,595 | 661 | 457 | 13 |
| State | 1 | 0 | 0 | 0 |

For counties and municipalities combined, 79 of 337 (23.4%) had at least one
screen. Across the full roster, 1,580 entries (38.4%) had an attempted website
check; 967 (23.5%) had a reached website. The snapshot contained 283 preliminary
references. These are not counts of approvals or distinct decisions. Failure,
redirect, an empty search, and a reached homepage do not establish absence or
complete coverage.

A separate private shared-host reconnaissance attempted 327 hosts associated
with 1,398 provisional district rows, reached 150 sites and found 92 exact
names on pages. Sixty-eight directly linked documents were screened with no
keyword match. These host-level observations do not establish which district
owns a document and are excluded from the table. The private EFF fallback and
its 381 third-party discovery leads are also excluded. See
[tenant reconnaissance](colorado-district-tenant-reconnaissance.md) and
[third-party discovery](colorado-third-party-discovery.md).
