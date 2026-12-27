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
        line(f.label, 160) && line(f.display, 100) && line(f.source, 512) &&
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
  if (!review?.notes.some((n) => n.confirmed)) return review;
  return { ...review, notes: review.notes.map((n) => n.confirmed ? { ...n, confirmed: false } : n) };
}

export function matchField(current, ref) {
  const chart = current.charts.get(ref.key);
  if (!chart) return { status: 'Original chart removed' };
  if (chart.issue) return { status: chart.issue };
  if (!chart.identified) return { status: 'No explicit row IDs · cannot verify' };
  const field = current.fields.find(({ ref: r }) =>
    r.key === ref.key && r.id === ref.id && r.column === ref.column);
  if (!field) return { status: chart.hidden.has(ref.id) ? 'Reading hidden' : 'Original reading removed' };
  if (field.ref.origin !== ref.origin) return { status: 'Source changed · verify manually' };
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
