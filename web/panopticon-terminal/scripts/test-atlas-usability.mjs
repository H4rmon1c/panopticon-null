import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
const root = new URL('../', import.meta.url);
const load = (path) => readFileSync(new URL(path, root), 'utf8');

test('recorded votes prevent contradictory missing-vote and missing-participant claims', () => {
  const context = vm.createContext({});
  vm.runInContext(load('scripts/16-civic-context.js'), context);
  const person = { id: 'voter', type: 'RECORDED_VOTER', name: 'A voter' };
  const vote = { attributes: [], relationships: [{ type: 'RECORDED_VOTE', target_entity_id: 'voter' }], timeline: [] };
  const unknowns = context.civicUnknowns(vote, { byId: new Map([['voter', person]]) });
  assert.ok(!unknowns.some((x) => /No named participant|No vote/.test(x)));
  const empty = context.civicUnknowns({ attributes: [], relationships: [], timeline: [] }, { byId: new Map() });
  assert.ok(empty.some((x) => /No named participant/.test(x)));
  assert.ok(empty.some((x) => /No vote/.test(x)));
});

test('relationship rows do not invent zero percent confidence', () => {
  const list = { children: [], replaceChildren() { this.children = []; }, append(node) { this.children.push(node); } };
  const count = {};
  const context = vm.createContext({
    state: { byId: new Map([['voter', { name: 'A voter' }]]) },
    $: (query) => query === '#relation-list' ? list : count,
    document: { createElement: () => ({ addEventListener() {} }) },
    escapeHtml: String,
  });
  vm.runInContext(load('scripts/03-dossier.js'), context);
  context.renderRelations({ relationships: [{ type: 'RECORDED_VOTE', target_entity_id: 'voter', label: 'Recorded Aye', review_state: 'SOURCE_VERIFIED' }] });
  assert.match(list.children[0].innerHTML, /SOURCE VERIFIED/);
  assert.doesNotMatch(list.children[0].innerHTML, /0%/);
});

test('initial deep link hydrates a decision beyond the first 100 records', async () => {
  const entities = Array.from({ length: 101 }, (_, i) => ({ id: `item-${i}`, type: 'DECISION' }));
  const requested = 'item-100';
  let selected = null;
  const noop = () => {};
  const context = vm.createContext({
    URLSearchParams, location: { hash: `#entity=${requested}`, search: '?ci=1' },
    state: {}, globe: null, Globe: function() { this.setData = noop; },
    $: () => ({}), wireUi: noop,
    client: { bootstrap: async () => ({ mode: 'public', status: {}, featured: [] }),
      search: async () => entities.slice(0, 100),
      getEntitiesByIds: async (ids) => ids.map((id) => entities.find((e) => e.id === id)).filter(Boolean) },
    normalizeEntities: (items) => items,
    renderStatus: noop, renderLayers: noop, renderActivity: noop, renderTimeline: noop, renderCommands: noop,
    selectEntity: async (id) => { selected = id; },
  });
  vm.runInContext(load('scripts/01-boot.js'), context);
  // Use a stub rather than wiring the real browser controls.
  context.wireUi = noop;
  context.normalizeEntities = (items) => items;
  await context.boot();
  assert.equal(selected, requested);
});

test('decision list delegates rendering to the source-bound card renderer', () => {
  const list = {}; const count = {}; let received;
  const snapshot = { entities: [{ id: 'decision', type: 'DECISION' }] };
  const context = vm.createContext({ client: { snapshot, mode: 'public' },
    currentState: () => ({ mode: 'public' }),
    civic$: (selector) => selector === '#atlas-record-list' ? list : selector === '#records-count' ? count : null,
    window: { renderDecisionCards: (...args) => { received = args; } } });
  const source = load('scripts/22-civic-runtime.js');
  vm.runInContext(source.slice(source.indexOf('function renderRecordList()')), context);
  context.renderRecordList();
  assert.equal(received[0], snapshot);
  assert.equal(received[1], 'public');
  assert.equal(received[3], list);
  assert.equal(received[4], count);
});

