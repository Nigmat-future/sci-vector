import { layoutPreview, reviewFigure } from './publication.js';
import { pendingCharts } from './distances.js';
import { workbench } from './workbench.js';
import { showSwarm } from './swarm.js';
import { gestures } from './gestures.js';
import { isSection, sectionExample, thumbnail } from './figure-key.js';
import { localEdit, proofArt, compareDrawing, printScale, pigment, tint } from './studio-review.js';
import { createProjects, preview, unpackProject } from './projects.js';
import { receiveArtwork, reviseSource } from './bridge.js';
import { scienceTools, validateRecipe } from './science.js';
import { packState, unpackState, flagChanges } from './project-state.js';
import { unconfirm, validateReview } from './review-state.js';
import { distribute, panels, members, separate, arrow, arrowSettings } from './geometry.js';
import { center, outer, svg, vector } from './drawing.js';
import { downloadFile } from './files.js';
import { swatches } from './commands.js';
import { forDisplay, readGraph, translated, validateGraph, validText } from './import-graph.js';
import { arrange, extent, fit, graphOf, insert, resize, stateOf, titleLayer } from './arrange.js';
import { catalog, readPlate } from './catalog.js';
import { chartStart } from './chart-start.js';
import { chartRow } from './table.js';
import './pptx.js'; // Load the optional writer before the user goes offline.

const $ = (id) => document.getElementById(id);
const hint = 'Drag a layer or draw a selection box. Shift-click to select more.';
const undo = [],
  redo = [];
let graph,
  states,
  opening,
  saved,
  siblings,
  section = false,
  labelsOn = true,
  drawing,
  nodes,
  outline,
  selected,
  bounds,
  review = null,
  widthMM = null,
  version = 0,
  revision = 0,
  isolated = false;
let selection = new Set(),
  multi = false;
const current = () => states[selected];
const layer = () => current().layer;
const dirty = () =>
  !!saved &&
  (saved.states !== states || saved.graph !== graph || saved.widthMM !== widthMM || saved.review !== review) &&
  !projects?.saved();
const label = (layer) => layer.label || layer.id;
function subjectName(state) {
  const row = chartRow(state);
  if (!row) return label(state.layer);
  const { role, marks } = state.layer;
  const part = role === 'data' ? row.display : marks[0]?.text === row.label ? 'Label' : 'Value';
  return row.label + ' · ' + part;
}
const exported = () =>
  graphOf(
    graph,
    states.filter((s) => !s.hidden)
  );
const selectedBox = () => extent([...selection].map((i) => states[i]));
const view = workbench({ notice: note, select, action, box: selectedBox });
const connected = !!$('ai-edit');
const projects = connected
  ? null
  : createProjects({
      snapshot: () => (graph ? packState(graph, states, widthMM, review) : null),
      restore: ({ graph, meta }, focus) => openFile(graph, { meta, focus, restore: true }),
      selection: () => layer().id,
      revisit: () => showDrawing(true),
      notice: note,
    });
if (connected) $('projects').hidden = true;
else {
  $('library-projects').hidden = false;
  $('library-projects').onclick = projects.show;
}
const science = scienceTools({
  panel: $('research'),
  insert: insertScience,
  insertDistances,
  replace: replaceScience,
  revise(recipe,token) {
    try { reviseSource(recipe,token); }
    catch (error) { note(error.message,true); }
  },
  notice: note,
});
$('science').onclick = () => science.open();
const dragging = gestures({
  read: () => ({ page: graph, drawing, outline, nodes, states, selection, multi }),
  view,
  select,
  action,
  place,
  move,
  offset,
  change,
  notice: note,
  blocked,
  revise(i) {
    select(i);
    $('revise-source')?.click();
  },
  edit: (i, n) => {
    choose(i, n, n);
    if (blocked()) return;
    view.inspect();
    $('text').focus();
    $('text').select();
  },
});
function select(i, additive = false, indices = null) {
  if (indices) return choose(i, -1, -1, indices);
  if (additive || multi) toggle(i);
  else choose(i);
}
function blocked(ids = selection) {
  for (const i of ids) {
    if (states[i].locked || states[i].hidden) {
      note('Unlock and show ' + label(states[i].layer) + ' before editing.', true);
      return true;
    }
  }
  return false;
}
function previewVisibility(printing = false) {
  for (let i = 0; i < nodes.length; i++) {
    const item = states[i].layer;
    const guide = section && /^sv-section-[a-d]$/.test(item.id);
    const hidden = states[i].hidden || (!printing &&
      ((isolated && !selection.has(i)) || (guide && !labelsOn)));
    nodes[i].classList.toggle('guide-selected', !printing && guide && item.owner === layer().id);
    if (hidden) nodes[i].setAttribute('display', 'none');
    else nodes[i].removeAttribute('display');
    nodes[i].classList.toggle('locked', !!states[i].locked);
  }
  $('isolate').setAttribute('aria-pressed', isolated);
}

let statusTimer;
function note(text = hint, error = false) {
  const el = $(document.body.classList.contains('editing') ? 'status' : 'notice');
  if (el.id === 'status') {
    el.classList.toggle('quiet', text === hint);
    clearTimeout(statusTimer);
    if (!error) statusTimer = setTimeout(() => el.classList.add('quiet'), 3900);
  }
  el.textContent = text;
  el.classList.toggle('error', error);
}

