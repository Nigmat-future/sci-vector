// Everything here belongs in the private project. Only edition-local field numbers
// travel with a comment. A fresh edition ID is issued on every review download.
import { validText, validateGraph } from './import-graph.js';

const uuid = (s) => typeof s === 'string' && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(s);
const line = (s, max) => validText(s) && s.length <= max;
const list = (a, max) => Array.isArray(a) && a.length <= max;
const index = (n, a) => Number.isInteger(n) && n >= 0 && n < a.length;
const exact = (obj, keys) => obj && typeof obj === 'object' && !Array.isArray(obj) &&
  Object.keys(obj).length === keys.length && keys.every((k) => Object.hasOwn(obj, k));

export const emptyReview = () => ({ version: 1, caption: '', links: [], editions: [], notes: [] });

function reference(r) {
  return r && uuid(r.key) && line(r.id, 48) && r.id && ['value', 'low', 'high'].includes(r.column) &&
    line(r.origin, 1024) && line(r.signature, 1024);
}
function message(n, edition) {
  return edition && uuid(n?.id) && index(n.field, edition.fields) && line(n.author, 60) &&
    line(n.text, 2000) && n.text.trim();
}
// A deck is the drawing sent out for PowerPoint edits. Its shape IDs mean nothing
// without the part list, which never leaves the private project.
const real = (n) => Number.isFinite(n) && Math.abs(n) < 1e7;
const hex = (s) => typeof s === 'string' && /^[0-9A-Fa-f]{6}$/.test(s);
const whole = (n, max) => Number.isInteger(n) && n >= 0 && n < max;
const roles = ['heading', 'grid', 'tick', 'baseline', 'profile', 'label', 'mark', 'value'];
const states = ['applied', 'kept', 'asked', 'noted'];
function validChange({ kind, target, value, parts, mark }, deck) {
  const { layers } = deck.graph;
  const [, a, b] = target.split(':');
  const has = (m) => whole(m, layers[parts[0]].marks.length);
  if (kind === 'title') return deck.charts.some((c) => c.key === a) && line(value, 120);
  if (kind === 'row') return deck.charts.some((c) => c.key === a) && hex(value);
  if (kind === 'place') return ['chart', 'study', 'batch', 'layer'].includes(a) && !!b &&
    [value?.k, value?.x, value?.y].every(real) && value.k > 0 && (a !== 'layer' || Number(b) === parts[0]) &&
    (mark === undefined || has(mark));
  if (Number(a) !== parts[0] || deck.parts[parts[0]].chart) return false;
  if (kind === 'gone') return value === true;
  if (kind === 'text') return has(mark) && line(value, 65536) && !!layers[a].marks[mark].text;
  if (kind === 'type') return has(mark) && !!layers[a].marks[mark].text && value && typeof value === 'object' &&
    (value.k === undefined || (real(value.k) && value.k > 0)) && ['boolean', 'undefined'].includes(typeof value.bold) &&
    ['sans', 'serif', 'cjk', undefined].includes(value.family);
  if (kind === 'line') return list(value, 4000) && value.length > 0 && value.every((u) => has(u?.mark) && real(u.k) && u.k > 0);
  return kind === 'ink' && list(value, 8000) && value.length > 0 && value.every((u) => has(u?.mark) &&
    ['fill', 'stroke'].includes(u.channel) && (u.hex === null || hex(u.hex)) && u.alpha >= 0 && u.alpha <= 1);
}
function validDeck(d) {
  if (!uuid(d?.id) || !/^[0-9a-f]{16}$/.test(d.token) || !real(d.time / 1e6) || typeof d.full !== 'boolean' ||
      !(d.width === null || (Number.isFinite(d.width) && d.width >= 25.4 && d.width <= 1422.4))) return false;
  const { layers } = validateGraph(d.graph);
  if (!list(d.charts, 60) || !Array.isArray(d.parts) || d.parts.length !== layers.length || !list(d.returns, 24)) return false;
  const charts = new Map();
  for (const c of d.charts) {
    if (!uuid(c?.key) || charts.has(c.key) || !line(c.heading, 48) || !c.heading.trim() || !line(c.suffix, 80) || !line(c.unit, 16) ||
        !line(c.style, 16) || !Number.isFinite(c.start) || !Number.isFinite(c.end) || c.start >= c.end ||
        ![c.place?.k, c.place?.x, c.place?.y].every(real) || !(c.place.k > 0) || !list(c.rows, 32) || !c.rows.length ||
        !c.rows.every((r) => line(r?.id, 48) && line(r.label, 32) && line(r.display, 40) && (r.color === '' || hex(r.color))) ||
        new Set(c.rows.map((r) => r.id)).size !== c.rows.length) return false;
    charts.set(c.key, { rows: new Set(c.rows.map((r) => r.id)), grid: new Set() });
  }
  for (const [i, p] of d.parts.entries()) {
    if (!layers[i].marks.length) return false;
    if (p?.chart !== undefined) {
      const chart = charts.get(p.chart);
      if (!chart || !roles.includes(p.part) || (p.n !== undefined && !whole(p.n, 5)) || (p.row !== undefined && !chart.rows.has(p.row)) ||
          (['label', 'mark', 'value'].includes(p.part) !== (p.row !== undefined)) ||
          (p.kinds !== undefined && !(list(p.kinds, 8) && p.kinds.every((k) => line(k, 24))))) return false;
      if (p.part === 'grid') chart.grid.add(p.n);
    } else if (!p || !line(p.layer, 160) || !line(p.role, 65536) || !line(p.label, 65536) || !whole(p.n, 4000) ||
        (p.study !== undefined && !uuid(p.study)) || (p.batch !== undefined && !/^[0-9a-f-]{36}$/.test(p.batch)) ||
        (p.marks !== undefined && !(Array.isArray(p.marks) && p.marks.length === layers[i].marks.length && p.marks.every((m) => whole(m, 30000)))))
      return false;
  }
  if ([...charts.values()].some((c) => c.grid.size !== 5)) return false;
  const seen = new Set();
  return d.returns.every((r) => /^[0-9a-f]{64}$/.test(r?.id) && !seen.has(r.id) && seen.add(r.id) && line(r.name, 60) && real(r.time / 1e6) &&
    line(r.reply, 20000) && typeof r.confirmed === 'boolean' && (!r.confirmed || r.reply.trim()) && list(r.items, 4000) &&
    r.items.every((n) => line(n?.target, 200) && line(n.label, 1200) && line(n.before, 1200) && line(n.after, 1200) &&
      states.includes(n.state) && line(n.note, 2000) && list(n.parts, 4000) && n.parts.every((i) => whole(i, layers.length)) &&
      (n.kind === 'data' || n.kind === 'new' || n.kind === 'loose' || (n.parts.length > 0 && validChange(n, d)))));
}

