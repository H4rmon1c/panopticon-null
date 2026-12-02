const SVG_NS = "http://www.w3.org/2000/svg";
const KIND_LABELS = {
  state: "State",
  county: "County",
  municipality: "City or town",
  school_district: "Unified school district",
  district_provisional: "District in DOLA discovery layer",
};
const RESEARCH_KIND_LABELS = {
  matter_reference: "matter references",
  meeting_document: "document references",
  agenda_portal_reference: "agenda portal references",
  official_page_context: "official page context",
};

// Public artifacts joined by the place view. The coverage API is the published
// consumer contract; the two research artifacts are published beside it. Any of
// them may be unavailable (for example when this directory is served before a
// release build); a missing artifact is shown as unavailable, never as a
// no-record finding.
export const COVERAGE_API_URL = "./api/v1/coverage.json";
export const RESEARCH_SIGNALS_URL = "./public/research-signals.json";
export const MOTION_SIDECAR_URLS = Object.freeze([
  "./public/garden-city-motion-v1.json",
  "./public/keenesburg-motion-v1.json",
  "./public/cortez-motion-v1.json",
  "./public/yuma-motion-v1.json",
  "./public/ouray-motion-v1.json",
  "./public/clearcreek-motion-v1.json",
  "./public/gunnison-motion-v1.json",
  "./public/columbine-motion-v1.json",
  "./public/georgetown-motion-v1.json",
  "./public/hudson-motion-v1.json",
  "./public/buenavista-motion-v1.json",
]);

export function normalizePlaceQuery(value) {
  return String(value ?? "").trim()
    .replace(/(?:,\s*|\s+)(?:co|colorado)\s*$/i, "")
    .replace(/^county\s+of\s+(.+)$/i, "$1 county")
    .replace(/^(?:city|town)\s+of\s+/i, "")
    .replace(/\s+/g, " ").toLocaleLowerCase();
}

// A typed place can match a municipality or a county even when neither has a
// published decision. The roster is a directory, not evidence of surveillance.
export function findCoveragePlaces(records, query, kind = null) {
  const needle = normalizePlaceQuery(query);
  const priority = { municipality: 0, county: 1, state: 2, school_district: 3, district_provisional: 4 };
  return records.filter((record) => (!kind || record.kind === kind) &&
    (!needle || normalizePlaceQuery(`${record.name} ${record.code}`).includes(needle)))
    .sort((a, b) => (priority[a.kind] ?? 5) - (priority[b.kind] ?? 5) || a.name.localeCompare(b.name));
}

// A geography row cannot create a case. Only a released decision in the
// validated public snapshot can be linked to it.
export function coverageDecisionIndex(records, snapshot) {
  const index = new Map();
  if (snapshot?.mode !== "public") return index;
  const entities = snapshot.entities ?? [];
  const byPublishedId = new Map(records.filter((record) => record.published_entity_id).map((record) => [record.published_entity_id, record.id]));
  const byRef = new Set(records.map((record) => record.id));
  const entityToRecords = new Map();
  for (const entity of entities) {
    if (entity.type !== "JURISDICTION") continue;
    const ids = new Set([
      byPublishedId.get(entity.id),
      byRef.has(entity.jurisdiction_ref) ? entity.jurisdiction_ref : undefined,
    ].filter(Boolean));
    if (ids.size) entityToRecords.set(entity.id, ids);
  }
  for (const entity of entities) {
    if (entity.type !== "DECISION" || !entity.slug) continue;
    const matched = new Set((entity.jurisdiction_ids ?? []).flatMap((id) => [...(entityToRecords.get(id) ?? [])]));
    for (const recordId of matched) {
      if (!index.has(recordId)) index.set(recordId, []);
      index.get(recordId).push(entity);
    }
  }
  return index;
}

export function coverageDecisionsFor(record, snapshot) {
  return record ? coverageDecisionIndex([record], snapshot).get(record.id) ?? [] : [];
}

// The public decision snapshot and geography roster contain no verified search
// audit. Neither a published case nor a directory entry proves a jurisdiction
// was searched. Unknown counts must stay null, including for published places.
export function coverageSearchStatus() {
  return {
    state: "not_established",
    last_searched_at: null,
    lookback_period: null,
    source_count: null,
    document_count: null,
    receipt_count: null,
  };
}

function isoDate(value) {
  const text = String(value ?? "");
  return /^\d{4}-\d{2}-\d{2}/.test(text) ? text.slice(0, 10) : null;
}

function laterDate(left, right) {
  if (!left) return right ?? null;
  if (!right) return left;
  return left >= right ? left : right;
}

function count(value) {
  return Number.isFinite(value) ? value : 0;
}