function display() {
  drawing = vector(forDisplay({ ...graph, layers: states.map((s) => s.layer) }));
  nodes = [...drawing.querySelectorAll('g')];
  nodes.forEach((node, i) => {
    node.dataset.key = node.id;
    node.removeAttribute('id');
    node.dataset.index = i;
    const { x, y } = states[i];
    node.setAttribute('transform', 'translate(' + x + ' ' + y + ')');
  });
  outline = svg('rect', { fill: 'none' });
  drawing.append(outline);
  $('art').replaceChildren(drawing);
  $('subject').replaceChildren(
    ...states.flatMap((state, i) => (state.layer.marks.length ? [new Option(subjectName(state), i)] : []))
  );
  $('title').textContent = graph.title || 'Untitled drawing';
  section = isSection(states);
  $('request').dataset.hint = 'Colour, move, scale or hide a layer';
  $('labels').hidden = !section;
  view.render(graph, drawing);
}
const footer = document.querySelector('footer');
function showDrawing(show) {
  $('welcome').hidden = show;
  document.body.classList.toggle('editing', show);
  if (show) $('view-options').append(footer);
  else $('graph').after(footer);
  view.arrangeTools();
}
$('project-title').onclick = () => {
  if (dragging()) return;
  const recent = $('continue');
  const image = preview({ graph: exported(), meta: {} }, 1200, 750);
  image.setAttribute('aria-hidden', 'true');
  recent.querySelector('canvas').replaceWith(image);
  recent.querySelector('span').textContent = $('title').textContent;
  recent.hidden = false;
  $('notice').textContent = dirty() ? 'Unsaved changes · Continue editing to save your work.' :
    projects?.saved() ? 'Saved locally · Open Projects for other figures and versions.' : 'Your current figure is open in this tab.';
  $('notice').classList.remove('error');
  showDrawing(false);
  recent.focus({ preventScroll: true });
};
$('continue').onclick = () => {
  showDrawing(true);
  $('art').focus({ preventScroll: true });
};
$('labels').onclick = () => {
  labelsOn = !labelsOn;
  $('labels').setAttribute('aria-pressed', labelsOn);
  previewVisibility();
  place();
  note(labelsOn ? 'Label guides visible.' : 'Labels hidden on the canvas only. Use Layers to hide them in exports.');
};
function plateSource({ item, record, look }) {
  const model = record.pdb ? 'PDB ' + record.pdb : 'Schematic';
  return [model, 'Gallery · ' + item.name, look, record.assembly && 'Assembly ' + record.assembly,
    record.doi && 'DOI ' + record.doi, record.note].filter(Boolean).join(' · ');
}
async function openFile(source, { meta, restore = false, origin = '', focus, plate = false, project = false, created = false } = {}) {
  if (!source || dragging() || (!restore && document.querySelector('dialog[open]'))) return false;
  const request = ++version;
  note('Opening graph…');
  try {
    const result = await (source instanceof File ? readGraph(source) : source);
    if (request !== version) return false;
    const data = plate || project ? result.graph : result;
    if (project) meta = result.meta;
    if (plate) origin = plateSource(result);
    const loaded = unpackState(data, meta);
    if (!restore && dirty() && !confirm('Discard your edits and open this graph?')) {
      note('Kept the current drawing.');
      return false;
    }
    graph = data;
    $('channel').value = 'fill';
    states = loaded.states;
    widthMM = loaded.widthMM;
    review = loaded.review;
    if (origin) for (const s of states) s.source = plate ? origin : origin + ' · ' + data.title.slice(0, 380);
    opening = { graph, states, widthMM, review };
    saved = created ? {} : opening;
    undo.length = redo.length = 0;
    revision++;
    isolated = multi = false;
    $('multi').setAttribute('aria-pressed', 'false');
    showDrawing(true);
    labelsOn = true;
    $('labels').setAttribute('aria-pressed', 'true');
    $('request').value = '';
    $('provenance').open = false;
    $('inspect-scroll').scrollTop = 0;
    $('inspector').hidden = $('picture').hidden = $('export').disabled = false;
    view.start();
    display();
    const first = states.findIndex(
      ({ layer: o, hidden }) =>
        !hidden && o.marks.length && o.role !== 'background' && !['paper', 'ground'].includes(o.id)
    );
    const preferred = states.findIndex(s => !s.hidden && s.layer.marks.length &&
      (s.layer.id === focus || (!focus && plate && s.layer.role === 'node')));
    const index = preferred >= 0 ? preferred : first >= 0 ? first : states.findIndex(s => !s.hidden && s.layer.marks.length);
    choose(index, -1, -1, [index], { rememberFocus: false });
    if (!restore) projects?.start(created);
    note();
    if (location.search) history.replaceState(null, '', location.pathname);
    return true;
  } catch (error) {
    if (request === version) note(error.message, true);
    return false;
  }
}
function place(dx = 0, dy = 0, guides = [], b = selectedBox()) {
  for (const i of selection) {
    const s = states[i];
    nodes[i].setAttribute('transform', 'translate(' + (s.x + dx) + ' ' + (s.y + dy) + ')');
  }
  const pad = Math.max(graph.w, graph.h) * 0.004;
  outline.setAttribute('x', b.x + dx - pad);
  outline.setAttribute('y', b.y + dy - pad);
  outline.setAttribute('width', b.w + 2 * pad);
  outline.setAttribute('height', b.h + 2 * pad);
  const concealed = [...selection].some(i => nodes[i].getAttribute('display') === 'none');
  if (concealed) outline.setAttribute('display', 'none');
  else outline.removeAttribute('display');
  view.handles(
    { ...b, x: b.x + dx, y: b.y + dy },
    concealed || [...selection].some((i) => states[i].locked),
    guides
  );
  const num = (n) => Math.round(n * 100) / 100;
  $('position').textContent = 'Δx ' + num(current().x + dx) + ' · Δy ' + num(current().y + dy);
}
function detail() {
  const group = nodes[selected].cloneNode(true);
  group.removeAttribute('transform');
  group.removeAttribute('display');
  // An editable text frame can be much wider than the actual lettering.
  const ink = layer().marks.every(m => m.text) ? nodes[selected].getBBox() : null;
  const { x, y, w, h } = ink?.width && ink.height
    ? { x: ink.x, y: ink.y, w: ink.width, h: ink.height } : bounds;
  const pad = Math.max(1, w, h) * 0.08;
  const preview = svg('svg', {
    viewBox: [x - pad, y - pad, w + 2 * pad, h + 2 * pad].join(' '),
    'stroke-linejoin': 'round',
    'stroke-linecap': 'round',
  });
  preview.append(group);
  $('detail').replaceChildren(preview);
}
function buttons() {
  $('undo').disabled = !undo.length;
  $('redo').disabled = !redo.length;
  const { x, y, layer } = current();
  const restricted = !!(current().hidden || current().locked);
  for (const b of document.querySelectorAll(':is(#fields, #palette) :is(button, input, select, textarea)'))
    b.disabled = restricted;
  $('reset').disabled = restricted || (!x && !y && layer === current().base);
}
function choose(index, part = -1, text = -1, indices = [index], options = {}) {
  const { rememberFocus = true, preserveChannel = false } = options;
  clearSites();
  selection = new Set(indices);
  selected = index;
  if (rememberFocus) {
    projects?.remember();
    $('inspect-scroll').scrollTop = 0;
  }
  const o = layer();
  $('request').title = 'Local command for ' + (selection.size > 1 ? selection.size + ' layers' : subjectName(current()));
  if (section && !labelsOn && /^sv-section-[a-d]$/.test(o.id) && rememberFocus) {
    labelsOn = true;
    $('labels').setAttribute('aria-pressed', 'true');
  }
  const menu = $('subject');
  menu.value = index;
  menu.selectedOptions[0].textContent = subjectName(current());
  $('page-readout').textContent = widthMM ? widthMM + ' mm' : graph.w + ' × ' + graph.h;
  $('marks').textContent = o.marks.length + (o.marks.length === 1 ? ' mark' : ' marks');
  $('name').value = o.label;
  const labels = [];
  const parts = [];
  for (const [i, mark] of o.marks.entries()) {
    if (mark.text) labels.push(new Option('Text ' + (labels.length + 1), i));
    parts.push(new Option(i + 1 + ' · ' + (mark.name || (mark.text ? 'Text' : 'Path')), i));
  }
  $('words').hidden = !labels.length;
  $('which').replaceChildren(...labels);
  $('which').hidden = labels.length < 2;
  if (o.marks[text]?.text) $('which').value = text;
  $('text').value = labels.length ? o.marks[$('which').value].text : '';
  if (parts.length > 1)
    parts.unshift(new Option(labels.length === parts.length ? 'All text' : 'All paths', '-1'));
  $('part').replaceChildren(...parts);
  if (o.marks[part]) $('part').value = part;
  if (section && part === -1 && !o.marks.some(m => m.text) && o.marks.length > 1 && !preserveChannel)
    $('channel').value = 'shade';
  bounds = outer(o.marks.map((m) => ({ width: 1, ...m })));
  $('picked').textContent = selection.size > 1 ? selection.size + ' selected' : '';
  previewVisibility();
  siblings = view.layers(states, selection, nodes, selected);
  updateCount();
  $('source-kind').textContent = current().study ? 'Scientific object' :
    current().source?.split(' · ')[0] || 'Original layer';
  updateSource();
  $('origin-note').textContent = current().source || 'No source information was supplied for this layer.';
  const entry = current().source?.match(/^PDB ([0-9][a-z0-9]{3}) · /i);
  if (entry) {
    const link = document.createElement('a');
    link.textContent = 'View PDB ' + entry[1] + ' ↗';
    link.href = 'https://www.rcsb.org/structure/' + entry[1];
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    $('origin-note').append(' ', link);
  }
  const study = current().study;
  science.update(
    study
      ? {
          study,
          source: study.recipe.distance
            ? states.find((s) => s.study?.key === study.recipe.distance.key)?.study : null,
          charts: [...new Set(states.map((s) => s.study).filter((c) => c?.recipe.distance?.key === study.key))],
          locate: locateSites,
          jump: selectStudy,
          detach: detachChart,
          recipe: study.recipe,
          edited: states.some((s) => s.study === study && s.edited),
          token: study.key + '-' + revision,
        }
      : null
  );
  place();
  detail();
  paints();
  buttons();
}

