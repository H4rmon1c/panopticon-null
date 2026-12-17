// Strict public-output validation for automated Colorado coverage records.
const onlyKeys = (value, keys) => value && typeof value === 'object' && !Array.isArray(value) &&
  Object.keys(value).every((key) => keys.includes(key));
const safeText = (value, maximum) => typeof value === 'string' && value.length > 0 && value.length <= maximum &&
  !/[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/u.test(value);
const digest = (value) => typeof value === 'string' && /^[0-9a-f]{64}$/.test(value);
const timestamp = (value) => typeof value === 'string' && Number.isFinite(Date.parse(value));
const nonnegative = (value) => Number.isSafeInteger(value) && value >= 0;
const httpsUrl = (value) => {
  if (typeof value !== 'string' || value.length > 4096) return false;
  try {
    const url = new URL(value);
    return url.protocol === 'https:' && url.hostname.includes('.') && !url.username && !url.password && !url.hash &&
      !url.port && !/^(?:localhost|\[|[0-9.]+$)/i.test(url.hostname) && !/\.(?:localhost|local|internal)$/i.test(url.hostname);
  } catch { return false; }
};
const email = /\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b/i;
const phone = /(?<!\d)(?:\+?1[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]\d{3}[\s.-]\d{4}(?!\d)/;
const ssn = /\b\d{3}-\d{2}-\d{4}\b/;
const street = /\b\d{1,5}\s+[A-Z][A-Za-z0-9.'-]*(?:\s+[A-Z][A-Za-z0-9.'-]*){0,4}\s+(?:Street|St\.?|Avenue|Ave\.?|Road|Rd\.?|Drive|Dr\.?|Lane|Ln\.?|Boulevard|Blvd\.?|Way|Court|Ct\.?)\b/i;

export function validateAutomatedReport(report) {
  const topKeys = ['schema_version', 'state', 'generated_at', 'notice', 'target_window', 'policy', 'counts', 'bodies', 'decisions', 'mentions', 'portraits', 'method'];
  if (!onlyKeys(report, topKeys) || report.schema_version !== 'pnull-automated-coverage-v1' ||
      report.state !== 'automated_checks_passed_not_human_reviewed' || !timestamp(report.generated_at) ||
      !safeText(report.notice, 2000) || !onlyKeys(report.target_window, ['start', 'end', 'months', 'basis']) ||
      !Array.isArray(report.bodies) || report.bodies.length > 2000 ||
      !Array.isArray(report.decisions) || report.decisions.length > 5000 ||
      !Array.isArray(report.mentions) || report.mentions.length > 10000 ||
      !Array.isArray(report.portraits) || report.portraits.length !== 0 ||
      !onlyKeys(report.method, ['decisions_rule', 'vote_rule', 'privacy_rule', 'correction_rule']) ||
      !onlyKeys(report.counts, Object.keys(report.counts ?? {})) || !onlyKeys(report.policy, ['version', 'actor', 'summary', 'limitations'])) {
    throw new Error('Invalid automated coverage report');
  }
  if (!report.counts || !Object.values(report.counts).every(nonnegative) ||
      report.counts.bodies !== new Set(report.bodies.map((body) => body.body_id)).size ||
      report.counts.source_views !== report.bodies.length ||
      report.counts.decisions_evidence_backed !== report.decisions.length ||
      report.counts.mentions !== report.mentions.length || report.target_window.months !== 24 ||
      report.policy.actor !== 'automated-source-policy-v1' || !Array.isArray(report.policy.limitations)) {
    throw new Error('Automated coverage counts are inconsistent');
  }
  const ids = new Set();
  const direct = { item: 0, consent_block: 0 };
  for (const item of report.decisions) {
    const keys = ['id', 'state', 'body_id', 'meeting_id', 'decision_date', 'title', 'signals', 'action', 'outcome',
      'vote_scope', 'aggregate_outcome', 'contract_link', 'evidence', 'context_evidence', 'evidence_chain',
      'gaps', 'privacy_state', 'review_state', 'extraction_version', 'body_name', 'body_kind', 'officials', 'stage'];
    if (!onlyKeys(item, keys) || !/^[a-z][a-z0-9-]{0,60}-[a-f0-9]{24}$/.test(item.id) || ids.has(item.id) ||
        item.state !== 'current' || item.review_state !== 'automated_checks_passed_not_human_reviewed' ||
        item.privacy_state !== 'clear' || item.stage !== 'automated_published' || !safeText(item.title, 1024) ||
        !safeText(item.body_name, 512) || !['item', 'consent_block', 'consent_designated_item', 'aggregate_only', 'not_established'].includes(item.vote_scope) ||
        !Array.isArray(item.signals) || !item.signals.every((signal) => safeText(signal, 200)) ||
        !Array.isArray(item.gaps) || item.gaps.length > 64 ||
        !onlyKeys(item.evidence, ['source_url', 'sha256', 'locator', 'quote', 'quote_sha256']) ||
        !onlyKeys(item.context_evidence, ['item_quote', 'item_locator', 'signal_quotes']) ||
        !httpsUrl(item.evidence.source_url) || !digest(item.evidence.sha256) || !safeText(item.evidence.locator, 1024) ||
        !Array.isArray(item.evidence_chain)) throw new Error('Invalid automated decision');
    ids.add(item.id);
    if (item.evidence.quote !== null && !safeText(item.evidence.quote, 4000)) throw new Error('Invalid automated evidence quote');
    if (!item.context_evidence || !Array.isArray(item.context_evidence.signal_quotes) ||
        item.context_evidence.signal_quotes.length > 8) throw new Error('Invalid automated signal context');
    const publicText = [item.evidence.quote, item.evidence.locator, item.context_evidence.item_quote,
      ...item.context_evidence.signal_quotes.map((entry) => entry.quote),
      ...item.gaps, ...item.signals].filter((value) => typeof value === 'string').join(' ');
    if (email.test(publicText) || phone.test(publicText) || ssn.test(publicText) || street.test(publicText))
      throw new Error('Automated public copy contains contact or address data');
    if (!Array.isArray(item.officials) || item.officials.length > 100) throw new Error('Invalid automated officials');
    for (const office of item.officials) {
      if (!onlyKeys(office, ['name', 'value', 'scope', 'role', 'official_id']) || !safeText(office.name, 100) ||
          !safeText(office.value, 32) || !safeText(office.scope, 64) || !safeText(office.official_id, 128)) throw new Error('Invalid automated vote');
      if (office.scope === 'item') direct.item++;
      if (office.scope === 'consent_block') direct.consent_block++;
    }
  }
  if (direct.item !== report.counts.named_votes_direct || direct.consent_block !== report.counts.named_votes_consent_block)
    throw new Error('Automated vote counts are inconsistent');
  for (const body of report.bodies) {
    const keys = ['body_id', 'body_name', 'body_kind', 'source_id', 'source_adapter', 'official_pages', 'policy', 'target_window',
      'index_checked', 'meetings_enumerated', 'meetings_in_target', 'months_with_indexed_meeting', 'months_with_screened_documents',
      'months_assessed', 'complete_months', 'documents_discovered', 'documents_captured', 'documents_screened', 'documents_partial',
      'documents_failed', 'decisions_published', 'decisions_withheld_privacy', 'decisions_superseded', 'named_votes_direct',
      'named_votes_consent_block', 'aggregate_outcomes', 'votes_not_established', 'portraits_sourced', 'portraits_not_established',
      'complete_24_month_lookback', 'gaps', 'months', 'lookback_note'];
    if (!onlyKeys(body, keys) || !safeText(body.body_id, 256) || !safeText(body.body_name, 512) || !safeText(body.source_id, 256) ||
        !body.official_pages.every(httpsUrl) || !onlyKeys(body.policy, ['decision', 'checked_at', 'actor', 'actor_kind', 'note']) ||
        !Array.isArray(body.months) || !Array.isArray(body.gaps) || body.complete_24_month_lookback !== false ||
        !body.months.every((month) => onlyKeys(month, ['month', 'meetings', 'agendas', 'minutes', 'packets', 'documents_captured',
          'documents_screened', 'documents_failed', 'documents_complete', 'gaps']) && /^\d{4}-\d{2}$/.test(month.month) &&
          [month.meetings, month.agendas, month.minutes, month.packets, month.documents_captured, month.documents_screened,
            month.documents_failed].every(nonnegative) && Array.isArray(month.gaps))) throw new Error('Invalid automated body coverage');
  }
  for (const mention of report.mentions) {
    if (!onlyKeys(mention, ['id', 'body_id', 'document_url', 'document_sha256', 'signals', 'evidence', 'review_state', 'state']) ||
        !safeText(mention.id, 256) || !httpsUrl(mention.document_url) || !digest(mention.document_sha256) ||
        mention.state !== 'context_mention_not_decision' || mention.review_state !== 'automated_checks_passed_not_human_reviewed' ||
        !Array.isArray(mention.signals) || !mention.evidence || !onlyKeys(mention.evidence, ['locator', 'quote']) ||
        !safeText(mention.evidence.locator, 1024) || (mention.evidence.quote !== null && !safeText(mention.evidence.quote, 4000)) ||
        email.test(mention.evidence.quote ?? '') || phone.test(mention.evidence.quote ?? '') || ssn.test(mention.evidence.quote ?? '') ||
        street.test(mention.evidence.quote ?? '')) throw new Error('Invalid automated mention');
  }
  return report;
}