export function validateReview(data) {
  if (data === undefined) return null;
  const check = (ok) => {
    if (!ok) throw Error('Invalid review history or limit exceeded (8 editions, 500 comments, 96 fields).');
  };
  check(data?.version === 1 && line(data.caption, 4000) && list(data.links, 96) && data.links.every(reference));
  check(list(data.editions, 8) && list(data.notes, 500));
  const editions = new Map(), ids = new Set();
  for (const e of data.editions) {
    check(uuid(e?.id) && !editions.has(e.id) && list(e.fields, 288) && e.fields.length &&
      typeof e.full === 'boolean' && line(e.caption, 16000) &&
      (e.width === null || (Number.isFinite(e.width) && e.width >= 25.4 && e.width <= 1422.4)));
    const { layers } = validateGraph(e.graph);
    const keys = new Set();
    for (const f of e.fields) {
      check(reference(f?.ref) && list(f.parts, 3) && f.parts.length === 3 &&
        f.parts.every((i) => index(i, layers) && layers[i].marks.length) &&
        list(f.sites, 8) && f.sites.every((i) => index(i, layers)) &&
        line(f.label, 160) && line(f.display, 100) && line(f.source, 512) && line(f.heading ?? '', 48) &&
        Number.isInteger(f.row) && f.row > 0 && f.row <= 32);
      const key = JSON.stringify([f.ref.key, f.ref.id, f.ref.column]);
      check(!keys.has(key));
      keys.add(key);
    }
    editions.set(e.id, e);
  }
  for (const n of data.notes) {
    check(message(n, editions.get(n?.edition)) && !ids.has(n.id) && line(n.reply, 2000) &&
      typeof n.confirmed === 'boolean' && (!n.confirmed || n.reply.trim()));
    ids.add(n.id);
  }
  if (data.decks !== undefined) {
    if (!list(data.decks, 8) || new Set(data.decks.map((d) => d?.token)).size !== data.decks.length || !data.decks.every(validDeck))
      throw Error('Invalid PowerPoint round-trip record, or more than 8 sent copies.');
  }
  return data;
}