function updateSource() {
  $('source-preview').replaceChildren(...($('provenance').open ? [thumbnail(current().base)] : []));
}
$('provenance').ontoggle = updateSource;
function withinGroup() {
  return siblings?.length > 1 && !document.body.classList.contains('browsing');
}
function updateCount() {
  const menu = $('subject');
  $('count').textContent = withinGroup()
    ? siblings.indexOf(selected) + 1 + ' / ' + siblings.length
    : menu.selectedIndex + 1 + ' / ' + menu.length;
}
$('library').addEventListener('viewchange', updateCount);

// Each revision shares untouched states and path arrays with its predecessor.
function remember(stack, other) {
  stack.push({ graph, states, widthMM, review, indices: [...selection], other });
  let marks = 0;
  for (let i = stack.length - 1; i >= 0; i--) {
    for (const s of stack[i].states) marks += s.layer.marks.length;
    if (marks > 100000 || stack.length - i > 100) {
      stack.splice(0, i + 1);
      break;
    }
  }
}
function present(next, message, keepPart = false) {
  const { states: update, indices = [...selection], page = graph } = next;
  const part = keepPart ? Number($('part').value) : -1;
  const text = keepPart ? Number($('which').value) : -1;
  const redraw =
    page !== graph || update.length !== states.length || update.some((s, i) => s.layer !== states[i].layer);
  const newSize = graph.w !== page.w || graph.h !== page.h;
  graph = page;
  states = update;
  revision++;
  if ('widthMM' in next) widthMM = next.widthMM;
  review = 'review' in next ? next.review : unconfirm(review);
  if (newSize) view.fit();
  if (redraw) display();
  else states.forEach((s, i) => nodes[i].setAttribute('transform', 'translate(' + s.x + ' ' + s.y + ')'));
  choose(indices[0], part, text, indices, { rememberFocus: false, preserveChannel: keepPart });
  note(message);
  projects?.changed();
}
function change(next, message, keepPart = false) {
  if (dragging()) return false;
  try {
    const incoming = new Map(next.states.map((s) => [s.layer.id, s]));
    for (const s of states)
      if (s.locked) {
        const n = incoming.get(s.layer.id);
        if (!n || n.layer !== s.layer || n.x !== s.x || n.y !== s.y)
          throw Error('Unlock ' + label(s.layer) + ' before editing it.');
      }
    if (!next.states.some((s) => !s.hidden && s.layer.marks.length))
      throw Error('Keep at least one layer visible.');
    graphOf(next.page || graph, next.states);
    if (!next.layoutOnly) next.states = flagChanges(states, next.states);
    remember(undo, next.indices || [...selection]);
    redo.length = 0;
    present(next, message, keepPart);
    return true;
  } catch (error) {
    note(error.message, true);
    return false;
  }
}
function commit(state, message) {
  if (blocked([selected])) return;
  const next = states.slice();
  next[selected] = state;
  change({ states: next }, message, true);
}
function back(from, to) {
  if (!from.length || dragging()) return;
  const step = from.pop();
  remember(to, step.indices);
  to.at(-1).indices = step.other;
  present({ ...step, page: step.graph }, from === undo ? 'Change undone.' : 'Change restored.');
}

function targets() {
  const marks = layer().marks;
  const part = Number($('part').value);
  if (part >= 0) return [marks[part]];
  const paths = marks.filter((m) => !m.text);
  return paths.length ? paths : marks;
}
function paints() {
  inspectors();
  const group = $('detail').querySelector('g');
  group.querySelector('.picked')?.classList.remove('picked');
  group.children[Number($('part').value)]?.classList.add('picked');
  const marks = targets();
  const channel = $('channel');
  for (const option of channel.options) {
    if (option.value === 'shade') option.disabled = option.hidden = marks.length < 2 || !!marks[0].text;
    else option.disabled = !marks.some(m => m[option.value] && (!m.text || option.value === 'fill'));
  }
  if (channel.selectedOptions[0].disabled) channel.value = channel.options[0].disabled ? 'stroke' : 'fill';
  const colours = channel.value === 'shade' ? new Set([pigment(marks).toUpperCase()]) :
    new Set(marks.map(m => m[channel.value]?.toUpperCase()).filter(Boolean));
  $('custom').value = '#' + colours.values().next().value;
  $('colour-value').textContent = colours.size > 1 ? 'Mixed' : $('custom').value.toUpperCase();
  for (const el of document.querySelectorAll('.tone'))
    el.setAttribute('aria-pressed', String(colours.size === 1 && colours.has(el.dataset.hex)));
}
function ink(colour) {
  const target = new Set(targets());
  const key = $('channel').value;
  if (key === 'shade') {
    if (pigment(layer().marks).toUpperCase() !== colour)
      commit({ ...current(), layer: tint(layer(), colour) }, 'Colour changed. Shading preserved.');
    return;
  }
  let changed = false;
  const marks = layer().marks.map((m) => {
    if (!target.has(m) || !m[key] || m[key].toUpperCase() === colour) return m;
    changed = true;
    return { ...m, [key]: colour };
  });
  if (changed) commit({ ...current(), layer: { ...layer(), marks } }, 'Colour changed.');
}
function pickPart() {
  const i = Number($('part').value);
  if (layer().marks[i]?.text) {
    $('which').value = i;
    $('text').value = layer().marks[i].text;
  }
  paints();
}

const measure = document.createElement('canvas').getContext('2d');
// Keep the original text box while shortening or extending a label.
// A scale, rotation or explicit font edit supplies a fresh reference.
const textReferences = new WeakMap();
function editText() {
  const i = Number($('which').value);
  const value = $('text').value;
  const mark = layer().marks[i];
  if (!value.trim() || !validText(value)) {
    $('text').value = mark.text;
    note('Enter a non-empty label without control characters.', true);
    return;
  }
  if (value === mark.text) return;
  const base = current().base;
  const source = textReferences.get(mark) || mark;
  const [cx] = center(source.box);
  let { size, box } = source;
  if (value !== source.text) {
    const face = mark.family === 'serif' ? '"Times New Roman", serif' : 'Arial, sans-serif';
    measure.font = (mark.bold ? 'bold ' : '') + size + 'px ' + face;
    const natural = Math.max(box.w, measure.measureText(value).width * 1.12);
    let room = 2 * Math.min(cx + current().x, graph.w - cx - current().x);
    // Leave a margin for the outline of a node containing its own label.
    if (base.marks.some((m) => !m.text)) {
      const { x, w } = layer().frame;
      room = Math.min(room, 1.6 * Math.min(cx - x, x + w - cx));
    }
    const width = Math.min(natural, Math.max(box.w, room));
    if (natural && width > 0) size *= width / natural;
    box = { ...box, x: cx - width / 2, w: width };
  }
  const marks = layer().marks.slice();
  marks[i] = { ...mark, text: value, size, box };
  textReferences.set(marks[i], source);
  const next = { ...layer(), marks };
  if (next.label === mark.text) next.label = value;
  const frame = layer().frame;
  next.frame = outer([{ box: frame }, ...marks.filter((m) => m.text).map((m) => ({ box: m.box }))]);
  commit({ ...current(), layer: next }, 'Text changed. Check the label and nearby shapes.');
}

