import { extent, fit, graphOf, insert, stateOf } from './arrange.js';
import { translated, forDisplay } from './import-graph.js';
import { vector, outer } from './drawing.js';
import { table } from './table.js';
import { pendingCharts } from './distances.js';

const key = (s) => s.study || s.batch || s;
const marked = (s) => s.layer.marks.length > 0;
const letter = (s) => s.layer.role === 'panel-letters';

function groups(states, selection) {
  const groups = new Map();
  states.forEach((s, i) => {
    if (!selection.has(i) || !marked(s) || letter(s)) return;
    const id = key(s);
    if (!groups.has(id)) groups.set(id, []);
    groups.get(id).push(i);
  });
  if (states.some((s, i) => marked(s) && groups.has(key(s)) && !selection.has(i)))
    throw Error('Select the complete object, or choose all visible panels. Reveal hidden members first.');
  if (groups.size < 2 || groups.size > 12)
    throw Error('Choose 2–12 panels. Group separate annotations before laying out the page.');
  return [...groups.values()];
}

function lettering(parts, slots, scale, old) {
  if (old && old.layer.marks.length !== parts.length)
    throw Error('The letter count changed. Remove the old letters or leave them in place.');
  const size = 9 * scale * 25.4 / 72;
  const marks = slots.map(({ x, y }, i) => {
    const initial = old?.layer.marks[i];
    if (old && !initial?.text) throw Error('Keep the panel letters as editable text.');
    const text = initial?.text || String.fromCharCode(65 + i);
    const box = { x, y, w: Math.max(1, text.length * 0.72) * size, h: 1.25 * size };
    return { name: 'Panel ' + (i + 1), family: 'sans', bold: true, fill: '182F42', ...initial, size, text, box };
  });
  return { id: old?.layer.id || 'letters', role: 'panel-letters', label: old?.layer.label || 'Panel letters',
    marks, frame: outer(marks) };
}

// Produce a complete candidate revision. No editor state changes during preview.
export function publication(page, states, selected, options) {
  const { width, gap, margin, columns, all, labels, autoHeight } = options;
  if (![89, 183].includes(width) || !Number.isInteger(columns) || columns < 0 || columns > 4 ||
      ![gap, margin].every((v) => Number.isFinite(v) && v >= 0 && v <= 20))
    throw Error('Use a gap and margin between 0 and 20 mm.');
  const selection = all ? new Set(states.flatMap((s,i) => s.hidden ? [] : [i])) : selected;
  const parts = groups(states, selection);
  const old = states.filter(letter);
  if (labels && old.length > 1) throw Error('Keep only one panel letter layer before repositioning it.');
  if (labels && old.length && (!all || old[0].hidden || old[0].locked))
    throw Error('Show and unlock the letter layer and use all panels to reposition it.');
  const n = Math.min(columns || (width === 89 ? 1 : parts.length > 6 ? 3 : 2), parts.length);
  const rows = Math.ceil(parts.length / n);
  const scale = page.w / width;
  const step = gap * scale, border = margin * scale;
  const band = labels ? 5 * scale : 0;
  const w = (page.w - 2 * border - (n - 1) * step) / n;
  const insets = 2 * border + (rows - 1) * step;
  const source = parts.map((ids) => extent(ids.map((i) => states[i])));
  const canResize = all && !states.some((s) => s.hidden) && (labels || !old.length);
  const ideal = Math.max(...source.map((b) => Math.min(1.5, b.h / Math.max(1, b.w))));
  const auto = autoHeight && canResize;
  const h = auto ? Math.ceil(insets + rows * (band + w * Math.max(0.45, ideal))) : page.h;
  const cell = (h - insets) / rows;
  if (w < 12 * scale || cell - band < 8 * scale)
    throw Error('Panels are too small. Reduce spacing or change the column count.');
  if (h / scale > 300 && auto) throw Error('Over 300 mm tall. Add columns or keep the page height.');
  const target = h === page.h ? page : { ...page, h };
  const slots = parts.map((_, i) => ({
    x: border + (i % n) * (w + step),
    y: border + Math.floor(i / n) * (cell + step),
  }));
  let next = states.slice();
  parts.forEach((indices, j) => {
    const layers = indices.map((i) => states[i]);
    if (layers.some((s) => s.locked || s.hidden)) throw Error('Show and unlock all chosen panels before arranging.');
    const { x, y } = slots[j];
    const fitted = fit(layers.map(translated), source[j], { x, y: y + band, w, h: cell - band });
    indices.forEach((i, k) => {
      next[i] = { ...states[i], ...stateOf(fitted[k]) };
    });
  });
  if (labels) {
    const layer = lettering(parts, slots, scale, old[0]);
    if (old.length) next[states.indexOf(old[0])] = stateOf(layer);
    else next = insert(target, next, [layer], false).states;
  }
  graphOf(target, next);
  return { page: target, states: next, indices: parts.flat(), widthMM: width, layoutOnly: true,
    summary: parts.length + ' panels · ' + n + ' × ' + rows + ' grid · ' + width + ' × ' +
      (h / scale).toFixed(1) + ' mm' + (autoHeight && !canResize ? ' · Page height kept for other layers.' : '') };
}

