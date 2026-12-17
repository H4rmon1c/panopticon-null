import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { validateAutomatedReport } from "../automated-api.js";

const current = JSON.parse(readFileSync(new URL("../public/automated-coverage.v1.json", import.meta.url)));
const clone = () => structuredClone(current);
function withDecision(report) {
  const body = report.bodies[0];
  report.decisions.push({
    id: `decision-${"a".repeat(24)}`, state: "current", review_state: "automated_checks_passed_not_human_reviewed",
    body_id: body.body_id, meeting_id: null, decision_date: "2026-01-01", title: "Approved: Flock Safety",
    signals: ["Flock Safety"], action: "approved", outcome: "approved", vote_scope: "item",
    aggregate_outcome: null, contract_link: "not_established",
    evidence: { source_url: "https://example.gov/minutes.pdf", sha256: "b".repeat(64), locator: "page 1 line 2",
      quote: "Motion approved.", quote_sha256: "c".repeat(64) },
    context_evidence: { item_quote: "Flock Safety cameras", item_locator: "page 1 line 1", signal_quotes: [] },
    evidence_chain: [], gaps: ["approval recorded; payment, execution, and deployment are not established"],
    privacy_state: "clear", extraction_version: "test", body_name: body.body_name, body_kind: body.body_kind,
    officials: [{ name: "Jane Doe", value: "Aye", scope: "item", role: "recorded vote", official_id: `official-${"d".repeat(24)}` }],
    stage: "automated_published",
  });
  report.counts.decisions_evidence_backed = 1;
  report.counts.named_votes_direct = 1;
  return report;
}

test("the published automated report validates", () => {
  validateAutomatedReport(clone());
});

test("synthetic automated decisions validate and preserve required boundaries", () => {
  const report = withDecision(clone());
  validateAutomatedReport(report);
  for (const change of [
    (value) => { value.private_note = "do not publish"; },
    (value) => { value.decisions[0].evidence.source_url = "http://example.gov/minutes.pdf"; },
    (value) => { value.decisions[0].evidence.sha256 = "not-a-digest"; },
    (value) => { value.decisions[0].review_state = "human_reviewed"; },
    (value) => { value.decisions[0].privacy_state = "withheld_personal_information"; },
    (value) => { value.decisions[0].id = `decision-${"e".repeat(24)}`; value.decisions.push(structuredClone(value.decisions[0])); },
    (value) => { value.counts.named_votes_direct = 0; },
    (value) => { value.decisions[0].evidence.quote = "Contact clerk@example.gov about the Flock Safety camera."; },
    (value) => { value.bodies[0].complete_24_month_lookback = true; },
    (value) => { value.bodies[0].policy.extra = "not allowed"; },
  ]) {
    const changed = withDecision(clone());
    change(changed);
    assert.throws(() => validateAutomatedReport(changed));
  }
});