function offset(x, y, box = selectedBox()) {
  const limit = (d, start, span, total) =>
    Math.min(
      Math.max(0, Math.floor(total - start - span)),
      Math.max(Math.min(0, Math.ceil(-start)), Math.round(d))
    );
  return [limit(x, box.x, box.w, graph.w), limit(y, box.y, box.h, graph.h)];
}
function move([x, y]) {
  if (!x && !y) return place();
  const moved = states.map((s, i) => (selection.has(i) ? { ...s, x: s.x + x, y: s.y + y } : s));
  change({ states: moved }, 'Selection moved. Check any connecting lines.', true);
}
function toggle(index) {
  const set = new Set(selection);
  if (set.has(index)) set.delete(index);
  else set.add(index);
  if (set.size) choose([...set][0], -1, -1, [...set]);
}
async function save(type) {
  const dialog = $('download');
  if (dialog.hasAttribute('aria-busy') || !reviewDistances()) return;
  dialog.setAttribute('aria-busy', 'true');
  $('saving').textContent = 'Preparing download…';
  const buttons = dialog.querySelectorAll('button');
  buttons.forEach((b) => (b.disabled = true));
  try {
    const data = exported();
    if (type === 'pptx') {
      const { w, h } = sizeInfo();
      if (Math.min(w, h) < 25.4 - 0.0001 || Math.max(w, h) > 1422.4001)
        throw Error('Both PowerPoint dimensions must be between 25.4 and 1422.4 mm.');
    }
    if (type === 'png' && (Math.max(data.w, data.h) > 8192 || data.w * data.h > 8000000))
      throw Error('This page is too large for a double-resolution PNG. Choose SVG or Studio.');
    if (type === 'pptx') {
      // Even an empty line becomes a styled run in DrawingML.
      let lines = 0;
      for (const o of data.layers) {
        for (const m of o.marks) {
          if (m.text) lines += m.text.split(/\r\n?|\n/).length;
          if (lines > 50000) throw Error('Use Studio for slides with over 50,000 lines of text.');
        }
      }
    }
    const file = await downloadFile(type === 'json' ? data : forDisplay(data), type, 'figure', widthMM);
    if (
      type === 'json' &&
      !review &&
      !widthMM &&
      !states.some((s) => s.hidden || s.locked || s.parts || s.study || s.batch)
    )
      saved = { states, graph, widthMM, review };
    dialog.close();
    note('Prepared ' + file + ' in this browser.');
  } catch (error) {
    $('saving').textContent = error.message || 'Could not export the drawing.';
  } finally {
    dialog.removeAttribute('aria-busy');
    buttons.forEach((b) => (b.disabled = false));
  }
}

$('interactive').hidden = connected;
$('interactive').onclick = async () => {
  const token = revision;
  try {
    const { openReview } = await import('./review.js');
    if (token !== revision || !$('download').open) return;
    $('download').close();
    openReview({
      graph, states, widthMM, review,
      apply(next) {
        validateReview(next);
        const data = packState(graph, states, widthMM, next);
        if (new Blob([JSON.stringify(data)]).size > 64 * 1024 * 1024 - 128)
          throw Error('Review would exceed the 64 MiB private project limit.');
        if (!change({ states, review: next, layoutOnly: true }, 'Review updated. Save your private project.'))
          throw Error('Could not update the review.');
      },
      locate(field) {
        isolated = false;
        choose(field.index);
        if (field.pair) locateSites(field.sourceStudy, field.pair);
        else note('Located ' + field.label + ' · row ' + field.row);
      },
      backup: projects.backup,
    });
  } catch (err) {
    if ($('download').open) $('saving').textContent = err.message;
    else note(err.message, true);
  }
};
// A returned PPTX is merged into the open project. It never replaces the drawing.
const isDeck = (file) => /\.pptx$/i.test(file.name);
async function roundTrip(files = null) {
  if (connected) return note('Merge PowerPoint files in Browser Studio.', true);
  if (!graph) return note('Open the private project this file was sent from, then drop the PPTX again.', true);
  if (dragging()) return;
  const token = revision;
  try {
    const { openRoundTrip } = await import('./roundtrip.js');
    if (token !== revision || document.querySelector('dialog[open]:not(#download)')) return;
    if ($('download').open) $('download').close();
    openRoundTrip({
      read: () => ({ graph, states, widthMM, review }),
      apply(next, message) {
        validateReview(next.review);
        const update = next.states || states;
        const data = packState(graph, update, widthMM, next.review);
        if (new Blob([JSON.stringify(data)]).size > 64 * 1024 * 1024 - 128)
          throw Error('This would exceed the 64 MiB private project limit. Remove an old sent copy first.');
        const indices = next.indices?.length ? next.indices : undefined;
        if (!change({ states: update, review: next.review, layoutOnly: true, ...(indices && { indices }) }, message))
          throw Error($('status').textContent);
      },
      locate(index) {
        isolated = false;
        choose(index);
        view.inspect();
      },
      backup: projects.backup,
    }, files);
  } catch (err) {
    if ($('download').open) $('saving').textContent = err.message;
    else note(err.message, true);
  }
}
$('round-trip-open').hidden = connected;
$('round-trip-open').onclick = () => roundTrip();
const charts = chartStart((data, recipe) => {
  if (document.body.classList.contains('editing')) return insertScience(data, recipe);
  const studies = [{ recipe, ids: data.layers.map(layer => layer.id) }];
  return openFile(data, { created: true, origin: 'Data chart', meta: { widthMM: 183, studies },
    focus: data.layers.find(layer => layer.role === 'data' && layer.id !== 'profile')?.id });
});
function openInput(file) {
  if (!file || document.querySelector('dialog[open]')) return;
  if (isDeck(file)) return roundTrip([file]);
  if (/\.project\.json$/i.test(file.name)) {
    if (connected) return note('Open private projects in the local Studio workspace.', true);
    return openFile(unpackProject(file), { project: true });
  }
  if (/\.(csv|tsv)$/i.test(file.name)) {
    const editing = document.body.classList.contains('editing');
    const stamp = revision;
    return charts.load(file, editing ? value => {
      if (stamp === revision && !document.querySelector('dialog[open]')) science.chart(value);
    } : null, note);
  }
  openFile(file);
}
$('choose').onclick = $('open').onclick = () => $('file').click();
$('file').onchange = (e) => {
  const [file] = e.target.files;
  openInput(file);
  e.target.value = '';
};
window.addEventListener('dragover', (e) => e.preventDefault());
window.addEventListener('drop', (e) => {
  e.preventDefault();
  const files = [...e.dataTransfer.files];
  if (files.length && files.every(isDeck)) roundTrip(files);
  else if (files.length === 1) openInput(files[0]);
  else if (files.length) note('Drop one Studio graph, project or table at a time.', true);
});
window.addEventListener('beforeunload', (e) => {
  if (dirty()) e.preventDefault();
});
$('undo').onclick = () => back(undo, redo);
$('redo').onclick = () => back(redo, undo);
$('reset').onclick = () => commit({ ...current(), ...stateOf(current().base) }, 'Original layer restored.');
$('subject').onchange = (e) => (multi ? toggle : choose)(Number(e.target.value));
function step(d) {
  if (withinGroup()) return choose(siblings[(siblings.indexOf(selected) + d + siblings.length) % siblings.length]);
  const menu = $('subject');
  choose(Number(menu.options[(menu.selectedIndex + d + menu.length) % menu.length].value));
}
$('prev').onclick = () => step(-1);
$('next').onclick = () => step(1);
$('which').onchange = (e) => {
  $('part').value = e.target.value;
  pickPart();
};
$('text').onchange = editText;
$('name').onchange = (e) => {
  if (!validText(e.target.value)) {
    e.target.value = layer().label;
    note('Enter a name without control characters.', true);
    return;
  }
  if (layer().label !== e.target.value)
    commit({ ...current(), layer: { ...layer(), label: e.target.value } }, 'Layer renamed.');
};
for (const id of ['text', 'name']) {
  $(id).onkeydown = (e) => {
    if (e.isComposing || e.shiftKey) return;
    if (e.key === 'Escape')
      $(id).value = id === 'text' ? layer().marks[$('which').value].text : layer().label;
    if (['Enter', 'Escape'].includes(e.key)) {
      e.preventDefault();
      $(id).blur();
    }
  };
}
$('part').onchange = pickPart;
$('detail').onclick = (e) => {
  if (!e.target.matches('path,text')) return;
  $('part').value = [...e.target.parentNode.children].indexOf(e.target);
  pickPart();
};
$('channel').onchange = paints;
$('custom').onchange = (e) => ink(e.target.value.slice(1).toUpperCase());
for (const name of ['blue', 'teal', 'green', 'amber', 'vermilion', 'purple', 'black']) {
  const button = document.createElement('button');
  button.className = 'tone';
  button.title = name[0].toUpperCase() + name.slice(1);
  button.setAttribute('aria-label', button.title);
  button.dataset.hex = swatches[name];
  button.style.setProperty('--tone', '#' + swatches[name]);
  button.onclick = () => ink(swatches[name]);
  $('inks').insertBefore(button, $('inks').querySelector('.mix'));
}
$('export').onclick = () => {
  $('saving').textContent =
    'Graph saves visible layers.' +
    (connected
      ? ' This editor has no local project storage.'
      : ' Projects keeps hidden artwork, locks, sources and object settings.');
  $('print-size').value = widthMM ? (widthMM === 89 || widthMM === 183 ? String(widthMM) : 'custom') : '';
  $('mm').hidden = $('print-size').value !== 'custom';
  $('mm').value = widthMM || 120;
  $('print-preview').replaceChildren(proofArt(exported()));
  sizeInfo();
  $('download').showModal();
  $('download').querySelector('.proof-rail').scrollTop = 0;
};
$('download').oncancel = (e) => {
  if ($('download').hasAttribute('aria-busy')) e.preventDefault();
};
for (const b of document.querySelectorAll('[data-format]')) b.onclick = () => save(b.dataset.format);
for (const id of ['file', 'choose', 'open', 'blank']) $(id).disabled = false;
$('swarm').disabled = false;
$('swarm').onclick = async () => {
  if (dragging()) return;
  if (!graph && !await openPlate('membrane'))
    return;
  showDrawing(true);
  showSwarm(drawing, {
    label: 'Draw with agents ↗',
    open: () => window.open('connected.html?agents=1', '_blank', 'noopener'),
  });
};
$('multi').onclick = () => {
  multi = !multi;
  $('multi').setAttribute('aria-pressed', String(multi));
  note(multi ? 'Tap objects to include or exclude them. Arrange and drag act on the set.' : hint);
};
$('arrange').onchange = (e) => {
  const op = e.target.value;
  e.target.value = '';
  if (op) action(op);
};
$('isolate').onclick = () => action('isolate');
const newFigure = () =>
  openFile({
    format: 'sci-vector.graph/1',
    title: 'New figure',
    w: 1600,
    h: 900,
    layers: [titleLayer(1600, 900, 'Figure title', true)],
  });
