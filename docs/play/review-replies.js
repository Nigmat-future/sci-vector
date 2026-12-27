import { validateGraph } from './import-graph.js';
import { fit, extent, stateOf } from './arrange.js';
import { matchField, captionParts, originOf } from './review-state.js';

export function compareNote(note, review, current, width) {
  const edition = review.editions.find((e) => e.id === note.edition);
  const before = edition.fields[note.field];
  const { field, status } = matchField(current, before.ref);
  const caption = captionParts(review.caption, review.links, current);
  const size = (w) => w ? w + ' mm' : 'default width';
  const position = (f) => 'Row ' + f.row + ' · ' + f.display;
  const heading = before.heading ?? originOf(before.ref).heading;
  const facts = [
    position(before) + ' → ' + (field ? position(field) : status),
    field && status !== 'Matched' && status,
    field && heading && heading !== field.heading && 'Chart title changed',
    edition.width !== width && size(edition.width) + ' → ' + size(width),
    caption.errors.length ? 'Caption needs verification' : edition.caption !== caption.text && 'Caption changed',
    edition.full && 'Original shared at full precision',
  ].filter(Boolean).join('   /   ');
  return { before, edition, field, facts, status, caption: caption.errors.length ? '' : caption.text };
}

export function replyText(review, current, width) {
  const done = [], open = [];
  for (const [i, n] of review.notes.entries()) {
    const { facts, before } = compareNote(n, review, current, width);
    const item = ['#' + (i + 1) + ' · ' + before.label, 'Comment — ' + n.text];
    if (n.confirmed) done.push([...item, 'Comparison — ' + facts, 'Response — ' + n.reply].join('\n'));
    else open.push(item.join('\n'));
  }
  return ['Responses (' + done.length + ')', ...done, 'Unresolved (' + open.length + ')', ...open].join('\n\n');
}

function wrap(text, limit) {
  const lines = [];
  let line = '', size = 0;
  const width = (s) => [...s].reduce((sum, c) => sum + (/[^\x20-\x7e]|[MW]/.test(c) ? 1.1 : .64), 0);
  // Keep a value and its short unit together, including the Å in a distance.
  const chunks = /[+-]?\d+(?:[.,]\d+)? [Åµμ°%a-zA-Z][\w./²³-]*|[!-~]+|./gsu;
  for (const word of text.replace(/\r\n?/g, '\n').match(chunks) || []) {
    for (const part of width(word) > limit ? [...word] : [word]) {
      const add = width(part);
      if (part === '\n' || size + add > limit) {
        lines.push(line.trimEnd());
        line = '';
        size = 0;
        if (!part.trim()) continue;
      }
      line += part;
      size += add;
    }
  }
  lines.push(line);
  return lines;
}

// A real drawing, so the standard PPTX writer keeps the data marks and
// response editable. Use only the selected row of each already shared graph.
export function replySlide(note, comparison, current) {
  if (!note.confirmed) throw Error('Confirm the comparison and response before making a slide.');
  const { before, edition, field, facts, status, caption } = comparison;
  const layers = [];
  const label = (text, x, y, w, height, size, bold = false) => {
    let lines;
    do {
      lines = wrap(text, w / size);
      if (lines.length * size * 1.35 <= height) break;
      if (--size < 16) throw Error('Too much text for one legible slide. Use the complete text draft or shorten your reply.');
    } while (true);
    const step = size * 1.35;
    lines.forEach((line, i) => {
      if (!line.trim()) return;
      const box = { x, y: y + (height - step * lines.length) / 2 + i * step, w, h: step };
      layers.push({ role: 'label', label: 'Response text', frame: box,
        marks: [{ name: 'Text', text: line, fill: bold ? '095C58' : '172939', box, size, bold, family: 'sans' }] });
    });
  };
  const crop = (graph, f, x) => {
    const rows = f.parts.map((i) => graph.layers[i]);
    layers.push(...fit(rows, extent(rows.map(stateOf)), { x, y: 188, w: 676, h: 52 }));
  };
  label(before.label, 60, 32, 1480, 82, 38, true);
  label('Original', 62, 130, 676, 48, 30, true);
  label('Current', 862, 130, 676, 48, 30, true);
  crop(edition.graph, before, 62);
  if (field) crop(current.graph, field, 862);
  else label(status, 862, 188, 676, 52, 22);
  for (const [text, x] of [[edition.caption, 62], [caption, 862]]) {
    if (text && wrap(text, 676 / 16).length <= 4) label(text, x, 250, 676, 90, 22);
  }
  label(facts, 60, 340, 1480, 114, 26);
  label('Comment', 60, 470, 1480, 44, 28, true);
  label(note.text, 80, 514, 1440, 124, 26);
  label('Response', 60, 650, 1480, 44, 28, true);
  label(note.reply, 80, 694, 1440, 174, 28);
  return validateGraph({ format: 'sci-vector.graph/1', w: 1600, h: 900, title: 'Figure revision',
    layers: layers.map((l, i) => ({ ...l, id: 'item-' + i, label: 'Revision part ' + (i + 1) })) });
}
