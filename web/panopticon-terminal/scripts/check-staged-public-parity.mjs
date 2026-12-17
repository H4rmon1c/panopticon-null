// Reproducible count parity for a built static release.
// Usage: node scripts/check-staged-public-parity.mjs /var/www/panopticon.fail/current
// Reads only public artifacts from the staged site, so it can be run against the
// production symlink without private state. Exits nonzero on any mismatch.
import { readFileSync, existsSync } from "node:fs";
import { join, resolve } from "node:path";

const site = resolve(process.argv[2] ?? "");
if (!process.argv[2]) throw new Error("Usage: node check-staged-public-parity.mjs <static-site-directory>");
const read = (path) => JSON.parse(readFileSync(join(site, path), "utf8"));
const snapshot = read("public/public-snapshot.json");
const coverage = read("api/v1/coverage.json");
const alerts = read("api/v1/alerts.json");
const research = read("api/v1/research.json");
const feed = read("api/v1/feed.json");
const automated = read("api/v1/automated-coverage.json");
const geography = read("geography/colorado-jurisdictions.json");
const failures = [];
const check = (label, values, note = "") => {
  const clean = values.filter((value) => value !== null && value !== undefined);
  const ok = clean.length > 0 && clean.every((value) => JSON.stringify(value) === JSON.stringify(clean[0]));
  console.log(`${ok ? "PASS" : "FAIL"} ${label}: ${clean.join(" / ")}${note ? ` (${note})` : ""}`);
  if (!ok) failures.push(label);
};

const decisions = snapshot.entities.filter((entity) => entity.type === "DECISION");
const releasedVoteRows = decisions.reduce((sum, decision) => sum + (decision.votes?.length ?? 0), 0);
const consentVoteRows = decisions.reduce((sum, decision) => sum + (decision.consent_block?.roll_call?.length ?? 0), 0);
const activeAlerts = alerts.records.filter((record) => record.state === "active");
const withdrawals = snapshot.withdrawals ?? [];
const researchActive = research.records.filter((record) => record.context_state !== "withdrawn");
const geographyEntries = geography.jurisdictions.length;
const geographySum = Object.values(geography.counts ?? {}).reduce((sum, value) => sum + value, 0);
const decisionPages = decisions.length + withdrawals.length;

check("released decisions", [decisions.length, coverage.totals.published_decisions, activeAlerts.length], "snapshot / coverage / alerts");
check("jurisdictions with released decisions", [coverage.totals.jurisdictions_with_published_records], "coverage");
check("roster entries without indexed records", [coverage.totals.jurisdictions_without_indexed_records, geographyEntries - coverage.totals.jurisdictions_with_published_records], "coverage / roster");
check("direct vote rows", [releasedVoteRows, coverage.totals.direct_vote_rows], "snapshot votes / coverage");
check("consent-block vote rows", [consentVoteRows, coverage.totals.consent_motion_rows], "snapshot consent blocks / coverage");
check("geography entries", [geographyEntries, geographySum, coverage.totals.geography_entries], "roster / roster counts / coverage");
check("preliminary references", [researchActive.length, (research.coverage.matter_references ?? 0) + (research.coverage.document_references ?? 0) + (research.coverage.agenda_portal_references ?? 0) + (research.coverage.official_page_references ?? 0)], "research records / research coverage");
check("decision share pages", [decisionPages], "decisions + withdrawals");
check("automated decisions", [automated.counts?.decisions_evidence_backed, automated.decisions?.length], "report count / records");
const automatedFeed = feed.items.filter((item) => item._panopticon?.kind === "automated_decision");
check("automated feed items", [automatedFeed.length, automated.decisions?.length], "feed / report");
if (automatedFeed.some((item) => item._panopticon?.record_kind !== "automated_checks_passed_not_human_reviewed" || item._panopticon?.human_reviewed !== false)) failures.push("automated feed label mismatch");
if (JSON.stringify(automated) !== JSON.stringify(read("public/automated-coverage.v1.json"))) failures.push("api/v1/automated-coverage.json differs from public/automated-coverage.v1.json");

// Every released decision must have a case-specific share page and an alert record.
const alertIds = new Set(alerts.records.map((record) => record.case_id));
for (const decision of decisions) {
  const page = join(site, "decisions", `${decision.slug}.html`);
  if (!existsSync(page)) failures.push(`missing decision page ${decision.slug}`);
  if (!alertIds.has(decision.slug)) failures.push(`missing alert record ${decision.slug}`);
}
for (const withdrawal of withdrawals) {
  const page = join(site, "decisions", `${withdrawal.case_id}.html`);
  if (!existsSync(page)) failures.push(`missing withdrawal notice ${withdrawal.case_id}`);
}

// The three handoff journeys must resolve to the expected publication state.
const journey = (id) => coverage.jurisdictions.find((row) => row.id === id);
const released = journey("us-co-place-0816000");
const preliminary = journey("us-co-county-08005");
const none = journey("us-co-county-08001");
if (released?.publication_state !== "published_records" || !released.decision_ids.includes("co-colorado-springs-25-581-2025-11-25")) failures.push("released journey state");
if (preliminary?.publication_state !== "records_not_indexed" || preliminary.decision_ids.length) failures.push("preliminary journey state");
if (none?.publication_state !== "records_not_indexed" || none.decision_ids.length) failures.push("no-record journey state");
if (researchActive.filter((record) => record.jurisdiction_ref === "us-co-county-08005").length === 0) failures.push("preliminary journey lost its research references");

// Public/private separation: none of these may exist in a published release.
for (const path of ["fixtures", "preview-snapshot.json", "pnull.db", ".env", "scripts/build-decision-pages.mjs", "scripts/validate.mjs", "geography/source-archives", ".git"]) {
  if (existsSync(join(site, path))) failures.push(`private or operator path leaked: ${path}`);
}
if (JSON.stringify(research) !== JSON.stringify(JSON.parse(readFileSync(join(site, "public/research-signals.json"), "utf8")))) {
  failures.push("api/v1/research.json differs from public/research-signals.json");
}

// Coverage publication state must match the released snapshot, not a search claim.
for (const row of coverage.jurisdictions) {
  const expected = row.decision_ids.length ? "published_records" : "records_not_indexed";
  if (row.publication_state !== expected) failures.push(`coverage state mismatch ${row.id}`);
  if (row.search_coverage?.state !== "not_established" || row.search_coverage.lookback_period !== null) failures.push(`search coverage invented ${row.id}`);
}
if (coverage.lookback_period !== null || coverage.totals.jurisdictions_with_established_search_coverage !== null) failures.push("search coverage invented globally");

if (failures.length) {
  console.error(`\n${failures.length} staged public parity failure(s): ${failures.slice(0, 20).join("; ")}`);
  process.exit(1);
}
console.log(`\nStaged public parity passed: ${decisions.length} decisions, ${releasedVoteRows} direct vote rows, ${researchActive.length} preliminary references, ${geographyEntries} directory entries.`);