$('blank').onclick = newFigure;
$('add-text').onclick = () => {
  if (
    change(
      insert(graph, states, [titleLayer(graph.w, graph.h, 'Label')], false),
      'Type your label in Live text.'
    )
  ) {
    view.inspect();
    $('text').focus();
    $('text').select();
  }
};
$('page-size').onclick = () => {
  $('page-name').value = graph.title || 'Untitled drawing';
  $('width').value = graph.w;
  $('height').value = graph.h;
  $('sizes').value = 'custom';
  $('size-info').textContent =
    'Content scales to fit. Column and Wide set the output width to 89 and 183 mm. Change it in Export.';
  $('dimensions').showModal();
};
$('sizes').onchange = () => {
  if ($('sizes').value !== 'custom') [$('width').value, $('height').value] = $('sizes').value.split(',');
};
$('resize').onsubmit = (e) => {
  e.preventDefault();
  const title = $('page-name').value.trim();
  try {
    if (!title || !validText(title)) throw Error('Enter a figure title.');
    const w = +$('width').value,
      h = +$('height').value;
    if (w * h > 60000000) throw Error('Choose a page up to 60 megapixels.');
    const next = resize(graph, states, w, h, title);
    if (next.states !== states) next.states = next.states.map((s, i) => ({ ...states[i], ...s }));
    if ($('sizes').value === '890,1100') next.widthMM = 89;
    else if ($('sizes').value === '1830,1200') next.widthMM = 183;
    else if ($('sizes').value !== 'custom') next.widthMM = null;
    graphOf(next.page, next.states);
    if (change(next, 'Page updated. Undo restores the previous page.')) $('dimensions').close();
  } catch (error) {
    $('size-info').textContent = error.message;
  }
};
$('add').onclick = async () => {
  $('insert').showModal();
  $('insert-info').textContent = 'Opening the gallery…';
  try {
    const { entries, looks } = await catalog();
    $('plate-list').replaceChildren(...entries.map((s) => new Option(s.name, s.id)));
    $('plate-look').replaceChildren(...looks.map(([k, v]) => new Option(v, k)));
    $('plate-list').onchange = () => {
      const item = entries[$('plate-list').selectedIndex];
      $('look-field').hidden = !item.look;
      $('plate-look').value = item.look || '';
    };
    $('plate-list').onchange();
    $('place').disabled = false;
    $('insert-info').textContent = 'New layers move together until you select another layer.';
  } catch {
    $('insert-info').textContent = 'Gallery unavailable. You can still insert a local graph.';
  }
};
let pending = 0;
async function addGraph(promise, plate = false) {
  const id = ++pending;
  $('place').disabled = true;
  $('insert-info').textContent = 'Preparing artwork…';
  try {
    const result = await promise;
    const data = plate ? result.graph : result;
    if (!$('insert').open || pending !== id) return;
    const next = insert(graph, states, data.layers);
    markBatch(next, plate ? plateSource(result) : data.title || 'Inserted drawing');
    graphOf(graph, next.states);
    if (!change(next, 'Artwork inserted. Drag to move the whole selection.')) return;
    $('insert').close();
  } catch (error) {
    if (id === pending) $('insert-info').textContent = error.message;
  } finally {
    if (id === pending) $('place').disabled = !$('plate-list').length;
  }
}
$('insert').onclose = () => ++pending;
$('local-insert').onclick = () => $('second').click();
$('second').onchange = (e) => {
  if (e.target.files[0]) addGraph(readGraph(e.target.files[0]));
  e.target.value = '';
};
$('place').onclick = () =>
  addGraph(readPlate($('plate-list').value, $('plate-look').value), true);
window.addEventListener('beforeprint', () => {
  clearSites();
  if (graph) previewVisibility(true);
});
window.addEventListener('afterprint', () => {
  if (graph) previewVisibility();
});
function reviewDistances() {
  const pending = pendingCharts(states);
  return !pending.length || confirm(pending.map((item) => item.title + ' · ' + item.issue).join('\n') +
    '\nExport the last applied values without updating?');
}
$('print-pdf').onclick = () => {
  if (!reviewDistances()) return;
  $('download').close();
  window.print();
};

function openPlate(id, look) {
  if (id === 'vesicle') return openFile(sectionExample(), {
    origin: 'Schematic · Positions and sizes are illustrative', meta: { widthMM: 183 }, focus: 'receptor-2',
  });
  return openFile(readPlate(id, look), { plate: true });
}
for (const link of $('welcome').querySelectorAll('a[href^="?plate="]')) {
  link.onclick = e => {
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    openPlate(new URL(link.href).searchParams.get('plate'));
  };
}
const query = new URLSearchParams(location.search);
if (!location.search && !location.hash)
  projects?.resume(() => !graph && !version && !document.querySelector('dialog[open]'));
else if (query.has('plate')) openPlate(query.get('plate'), query.get('look'));
else if (query.has('new')) $('blank').click();
else if (/^#receive=[a-f0-9-]{36}$/.test(location.hash) && globalThis.BroadcastChannel) {
  const channel = new BroadcastChannel('sci-vector-' + location.hash.slice(9));
  history.replaceState(null, '', location.pathname);
  const incoming = new Promise((resolve, reject) => {
    const timeout = setTimeout(() => {
      channel.close();
      reject(Error('The original tab did not answer. Open a saved graph instead.'));
    }, 20000);
    channel.onmessage = ({ data }) => {
      clearTimeout(timeout);
      channel.close();
      resolve(data);
    };
    channel.postMessage('ready');
  });
  openFile(incoming.then(validateGraph));
}