export function layoutPreview({ page, states, selection, widthMM, commit }) {
  const get = (id) => document.getElementById(id);
  const dialog = get('publication');
  const result = get('layout-result'), apply = get('apply-layout');
  const preview = get('layout-preview');
  const letters = states.some(letter);
  get('layout-width').value = widthMM === 89 ? '89' : '183';
  get('layout-scope').value = new Set([...selection].map((i) => key(states[i]))).size > 1 && !letters
    ? 'selected' : 'visible';
  get('layout-letters').checked = letters;
  get('letter-caption').textContent = letters ? 'Reposition existing letters at 9 pt' : 'Add editable A, B, C… at 9 pt';
  let draft;
  function render() {
    draft = null;
    apply.disabled = true;
    preview.replaceChildren();
    try {
      const candidate = publication(page, states, selection, {
        all: get('layout-scope').value === 'visible', width: +get('layout-width').value,
        columns: +get('layout-columns').value, gap: get('layout-gap').valueAsNumber,
        margin: get('layout-margin').valueAsNumber, labels: get('layout-letters').checked,
        autoHeight: get('layout-height').checked,
      });
      const graph = graphOf(candidate.page, candidate.states.filter((s) => !s.hidden));
      const picture = vector(forDisplay(graph));
      picture.querySelectorAll('[id]').forEach((el) => el.removeAttribute('id'));
      picture.setAttribute('aria-label', 'Proposed panel layout');
      preview.append(picture);
      result.textContent = candidate.summary;
      result.classList.remove('error');
      draft = candidate;
      apply.disabled = false;
    } catch (err) {
      result.classList.add('error');
      result.textContent = err.message;
    }
  }
  dialog.oninput = render;
  apply.onclick = () => {
    if (draft && commit(draft)) dialog.close();
  };
  dialog.onclose = () => {
    preview.replaceChildren();
    dialog.oninput = dialog.onclose = apply.onclick = null;
    draft = null;
  };
  render();
  dialog.showModal();
  dialog.scrollTop = 0;
}

// Heuristics at the requested physical width. These are review prompts, not journal rules.
export function inspectFigure(page, states, width) {
  const pt = width * 72 / (25.4 * page.w);
  const findings = [];
  const panels = new Map();
  const seen = new Set();
  const problems = pendingCharts(states);
  const stale = new Map(problems.map((p) => [p.key, p.issue]));
  const add = (i, message) => findings.push({ index: i, message });
  states.forEach((s, i) => {
    if (s.hidden || !marked(s)) return;
    if (s.study && !seen.has(s.study)) {
      seen.add(s.study);
      const recipe = s.study.recipe;
      if (stale.has(s.study.key)) add(i, stale.get(s.study.key));
      if (recipe.kind === 'plot') {
        if (!recipe.interval && table(recipe).intervals) add(i, 'Define the interval endpoints in the chart or caption.');
        if (states.some((v) => v.study === s.study && v.edited))
          add(i, 'Hand-edited chart. Compare the marks with the saved data.');
      }
    }
    if (s.study || s.batch) {
      const group = key(s);
      if (!panels.has(group)) panels.set(group, { i, items: [] });
      panels.get(group).items.push(s);
    }
    let text = Infinity, stroke = Infinity, outside = false;
    for (const m of s.layer.marks) {
      if (m.opacity === 0) continue;
      if (m.text) text = Math.min(text, m.size * pt);
      if (m.stroke && !m.text) stroke = Math.min(stroke, (m.width ?? 1) * pt);
      const { x, y, w, h } = m.box;
      if (x + s.x < -0.01 || y + s.y < -0.01 || x + s.x + w > page.w + 0.01 ||
          y + s.y + h > page.h + 0.01) outside = true;
    }
    if (outside) add(i, 'Artwork extends beyond the page.');
    if (text < 6 - 1e-6) add(i, 'Small text · ' + text.toFixed(2) + ' pt');
    if (stroke < 0.25 - 1e-6) add(i, 'Thin stroke · ' + stroke.toFixed(2) + ' pt');
  });
  // Check only different inserted objects. Intersections inside a molecule are expected.
  const boxes = [...panels.values()].map(({i,items}) => ({ i, ...extent(items) })).sort((a,b) => a.x - b.x);
  const touches = new Set();
  for (let j = 0; j < boxes.length; j++) {
    const a = boxes[j];
    for (let k = j + 1; k < boxes.length && boxes[k].x < a.x + a.w; k++) {
      const b = boxes[k];
      const cross = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
      if (cross > 0.01 && a.x + a.w - b.x > 0.01) {
        touches.add(a.i);
        touches.add(b.i);
        break;
      }
    }
  }
  for (const i of touches) add(i, 'Panel bounds overlap. Check the placement.');
  return findings;
}

export function reviewFigure(page, states, width, locate) {
  const root = document.getElementById('proof-review');
  const list = root.querySelector('ol');
  const issues = inspectFigure(page, states, width);
  root.querySelector('summary').textContent = issues.length
    ? 'Figure checks · ' + issues.length + ' to review' : 'Figure checks · No flags';
  list.replaceChildren();
  let cursor = 0;
  function more() {
    const end = Math.min(cursor + 20, issues.length);
    for (; cursor < end; cursor++) {
      const { index, message } = issues[cursor];
      const item = document.createElement('li');
      const button = document.createElement('button');
      const layer = states[index].layer;
      button.type = 'button';
      button.textContent = message + ' · ' + (layer.label || layer.id).slice(0, 80);
      button.onclick = () => locate(index);
      item.append(button);
      list.append(item);
    }
    if (cursor < issues.length) {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = 'Show more';
      button.onclick = () => { button.remove(); more(); };
      list.append(button);
    }
  }
  more();
  list.scrollTop = 0;
}
