import { center, outer, svg, vector } from './drawing.js';
import { downloadFile } from './files.js';
import { swatches } from './commands.js';
import { forDisplay, readGraph, validateGraph, validText } from './import-graph.js';
import { arrange, extent, frame, graphOf, insert, resize, stateOf, titleLayer } from './arrange.js';
import { catalog, readPlate } from './catalog.js';
import './pptx.js'; // Load the optional writer before the user goes offline.

const $ = (id) => document.getElementById(id);
const hint = 'Drag a layer or draw a selection box. Shift-click to select more.';
const undo = [], redo = [];
let graph, states, saved, drawing, nodes, outline, selected, bounds, drag, version = 0;
let selection = new Set(), multi = false;
const current = () => states[selected];
const layer = () => current().layer;
const dirty = () => !!saved && (saved.states !== states || saved.graph !== graph);
const label = (layer) => layer.label || layer.id;
const exported = () => graphOf(graph, states);

function note(text = hint, error = false) {
  const el = $(graph ? 'status' : 'notice');
  el.textContent = text;
  el.classList.toggle('error', error);
}

function display() {
  drawing = vector(forDisplay({ ...graph, layers: states.map((s) => s.layer) }));
  nodes = [...drawing.querySelectorAll('g')];
  nodes.forEach((node, i) => {
    node.removeAttribute('id');
    node.dataset.index = i;
    const { x, y } = states[i];
    node.setAttribute('transform', 'translate(' + x + ' ' + y + ')');
  });
  outline = svg('rect', { fill: 'none' });
  drawing.append(outline);
  $('art').replaceChildren(drawing);
  $('subject').replaceChildren(...states.flatMap(({ layer: o }, i) => o.marks.length ? [new Option(label(o), i)] : []));
  $('title').textContent = graph.title || 'Untitled drawing';
}
async function openFile(source) {
  if (!source || drag || document.querySelector('dialog[open]')) return;
  const request = ++version;
  note('Opening graph…');
  try {
    const data = await (source instanceof File ? readGraph(source) : source);
    if (request !== version) return;
    if (dirty() && !confirm('Discard your edits and open this graph?')) {
      note('Kept the current drawing.');
      return;
    }
    graph = data;
    states = graph.layers.map(stateOf);
    saved = { graph, states };
    undo.length = redo.length = 0;
    $('welcome').hidden = true;
    $('inspector').hidden = $('picture').hidden = $('export').disabled = false;
    display();
    const first = graph.layers.findIndex((o) =>
      o.marks.length && o.role !== 'background' && !['paper', 'ground'].includes(o.id),
    );
    choose(first < 0 ? Number($('subject').options[0].value) : first);
    note();
    if (location.search) history.replaceState(null, '', location.pathname);
  } catch (error) {
    if (request === version) note(error.message, true);
  }
}
function place(dx = 0, dy = 0) {
  for (const i of selection) {
    const s = states[i];
    nodes[i].setAttribute('transform', 'translate(' + (s.x + dx) + ' ' + (s.y + dy) + ')');
  }
  const b = extent([...selection].map((i) => states[i]));
  const pad = Math.max(graph.w, graph.h) * 0.004;
  outline.setAttribute('x', b.x + dx - pad);
  outline.setAttribute('y', b.y + dy - pad);
  outline.setAttribute('width', b.w + 2 * pad);
  outline.setAttribute('height', b.h + 2 * pad);
  const num = (n) => Math.round(n * 100) / 100;
  $('position').textContent = 'Δx ' + num(current().x + dx) + ' · Δy ' + num(current().y + dy);
}
function detail() {
  const group = nodes[selected].cloneNode(true);
  group.removeAttribute('transform');
  const { x, y, w, h } = bounds;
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
  $('reset').disabled = !x && !y && layer === current().base;
}
function choose(index, part = -1, text = -1, indices = [index]) {
  selection = new Set(indices);
  selected = index;
  const o = layer();
  const menu = $('subject');
  menu.value = index;
  menu.selectedOptions[0].textContent = label(o);
  $('count').textContent = menu.selectedIndex + 1 + ' / ' + menu.length;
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
  bounds = outer(o.marks.map((m) => ({ width: 1, ...m })));
  $('picked').textContent = selection.size > 1 ? selection.size + ' selected' : '';
  place();
  detail();
  paints();
  buttons();
}

