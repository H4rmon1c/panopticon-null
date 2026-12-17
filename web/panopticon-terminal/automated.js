const summary = document.querySelector('#automated-summary');
const notice = document.querySelector('#automated-notice');
const search = document.querySelector('#automated-search');
const count = document.querySelector('#automated-count');
const results = document.querySelector('#automated-results');
const coverage = document.querySelector('#automated-coverage');
const mentions = document.querySelector('#automated-mentions');
const node = (tag, name, value) => {
  const element = document.createElement(tag);
  if (name) element.className = name;
  if (value !== undefined && value !== null) element.textContent = value;
  return element;
};
const external = (url, text) => {
  const link = node('a', 'source', text);
  link.href = url; link.target = '_blank'; link.rel = 'noopener noreferrer';
  return link;
};
const percent = new Intl.NumberFormat('en-US').format;
const voteScope = {
  item: 'Direct-item vote: the source attaches these positions to this motion. A specific contract approval or deployment is still only what the passage says.',
  consent_block: 'Consent-block vote context: these positions were recorded on the consent agenda. A separate vote on this item is not established.',
  aggregate_only: 'Aggregate outcome only: the source gives a tally or unanimous phrase but no named positions.',
  not_established: 'Individual vote not established by this captured passage.',
};
const reviewLabel = 'AUTOMATED CHECKS PASSED · NOT HUMAN REVIEWED';

function decisionText(item) {
  return [item.body_name, item.title, item.action, item.outcome, ...(item.signals ?? []),
    item.evidence?.quote, item.context_evidence?.item_quote, ...(item.context_evidence?.signal_quotes ?? []).map((x) => x.quote),
    ...(item.officials ?? []).map((x) => x.name), ...(item.gaps ?? [])].filter(Boolean).join(' ').toLowerCase();
}

function renderDecision(item) {
  const card = node('article', 'card automated-decision');
  card.id = item.id;
  card.append(node('p', 'label', reviewLabel));
  card.append(node('h2', '', item.body_name ?? item.body_id));
  card.append(node('p', 'file', `Recorded ${item.decision_date ?? 'date not established'} · ${item.action} → ${item.outcome}`));
  card.append(node('p', 'title', item.title));
  card.append(node('p', 'signals', (item.signals ?? []).join(' · ')));
  if (item.vote_scope === 'consent_block') card.append(node('p', 'note', 'CONSENT-BLOCK CONTEXT — not an individual item vote.'));
  if (item.vote_scope === 'aggregate_only') card.append(node('p', 'note', 'AGGREGATE OUTCOME ONLY — no named individual votes.'));
  if (item.evidence?.quote) card.append(node('blockquote', '', item.evidence.quote));
  else card.append(node('p', 'note', 'The public excerpt is withheld; the source digest and locator remain available in the private evidence record.'));
  const provenance = node('p', 'meta', `Evidence: ${item.evidence?.locator ?? 'locator not established'} · SHA-256 ${item.evidence?.sha256 ?? 'not established'}`);
  card.append(provenance);
  if (item.evidence?.source_url) card.append(external(item.evidence.source_url, 'Open captured official source ↗'));
  const context = item.context_evidence ?? {};
  const contextBits = [];
  if (context.item_quote) contextBits.push({ quote: context.item_quote, locator: context.item_locator });
  for (const bit of context.signal_quotes ?? []) contextBits.push(bit);
  if (contextBits.length) {
    const details = node('details', 'proof');
    details.open = true;
    details.append(node('summary', '', 'Item context that identifies the technology'));
    const list = node('ul', 'context');
    for (const bit of contextBits) {
      list.append(node('li', '', `${bit.locator ?? 'locator not established'}: ${bit.quote ?? ''}`));
    }
    details.append(list); card.append(details);
  }
  const votes = item.officials ?? [];
  card.append(node('h3', '', 'Recorded positions'));
  card.append(node('p', 'meta', voteScope[item.vote_scope] ?? voteScope.not_established));
  if (votes.length) {
    for (const vote of votes) {
      const row = node('div', 'automated-vote');
      row.append(node('span', '', `${vote.name}${vote.role ? ` · recorded as ${vote.role}` : ''}`));
      row.append(node('strong', '', vote.scope === 'consent_block' ? `${vote.value} (block)` : vote.value));
      card.append(row);
    }
  } else {
    card.append(node('p', 'meta', 'No individual position is established in this capture.'));
  }
  if (item.aggregate_outcome) card.append(node('p', 'meta', `Aggregate wording: ${item.aggregate_outcome}`));
  if (item.gaps?.length) {
    card.append(node('h3', '', 'Not established'));
    const list = node('ul', 'automated-gaps');
    for (const gap of item.gaps) list.append(node('li', '', gap));
    card.append(list);
  }
  const permalink = node('a', 'source', 'Link to this automated record ↗');
  const url = new URL('./automated.html', location.href); url.searchParams.set('decision', item.id);
  permalink.href = url.href; card.append(permalink);
  const proof = node('details', 'proof');
  proof.append(node('summary', '', 'Check details'));
  proof.append(node('p', '', `Review state: ${item.review_state?.replaceAll('_', ' ') ?? 'automated checks'}`));
  proof.append(node('p', 'meta', 'No human reviewer was created, named, or implied. The automated policy checks are recorded separately from the old human-reviewed release route.'));
  proof.append(node('p', 'digest', `Source SHA-256 ${item.evidence?.sha256 ?? 'not established'}`));
  card.append(proof);
  return card;
}