test('the research link carries a visitor search safely into preliminary results', () => {
  const list = {}; const link = {}; const input = { value: 'Arapahoe & Flock' };
  const context = vm.createContext({ client: { snapshot: { entities: [] }, mode: 'public' },
    currentState: () => ({ mode: 'public' }),
    civic$: (selector) => ({ '#atlas-record-list': list, '#records-query': input, '#records-research-link': link })[selector] ?? null,
    window: { renderDecisionCards() {} } });
  const source = load('scripts/22-civic-runtime.js');
  vm.runInContext(source.slice(source.indexOf('function renderRecordList()')), context);
  context.renderRecordList();
  assert.equal(link.href, './research.html?q=Arapahoe%20%26%20Flock');
  assert.match(link.textContent, /preliminary research/);
  input.value = '';
  context.renderRecordList();
  assert.equal(link.href, './research.html');
});

test('changes shortcut opens and closes the activity panel', () => {
  const body = { dataset: {} }; const notices = [];
  const context = vm.createContext({ document: { body }, currentState: () => ({}),
    civic$: () => ({ classList: { add() {}, remove() {} } }), setTimeout: () => {}, announce: (message) => notices.push(message) });
  vm.runInContext(load('scripts/15-civic-actions.js'), context);
  context.runCivicAction('changes'); assert.equal(body.dataset.activity, 'visible');
  context.runCivicAction('changes'); assert.equal(body.dataset.activity, 'hidden');
  assert.deepEqual(notices, ['SHOWING RECENT PUBLISHED CHANGES', 'RECENT CHANGES CLOSED']);
});

test('connections shortcut exposes the map and updates its return control', () => {
  const body = { dataset: {} }; const toggle = { setAttribute(k,v) { this[k] = v; } }; let resized = false;
  const context = vm.createContext({ document: { body, querySelector: () => null }, civic$: () => toggle, atlas: { resize() { resized = true; } } });
  const source = load('scripts/22-civic-runtime.js');
  vm.runInContext(source.slice(source.indexOf('function setAtlasView('), source.indexOf('function renderRecordList()')), context);
  context.setAtlasView(true); assert.equal(body.dataset.atlasView, 'map');
  assert.equal(toggle['aria-pressed'], 'true'); assert.equal(toggle.textContent, 'Back to decisions'); assert.equal(resized, true);
  context.setAtlasView(false); assert.equal(body.dataset.atlasView, 'records');
});

test('homepage decision cards stay bound to the released snapshot', () => {
  const home = load('home.html');
  const snapshot = JSON.parse(readFileSync(new URL('../public/public-snapshot.json', import.meta.url), 'utf8'));
  const cardPattern = /<a class="record" href="\.\/decisions\/([a-z0-9-]+)\.html">([\s\S]*?)<\/a>/g;
  const cards = [...home.matchAll(cardPattern)].map((match) => ({ slug: match[1], html: match[2] }));
  const released = new Set(snapshot.case_releases.map((release) => release.case_id));
  assert.equal(cards.length, released.size, 'homepage shows one card per released decision');
  assert.deepEqual(new Set(cards.map((card) => card.slug)), released);
  assert.match(home, /<a class="record" href="\.\/research\.html">/, 'homepage keeps the preliminary-research card');
  const months = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'];
  for (const card of cards) {
    const entity = snapshot.entities.find((item) => item.type === 'DECISION' && item.slug === card.slug);
    assert.ok(entity, `homepage card ${card.slug} has a released decision`);
    const date = String(entity.updated_at ?? entity.date ?? '');
    assert.match(date, /^\d{4}-\d{2}-\d{2}$/, `homepage card ${card.slug} decision date`);
    const label = `${months[Number(date.slice(5, 7)) - 1]} ${date.slice(0, 4)}`;
    assert.ok(card.html.includes(label), `homepage card ${card.slug} shows its record date label ${label}`);
    assert.ok(card.html.includes('RELEASED RECORD'), `homepage card ${card.slug} is labeled as a released record`);
  }
});