// Join the published preliminary-research snapshot to the geography roster by
// jurisdiction_ref. A reference is a lead found in a source, never a decision.
export function researchPlaceIndex(report) {
  const byPlace = new Map();
  const empty = {
    byPlace,
    attempts: new Map(),
    generatedAt: null,
    coverage: null,
    totalActive: 0,
    totalWithdrawn: 0,
    available: false,
  };
  if (!report || report.state !== "preliminary" || !Array.isArray(report.records)) return empty;
  const attempts = new Map();
  for (const attempt of report.coverage?.search_attempts ?? []) {
    if (attempt?.jurisdiction_ref) attempts.set(attempt.jurisdiction_ref, attempt);
  }
  let totalActive = 0;
  let totalWithdrawn = 0;
  for (const record of report.records) {
    const ref = record?.jurisdiction_ref;
    if (!ref) continue;
    const entry = byPlace.get(ref) ?? {
      active: 0,
      withdrawn: 0,
      kinds: {},
      latestChecked: null,
    };
    if (record.context_state === "withdrawn") {
      entry.withdrawn += 1;
      totalWithdrawn += 1;
    } else {
      entry.active += 1;
      totalActive += 1;
      entry.kinds[record.kind] = count(entry.kinds[record.kind]) + 1;
    }
    entry.latestChecked = laterDate(entry.latestChecked, laterDate(isoDate(record.last_screened_at), isoDate(record.captured_at)));
    byPlace.set(ref, entry);
  }
  for (const [ref, attempt] of attempts) {
    const entry = byPlace.get(ref) ?? { active: 0, withdrawn: 0, kinds: {}, latestChecked: null };
    entry.attempt = attempt;
    entry.latestChecked = laterDate(entry.latestChecked, isoDate(attempt.checked_at));
    byPlace.set(ref, entry);
  }
  return {
    byPlace,
    attempts,
    generatedAt: isoDate(report.generated_at),
    generatedAtExact: typeof report.generated_at === "string" ? report.generated_at : null,
    coverage: report.coverage ?? null,
    totalActive,
    totalWithdrawn,
    available: true,
  };
}

export function researchPlaceSummary(index, jurisdictionRef) {
  if (!index?.available || !jurisdictionRef) return null;
  return index.byPlace.get(jurisdictionRef) ?? null;
}

// The place view distinguishes four public things: released decisions,
// preliminary references (leads), motion-record transcripts (preliminary
// actions), and directory entries. It never converts a directory entry or a
// preliminary lead into a decision.
export function placeRecordView(record, { decisions = [], research = null, attempt = null } = {}) {
  if (!record) return null;
  const decisionList = decisions.filter((decision) => decision?.slug);
  const referenceCount = count(research?.active);
  const state = decisionList.length ? "released" : referenceCount ? "preliminary_only" : "records_not_indexed";
  const kindParts = Object.entries(research?.kinds ?? {})
    .filter(([, value]) => value > 0)
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([kind, value]) => `${value} ${RESEARCH_KIND_LABELS[kind] ?? kind}`);
  return {
    state,
    stateLabel: state === "released"
      ? "Released decision"
      : state === "preliminary_only"
        ? "Preliminary references only"
        : "Records not indexed",
    stateDetail: state === "released"
      ? null
      : state === "preliminary_only"
        ? `No released decision is indexed for this place. ${referenceCount} preliminary source reference${referenceCount === 1 ? "" : "s"} mention it; a mention does not establish an approval, individual vote, signed contract, or deployment.`
        : "No released decision and no preliminary source reference is indexed for this place. This is not evidence that no relevant record exists.",
    decisionList,
    referenceCount,
    withdrawnCount: count(research?.withdrawn),
    referenceKinds: kindParts,
    checkedAt: research?.latestChecked ?? isoDate(attempt?.checked_at),
    attempt: attempt ?? research?.attempt ?? null,
    generatedAt: null,
    lookbackPeriod: "not established",
    searchCoverage: coverageSearchStatus(),
  };
}

export function formatPublicCount(value) {
  return Number.isFinite(value) ? value.toLocaleString("en-US") : null;
}

function derivedPublishedDecisions(records, snapshot) {
  const index = coverageDecisionIndex(records, { ...(snapshot ?? {}), mode: "public" });
  const places = new Set();
  const decisions = new Set();
  for (const [recordId, rows] of index) {
    places.add(recordId);
    for (const row of rows) decisions.add(row.slug ?? row.id);
  }
  return { decisions: decisions.size, jurisdictions: places.size, index };
}