export function readComments(review, file) {
  if (!exact(file, ['format', 'edition', 'comments']) || file.format !== 'sci-vector.comments/1' ||
      !uuid(file.edition) || !list(file.comments, 100) || !file.comments.length)
    throw Error('Choose a Sci Vector comments.json with 1–100 comments.');
  const edition = review.editions.find((e) => e.id === file.edition);
  if (!edition) throw Error('Different project or expired edition. Open the private project saved after sharing.');
  const seen = new Set(), fresh = [];
  for (const entry of file.comments) {
    if (!exact(entry, ['id', 'field', 'author', 'text']) || !message(entry, edition))
      throw Error('Invalid comment or unknown field. No comments imported.');
    if (seen.has(entry.id)) throw Error('Duplicate comment ID in file. No comments imported.');
    seen.add(entry.id);
    const saved = review.notes.find((n) => n.id === entry.id);
    if (!saved) fresh.push({ ...entry, edition: edition.id, reply: '', confirmed: false });
    else if (saved.edition !== edition.id || ['field', 'author', 'text'].some((k) => saved[k] !== entry[k]))
      throw Error('Conflicting comment ID. No comments imported.');
  }
  if (review.notes.length + fresh.length > 500) throw Error('This project would exceed 500 comments.');
  return fresh;
}

// A confirmed claim is only valid for the drawing and caption the author saw.
export function unconfirm(review) {
  const reopen = (n) => n.confirmed ? { ...n, confirmed: false } : n;
  const decks = review?.decks?.some((d) => d.returns.some((r) => r.confirmed));
  if (!decks && !review?.notes.some((n) => n.confirmed)) return review;
  return { ...review, notes: review.notes.map(reopen),
    ...(decks && { decks: review.decks.map((d) => ({ ...d, returns: d.returns.map(reopen) })) }) };
}

// Up to v1.4.7 the origin also held the display title, so retitling a chart
// disconnected its comments. Compare the source only. Shared files keep both forms.
export function originOf(ref) {
  try {
    const [key, citation, heading] = JSON.parse(ref.origin);
    return { source: JSON.stringify([key ?? null, citation]), heading };
  } catch {
    return { source: ref.origin };
  }
}

export function matchField(current, ref) {
  const chart = current.charts.get(ref.key);
  if (!chart) return { status: 'Original chart removed' };
  if (chart.issue) return { status: chart.issue };
  if (!chart.identified) return { status: 'No explicit row IDs · cannot verify' };
  const field = current.fields.find(({ ref: r }) =>
    r.key === ref.key && r.id === ref.id && r.column === ref.column);
  if (!field) return { status: chart.hidden.has(ref.id) ? 'Reading hidden' : 'Original reading removed' };
  if (originOf(field.ref).source !== originOf(ref).source) return { status: 'Source changed · verify manually' };
  const changed = field.ref.signature !== ref.signature;
  const status = [changed && 'Reading, unit, interval or precision changed · verify', chart.locked && 'Locked']
    .filter(Boolean).join(' · ') || 'Matched';
  return { field, changed, status };
}

export function captionParts(caption, links, current) {
  const parts = [], errors = [];
  let start = 0;
  for (const m of caption.matchAll(/\[\[(\d+)\]\]/g)) {
    parts.push(caption.slice(start, m.index));
    const ref = links[Number(m[1]) - 1];
    const hit = ref ? matchField(current, ref) : { status: 'Unknown field' };
    if (!hit.field || hit.changed) errors.push(m[0] + ' ' + hit.status);
    parts.push(hit.field || m[0]);
    start = m.index + m[0].length;
  }
  parts.push(caption.slice(start));
  const text = parts.map((p) => typeof p === 'string' ? p : p.display).join('');
  if (text.length > 16000) errors.push('Shorten the caption.');
  return { parts, text, errors };
}