export function modelTools() {
  return {
    exported,
    async agentCanvas() {
      if (dragging() || (!graph && !(await newFigure()))) return;
      showDrawing(true);
      const expected = revision;
      return {
        w: graph.w, h: graph.h, revision: expected,
        source: vector(forDisplay(exported())),
        add(layers) {
          if (expected !== revision) throw Error('The figure changed. Reopen Cursor swarm.');
          const next = insert(graph, states, layers, false);
          if (!change(next, 'Agent layers added. Check the subjects and labels.'))
            throw Error('Could not add the layers. Check the figure limits.');
          if (isolated) action('isolate');
        },
      };
    },
    instruction: () => $('request').value.trim(),
    selected: () => layer().id,
    apply: (data, id) => {
      const layers = new Map(data.layers.map((l) => [l.id, l]));
      const next = states.map((s) => {
        const layer = layers.get(s.layer.id);
        if (!layer || JSON.stringify(layer) === JSON.stringify(translated(s))) return s;
        return { ...s, layer, x: 0, y: 0 };
      });
      if (
        !change(
          { states: next, indices: [states.findIndex((s) => s.layer.id === id)] },
          'Proposal applied. Check labels and nearby shapes.'
        )
      )
        throw Error('Could not apply the edits. Check locked layers.');
      $('request').value = '';
    },
  };
}

function action(op, index = null, offset = null) {
  if (!graph || dragging()) return;
  if (op === 'undo' || op === 'redo') return $(op).click();
  if (op === 'escape') {
    if (isolated) action('isolate');
    else if (document.body.classList.contains('focused')) $('focus').click();
    else if (multi) $('multi').click();
    return;
  }
  if (op === 'isolate') {
    isolated = !isolated;
    previewVisibility();
    place();
    note(
      isolated
        ? 'Isolated for inspection. Exports include all visible layers.'
        : 'All visible layers restored.'
    );
    return;
  }
  const ids = index == null ? selection : new Set(Array.isArray(index) ? index : [index]);
  if (op === 'publication') {
    const start = revision;
    layoutPreview({
      page: graph, states, selection, widthMM,
      commit(next) {
        if (start !== revision) {
          note('The figure changed. Open the layout again.', true);
          return false;
        }
        return change(next, 'Publication layout applied. Undo restores the previous page.');
      },
    });
    return;
  }
  if (op === 'lock' || op === 'hide') {
    const field = op === 'lock' ? 'locked' : 'hidden';
    if (op === 'hide' && [...ids].some((i) => states[i].locked))
      return note('Unlock the layer before hiding it.', true);
    const on = ![...ids].every((i) => states[i][field]);
    const next = states.map((s, i) => (ids.has(i) ? { ...s, [field]: on } : s));
    if (field === 'hidden') isolated = false;
    const first = next.findIndex((s) => !s.hidden && s.layer.marks.length);
    const kept = [...selection].filter((i) => !next[i].hidden);
    const indices = kept.length ? kept : [first];
    change(
      { states: next, indices },
      (field === 'locked' ? (on ? 'Locked' : 'Unlocked') : on ? 'Hidden' : 'Shown') + ' in this project.'
    );
    return;
  }
  if (blocked()) return;
  try {
    let next;
    const chosen = states.filter((_, i) => selection.has(i));
    if (op.startsWith('space-')) next = distribute(states, selection, op.at(-1));
    else if (op === 'layout') next = { ...panels(graph, states, selection), layoutOnly: true };
    else if (op === 'ungroup') {
      if (selection.size !== 1) throw Error('Select one group to separate.');
      const s = current();
      next = separate(graph, states, selected, s.parts);
      next.indices.forEach((i, n) => (next.states[i].source = s.parts[n].source));
    } else if (op === 'duplicate' && offset) {
      const [dx, dy] = offset;
      next = insert(
        graph,
        states,
        chosen.map((s) => translated({ ...s, x: s.x + dx, y: s.y + dy })),
        false
      );
    } else next = arrange(graph, states, selection, op);
    if (op === 'merge') {
      if (chosen.some((s) => s.parts || s.study))
        throw Error('Keep adjustable objects and existing groups separate. Group ordinary layers instead.');
      const item = next.states[next.indices[0]];
      item.parts = members(chosen);
      item.source = [...new Set(chosen.map((s) => s.source).filter(Boolean))].join(' · ').slice(0, 1024);
    }
    if (op === 'duplicate') {
      const clones = new Map();
      next.indices.forEach((i, n) => {
        const s = chosen[n];
        const t = next.states[i];
        t.source = s.source;
        t.parts = s.parts;
        if (s.batch) {
          if (!clones.has(s.batch)) clones.set(s.batch, crypto.randomUUID());
          t.batch = clones.get(s.batch);
        }
        if (s.study) {
          if (!clones.has(s.study)) clones.set(s.study, { ...s.study, key: crypto.randomUUID() });
          if (states.every((z, k) => z.study !== s.study || selection.has(k))) {
            t.study = clones.get(s.study);
            t.edited = s.edited;
          }
        }
      });
      // A duplicate pair follows the duplicate source. A chart copied alone keeps its source.
      const copied = new Map([...clones].filter(([s]) => s?.recipe && states.every(
        (z, k) => z.study !== s || selection.has(k)
      )).map(([s, copy]) => [s.key, copy]));
      for (const item of copied.values()) {
        const link = item.recipe.distance;
        if (link && copied.has(link.key))
          item.recipe = { ...item.recipe, distance: { ...link, key: copied.get(link.key).key } };
      }
    }
    change(
      next,
      op === 'merge'
        ? 'Grouped. Choose Ungroup to separate the original layers.'
        : 'Arrangement updated. Check labels and lines.'
    );
  } catch (error) {
    note(error.message, true);
  }
}

