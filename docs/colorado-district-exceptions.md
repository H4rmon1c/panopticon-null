# District exceptions review — December 1, 2026

Scope: the 10 non-active rows matched to the 3,595-row DOLA provisional layer,
and the 15 repeated district names. Reconciliation with the register was already
complete; this review asks the narrower questions of legal identity and current
status.

Artifact: [`data/colorado-inventory/district-exceptions.json`](../data/colorado-inventory/district-exceptions.json)
Schema: `pnull-district-exceptions-v1`
Source: DOLA `7rar-v5z8` with `lgStatus`, `dateForme`, `dateDisso`, `prevName`,
official URL, and city fields; full response SHA-256
`92aae5cef1c9fa8190f29df97fdca396e63bbbdd9ffae6ead9c3569778aa1adf`
(1,277,017 bytes; the required 25-row subset is committed).

## Non-active rows: 9 of 10 statuses resolved

| LGID | Body | Code | Formed | Dissolved | Resolution |
| --- | --- | --- | --- | --- | --- |
| 65213 | Adonea Metropolitan District No. 1 | 3.0 | 2004-02-03 | 2010-12-14 | dissolved |
| 66659 | Reata Ridge Village Metropolitan District No. 2 | 3.0 | 2016-05-20 | 2017-11-28 | dissolved (successor formed same day) |
| 66840 | Donald Wescott Fire Protection District Northern Subdistrict | 3.0 | 2016-02-25 | 2023-11-30 | dissolved |
| 66906 | East Creek Metropolitan District No. 1 | 2.0 | 2018-05-29 | 2024-03-07 | dissolved |
| 66907 | East Creek Metropolitan District No. 2 | 2.0 | 2018-05-29 | 2024-03-07 | dissolved |
| 67105 | Waterfield Metropolitan District No. 1 | 3.0 | 2019-02-11 | 2021-11-08 | dissolved |
| 67106 | Waterfield Metropolitan District No. 2 | 3.0 | 2019-02-11 | 2021-11-08 | dissolved |
| 67107 | Waterfield Metropolitan District No. 3 | 3.0 | 2019-02-11 | 2021-11-08 | dissolved |
| 67109 | Sabell Metropolitan District No. 1 | 3.0 | 2019-01-24 | 2020-10-15 | dissolved |
| 68053 | Twin Mesa Metropolitan District | 6.0 | 2024-11-06 | — | **unresolved status** |

`dateDisso` is official and establishes dissolution for nine rows. The pinned
metadata does not define what status codes 2.0, 3.0, and 6.0 mean, so the codes
themselves are not interpreted. Twin Mesa has status 6.0, no dissolution date,
and was formed in 2024: **status unresolved**, recorded as provisional.

## Repeated names: 15 groups, 3 resolutions, 12 left provisional

| Name | LGIDs | Resolution |
| --- | --- | --- |
| Mountain Shadows Metropolitan District | 65268, 66480 | **renamed**: 65268 carries `prevName` = Jefferson Center Metropolitan District No. 6 |
| Reata Ridge Village Metropolitan District No. 2 | 66659, 66827 | **dissolved + successor**: 66659 dissolved 2017-11-28; 66827 formed the same day |
| Mountain Vista Metropolitan District | 19072, 65724 | **possible duplicate identity**: same official URL, different formation dates; not merged |
| Four Mile Fire Protection District | 07011, 60018 | distinct provisional (1963 / 1994; different official URLs) |
| Forest Lakes Metropolitan District | 21064, 34011 | distinct provisional |
| Reserve Metropolitan District No. 1 | 26020, 66510 | distinct provisional |
| Reserve Metropolitan District No. 2 | 26021, 66511 | distinct provisional |
| Reserve Metropolitan District No. 3 | 66512, 68222 | distinct provisional (2014 / 2025) |
| Deer Creek Metropolitan District | 30140, 47020 | distinct provisional |
| Fairview Cemetery District | 32005, 42009 | distinct provisional (no dates or URLs) |
| Horse Creek Metropolitan District | 65178, 65289 | distinct provisional |
| Highlands Metropolitan District No. 1 | 66033, 66286 | distinct provisional |
| Highlands Metropolitan District No. 2 | 66034, 66287 | distinct provisional |
| Highlands Metropolitan District No. 3 | 66288, 66786 | distinct provisional |
| Centerra South Metropolitan District No. 3 | 67965, 68131 | distinct provisional (2023 / 2025) |

**Summary:** 9 statuses resolved, 1 status unresolved; 1 rename resolved, 1
succession resolved, 1 possible duplicate unresolved, 12 groups left
provisional; **0 source rows changed, merged, renamed in our data, or deleted.**

Matching every row in a register establishes reconciliation with that register.
It does not establish legal identity or current operating status; those require
their own official evidence, which the formation, dissolution, previous-name,
and URL fields partly supply.

Shared hosts remain preserved as separate bodies. A shared URL is not proof of
duplication, and a repeated name is not a merge instruction.

## Reproduce

```sh
python3 scripts/co_inventory_statewide/district_exceptions.py
python3 scripts/co_inventory_statewide/district_exceptions.py --check
```

## What this changes for launch claims

The 3,595 provisional rows remain provisional. Nine bodies can now be described
as **dissolved on a sourced date**; one remains status-unknown; twelve
name-collision groups remain distinct provisional identities. No case or
surveillance claim may be attached to a dissolved or unresolved identity
without re-checking its successor.
