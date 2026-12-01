import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, mkdtempSync, mkdirSync, writeFileSync, symlinkSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { buildCoverage, boundedJson, writeCoverage } from './build-coverage-api.mjs';
import {
  coverageTotalsModel, coverageDecisionsFor, findCoveragePlaces, loadMotionSidecarSummary,
  placeRecordView, researchPlaceIndex, researchPlaceSummary,
} from './24-colorado-coverage.mjs';

const snapshot = JSON.parse(readFileSync(new URL('../public/public-snapshot.json', import.meta.url)));
const geography = JSON.parse(readFileSync(new URL('../geography/colorado-jurisdictions.json', import.meta.url)));
const research = JSON.parse(readFileSync(new URL('../public/research-signals.json', import.meta.url)));
const publicSnapshot = { ...snapshot, mode: 'public' };

test('real release counts decisions, not map entries or held cases', () => {
  const report = buildCoverage(snapshot, geography);
  assert.equal(report.coverage_state, 'partial');
  assert.equal(report.lookback_period, null);
  assert.equal(report.totals.geography_entries, 4111);
  assert.equal(report.totals.published_decisions, 5);
  assert.equal(report.totals.jurisdictions_with_published_records, 4);
  assert.equal(report.totals.jurisdictions_without_indexed_records, 4107);
  assert.equal(report.totals.jurisdictions_without_published_decisions, 4107);
  assert.equal(report.totals.jurisdictions_with_established_search_coverage, null);
  assert.equal(report.totals.direct_vote_rows, 47);
  assert.equal(report.totals.consent_motion_rows, 0);
  assert.equal(report.jurisdictions.find(row => row.id === 'us-co-place-0812415').coverage_state, 'published_records');
  assert.equal(report.jurisdictions.find(row => row.id === 'us-co-place-0870360').coverage_state, 'records_not_indexed');
  assert.deepEqual(buildCoverage(snapshot, geography), report);
  assert.equal(JSON.stringify(report).includes('reviewer'), false);
});

test('publication and geography cannot invent a completed search or no-match finding', () => {
  const changed = structuredClone(snapshot);
  changed.search_coverage = { state: 'searched_no_match', last_searched_at: '2026-11-10T00:00:00Z', receipt_count: 100 };
  changed.entities.find(row => row.type === 'JURISDICTION').last_searched_at = '2026-11-10T00:00:00Z';
  const roster = structuredClone(geography);
  roster.jurisdictions[0].search_coverage = changed.search_coverage;
  const report = buildCoverage(changed, roster);
  const unknown = { state: 'not_established', last_searched_at: null, lookback_period: null, source_count: null, document_count: null, receipt_count: null };
  assert.deepEqual(report.search_coverage, unknown);
  for (const row of report.jurisdictions) {
    assert.deepEqual(row.search_coverage, unknown);
    assert.equal(row.publication_state, row.decision_ids.length ? 'published_records' : 'records_not_indexed');
  }
  assert.ok(report.jurisdictions.some(row => row.publication_state === 'published_records'));
  assert.ok(report.jurisdictions.some(row => row.publication_state === 'records_not_indexed'));
  assert.doesNotMatch(JSON.stringify(report), /searched_no_match|2026-11-10T00:00:00Z/);
});

test('synthetic and preview snapshots never become coverage', () => {
  for (const key of ['demo', 'preview']) {
    const changed = structuredClone(snapshot);
    changed[key] = true;
    assert.throws(() => buildCoverage(changed, geography));
  }
});

test('ambiguous or missing geographic bindings fail instead of hiding published decisions', () => {
  const duplicated = structuredClone(geography);
  duplicated.jurisdictions.push(duplicated.jurisdictions[0]);
  assert.throws(() => buildCoverage(snapshot, duplicated), /duplicate geography/);
  const missing = structuredClone(geography);
  missing.jurisdictions = missing.jurisdictions.filter(row => row.id !== 'us-co-place-0816000');
  missing.counts.municipality--;
  assert.throws(() => buildCoverage(snapshot, missing), /missing a geography binding/);
  const wrong = structuredClone(geography);
  wrong.counts.county++;
  assert.throws(() => buildCoverage(snapshot, wrong), /counts differ/);
});