// Totals keep four public things separate: directory entries, released
// decisions, preliminary references and motion records. Every number is read
// from a generated artifact; none is a hardcoded launch count.
export function coverageTotalsModel({ geography, coverage = null, snapshot = null, research = null, motion = null } = {}) {
  const records = geography?.jurisdictions ?? [];
  const counts = geography?.counts ?? {};
  const derived = derivedPublishedDecisions(records, snapshot);
  const totals = coverage?.totals ?? null;
  const publishedDecisions = totals?.published_decisions ?? derived.decisions;
  const jurisdictionsWithRecords = totals?.jurisdictions_with_published_records ?? derived.jurisdictions;
  const coverageRows = Array.isArray(coverage?.jurisdictions) ? coverage.jurisdictions : null;
  const entityDecisions = (snapshot?.entities ?? []).filter((entity) => entity.type === "DECISION");
  const derivedDirectVoteRows = entityDecisions.reduce((sum, decision) => sum + (decision.votes?.length ?? 0), 0);
  const derivedConsentRows = entityDecisions.reduce((sum, decision) => sum + (decision.consent_block?.roll_call?.length ?? 0), 0);
  const geographyEntries = totals?.geography_entries ?? records.length;
  const withoutIndexedRecords = totals?.jurisdictions_without_indexed_records
    ?? Math.max(0, geographyEntries - jurisdictionsWithRecords);
  const researchTotal = research?.available ? research.totalActive : null;
  const researchCoverage = research?.coverage ?? null;
  return {
    directory: {
      entries: geographyEntries,
      byKind: { ...counts },
      archivedOn: isoDate(geography?.source_archived_on),
      withoutIndexedRecords,
    },
    released: {
      decisions: publishedDecisions,
      jurisdictions: jurisdictionsWithRecords,
      directVoteRows: totals?.direct_vote_rows ?? derivedDirectVoteRows,
      consentRows: totals?.consent_motion_rows ?? derivedConsentRows,
      checkedAt: null,
    },
    preliminary: {
      available: Boolean(research?.available),
      references: researchTotal,
      withdrawn: research?.available ? research.totalWithdrawn : null,
      jurisdictions: researchCoverage?.jurisdictions_with_mentions ?? null,
      recordedActions: researchCoverage?.recorded_actions ?? null,
      recordedVoteEntries: researchCoverage?.recorded_vote_entries ?? null,
      screeningErrors: researchCoverage?.document_screening?.error ?? null,
      generatedAt: research?.generatedAt ?? null,
      generatedAtExact: research?.generatedAtExact ?? null,
    },
    motion: motion
      ? {
          configured: motion.configured,
          available: motion.available,
          unavailable: motion.unavailable,
          unknown: motion.unknown,
          results: motion.results,
        }
      : null,
    coverageAvailable: Boolean(coverage),
    coverageRows,
    caveats: [
      "Directory entries are places to search, not evidence of surveillance.",
      "Preliminary references are leads found in sources; they are not released decisions or votes.",
      "Motion records are preliminary sidecar transcripts; they are not released decisions.",
      "Search coverage, lookback periods, and check dates are not established unless a date is shown.",
    ],
  };
}

function countyPath(geometry) {
  const polygons = geometry.type === "Polygon" ? [geometry.coordinates] : geometry.coordinates;
  const parts = [];
  for (const polygon of polygons) {
    for (const ring of polygon) {
      if (!ring.length) continue;
      const points = ring.map(([lon, lat]) => [
        ((lon + 109.1) / 7.1 * 700).toFixed(2),
        ((41.1 - lat) / 4.2 * 440).toFixed(2),
      ]);
      parts.push(`M${points.map((point) => point.join(" ")).join("L")}Z`);
    }
  }
  return parts.join("");
}

function element(tag, className, textValue) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (textValue !== undefined) node.textContent = textValue;
  return node;
}

function appendText(container, tag, className, text) {
  container.append(element(tag, className, text));
  return container;
}