function markBatch(next, source) {
  const batch = crypto.randomUUID();
  for (const item of next.states.slice(states.length)) {
    item.source = source;
    item.batch = batch;
  }
}
function attach(next, data, recipe, key = crypto.randomUUID()) {
  const study = { recipe: validateRecipe(recipe), key };
  for (const i of next.indices) {
    next.states[i].study = study;
    next.states[i].source = data.title.slice(0, 380);
  }
  return next;
}
function clearSites() {
  drawing?.querySelectorAll('.distance-site').forEach((ring) => ring.remove());
}
function locateSites(study, pair) {
  clearSites();
  const atoms = study.recipe.spatial.atoms;
  const targets = [pair.a, pair.b].map((index) => {
    const [name, element] = atoms[index];
    if (atoms.some(([label], i) => label === name && i !== index)) return [];
    const expected = name + ' · ' + element;
    return states.filter((s) => s.study === study && !s.hidden && s.layer.role === 'node' &&
      (s.layer.label === expected ||
        (study.recipe.plate && /^[A-D] · /.test(s.layer.label) && s.layer.label.slice(4) === expected)));
  });
  if (isolated || targets.some((group) => !group.length || (!study.recipe.plate && group.length !== 1)))
    return note('Show both original atoms in the structure before locating this pair.', true);
  for (const s of targets.flat()) {
    const box = extent([s]);
    drawing.append(svg('circle', {
      class: 'distance-site', cx: box.x + box.w / 2, cy: box.y + box.h / 2,
      r: Math.max(box.w, box.h) / 2 + graph.w / 180, fill: 'none',
      stroke: '#DE4C1C', 'stroke-width': 3, 'vector-effect': 'non-scaling-stroke', 'pointer-events': 'none',
    }));
  }
  note('Located ' + pair.label + ' in the structure.');
}
function selectStudy(study) {
  const indices = states.flatMap((s, i) => s.study === study && s.layer.marks.length ? [i] : []);
  if (indices.length) choose(indices[0], -1, -1, indices);
}
function detachChart(token) {
  const study = current().study;
  if (!study?.recipe.distance || token !== study.key + '-' + revision) return;
  if (blocked(states.flatMap((s, i) => s.study === study ? [i] : []))) return;
  const { distance, ...recipe } = study.recipe;
  const copy = { ...study, recipe };
  change({ states: states.map((s) => s.study === study ? { ...s, study: copy } : s) },
    'Independent chart. Undo to restore the link.');
}
function insertDistances(data, recipe, token, layout) {
  const study = current().study;
  if (!study || token !== study.key + '-' + revision || study.key !== recipe.distance.key)
    throw Error('Select the current structure again.');
  const next = attach(insert(graph, states, validateGraph(data).layers), data, recipe);
  if (layout) {
    const indices = states.flatMap((s, i) => s.study === study ? [i] : []);
    if (blocked(indices)) return;
    const pair = new Set([...indices, ...next.indices]);
    const arranged = panels(graph, next.states, pair);
    next.states = arranged.states;
    next.layoutOnly = true;
  }
  if (change(next, 'Distance chart linked. Select a row to locate both atoms.')) {
    view.inspect();
    $('inspect-scroll').scrollTop = 0;
  }
}
function insertScience(data, recipe) {
  const next = attach(insert(graph, states, validateGraph(data).layers), data, recipe);
  const ok = change(next, 'Object inserted. Select any part to adjust its source settings.');
  if (ok) {
    view.inspect();
    $('inspect-scroll').scrollTop = 0;
  }
  return ok;
}
function replaceScience(data, recipe, token) {
  const study = current().study;
  if (!study || token !== study.key + '-' + revision)
    throw Error('The drawing changed. Select the object again.');
  const affected = states.filter((s) => s.study === study);
  const first = states.indexOf(affected[0]);
  const keys = new Set(affected.map((s) => s.layer.id));
  if (affected.some((s, n) => s.locked || s.hidden || states[first + n] !== s))
    throw Error('Show and unlock the complete object and keep its layers together before rebuilding it.');
  const rest = states.filter((s) => s.study !== study);
  if (
    rest.some(({ layer: l }) =>
      [l.source, l.target, l.owner, ...l.marks.map((m) => m.owner)].some((id) => keys.has(id))
    )
  )
    throw Error('Another layer references this object. Insert a new copy instead.');
  const from = extent(validateGraph(data).layers.map(stateOf));
  const fitted = fit(data.layers, from, extent(affected));
  const added = insert(graph, states, fitted, false).states.slice(states.length);
  rest.splice(first, 0, ...added);
  const indices = added.map((_, n) => first + n);
  return change(
    attach({ states: rest, indices }, data, recipe, study.key),
    'Scientific object rebuilt as a new revision. Check annotations.'
  );
}
receiveArtwork(async ({ graph: data, source, insert: adding, widthMM, recipe, token }) => {
  validateGraph(data);
  if (dragging() || document.querySelector('dialog[open]'))
    throw Error('Finish the current Studio operation first.');
  if (recipe) validateRecipe(recipe);
  if (token) {
    const study = current()?.study;
    if (!study || token !== study.key + '-' + revision)
      throw Error('Studio changed. Reopen the object from the current revision.');
    if (states.some(s => s.study === study && s.edited) &&
        !confirm('Replace hand edits to this object with the new drawing? Other layers stay unchanged.'))
      throw Error('Update cancelled. Studio kept your hand edits.');
    if (!replaceScience(data,recipe,token)) throw Error($('status').textContent);
    view.inspect();
    return;
  }
  if (!adding || !graph) {
    const studies = recipe ? [{ recipe, ids:data.layers.map(l => l.id) }] : [];
    if (!(await openFile(data, { origin: source, meta: { widthMM, studies } }))) throw Error('The current drawing was kept.');
  } else {
    const next = insert(graph, states, data.layers);
    if (recipe) attach(next,data,recipe);
    else markBatch(next, source + ' · ' + data.title.slice(0, 380));
    if (!change(next, 'Inserted from ' + source + '. Drag the selected layers together.'))
      throw Error($('status').textContent);
    showDrawing(true);
    view.compact();
  }
});

function inspectors() {
  const mark = layer().marks[+$('which').value];
  $('typesetting').hidden = !mark?.text;
  if (mark?.text) {
    $('font').value = mark.family || 'sans';
    $('type-size').value = +mark.size.toFixed(2);
    $('weight').setAttribute('aria-pressed', !!mark.bold);
  }
  const stroke = targets().find((m) => m.stroke && !m.text);
  $('stroke-field').hidden = !stroke;
  if (stroke) $('line-weight').value = stroke.width ?? 1;
  const settings = arrowSettings(translated(current()));
  $('connector').hidden = !settings;
  if (settings) {
    $('arrow-tip').value = settings.tip;
    $('bend').value = settings.bend;
    for (const name of ['start', 'end'])
      for (const [i, axis] of ['x', 'y'].entries())
        $(name + '-' + axis).value = +settings[name][i].toFixed(4);
  }
}
$('add-arrow').onclick = () => {
  const { w, h } = graph;
  const data = arrow([0.25 * w, 0.5 * h], [0.75 * w, 0.5 * h], 0, 'point', Math.min(w, h) / 220, '1D42AB');
  if (
    change(
      insert(graph, states, [data], false),
      'Arrow inserted. Adjust the endpoints and curve in the inspector.'
    )
  )
    view.inspect();
};
function changeArrow() {
  const coords = ['start-x', 'start-y', 'end-x', 'end-y'].map((id) => $(id).valueAsNumber);
  try {
    if (coords.some((v, i) => !Number.isFinite(v) || v < 0 || v > (i % 2 ? graph.h : graph.w)))
      throw Error('Choose endpoints inside the page.');
    const mark = layer().marks[0];
    const next = arrow(
      coords.slice(0, 2),
      coords.slice(2),
      +$('bend').value,
      $('arrow-tip').value,
      mark.width ?? 1,
      mark.stroke || '171E2E'
    );
    const f = next.frame;
    if (f.x < 0 || f.y < 0 || f.x + f.w > graph.w || f.y + f.h > graph.h)
      throw Error('Move the line inward to keep its tip and curve on the page.');
    commit(
      { ...current(), x: 0, y: 0, layer: { ...layer(), marks: next.marks, frame: f } },
      'Arrow updated.'
    );
  } catch (error) {
    noticeError(error);
  }
}
function noticeError(error) {
  inspectors();
  note(error.message, true);
}
for (const el of $('connector').querySelectorAll('input,select')) el.onchange = changeArrow;
$('line-weight').onchange = (e) => {
  const width = e.target.valueAsNumber;
  if (!Number.isFinite(width) || width <= 0 || width > 1000)
    return noticeError(Error('Choose a positive stroke width up to 1000.'));
  const chosen = new Set(targets());
  const marks = layer().marks.map((m) => (chosen.has(m) && m.stroke ? { ...m, width } : m));
  commit({ ...current(), layer: { ...layer(), marks } }, 'Stroke width updated.');
};
function styleText(options) {
  const marks = layer().marks.slice(),
    i = +$('which').value;
  const mark = marks[i];
  if (!mark?.text) return;
  const next = { ...mark, ...options };
  if (!Number.isFinite(next.size) || next.size <= 0 || next.size > 10000)
    return noticeError(Error('Choose a positive text size up to 10,000.'));
  const [cx, cy] = center(mark.box);
  measure.font =
    (next.bold ? 'bold ' : '') +
    next.size +
    'px ' +
    (next.family === 'serif' ? 'Georgia,serif' : 'Arial,sans-serif');
  const w = measure.measureText(next.text).width * 1.08,
    h = next.size * 1.34;
  if (
    cx + current().x - w / 2 < 0 ||
    cx + current().x + w / 2 > graph.w ||
    cy + current().y - h / 2 < 0 ||
    cy + current().y + h / 2 > graph.h
  )
    return noticeError(Error('Text would extend past the page. Choose a smaller size or move the layer.'));
  marks[i] = { ...next, box: { x: cx - w / 2, y: cy - h / 2, w, h } };
  commit(
    { ...current(), layer: { ...layer(), marks, frame: outer(marks.map((m) => ({ width: 1, ...m }))) } },
    'Lettering updated.'
  );
}
$('font').onchange = (e) => styleText({ family: e.target.value });
$('weight').onclick = (e) => styleText({ bold: e.currentTarget.getAttribute('aria-pressed') !== 'true' });
$('type-size').onchange = (e) => styleText({ size: e.target.valueAsNumber });
const field = $('text');
function symbol(text) {
  const offset = field.selectionStart;
  field.setRangeText(text, offset, field.selectionEnd, 'end');
  editText();
  field.focus();
  field.setSelectionRange(offset + text.length, offset + text.length);
}
for (const c of 'αβγΔθλμΩ±×°Å') {
  const b = document.createElement('button');
  b.textContent = c;
  b.title = 'Insert ' + c;
  b.onclick = () => symbol(c);
  $('greek').append(b);
}
for (const [id, values] of [
  ['sup', '⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾'],
  ['sub', '₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎'],
]) {
  $(id).onclick = () => {
    const str = field.value.slice(field.selectionStart, field.selectionEnd);
    const result = [...str].map((c) => values['0123456789+-=()'.indexOf(c)] || c).join('');
    if (result === str) return note('Select digits or + − = ( ) in the live text first.');
    symbol(result);
  };
}
$('typesetting').onpointerdown = (e) => {
  if (e.target.closest('button') && document.activeElement === field) e.preventDefault();
};