test('unsafe input files and API directory symlinks are rejected', () => {
  const dir = mkdtempSync(join(tmpdir(), 'pnull-coverage-'));
  try {
    writeFileSync(join(dir, 'large.json'), ' '.repeat(200));
    assert.throws(() => boundedJson(join(dir, 'large.json'), 20), /bounded regular file/);
    symlinkSync(join(dir, 'large.json'), join(dir, 'link.json'));
    assert.throws(() => boundedJson(join(dir, 'link.json'), 1000));
    mkdirSync(join(dir, 'public'));
    mkdirSync(join(dir, 'geography'));
    mkdirSync(join(dir, 'outside'));
    writeFileSync(join(dir, 'public/public-snapshot.json'), JSON.stringify(snapshot));
    writeFileSync(join(dir, 'geography/colorado-jurisdictions.json'), JSON.stringify(geography));
    symlinkSync(join(dir, 'outside'), join(dir, 'api'));
    assert.throws(() => writeCoverage(dir), /real directory/);
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test('metadata cannot smuggle nested private fields or misleading text', () => {
  const changed = structuredClone(snapshot);
  changed.status.dataset_version = { private_note: 'not public' };
  assert.throws(() => buildCoverage(changed, geography));
  const bad = structuredClone(geography);
  bad.source_archived_on = { private_note: 'not public' };
  assert.throws(() => buildCoverage(snapshot, bad));
  const bidi = structuredClone(geography);
  bidi.jurisdictions[0].name = 'Colorado\u202e';
  assert.throws(() => buildCoverage(snapshot, bidi));
});


test('three public journeys are distinguishable from generated artifacts', () => {
  const report = buildCoverage(snapshot, geography);
  const researchIndex = researchPlaceIndex(research);
  const released = geography.jurisdictions.find((row) => row.id === 'us-co-place-0816000');
  const preliminary = geography.jurisdictions.find((row) => row.id === 'us-co-county-08005');
  const none = geography.jurisdictions.find((row) => row.id === 'us-co-county-08001');

  const releasedView = placeRecordView(released, {
    decisions: coverageDecisionsFor(released, publicSnapshot),
    research: researchPlaceSummary(researchIndex, released.id),
  });
  const preliminaryView = placeRecordView(preliminary, {
    decisions: coverageDecisionsFor(preliminary, publicSnapshot),
    research: researchPlaceSummary(researchIndex, preliminary.id),
    attempt: research.coverage.search_attempts.find((row) => row.jurisdiction_ref === preliminary.id),
  });
  const noneView = placeRecordView(none, {
    decisions: coverageDecisionsFor(none, publicSnapshot),
    research: researchPlaceSummary(researchIndex, none.id),
    attempt: research.coverage.search_attempts.find((row) => row.jurisdiction_ref === none.id),
  });

  assert.equal(releasedView.state, 'released');
  assert.equal(releasedView.decisionList.length, 1);
  assert.equal(releasedView.decisionList[0].slug, 'co-colorado-springs-25-581-2025-11-25');
  assert.equal(preliminaryView.state, 'preliminary_only');
  assert.equal(preliminaryView.stateLabel, 'Preliminary references only');
  assert.equal(preliminaryView.referenceCount, 8);
  assert.equal(preliminaryView.checkedAt, '2026-11-11');
  assert.equal(noneView.state, 'records_not_indexed');
  assert.equal(noneView.stateLabel, 'Records not indexed');
  assert.equal(noneView.referenceCount, 0);
  assert.doesNotMatch(JSON.stringify([releasedView, preliminaryView, noneView]), /no surveillance|no matches|nothing found/i);
  assert.equal(report.totals.jurisdictions_with_published_records, 4);
  assert.equal(report.totals.jurisdictions_without_indexed_records, 4107);
});

test('public totals come from each generated artifact, not launch hardcodes', () => {
  const report = buildCoverage(snapshot, geography);
  const researchIndex = researchPlaceIndex(research);
  const motion = { configured: 11, available: 9, unavailable: 2, unknown: 0, results: [] };
  const model = coverageTotalsModel({ geography, coverage: report, snapshot: publicSnapshot, research: researchIndex, motion });
  assert.equal(model.released.decisions, 5);
  assert.equal(model.released.jurisdictions, 4);
  assert.equal(model.released.directVoteRows, 47);
  assert.equal(model.directory.entries, 4111);
  assert.equal(model.directory.archivedOn, '2026-11-10');
  assert.equal(model.preliminary.references, 289);
  assert.equal(model.preliminary.jurisdictions, 61);
  assert.equal(model.preliminary.recordedActions, 78);
  assert.equal(model.preliminary.generatedAt, '2026-11-11');
  assert.equal(model.motion.available, 9);

  // Removing a released decision must move the public counts.
  const changed = structuredClone(publicSnapshot);
  const gone = 'co-castle-rock-res-2025-071-2025-06-03';
  changed.entities = changed.entities.filter((entity) => entity.slug !== gone);
  changed.case_releases = changed.case_releases.filter((item) => item.case_id !== gone);
  const changedModel = coverageTotalsModel({ geography, snapshot: changed, research: researchIndex });
  assert.equal(changedModel.released.decisions, 4);
  assert.equal(changedModel.released.jurisdictions, 3);
  assert.equal(changedModel.coverageAvailable, false);
  assert.equal(changedModel.released.directVoteRows, 40);
  assert.equal(changedModel.released.consentRows, 0);
  // No coverage API: the same totals are derived from the snapshot itself.
  assert.equal(changedModel.directory.entries, 4111);
});

test('a directory entry with no artifact data is never a no-surveillance finding', () => {
  const view = placeRecordView({ id: 'x', name: 'Nowhere', kind: 'municipality', code: '1', source_locator: 'x' }, {});
  assert.equal(view.state, 'records_not_indexed');
  assert.equal(view.stateLabel, 'Records not indexed');
  assert.match(view.stateDetail, /not evidence that no relevant record exists/);
  assert.equal(view.referenceCount, 0);
  assert.equal(view.searchCoverage.state, 'not_established');
  assert.equal(view.lookbackPeriod, 'not established');
});

test('research index keeps withdrawn contexts separate from active references', () => {
  const index = researchPlaceIndex(research);
  const arapahoe = researchPlaceSummary(index, 'us-co-county-08005');
  assert.equal(arapahoe.active, 8);
  assert.equal(arapahoe.withdrawn, 0);
  assert.equal(Object.values(arapahoe.kinds).reduce((sum, value) => sum + value, 0), 8);
  assert.equal(arapahoe.kinds.matter_reference, 8);
  const checkedNoMatch = researchPlaceSummary(index, 'us-co-county-08001');
  assert.equal(checkedNoMatch.active, 0);
  assert.equal(checkedNoMatch.attempt.website_check, 'site_checked');
  assert.equal(checkedNoMatch.attempt.documents_failed, 9);
  assert.equal(researchPlaceSummary(index, 'us-co-place-0000000'), null);
  assert.equal(researchPlaceIndex(null).available, false);
  assert.equal(researchPlaceIndex(null).totalActive, 0);
});

test('motion sidecar counts follow what this deployment actually serves', async () => {
  const summary = await loadMotionSidecarSummary(async (path) => ({ state: path.includes('yuma') ? 'available' : 'not_available' }));
  assert.equal(summary.configured, 11);
  assert.equal(summary.available, 1);
  assert.equal(summary.unavailable, 10);
  assert.equal(summary.unknown, 0);
  const broken = await loadMotionSidecarSummary(async () => { throw new Error('missing'); });
  assert.equal(broken.configured, 11);
  assert.equal(broken.unknown, 11);
});

test('place search finds counties and municipalities without a decision', () => {
  assert.equal(findCoveragePlaces(geography.jurisdictions, 'Adams County')[0].id, 'us-co-county-08001');
  assert.equal(findCoveragePlaces(geography.jurisdictions, 'castle rock')[0].id, 'us-co-place-0812415');
  assert.equal(findCoveragePlaces(geography.jurisdictions, 'city of denver', 'municipality')[0].id, 'us-co-place-0820000');
});
