import { center, outer, svg, vector } from './drawing.js';
import { downloadFile } from './files.js';
import { swatches } from './commands.js';
import { forDisplay, readGraph, translated, validateGraph, validText } from './import-graph.js';
import './pptx.js'; // Load the optional writer before the user goes offline.

const $ = (id) => document.getElementById(id);
const hint = 'Drag a layer or use the arrow keys. Hold Shift for a larger step.';
const undo = [], redo = [];
let graph, states, saved, drawing, nodes, outline, selected, bounds, drag, version = 0;
const current = () => states[selected];
const layer = () => current().layer;
const dirty = () => states?.some((s, i) =>
  s.layer !== saved[i].layer || s.x !== saved[i].x || s.y !== saved[i].y,
);
const initial = (layer) => ({ layer, x: 0, y: 0 });
const label = (layer) => layer.label || layer.id;

function note(text = hint, error = false) {
  const el = $(graph ? 'status' : 'notice');
  el.textContent = text;
  el.classList.toggle('error', error);
}

// File IDs belong to the exported graph, never to the editor's DOM namespace.
function identify(node, index) {
  node.removeAttribute('id');
  node.dataset.index = index;
  return node;
}
async function openFile(file) {
  if (!file || drag || $('download').open) return;
  const request = ++version;
  note('Opening graph…');
  try {
    const data = await readGraph(file);
    if (request !== version) return;
    const figure = vector(forDisplay(data));
    const groups = [...figure.querySelectorAll('g')].map(identify);
    const menu = data.layers.flatMap((o, i) => o.marks.length ? [new Option(label(o), i)] : []);
    if (dirty() && !confirm('Discard your edits and open this graph?')) {
      note('Kept the current drawing.');
      return;
    }
    graph = data;
    states = graph.layers.map(initial);
    saved = states.slice();
    undo.length = redo.length = 0;
    drawing = figure;
    nodes = groups;
    outline = svg('rect', { fill: 'none' });
    drawing.append(outline);
    $('art').replaceChildren(drawing);
    $('subject').replaceChildren(...menu);
    $('title').textContent = graph.title || 'Untitled drawing';
    $('welcome').hidden = true;
    $('inspector').hidden = $('picture').hidden = $('export').disabled = false;
    const first = graph.layers.findIndex((o) =>
      o.marks.length && o.role !== 'background' && !['paper', 'ground'].includes(o.id),
    );
    choose(first < 0 ? Number(menu[0].value) : first);
    note();
  } catch (error) {
    if (request === version) note(error.message, true);
  }
}

function place({ x, y }) {
  const transform = 'translate(' + x + ' ' + y + ')';
  nodes[selected].setAttribute('transform', transform);
  outline.setAttribute('transform', transform);
  $('position').textContent = 'Δx ' + x + ' · Δy ' + y;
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
  $('reset').disabled = !x && !y && layer === graph.layers[selected];
}
function choose(index, part = -1, text = -1) {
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
  const pad = Math.max(graph.w, graph.h) * 0.004;
  outline.setAttribute('x', bounds.x - pad);
  outline.setAttribute('y', bounds.y - pad);
  outline.setAttribute('width', bounds.w + 2 * pad);
  outline.setAttribute('height', bounds.h + 2 * pad);
  place(current());
  detail();
  paints();
  buttons();
}

// Keep path arrays shared across history. A drag needs only a layer index and two offsets.
function remember(stack, index = selected) {
  stack.push({ index, state: states[index] });
  let marks = 0;
  for (let i = stack.length - 1; i >= 0; i--) {
    marks += stack[i].state.layer.marks.length;
    if (marks > 100000 || stack.length - i > 100) {
      stack.splice(0, i + 1);
      break;
    }
  }
}
function show(state, index) {
  const same = index === selected;
  const redraw = state.layer !== states[index].layer;
  states[index] = state;
  if (redraw) {
    const figure = vector(forDisplay({ ...graph, layers: [state.layer] }));
    const node = identify(figure.querySelector('g'), index);
    nodes[index].replaceWith(node);
    nodes[index] = node;
  }
  if (!same) choose(index);
  else if (redraw) choose(index, Number($('part').value), Number($('which').value));
  else {
    place(state);
    buttons();
  }
}
function commit(state, message) {
  remember(undo);
  redo.length = 0;
  show(state, selected);
  note(message);
}
function back(from, to) {
  if (!from.length || drag) return;
  const { index, state } = from.pop();
  remember(to, index);
  show(state, index);
  note(from === undo ? 'Change undone.' : 'Change restored.');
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
  const base = graph.layers[selected];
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
  const limit = (d, start, span, total) => Math.min(
    Math.max(0, Math.floor(total - start - span)),
    Math.max(Math.min(0, Math.ceil(-start)), Math.round(d)),
  );
  return {
    layer: layer(),
    x: limit(x, bounds.x, bounds.w, graph.w),
    y: limit(y, bounds.y, bounds.h, graph.h),
  };
}
function move(next) {
  if (current().x !== next.x || current().y !== next.y)
    commit(next, 'Layer moved. Check any connecting lines.');
  else place(current());
}
function point(e) {
  return new DOMPoint(e.clientX, e.clientY).matrixTransform(drawing.getScreenCTM().inverse());
}
$('art').onpointerdown = (e) => {
  const node = e.target.closest('g[data-index]');
  if (!node || !e.isPrimary || e.button !== 0 || drag) return;
  $('art').focus({ preventScroll: true });
  const index = Number(node.dataset.index);
  if (index !== selected) choose(index);
  $('art').setPointerCapture(e.pointerId);
  $('art').classList.add('moving');
  drag = { id: e.pointerId, start: point(e), next: current() };
  note();
};
$('art').onpointermove = (e) => {
  if (!drag || drag.id !== e.pointerId) return;
  const { x, y } = point(e);
  drag.next = offset(current().x + x - drag.start.x, current().y + y - drag.start.y);
  place(drag.next);
};
function end(e) {
  if (!drag || drag.id !== e.pointerId) return;
  $('art').classList.remove('moving');
  const next = drag.next;
  drag = null;
  if (e.type === 'pointerup') move(next);
  else place(current());
}
$('art').onpointerup = $('art').onpointercancel = $('art').onlostpointercapture = end;

document.addEventListener('keydown', (e) => {
  if (!graph || drag || e.isComposing || e.defaultPrevented || $('download').open) return;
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
  move(offset(current().x + d * dir[0], current().y + d * dir[1]));
});

async function save(type) {
  const dialog = $('download');
  if (dialog.hasAttribute('aria-busy')) return;
  dialog.setAttribute('aria-busy', 'true');
  $('saving').textContent = 'Preparing download…';
  const buttons = dialog.querySelectorAll('button');
  buttons.forEach((b) => (b.disabled = true));
  try {
    const data = validateGraph({ ...graph, layers: states.map(translated) });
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
    if (type === 'json') saved = states.slice();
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
$('reset').onclick = () => commit(initial(graph.layers[selected]), 'Original layer restored.');
$('subject').onchange = (e) => choose(Number(e.target.value));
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
for (const id of ['file', 'choose', 'open']) $(id).disabled = false;