// Each revision shares untouched states and path arrays with its predecessor.
function remember(stack, other) {
  stack.push({ graph, states, indices: [...selection], other });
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
  const redraw = page !== graph || update.length !== states.length ||
    update.some((s, i) => s.layer !== states[i].layer);
  graph = page;
  states = update;
  if (redraw) display();
  else states.forEach((s, i) => nodes[i].setAttribute('transform', 'translate(' + s.x + ' ' + s.y + ')'));
  choose(indices[0], part, text, indices);
  note(message);
}
function change(next, message, keepPart = false) {
  if (drag) return;
  try {
    if (!keepPart) graphOf(next.page || graph, next.states);
    remember(undo, next.indices || [...selection]);
    redo.length = 0;
    present(next, message, keepPart);
    return true;
  } catch (error) { note(error.message, true); return false; }
}
function commit(state, message) {
  const next = states.slice();
  next[selected] = state;
  change({ states: next }, message, true);
}
function back(from, to) {
  if (!from.length || drag) return;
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
  const group = $('detail').querySelector('g');
  group.querySelector('.picked')?.classList.remove('picked');
  group.children[Number($('part').value)]?.classList.add('picked');
  const marks = targets();
  const channel = $('channel');
  for (const option of channel.options)
    option.disabled = !marks.some((m) => m[option.value] && (!m.text || option.value === 'fill'));
  if (channel.selectedOptions[0].disabled) channel.value = channel.value === 'fill' ? 'stroke' : 'fill';
  const colours = new Set(marks.map((m) => m[channel.value]?.toUpperCase()).filter(Boolean));
  $('custom').value = '#' + colours.values().next().value;
  for (const el of document.querySelectorAll('.tone'))
    el.setAttribute('aria-pressed', String(colours.size === 1 && colours.has(el.dataset.hex)));
}
function ink(colour) {
  const target = new Set(targets());
  const key = $('channel').value;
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
  const source = base.marks[i];
  const [cx] = center(source.box);
  let { size, box } = source;
  if (value !== source.text) {
    const face = mark.family === 'serif' ? '"Times New Roman", serif' : 'Arial, sans-serif';
    measure.font = (mark.bold ? 'bold ' : '') + size + 'px ' + face;
    const natural = Math.max(box.w, measure.measureText(value).width * 1.12);
    let room = 2 * Math.min(cx + current().x, graph.w - cx - current().x);
    // Leave a margin for the outline of a node containing its own label.
    if (base.marks.some((m) => !m.text)) {
      const { x, w } = base.frame;
      room = Math.min(room, 1.6 * Math.min(cx - x, x + w - cx));
    }
    const width = Math.min(natural, Math.max(box.w, room));
    if (natural && width > 0) size *= width / natural;
    box = { ...box, x: cx - width / 2, w: width };
  }
  const marks = layer().marks.slice();
  marks[i] = { ...mark, text: value, size, box };
  const next = { ...layer(), marks };
  if (next.label === mark.text) next.label = value;
  const frame = base.frame;
  next.frame = outer([{ box: frame }, ...marks.filter((m) => m.text).map((m) => ({ box: m.box }))]);
  commit({ ...current(), layer: next }, 'Text changed. Check the label and nearby shapes.');
}

