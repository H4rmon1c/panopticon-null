# Colorado public-record coverage contract

The coverage target is every Colorado public body that can make a relevant surveillance-technology decision, regardless of population. A town with 200 residents belongs in the same source queue as a major city. The current geography roster is a starting index, not a complete list of agencies, tribal governments, universities, authorities, or overlapping districts.

## What each public record must show

- **Decision:** the public body, exact matter identifier, date, action, outcome, technology, contract or award connection when established, and a link to each preserved source with an exact locator and SHA-256 digest. An ordinance mention does not become a vendor award.
- **Vote:** every named position the official record supplies, tied to that exact decision or motion. A direct item roll call is shown on the item. A consent-block roll call is shown as block context and never assigned to an individual consent item. An aggregate phrase such as “all in favor” does not establish each person's vote without a named roster and an explicit voting record.
- **Official:** use a stable identity key from the jurisdiction and official record, not a name match across towns. Role and term require their own source. Preserve an official portrait's original bytes and digest and show both a local preview and access to the uncropped original when identity and provenance are established. A missing public portrait is marked “not established”; no image is inferred or generated.
- **Gap or correction:** a relevant decision can be shown with a missing vote, contract, signature, payment, role, or portrait marked “not established.” Later source revisions and corrections must remain visible without overwriting the earlier record.

## Acquisition order

1. Archive the public body's official HTML index, agenda, minutes, contract, and award documents with bounded HTTPS reads and immutable raw bytes.
2. Use an official API when a document omits structured vote rows, to catch a missing document, or to check a changed record. Preserve the API response and exact row locator too. If documents and API disagree, hold the disputed fact for reconciliation instead of silently choosing one.
3. Publish only facts supported by a current source-policy authority (automated technical checks or a recorded human review), raw-byte digests, private fetch receipts, automated evidence/privacy checks, and the case's evidence links. This is a source-level gate that does not require a person to approve every record.

The public atlas reads the local published dataset. It does not call municipal APIs when a visitor opens a map or decision page.

## Automated publication authority

A source, record, citation, portrait, decision, or routine publication must not require human approval one at a time. The coverage pipeline records deterministic checks and its own authority:

- A source-level **automated source-policy check** covers official HTTPS scope, a preserved `robots.txt` response, robots path rules, request bounds, and public-page access. It records actor `automated-source-policy-v1` and authority kind `automated`. It does not claim that a person read the terms.
- A record-level **automated evidence and privacy check** binds the exact source bytes, SHA-256 digest, locator, extraction version, and public excerpt. Records that pass are published as `automated_checks_passed_not_human_reviewed`. A record that fails a privacy or evidence check is withheld or marked unresolved; the run continues with other records.
- The older human-reviewed release path remains for the existing released cases and must not be relabelled as automated. The two states are reported separately and must never be added into one "verified" count.
- Automated reviewers are never given a person's name, and legacy records without an authority kind are labelled `legacy_unspecified`, not assumed human.

A changed source config, robots response, source digest, or extraction version invalidates the affected automated checks. A new check may be run automatically; it must not silently reuse an expired check or a stale capture.

## Coverage accounting

Report these separately for each jurisdiction: official source discovered; automated or human source-policy authority; index captured and last checked; relevant matters found; evidence-backed automated decisions published; human-reviewed released decisions (legacy path); direct named votes; consent-block votes; aggregate-only outcomes; votes not established; verified original portraits; portraits not established; contract/award links established; and unresolved corrections. A map entry without a published case says “Records not indexed,” not “no surveillance.”

A body-month has an official-index check only when the index was actually read for that body. `index checked` is not the same as `24-month lookback complete`. A complete lookback additionally needs a source-level index-completeness proof (or an official meeting schedule reconciled against the index), every listed meeting accounted for, every discovered meeting document either screened or explicitly failed, and missing meetings/documents labelled. Without all of those, report partial body-months, list the gaps, and keep the complete-lookback count at zero. Statewide launch claims require a sourced inventory of public bodies and measured lookback periods, not just a populated geography map or a projected percentage.
