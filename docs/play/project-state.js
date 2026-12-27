import { validText, validateGraph } from './import-graph.js';
import { stateOf, graphOf } from './arrange.js';
import { validateRecipe } from './science.js';
import { validateReview } from './review-state.js';

export function packState(graph, states, widthMM, review = null) {
  const hidden = [],
    locked = [],
    sources = [],
    groups = [],
    batches = [],
    sets = new Map();
  // Persist chart keys once referenced. Legacy projects round-trip unchanged.
  const linked = new Set(states.map((s) => s.study?.recipe.distance?.key).filter(Boolean));
  if (review) {
    for (const link of review.links) linked.add(link.key);
    for (const edition of review.editions) for (const field of edition.fields) linked.add(field.ref.key);
    for (const deck of review.decks || []) for (const part of deck.parts) linked.add(part.chart || part.study);
  }
  for (const s of states) {
    const id = s.layer.id;
    if (s.hidden) hidden.push(id);
    if (s.locked) locked.push(id);
    if (s.source) sources.push([id, s.source]);
    if (s.batch) batches.push([id, s.batch]);
    if (s.parts) groups.push([id, s.parts]);
    if (s.study) {
      if (!sets.has(s.study.key)) sets.set(s.study.key, { recipe: s.study.recipe, edited: false, ids: [] });
      const set = sets.get(s.study.key);
      if (linked.has(s.study.key)) set.key = s.study.key;
      set.ids.push(id);
      set.edited ||= !!s.edited;
    }
  }
  return {
    graph: graphOf(graph, states),
    meta: {
      hidden,
      locked,
      widthMM,
      groups: Object.fromEntries(groups),
      sources: Object.fromEntries(sources),
      batches: Object.fromEntries(batches),
      studies: [...sets.values()],
      ...(review && { review }),
    },
  };
}

function check(ok) {
  if (!ok) throw Error('Invalid project settings. Open a trusted copy of the project.');
}
function parts(data, count) {
  check(Array.isArray(data) && data.length > 1 && data.length <= 4000);
  let marks = 0;
  const ids = new Set();
  for (const part of data) {
    check(part && validText(part.id) && /^[a-zA-Z][a-zA-Z0-9_-]{0,159}$/.test(part.id) && !ids.has(part.id));
    ids.add(part.id);
    check(
      validText(part.role) &&
        validText(part.label) &&
        validText(part.source) &&
        Number.isSafeInteger(part.plane)
    );
    check(
      Number.isInteger(part.count) &&
        part.count >= 1 &&
        Array.isArray(part.owners) &&
        part.owners.length === part.count &&
        part.owners.every(validText)
    );
    marks += part.count;
  }
  check(marks === count);
  return data;
}

export function unpackState(graph, meta = {}) {
  validateGraph(graph);
  const {
    hidden = [],
    locked = [],
    sources = {},
    groups = {},
    batches = {},
    studies = [],
    widthMM = null,
  } = meta;
  const ids = new Set(graph.layers.map((l) => l.id));
  for (const list of [hidden, locked]) check(Array.isArray(list) && list.every((id) => ids.has(id)));
  check(widthMM === null || (Number.isFinite(widthMM) && widthMM >= 25.4 && widthMM <= 1422.4));
  check(Array.isArray(studies) && studies.length <= ids.size);
  const sets = new Map();
  const keys = new Set();
  for (const item of studies) {
    check(Array.isArray(item?.ids) && item.ids.length > 0);
    const key = item.key ?? crypto.randomUUID();
    check(typeof key === 'string' && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(key) && !keys.has(key));
    keys.add(key);
    const set = { key, recipe: validateRecipe(item.recipe) };
    for (const id of item.ids) {
      check(ids.has(id) && !sets.has(id));
      sets.set(id, { study: set, edited: !!item.edited });
    }
  }
  const states = graph.layers.map((l) => {
    const s = stateOf(l),
      id = l.id;
    if (hidden.includes(id)) s.hidden = true;
    if (locked.includes(id)) s.locked = true;
    if (Object.hasOwn(sources, id)) {
      check(validText(sources[id]));
      s.source = sources[id];
    }
    if (Object.hasOwn(batches, id)) {
      check(typeof batches[id] === 'string' && /^[0-9a-f-]{36}$/.test(batches[id]) && !sets.has(id));
      s.batch = batches[id];
    }
    if (Object.hasOwn(groups, id)) s.parts = parts(groups[id], l.marks.length);
    return Object.assign(s, sets.get(id));
  });
  check(states.some((s) => s.layer.marks.length && !s.hidden));
  return { states, widthMM, review: validateReview(meta.review) };
}

export function flagChanges(states, next) {
  // Keep object provenance through translation / resizing. Vanished members dirty the whole study.
  const old = new Map(states.map((s) => [s.layer.id, s]));
  const remaining = new Set(next.map((s) => s.layer.id));
  const partial = new Set(
    states.filter((s) => s.study && !remaining.has(s.layer.id)).map((s) => s.study.key)
  );
  return next.map((s) => {
    const prior = old.get(s.layer.id);
    if (!prior?.study || s.study !== prior.study) return s;
    if (s.layer === prior.layer && s.x === prior.x && s.y === prior.y && !partial.has(s.study.key)) return s;
    return { ...s, edited: true };
  });
}