function offset(x, y) {
  const box = extent([...selection].map((i) => states[i]));
  const limit = (d, start, span, total) => Math.min(
    Math.max(0, Math.floor(total - start - span)),
    Math.max(Math.min(0, Math.ceil(-start)), Math.round(d)),
  );
  return [limit(x, box.x, box.w, graph.w), limit(y, box.y, box.h, graph.h)];
}
function move([x, y]) {
  if (!x && !y) return place();
  const moved = states.map((s, i) => selection.has(i) ? { ...s, x: s.x + x, y: s.y + y } : s);
  change({ states: moved }, 'Selection moved. Check any connecting lines.', true);
}
function point(e) {
  return new DOMPoint(e.clientX, e.clientY).matrixTransform(drawing.getScreenCTM().inverse());
}
function toggle(index) {
  const set = new Set(selection);
  if (set.has(index)) set.delete(index);
  else set.add(index);
  const ids = [...set];
  if (ids.length) choose(ids[0], -1, -1, ids);
}
$('art').onpointerdown = (e) => {
  if (!e.isPrimary || e.button !== 0 || drag) return;
  $('art').focus({ preventScroll: true });
  const node = e.target.closest('g[data-index]');
  const index = node && Number(node.dataset.index);
  const additive = e.shiftKey || multi;
  const l = node && states[index].layer;
  const paper = !l || l.role === 'background' || ['paper', 'ground'].includes(l.id);
  if (node && additive && !paper) return toggle(index);
  if (!paper && !selection.has(index)) choose(index);
  $('art').setPointerCapture(e.pointerId);
  $('art').classList.add('moving');
  drag = { id: e.pointerId, start: point(e), next: [0, 0], paper, additive };
  note();
};
$('art').onpointermove = (e) => {
  if (!drag || drag.id !== e.pointerId) return;
  const { x, y } = point(e);
  const dx = x - drag.start.x, dy = y - drag.start.y;
  if (drag.paper) {
    drag.area = { x: Math.min(x, drag.start.x), y: Math.min(y, drag.start.y), width: Math.abs(dx), height: Math.abs(dy) };
    for (const [k, v] of Object.entries(drag.area)) outline.setAttribute(k, v);
    return;
  }
  drag.next = offset(dx, dy);
  place(...drag.next);
};
function end(e) {
  if (!drag || drag.id !== e.pointerId) return;
  $('art').classList.remove('moving');
  const { next, paper, area, additive } = drag;
  drag = null;
  if (e.type !== 'pointerup') return place();
  if (!paper) return move(next);
  if (!area) return place();
  const set = new Set(additive ? selection : []);
  states.forEach((s, i) => {
    if (!s.layer.marks.length) return;
    const b = frame(s);
    if (b.x >= area.x && b.y >= area.y && b.x + b.w <= area.x + area.width &&
      b.y + b.h <= area.y + area.height && s.layer.role !== 'background' && !['paper', 'ground'].includes(s.layer.id)) set.add(i);
  });
  const ids = [...set];
  if (ids.length) choose(ids[0], -1, -1, ids);
  else { place(); note('Draw around the entire layer to select it.'); }
}
$('art').onpointerup = $('art').onpointercancel = $('art').onlostpointercapture = end;

document.addEventListener('keydown', (e) => {
  if (!graph || drag || e.isComposing || e.defaultPrevented || document.querySelector('dialog[open]')) return;
  if (e.target.closest('input,textarea')) return;
  if (e.metaKey || e.ctrlKey) {
    if (e.key.toLowerCase() === 'z') {
      e.preventDefault();
      $(e.shiftKey ? 'redo' : 'undo').click();
    }
    return;
  }
  if (e.target.closest('select')) return;
  const dir = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
  if (!dir) return;
  e.preventDefault();
  const d = e.shiftKey ? 10 : 1;
  move(offset(d * dir[0], d * dir[1]));
});

async function save(type) {
  const dialog = $('download');
  if (dialog.hasAttribute('aria-busy')) return;
  dialog.setAttribute('aria-busy', 'true');
  $('saving').textContent = 'Preparing download…';
  const buttons = dialog.querySelectorAll('button');
  buttons.forEach((b) => (b.disabled = true));
  try {
    const data = exported();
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
    const file = await downloadFile(type === 'json' ? data : forDisplay(data), type, 'figure');
    if (type === 'json') saved = { states, graph };
    dialog.close();
    note('Prepared ' + file + ' in this browser.');
  } catch (error) {
    $('saving').textContent = error.message || 'Could not export the drawing.';
  } finally {
    dialog.removeAttribute('aria-busy');
    buttons.forEach((b) => (b.disabled = false));
  }
}