function renderMention(item) {
  const box = node('article', 'automated-mention');
  box.append(node('p', 'label', 'CONTEXT MENTION · NOT A DECISION'));
  box.append(node('p', 'file', item.body_id));
  box.append(node('p', 'signals', (item.signals ?? []).join(' · ')));
  if (item.evidence?.quote) box.append(node('p', '', item.evidence.quote));
  box.append(node('p', 'meta', `Locator: ${item.evidence?.locator ?? 'not established'} · SHA-256 ${item.document_sha256 ?? 'not established'}`));
  if (item.document_url) box.append(external(item.document_url, 'Open captured official document ↗'));
  return box;
}

function renderCoverage(bodies) {
  const table = node('table', 'automated-table');
  const head = node('thead', ''); const hr = node('tr', '');
  for (const label of ['Body', 'Official source state', 'Months checked', 'Months with meetings', 'Docs screened', 'Decisions', 'Direct named positions', 'Complete 24-month lookback']) hr.append(node('th', '', label));
  head.append(hr); table.append(head);
  const body = node('tbody', '');
  for (const item of bodies) {
    const row = node('tr', '');
    row.append(node('td', '', item.body_name ?? item.body_id));
    row.append(node('td', '', `${item.policy?.decision ?? 'not checked'} · index ${item.index_checked ? 'read' : 'not read'}`));
    row.append(node('td', 'num', String(item.months_assessed ?? 0)));
    row.append(node('td', 'num', String(item.months_with_indexed_meeting ?? 0)));
    row.append(node('td', 'num', String(item.documents_screened ?? 0)));
    row.append(node('td', 'num', String(item.decisions_published ?? 0)));
    row.append(node('td', 'num', String(item.named_votes_direct ?? 0)));
    row.append(node('td', '', item.complete_24_month_lookback ? 'measured' : 'not established'));
    body.append(row);
  }
  table.append(body); coverage.replaceChildren(table);
}

try {
  const response = await fetch('./public/automated-coverage.v1.json', { cache: 'no-store' });
  if (!response.ok) throw new Error('report unavailable');
  const text = await response.text();
  if (text.length > 16 * 1024 * 1024) throw new Error('report too large');
  const report = JSON.parse(text);
  const counts = report.counts ?? {};
  summary.textContent = `${percent(counts.bodies ?? 0)} public bodies with source views · ${percent(counts.bodies_with_discovery_attempt ?? 0)} bounded site-discovery attempts · ${percent(counts.body_months_checked ?? 0)} body-months had an official index read · ${percent(counts.body_months_with_screened_documents ?? 0)} body-months had screened documents · ${percent(counts.documents_screened ?? 0)} documents screened · ${percent(counts.decisions_evidence_backed ?? 0)} automated decisions · ${percent(counts.named_votes_direct ?? 0)} direct named positions · ${percent(counts.named_votes_consent_block ?? 0)} consent-block positions · ${percent(counts.complete_24_month_lookbacks ?? 0)} complete 24-month lookbacks`;
  notice.textContent = `${report.notice ?? ''} Target window ${report.target_window?.start ?? 'not established'} to ${report.target_window?.end ?? 'not established'}. Policy: ${report.policy?.version ?? 'not recorded'}.`;
  const decisions = report.decisions ?? [];
  const allMentions = report.mentions ?? [];
  const selected = new URLSearchParams(location.search).get('decision');
  const render = () => {
    const query = search.value.trim().toLowerCase();
    const filtered = decisions.filter((item) => (!selected || item.id === selected) && (!query || decisionText(item).includes(query)));
    count.textContent = `${filtered.length} automated decision${filtered.length === 1 ? '' : 's'} match${selected ? ' this record' : ''}${filtered.length > 200 ? ' · showing the first 200' : ''}`;
    results.replaceChildren();
    if (!filtered.length) results.append(node('p', 'empty', decisions.length ? 'No automated decision matches this search.' : 'No automated decision has passed the evidence and privacy checks yet. This is not evidence that no relevant decision exists.'));
    for (const item of filtered.slice(0, 200)) results.append(renderDecision(item));
    const visibleMentions = allMentions.filter((item) => !query || [item.body_id, ...(item.signals ?? []), item.evidence?.quote].filter(Boolean).join(' ').toLowerCase().includes(query));
    mentions.replaceChildren();
    for (const item of visibleMentions.slice(0, 100)) mentions.append(renderMention(item));
    if (!visibleMentions.length) mentions.append(node('p', 'empty', 'No captured context mention matches.'));
    renderCoverage((report.bodies ?? []).filter((item) => !query || item.body_name?.toLowerCase().includes(query) || item.body_id.toLowerCase().includes(query)));
  };
  search.addEventListener('input', render);
  render();
} catch {
  summary.textContent = 'Automated coverage records are temporarily unavailable.';
}