async function fetchJson(url) {
  const response = await fetch(url, { cache: "no-store", headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error(`${url} (${response.status})`);
  return response.json();
}

// The 11 motion sidecars are published as separate preliminary transcripts.
// Count what this deployment actually serves: an unavailable sidecar is not a
// missing motion and never subtracts from released decisions.
export async function loadMotionSidecarSummary(fetchJsonFn = fetchJson) {
  const results = await Promise.all(MOTION_SIDECAR_URLS.map(async (path) => {
    try {
      const data = await fetchJsonFn(path);
      return { path, state: data?.state === "available" ? "available" : "unavailable" };
    } catch {
      return { path, state: "unknown" };
    }
  }));
  return {
    configured: results.length,
    available: results.filter((row) => row.state === "available").length,
    unavailable: results.filter((row) => row.state === "unavailable").length,
    unknown: results.filter((row) => row.state === "unknown").length,
    results,
  };
}

export function installColoradoCoverage({ getSnapshot }) {
  const dialog = document.querySelector("#coverage-dialog");
  const openButton = document.querySelector("#coverage-open");
  if (!dialog || !openButton) return;
  const closeButton = dialog.querySelector("#coverage-close");
  const summary = dialog.querySelector("#coverage-summary");
  const list = dialog.querySelector("#coverage-list");
  const map = dialog.querySelector("#coverage-map");
  const detail = dialog.querySelector("#coverage-detail");
  const search = dialog.querySelector("#coverage-search");
  const resultCount = dialog.querySelector("#coverage-result-count");
  const tabs = [...dialog.querySelectorAll("[data-coverage-kind]")];
  let registry;
  let coverageReport = null;
  let researchIndex = researchPlaceIndex(null);
  let motionSummary = null;
  let loadPromise;
  let supplementalPromise;
  let kind = "municipality";
  let searchAllKinds = false;
  let pendingQuery = null;
  let pendingPlace = null;
  let selectedId = null;
  let lastOpener = null;
  let indexedEntities = null;
  let indexedMode = null;
  let caseIndex = new Map();
  const overviewMap = document.querySelector("#records-county-map");
  if (overviewMap) fetch("./geography/colorado-jurisdictions.json", {cache:"no-store"})
    .then((response) => { if (!response.ok) throw new Error("County map unavailable"); return response.json(); })
    .then((data) => {
      if (data.schema_version !== 1 || data.counts?.county !== 64 || !Array.isArray(data.jurisdictions)) throw new Error("Invalid county map");
      for (const county of data.jurisdictions.filter((item) => item.kind === "county")) {
        const shape = document.createElementNS(SVG_NS, "path");
        shape.setAttribute("d", countyPath(county.geometry));
        shape.setAttribute("tabindex", "0"); shape.setAttribute("role", "button");
        shape.setAttribute("aria-label", county.name);
        const title = document.createElementNS(SVG_NS, "title"); title.textContent = county.name; shape.append(title);
        const activate = () => open(county.name);
        shape.addEventListener("click", activate);
        shape.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); activate(); } });
        overviewMap.append(shape);
      }
    }).catch(() => { overviewMap.setAttribute("aria-label", "County map unavailable; use place search below"); });

  function ensureCaseIndex() {
    const snapshot = getSnapshot();
    if (snapshot.entities !== indexedEntities || snapshot.mode !== indexedMode) {
      caseIndex = coverageDecisionIndex(registry.jurisdictions, snapshot);
      indexedEntities = snapshot.entities;
      indexedMode = snapshot.mode;
    }
  }

  function casesFor(record) {
    ensureCaseIndex();
    return caseIndex.get(record.id) ?? [];
  }

  function researchFor(record) {
    return researchPlaceSummary(researchIndex, record.id);
  }

  function caseDates(decisions) {
    const snapshot = getSnapshot();
    const sources = new Map((snapshot.sources ?? []).map((source) => [source.id, source]));
    const evidence = new Map((snapshot.evidence ?? []).map((item) => [item.id, item]));
    const releases = new Map((snapshot.case_releases ?? []).map((item) => [item.case_id, item.release ?? {}]));
    let checked = null;
    for (const decision of decisions) {
      // Additive public contract field: a sanitized source-check timestamp, when
      // the exporter publishes one. Null today; the view says so instead of
      // inventing a date.
      checked = laterDate(checked, isoDate(releases.get(decision.slug)?.checked_at));
      for (const attribute of decision.attributes ?? []) {
        const proof = evidence.get(attribute.evidence_id);
        if (!proof) continue;
        checked = laterDate(checked, laterDate(isoDate(proof.checked_at), isoDate(sources.get(proof.source_id)?.checked_at)));
      }
    }
    return laterDate(checked, isoDate(snapshot.status?.last_publish));
  }

  function select(record) {
    selectedId = record.id;
    if (kind !== record.kind) {
      kind = record.kind;
    }
    searchAllKinds = false;
    tabs.forEach((tab) => tab.classList.toggle("is-active", tab.dataset.coverageKind === kind));
    renderList();
    renderDetail(record);
    map.querySelectorAll("path").forEach((path) => path.classList.toggle("is-selected", path.dataset.id === record.id));
    // A selected place is shareable and survives a reload without a backend.
    try {
      const next = new URL(location.href);
      next.searchParams.set("place", record.id);
      history.replaceState(null, "", `${next.pathname}${next.search}${next.hash}`);
    } catch { /* History can be unavailable in an embedded view. */ }
    // On a narrow screen the detail sits below the browser list; bring it into
    // view without moving focus away from the selected place button.
    if (matchMedia("(max-width: 800px)").matches) detail.scrollIntoView({ block: "start" });
  }

  function renderMap() {
    map.replaceChildren();
    for (const county of registry.jurisdictions.filter((record) => record.kind === "county")) {
      const path = document.createElementNS(SVG_NS, "path");
      path.setAttribute("d", countyPath(county.geometry));
      path.setAttribute("fill-rule", "evenodd");
      path.setAttribute("tabindex", "0");
      path.setAttribute("role", "button");
      path.setAttribute("aria-label", county.name);
      path.dataset.id = county.id;
      path.addEventListener("click", () => select(county));
      path.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          select(county);
        }
      });
      map.append(path);
    }
  }

  function renderTotals() {
    if (!registry) return;
    const snapshot = getSnapshot();
    const model = coverageTotalsModel({
      geography: registry,
      coverage: coverageReport,
      snapshot,
      research: researchIndex,
      motion: motionSummary,
    });
    summary.replaceChildren();
    const grid = element("div", "coverage-totals");
    const tiles = [
      {
        key: "released",
        label: "Released decisions",
        value: model.released.decisions,
        note: `${model.released.jurisdictions ?? "unknown"} jurisdiction${model.released.jurisdictions === 1 ? "" : "s"} with published records` +
          (Number.isFinite(model.released.directVoteRows) ? ` · ${model.released.directVoteRows} direct vote rows` : "") +
          (Number.isFinite(model.released.consentRows) ? ` · ${model.released.consentRows} consent-block rows` : ""),
      },
      {
        key: "preliminary",
        label: "Preliminary references",
        value: model.preliminary.available ? model.preliminary.references : null,
        note: model.preliminary.available
          ? `${model.preliminary.jurisdictions ?? "unknown"} jurisdictions with linked references · ${model.preliminary.recordedActions ?? "unknown"} recorded actions · not released decisions`
          : "Research snapshot unavailable in this build",
      },
      {
        key: "motion",
        label: "Motion records",
        value: model.motion ? model.motion.available : null,
        note: model.motion
          ? `${model.motion.configured} configured preliminary transcripts · ${model.motion.unavailable} not available in this build`
          : "Motion records not checked in this build",
      },
      {
        key: "directory",
        label: "Directory entries",
        value: model.directory.entries,
        note: `${model.directory.byKind.county ?? "unknown"} counties · ${model.directory.byKind.municipality ?? "unknown"} cities and towns · ${model.directory.byKind.school_district ?? "unknown"} school districts · ${formatPublicCount(model.directory.byKind.district_provisional) ?? "unknown"} provisional districts · ${formatPublicCount(model.directory.withoutIndexedRecords) ?? "unknown"} without indexed records`,
      },
    ];
    for (const tile of tiles) {
      const card = element("div", "coverage-total");
      card.dataset.kind = tile.key;
      card.append(element("span", "coverage-total__label", tile.label));
      card.append(element("strong", "coverage-total__value", formatPublicCount(tile.value) ?? "not reported"));
      card.append(element("span", "coverage-total__note", tile.note));
      grid.append(card);
    }
    summary.append(grid);
    const dates = [];
    if (model.directory.archivedOn) dates.push(`Directory archived ${model.directory.archivedOn}`);
    if (model.preliminary.generatedAt) dates.push(`Preliminary snapshot generated ${model.preliminary.generatedAt} (not live)`);
    dates.push(model.released.checkedAt ? `Released source check ${model.released.checkedAt}` : "Released source check dates: not published in this release");
    dates.push(model.coverageAvailable ? "Established search coverage: not established" : "Coverage API unavailable in this build; counts derived from the released snapshot and roster");
    summary.append(element("p", "coverage-totals__dates", dates.join(" · ")));
    summary.append(element("p", "coverage-totals__caveat",
      "Counts describe published artifacts, not completed searches. Lookback periods and jurisdiction search coverage are not established. Records not indexed does not mean no relevant record exists."));
    renderRecordTotals(model);
  }

  // The same totals appear on the atlas records surface so released decisions,
  // preliminary references, motion records, and directory entries stay
  // distinguishable in navigation, not only inside the place dialog.
  function renderRecordTotals(model) {
    const container = document.querySelector("#records-totals");
    if (!container) return;
    container.replaceChildren();
    const entries = [
      { label: "Released decisions", value: model.released.decisions, note: "source-verified decisions with record pages", href: null },
      { label: "Preliminary references", value: model.preliminary.available ? model.preliminary.references : null, note: "leads from public sources, not decisions", href: "./research.html" },
      { label: "Motion records", value: model.motion ? model.motion.available : null, note: "preliminary motion transcripts", href: "./research.html" },
      { label: "Directory entries", value: model.directory.entries, note: "places to search, not evidence", href: null },
    ];
    for (const entry of entries) {
      const item = element(entry.href ? "a" : "div", "records-total");
      if (entry.href) item.href = entry.href;
      item.append(element("strong", "", formatPublicCount(entry.value) ?? "not reported"), element("span", "", entry.label), element("small", "", entry.note));
      if (!entry.href) {
        item.tabIndex = 0;
        item.setAttribute("role", "button");
        item.addEventListener("click", () => open());
        item.addEventListener("keydown", (event) => {
          if (event.key === "Enter" || event.key === " ") { event.preventDefault(); open(); }
        });
      }
      container.append(item);
    }
    container.hidden = false;
  }

  function renderList() {
    if (!registry) return;
    const query = search.value.trim();
    // A typed name searches every kind, so "Adams County" is found from the
    // default cities-and-towns tab. An empty query keeps the tab filter.
    const allKinds = searchAllKinds || query.length > 0;
    const matches = findCoveragePlaces(registry.jurisdictions, query, allKinds ? null : kind);
    resultCount.textContent = `${matches.length.toLocaleString()} matches${matches.length > 100 ? " · showing first 100; narrow the search to find more" : ""}`;
    list.replaceChildren();
    for (const record of matches.slice(0, 100)) {
      const button = element("button", "coverage-result");
      button.type = "button";
      button.classList.toggle("is-selected", record.id === selectedId);
      button.append(element("strong", "", record.name));
      if (allKinds) button.append(element("span", "", KIND_LABELS[record.kind] ?? "Jurisdiction"));
      const view = placeRecordView(record, { decisions: casesFor(record), research: researchFor(record) });
      button.append(element("span", view.state === "released" ? "coverage-result__published" : view.state === "preliminary_only" ? "coverage-result__preliminary" : "coverage-result__not-indexed",
        view.state === "released"
          ? `${view.decisionList.length} released decision${view.decisionList.length === 1 ? "" : "s"}`
          : view.state === "preliminary_only"
            ? `${view.referenceCount} preliminary reference${view.referenceCount === 1 ? "" : "s"} · no released decision`
            : "Records not indexed"));
      button.append(element("span", "coverage-result__search", view.state === "released"
        ? "Source check date: see decision record · search coverage not established"
        : "Search coverage and lookback not established"));
      button.addEventListener("click", () => select(record));
      list.append(button);
    }
    if (!matches.length) {
      list.append(element("p", "coverage-empty",
        "No jurisdiction name matches this search. The directory is a starting index, not a complete list of Colorado public bodies. Try a county or municipality name, or browse the preliminary research."));
    }
  }

  function renderResearchBlock(record, view) {
    const research = researchFor(record);
    if (view.state === "released") {
      const attempt = research?.attempt;
      if (!researchIndex.available && !attempt) return null;
      const block = element("div", "coverage-detail__block");
      block.append(element("h4", "", "Preliminary source checks"));
      if (research?.active) {
        block.append(element("p", "coverage-detail__unknown",
          `${research.active} preliminary source reference${research.active === 1 ? "" : "s"} mention this place in addition to the released decision. References are leads; they are not part of the released finding.`));
      }
      if (attempt) {
        block.append(element("p", "coverage-detail__meta",
          `Directory screening recorded ${isoDate(attempt.checked_at) ?? "an unrecorded date"}: ` +
          `${attempt.website_check === "site_checked" ? "the site was reached" : "the site was unavailable"} · ` +
          `${count(attempt.documents_screened)} documents with verified coverage · ${count(attempt.documents_failed)} incomplete · ` +
          `${count(attempt.documents_redirected)} redirected · ${count(attempt.documents_queued)} queued · lookback period not established.`));
      } else {
        block.append(element("p", "coverage-detail__meta", "No directory website search attempt is recorded for this place in the preliminary snapshot."));
      }
      if (researchIndex.generatedAt) block.append(element("p", "coverage-detail__meta", `Preliminary snapshot generated ${researchIndex.generatedAt}; it is not a live source check.`));
      block.append(element("p", "coverage-detail__caveat",
        "Preliminary screening is partial: failed, queued, redirected, and OCR-revalidated documents remain uninspected. The date range covered is not established."));
      return block;
    }
    if (view.state === "preliminary_only") {
      const block = element("div", "coverage-detail__block");
      block.append(element("h4", "", "Preliminary references only"));
      block.append(element("p", "coverage-detail__unknown", view.stateDetail));
      if (view.referenceKinds.length) block.append(element("p", "coverage-detail__meta", `Reference kinds: ${view.referenceKinds.join(" · ")}.`));
      if (research?.latestChecked) block.append(element("p", "coverage-detail__meta", `Latest recorded source check for this place: ${research.latestChecked}.`));
      else block.append(element("p", "coverage-detail__meta", "Source check date for these references: not recorded."));
      if (researchIndex.generatedAt) block.append(element("p", "coverage-detail__meta", `Preliminary snapshot generated ${researchIndex.generatedAt}; it is not a live source check.`));
      const attempt = view.attempt;
      if (attempt) {
        block.append(element("p", "coverage-detail__meta",
          `Directory check ${attempt.website_check === "site_checked" ? "reached the site" : "was unavailable"} on ${isoDate(attempt.checked_at) ?? "an unrecorded date"} · ` +
          `${count(attempt.documents_screened)} documents with verified coverage · ${count(attempt.documents_failed)} incomplete · ${count(attempt.documents_queued)} queued.`));
      }
      block.append(element("p", "coverage-detail__caveat",
        "Incomplete screening is expected: failed, queued, redirected, and OCR-revalidated documents remain uninspected. A mention is not an approval, a vote, a signed contract, or a deployment."));
      return block;
    }
    const block = element("div", "coverage-detail__block");
    block.append(element("h4", "", "Records not indexed"));
    block.append(element("p", "coverage-detail__unknown", view.stateDetail));
    if (view.attempt) {
      block.append(element("p", "coverage-detail__meta",
        `A directory website check was recorded on ${isoDate(view.attempt.checked_at) ?? "an unrecorded date"}: ` +
        `${view.attempt.website_check === "site_checked" ? "the site was reached" : "the site was unavailable"} · ` +
        `${count(view.attempt.documents_screened)} documents with verified coverage · ${count(view.attempt.documents_failed)} incomplete · ${count(view.attempt.documents_queued)} queued.`));
      block.append(element("p", "coverage-detail__caveat",
        "A partial directory check is not a complete search. No matching preliminary reference is indexed; that is not proof that no relevant record exists."));
    } else {
      block.append(element("p", "coverage-detail__meta", "No directory website search attempt is recorded for this place."));
    }
    return block;
  }

  function renderDetail(record) {
    detail.replaceChildren();
    const heading = element("h3", "", record.name);
    detail.append(heading);
    detail.append(element("p", "coverage-detail__meta", `${KIND_LABELS[record.kind]} · Official code ${record.code} · ${record.source_locator}`));
    const decisions = casesFor(record);
    const research = researchFor(record);
    const view = placeRecordView(record, { decisions, research });
    const badge = element("p", `coverage-detail__state is-${view.state.replaceAll("_", "-")}`, view.stateLabel);
    detail.append(badge);
    if (view.state === "released") {
      const checked = caseDates(decisions);
      detail.append(element("p", "coverage-detail__published",
        `${decisions.length} released decision${decisions.length === 1 ? "" : "s"} linked by a reviewed jurisdiction record.`));
      const directRows = decisions.reduce((sum, decision) => sum + (decision.votes?.length ?? 0), 0);
      const consentRows = decisions.reduce((sum, decision) => sum + (decision.consent_block?.roll_call?.length ?? 0), 0);
      if (directRows || consentRows) {
        detail.append(element("p", "coverage-detail__meta",
          `Recorded vote rows: ${directRows} direct${consentRows ? ` · ${consentRows} consent-block context` : " · 0 consent-block rows"}.`));
      }
      for (const decision of decisions) {
        const link = element("a", "coverage-decision-link", `Read ${decision.name} and its sources →`);
        link.href = decision.share_url?.includes(`/decisions/${decision.slug}.html`)
          ? `./decisions/${encodeURIComponent(decision.slug)}.html`
          : `./decision.html?decision=${encodeURIComponent(decision.slug)}`;
        detail.append(link);
      }
      detail.append(element("p", "coverage-detail__meta",
        checked
          ? `Sources last checked ${checked} before this release.`
          : "Source check date: not published in this release. Each decision page shows the exact source locator and SHA-256 digest for every recorded fact."));
    }
    const researchBlock = renderResearchBlock(record, view);
    if (researchBlock) detail.append(researchBlock);
    // Search coverage is a separate fact from publication status. The public
    // artifacts establish neither a search date nor a lookback period.
    const searchBlock = element("div", "coverage-detail__block coverage-detail__search");
    searchBlock.append(element("h4", "", "Search coverage"));
    searchBlock.append(element("p", "coverage-detail__unknown",
      "Search coverage: not established. Last searched: not established. Lookback period: not established."));
    searchBlock.append(element("p", "coverage-detail__caveat",
      "Published decisions document individual records. They do not establish that every relevant record in this jurisdiction has been searched. Directory and publication counts do not measure completed searches."));
    detail.append(searchBlock);
    const links = element("div", "coverage-detail__links");
    const researchLink = element("a", "coverage-decision-link",
      view.state === "released" ? "Browse all preliminary research for this place →" : "Browse preliminary references for this place →");
    researchLink.href = `./research.html?jurisdiction=${encodeURIComponent(record.id)}`;
    links.append(researchLink);
    detail.append(links);
    detail.append(element("p", "coverage-detail__caveat", "This entry is a jurisdiction directory record. It is not evidence that a surveillance decision, contract, or deployment exists here."));
    if (record.kind === "district_provisional") {
      detail.append(element("p", "coverage-detail__caveat", `DOLA discovery layer · source status code ${record.source_status_code ?? "unknown"} · source update ${record.source_last_update ?? "unknown"}. District identity, current legal status, and boundary need independent checking before a case is attributed.`));
    }
    const source = registry.sources[record.source_id];
    const link = element("a", "coverage-source-link", "Open official geography source (may have changed) ↗");
    link.href = source.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    detail.append(link);
    detail.append(element("p", "coverage-detail__digest", `Archived source bytes SHA-256 ${source.sha256}`));
  }

  function findPendingPlace() {
    if (!pendingPlace) return null;
    const value = String(pendingPlace).slice(0, 200);
    if (/^[a-z0-9-]{1,120}$/.test(value)) return registry.jurisdictions.find((record) => record.id === value) ?? null;
    return findCoveragePlaces(registry.jurisdictions, value)[0] ?? null;
  }

  function render() {
    const counts = registry.counts;
    renderTotals();
    renderMap();
    const publishedPlace = registry.jurisdictions.find((record) => record.published_entity_id === "jurisdiction_co_colorado_springs");
    const routed = findPendingPlace();
    const current = selectedId ? registry.jurisdictions.find((record) => record.id === selectedId) : null;
    if (pendingQuery !== null) {
      search.value = pendingQuery;
      searchAllKinds = true;
      selectedId = null;
      tabs.forEach((tab) => tab.classList.remove("is-active"));
    } else if (routed) {
      search.value = routed.name;
      kind = routed.kind;
      selectedId = routed.id;
    } else if (!current && publishedPlace) selectedId = publishedPlace.id;
    renderList();
    if (pendingQuery !== null) {
      detail.replaceChildren(element("p", "coverage-detail__unknown", "Choose a place to see its available records and sources."));
      pendingQuery = null;
      search.focus();
    } else if (routed) {
      tabSelection(routed.kind);
      renderDetail(routed);
      pendingPlace = null;
    } else if (current) {
      tabSelection(current.kind);
      renderDetail(current);
    } else if (publishedPlace) {
      renderDetail(publishedPlace);
    }
  }

  function tabSelection(selectedKind) {
    kind = selectedKind;
    searchAllKinds = false;
    tabs.forEach((tab) => tab.classList.toggle("is-active", tab.dataset.coverageKind === kind));
  }

  function loadBase() {
    return fetch("./geography/colorado-jurisdictions.json", { cache: "no-store" })
      .then((response) => {
        if (!response.ok) throw new Error(`Geography unavailable (${response.status})`);
        return response.json();
      })
      .then((data) => {
        if (data.schema_version !== 1 || data.counts?.county !== 64 || !Array.isArray(data.jurisdictions)) {
          throw new Error("Geography registry failed validation");
        }
        registry = data;
        render();
      });
  }

  function loadSupplemental() {
    return Promise.all([
      fetchJson(COVERAGE_API_URL).then((report) => { coverageReport = report; }).catch(() => { coverageReport = null; }),
      fetchJson(RESEARCH_SIGNALS_URL).then((report) => { researchIndex = researchPlaceIndex(report); }).catch(() => { researchIndex = researchPlaceIndex(null); }),
      loadMotionSidecarSummary().then((summaryValue) => { motionSummary = summaryValue; }).catch(() => { motionSummary = null; }),
    ]).then(() => {
      if (!registry) return;
      renderList();
      renderTotals();
      if (dialog.open) render();
    });
  }

  function open(query = null) {
    if (query !== null) pendingQuery = query;
    if (!dialog.open) {
      lastOpener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      dialog.showModal();
    }
    if (registry) {
      render();
    } else if (!loadPromise) {
      loadPromise = loadBase().catch((error) => {
        summary.textContent = error.message;
        loadPromise = null;
      });
    }
    if (!supplementalPromise) {
      supplementalPromise = loadSupplemental().catch(() => {
        supplementalPromise = null;
      });
    }
  }

  const route = new URLSearchParams(location.search).get("place");
  if (route) pendingPlace = route;

  openButton.addEventListener("click", () => open());
  window.addEventListener("pnull:find-place", (event) => {
    const query = event.detail?.query;
    if (typeof query === "string" && query.trim()) open(query.trim().slice(0, 200));
  });
  closeButton.addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
  // Native dialog focus restoration cannot help when the opener is re-rendered
  // (the totals tiles are rebuilt). Return focus to a stable, equivalent control.
  dialog.addEventListener("close", () => {
    if (lastOpener?.isConnected) {
      lastOpener.focus();
      return;
    }
    const candidates = [
      document.querySelector("#coverage-open"),
      ...[...document.querySelectorAll("#records-totals [role=button]")].reverse(),
    ];
    candidates.find((element) => element && element.getClientRects().length)?.focus?.();
  });
  tabs.forEach((tab) => tab.addEventListener("click", () => {
    kind = tab.dataset.coverageKind;
    searchAllKinds = false;
    search.value = "";
    tabs.forEach((item) => item.classList.toggle("is-active", item === tab));
    renderList();
  }));
  search.addEventListener("input", renderList);
  window.addEventListener("pnull:snapshot-ready", () => {
    if (!registry) return;
    const selected = registry.jurisdictions.find((record) => record.id === selectedId)
      ?? registry.jurisdictions.find((record) => record.published_entity_id === "jurisdiction_co_colorado_springs");
    if (selected) renderDetail(selected);
    renderList();
    renderTotals();
  });
  // The records surface shows the published-index totals without requiring a
  // visitor to open the place dialog first.
  if (document.querySelector("#records-totals")) {
    loadPromise = loadBase().catch((error) => {
      loadPromise = null;
      summary.textContent = error.message;
    });
    supplementalPromise = loadSupplemental().catch(() => {
      supplementalPromise = null;
    });
  }
  if (route) open();
}