$('choose').onclick = $('open').onclick = () => $('file').click();
$('file').onchange = (e) => {
  openFile(e.target.files[0]);
  e.target.value = '';
};
window.addEventListener('dragover', (e) => e.preventDefault());
window.addEventListener('drop', (e) => {
  e.preventDefault();
  if (e.dataTransfer.files.length === 1) openFile(e.dataTransfer.files[0]);
  else note('Drop one graph.json file at a time.', true);
});
window.addEventListener('beforeunload', (e) => {
  if (dirty()) e.preventDefault();
});
$('undo').onclick = () => back(undo, redo);
$('redo').onclick = () => back(redo, undo);
$('reset').onclick = () => commit(stateOf(current().base), 'Original layer restored.');
$('subject').onchange = (e) => (multi ? toggle : choose)(Number(e.target.value));
function step(d) {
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
  $('saving').textContent = 'Save a Studio graph to edit this drawing again.';
  $('download').showModal();
};
$('download').oncancel = (e) => {
  if ($('download').hasAttribute('aria-busy')) e.preventDefault();
};
for (const b of document.querySelectorAll('[data-format]')) b.onclick = () => save(b.dataset.format);
for (const id of ['file', 'choose', 'open', 'blank']) $(id).disabled = false;
$('multi').onclick = () => {
  multi = !multi;
  $('multi').setAttribute('aria-pressed', String(multi));
  note(multi ? 'Tap objects to include or exclude them. Arrange and drag act on the set.' : hint);
};
$('arrange').onchange = (e) => {
  const op = e.target.value;
  e.target.value = '';
  if (!op) return;
  try {
    change(arrange(graph, states, selection, op), op === 'merge'
      ? 'Combined as one layer. Undo to separate the originals.' : 'Arrangement updated. Check labels and lines.');
  } catch (error) { note(error.message, true); }
};

$('blank').onclick = () => openFile({
  format: 'sci-vector.graph/1', title: 'New figure', w: 1600, h: 900,
  layers: [titleLayer(1600, 900, 'Figure title', true)],
});
$('add-text').onclick = () => {
  if (change(insert(graph, states, [titleLayer(graph.w, graph.h, 'Label')], false), 'Type your label in Live text.')) {
    $('text').focus();
    $('text').select();
  }
};
$('page-size').onclick = () => {
  $('page-name').value = graph.title || 'Untitled drawing';
  $('width').value = graph.w;
  $('height').value = graph.h;
  $('sizes').value = 'custom';
  $('size-info').textContent = 'Drawing units. Content scales to fit. Use Studio for physical print sizes.';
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
    const w = +$('width').value, h = +$('height').value;
    if (w * h > 60000000) throw Error('Choose a page up to 60 megapixels.');
    const next = resize(graph, states, w, h, title);
    graphOf(next.page, next.states);
    if (change(next, 'Page updated. Undo restores the previous page.')) $('dimensions').close();
  } catch (error) { $('size-info').textContent = error.message; }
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
  } catch { $('insert-info').textContent = 'Gallery unavailable. You can still insert a local graph.'; }
};
let pending = 0;
async function addGraph(promise) {
  const id = ++pending;
  $('place').disabled = true;
  $('insert-info').textContent = 'Preparing artwork…';
  try {
    const data = await promise;
    if (!$('insert').open || pending !== id) return;
    const next = insert(graph, states, data.layers);
    graphOf(graph, next.states);
    change(next, 'Artwork inserted. Drag to move the whole selection.');
    $('insert').close();
  } catch (error) {
    if (id === pending) $('insert-info').textContent = error.message;
  } finally { if (id === pending) $('place').disabled = !$('plate-list').length; }
}
$('insert').onclose = () => ++pending;
$('local-insert').onclick = () => $('second').click();
$('second').onchange = (e) => {
  if (e.target.files[0]) addGraph(readGraph(e.target.files[0]));
  e.target.value = '';
};
$('place').onclick = () => addGraph(readPlate($('plate-list').value, $('plate-look').value).then((p) => p.graph));
$('print-pdf').onclick = () => { $('download').close(); window.print(); };

const query = new URLSearchParams(location.search);
if (query.has('plate')) openFile(readPlate(query.get('plate'), query.get('look')).then((p) => p.graph));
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
    exported, selected: () => layer().id,
    apply: (data, id) => change({
      states: data.layers.map((l, i) => ({ ...stateOf(l), base: states[i].base })),
      indices: [data.layers.findIndex((o) => o.id === id)],
    }, 'Proposal applied. Check labels and nearby shapes.'),
  };
}