function sizeInfo() {
  const unit = widthMM
    ? widthMM / graph.w
    : (Math.max((graph.poster ? 2592 : 960) / Math.max(graph.w, graph.h), 72 / Math.min(graph.w, graph.h)) *
        25.4) /
      72;
  const w = unit * graph.w,
    h = unit * graph.h;
  const visible = states.filter((s) => !s.hidden);
  let size = Infinity,
    marks = 0;
  for (const s of visible)
    for (const m of s.layer.marks) {
      if (m.text && m.opacity !== 0) size = Math.min(size, (m.size * unit * 72) / 25.4);
      marks++;
    }
  $('proof-size').textContent =
    (widthMM ? 'PPTX & SVG' : 'PPTX') +
    ' · ' +
    w.toFixed(2) +
    ' × ' +
    h.toFixed(2) +
    ' mm' +
    (Number.isFinite(size)
      ? ' · smallest text ' +
        size.toFixed(2) +
        ' pt' +
        (size < 1 ? ' (1 pt minimum in PowerPoint)' : size < 6 ? ' · check readability' : '')
      : '');
  $('proof-objects').textContent =
    visible.length +
    ' visible layers · ' +
    marks +
    ' marks · PNG ' +
    graph.w * 2 +
    ' × ' +
    graph.h * 2 +
    ' px. Print uses browser settings.';
  if ($('download').hasAttribute('aria-busy')) return { w, h };
  printScale(w, h, size, widthMM);
  reviewFigure(graph, states, w, locateFinding);
  return { w, h };
}
function locateFinding(index, part = -1) {
  if ($('download').hasAttribute('aria-busy')) return;
  $('download').close();
  isolated = false;
  choose(index, part, part);
  view.inspect();
  view.locate();
  note('Review ' + label(states[index].layer) + ' at the selected print width.');
}
$('print-preview').onclick = event => {
  if (!event.target.matches('text.small-type')) return;
  const group = event.target.parentNode;
  const row = [...group.ownerSVGElement.querySelectorAll('g')].indexOf(group);
  const entry = states.filter(s => !s.hidden)[row];
  if (entry) locateFinding(states.indexOf(entry), [...group.children].indexOf(event.target));
};
function setWidth() {
  const v = $('print-size').value;
  $('mm').hidden = v !== 'custom';
  const w = v === 'custom' ? $('mm').valueAsNumber : v ? Number(v) : null;
  if (w !== null && (!Number.isFinite(w) || w < 25.4 || w > 1422.4)) {
    $('mm').value = widthMM || 120;
    $('print-size').value = widthMM ? 'custom' : '';
    $('mm').hidden = !widthMM;
    $('saving').textContent = 'Width must be 25.4–1422.4 mm. Previous settings restored.';
    return;
  }
  if (widthMM !== w) change({ states, widthMM: w }, 'Vector output width updated.');
  sizeInfo();
}
$('print-size').onchange = $('mm').onchange = setWidth;
for (const button of document.querySelectorAll('[data-mm]')) button.onclick = () => {
  $('print-size').value = button.dataset.mm;
  setWidth();
};
$('download').onclose = () => $('print-preview').replaceChildren();
$('review-changes').onclick = () => {
  if (dragging()) return;
  compareDrawing(opening, { graph, states, widthMM, review }, index => {
    isolated = false;
    choose(index);
    view.inspect();
    $('inspect-scroll').scrollTop = 0;
  });
};
function guide() {
  const editing = document.body.classList.contains('editing');
  if ($('view-options').matches(':popover-open')) $('view-options').hidePopover();
  $('guide-start').hidden = editing;
  $('guide-connect').hidden = !editing;
  $('opt-in').hidden = editing && !connected;
  $('command-list').hidden = !editing;
  $('guide-target').textContent = editing
    ? 'Selected · ' + (selection.size > 1 ? selection.size + ' layers' : subjectName(current())) +
      '. Edit any command before you preview it. You can also name a layer or chart row.'
    : 'Use a layer name, a chart row or “this” for the selection. Colours can be names, hex, RGB or HSL.';
  $('start-guide').showModal();
}
$('how-to').onclick = $('command-help').onclick = guide;
$('ai-guide').onclick = () => {
  guide();
  $('guide-ai').scrollIntoView({ block: 'center' });
};
$('command-list').onclick = e => {
  if (!e.target.matches('button')) return;
  $('start-guide').close();
  const field = $('request');
  field.value = e.target.textContent;
  field.focus();
  field.select();
};
$('guide-connect').onclick = () => {
  $('start-guide').close();
  $(connected ? 'ai-edit' : 'ai-setup').click();
};

// Keep the local editor's network policy restricted to this origin. Only a
// deliberate click loads the separate document that can contact a provider.
if (!connected) {
  const panel = $('ai-window'), loading = $('ai-loading');
  let frame, open;
  loading.querySelector('button').onclick = () => panel.close();
  panel.onclose = () => {
    if (open) frame.contentDocument.getElementById('assistant')?.close();
    else { frame?.remove(); frame = null; }
  };
  function launch() {
    if (!panel.open) return;
    loading.hidden = true;
    frame.contentDocument.documentElement.toggleAttribute('data-dark', document.documentElement.hasAttribute('data-dark'));
    open();
  }
  $('ai-setup').onclick = () => {
    if (!graph || dragging() || blocked()) return;
    panel.showModal();
    if (open) return launch();
    loading.hidden = false;
    loading.querySelector('p').textContent = 'Opening AI settings…';
    const child = document.createElement('iframe');
    child.id = 'model-frame';
    child.title = 'AI editing and connection settings';
    child.referrerPolicy = 'no-referrer';
    child.src = 'connected.html#edit-panel';
    child.onload = () => {
      if (child !== frame || !panel.open) return;
      try {
        const { selected, exported, instruction, apply } = modelTools();
        open = child.contentWindow.bindStudio({ selected, exported, instruction, apply }, () => panel.close());
        launch();
      } catch {
        child.remove();
        frame = open = null;
        loading.hidden = false;
        loading.querySelector('p').textContent = 'Could not load AI settings. Check your connection or continue with Local commands.';
      }
    };
    frame = child;
    panel.append(frame);
  };
}

localEdit({
  read: () => ({ graph, states, selection, revision, drawing }),
  apply(next, message) {
    isolated = false;
    return change(next, message);
  },
  notice: note,
});
