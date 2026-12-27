import { loadDrawing, svg, vector, outer, center } from './drawing.js';
import { downloadFile, readTab, saveTab } from './files.js';
import { swatches } from './commands.js';
import { installAssistant, openAssistantFromLink } from './assistant.js';
import { studioAction } from './bridge.js';

const $ = (id) => document.getElementById(id);
const cases = [
  ['binary', 'Tree', 'Binary search tree'],
  ['capacitor', 'Capacitor', 'Parallel plate capacitor'],
  ['carnot', 'Engine', 'Carnot heat engine'],
  ['earth', 'Earth', 'Earth in section'],
  ['eclipse', 'Eclipse', 'Solar eclipse'],
  ['pn', 'Junction', 'PN junction'],
];
const cache = new Map(),
  drawings = new Map(),
  palette = ['blue', 'teal', 'vermilion', 'amber', 'purple', 'black'];
let active,
  key,
  selected,
  version = 0,
  isolated = false;
const current = () => active.graph.layers.find((o) => o.id === selected);
const pressed = (id, state) => $(id).setAttribute('aria-pressed', String(state));
const status = (t) => {
  $('status').textContent = t;
};
studioAction({
  follow: $('export'),
  report: status,
  artwork() {
    const graph = isolated ? exportedDetail() : structuredClone(active.graph);
    const revision = new URL(active.source).searchParams.get('oldid');
    const title = [graph.title, 'PNG reconstruction', 'Wikimedia Commons revision ' + revision].join(' · ');
    return { graph: { ...graph, title }, source: 'Studies - ' + active.graph.title };
  },
});
const measure = document.createElement('canvas').getContext('2d');
const saved = readTab('studies') || {};
const edits = saved.edits || {};
let backup;
function clearUndo() {
  backup = null;
  $('undo-ai').hidden = true;
}

function updateText(layer, mark, value) {
  const base = cache.get(key).graph.layers.find((o) => o.id === layer.id);
  const source = base.marks[layer.marks.indexOf(mark)];
  const [cx, cy] = center(source.box);
  if (layer.label === mark.text) layer.label = value;
  mark.text = value;
  mark.size = source.size;
  mark.box = { ...source.box };
  if (value !== source.text) {
    measure.font =
      (mark.bold ? 'bold ' : '') +
      mark.size +
      'px ' +
      (mark.family === 'serif' ? '"Times New Roman", serif' : 'Arial, sans-serif');
    const width = Math.max(source.box.w, measure.measureText(value).width * 1.12);
    const scale = Math.min(1, (2 * Math.min(cx, active.graph.w - cx)) / width);
    mark.size *= scale;
    const w = width * scale,
      h = Math.max(source.box.h, mark.size * 1.24);
    mark.box = { x: cx - w / 2, y: cy - h / 2, w, h };
  }
  layer.frame = layer.marks.every((m, i) => m.text === base.marks[i].text)
    ? { ...base.frame }
    : outer(layer.marks);
}
function colour(layer, name) {
  const pigment = swatches[name] || (/^[0-9A-F]{6}$/.test(name) ? name : null);
  if (typeof pigment !== 'string') return;
  const art = layer.marks.some((m) => !m.text);
  for (const m of layer.marks) {
    if (art && m.text) continue;
    if (m.fill) m.fill = pigment;
    if (m.stroke) m.stroke = pigment;
  }
}
function restoreEdits() {
  edits[key] ??= {};
  for (const layer of active.graph.layers) {
    const change = edits[key][layer.id];
    if (!change) continue;
    if (typeof change.colour === 'string') colour(layer, change.colour);
    layer.marks.forEach((m, i) => {
      const text = change.labels?.[i];
      if (m.text && typeof text === 'string' && text.length && text.length <= 120)
        updateText(layer, m, text);
    });
  }
}

function exportedDetail() {
  const item = structuredClone(current());
  const { x, y, w, h } = item.frame;
  const pad = Math.max(12, Math.max(w, h) * 0.08);
  const dx = pad - x,
    dy = pad - y;
  for (const box of [item.frame, ...item.marks.map((m) => m.box)]) {
    box.x += dx;
    box.y += dy;
  }
  for (const m of item.marks) {
    for (const op of m.ops)
      for (const pt of op.slice(1)) {
        pt[0] += dx;
        pt[1] += dy;
      }
  }
  item.source = item.target = item.owner = '';
  item.role = 'node';
  return {
    format: active.graph.format,
    title: item.label,
    w: Math.ceil(w + pad * 2),
    h: Math.ceil(h + pad * 2),
    layers: [item],
  };
}
function compare(original) {
  $('source').hidden = !original;
  $('tracing').hidden = original;
  $('original').textContent = original ? 'Back to drawing' : 'Compare original';
  pressed('original', original);
}
function label(o) {
  return o.label || o.id;
}
function display(redraw = true, updateFields = true) {
  const o = current(),
    src = active.objects.find((x) => x.id === selected);
  compare(false);
  if (redraw) {
    const drawing = vector(active.graph);
    drawing.querySelectorAll('g').forEach((g) => {
      const item = active.graph.layers.find((l) => l.id === g.id);
      const { x, y, w, h } = item.frame;
      // Support selecting inside a hollow node without obscuring its live text.
      if (active.objects.find((x) => x.id === item.id)?.geometry === 'ring') {
        g.prepend(
          svg('ellipse', { cx: x + w / 2, cy: y + h / 2, rx: w / 2, ry: h / 2, fill: 'transparent' }),
        );
      }
      if (['edge', 'arrow'].includes(item.role)) {
        const line = g.querySelector('path[stroke]');
        if (line)
          g.prepend(
            svg('path', {
              d: line.getAttribute('d'),
              stroke: 'transparent',
              fill: 'none',
              'stroke-width': 10,
            }),
          );
      }
    });
    $('tracing').replaceChildren(drawing);
  }
  $('tracing').querySelector('.frame')?.remove();
  const preview = vector(exportedDetail());
  preview.querySelector('g').removeAttribute('id');
  $('fragment').replaceChildren(preview);
  const { x, y, w, h } = o.frame;
  const outline = svg('svg', { viewBox: '0 0 ' + active.graph.w + ' ' + active.graph.h, class: 'frame' });
  outline.append(
    svg('rect', {
      x: x - 4,
      y: y - 4,
      width: w + 8,
      height: h + 8,
      fill: 'none',
      stroke: 'var(--blue)',
      'stroke-width': 1.25,
      'stroke-dasharray': '4 3',
      'vector-effect': 'non-scaling-stroke',
    }),
  );
  $('tracing').append(outline);
  for (const g of $('tracing').querySelectorAll('g')) {
    g.classList.toggle('isolated', isolated && g.id !== 'ground' && g.id !== selected);
  }
  $('isolate').textContent = isolated ? 'Show all' : 'Isolate';
  pressed('isolate', isolated);
  const choice = $('selected');
  choice.value = selected;
  choice.selectedOptions[0].textContent = label(o);
  $('category').textContent = src?.geometry || o.role;
  $('id').textContent = o.id;
  $('reset').disabled =
    JSON.stringify(o) === JSON.stringify(cache.get(key).graph.layers.find((l) => l.id === selected));
  if (!updateFields) return;
  $('words').replaceChildren();
  const text = o.marks.filter((m) => m.text);
  text.forEach((m, i) => {
    const label = document.createElement('label');
    label.textContent = text.length > 1 ? 'Label ' + (i + 1) : 'Live text';
    const input = document.createElement('input');
    input.maxLength = 120;
    input.value = m.text;
    let before = m.text;
    input.onfocus = () => {
      before = m.text;
    };
    input.onkeydown = (e) => {
      if (e.isComposing) return;
      if (e.key === 'Enter') input.blur();
      else if (e.key === 'Escape') {
        input.value = before;
        input.dispatchEvent(new Event('input'));
        input.blur();
      }
    };
    input.onblur = () => {
      input.value = m.text;
    };
    input.oninput = () => {
      const value = input.value.trim();
      if (!value || /[\u0000-\u001f\ufffe\uffff]/.test(value)) return;
      clearUndo();
      updateText(o, m, value);
      const change = (edits[key][selected] ??= {});
      change.labels = o.marks.map((m) => m.text || null);
      display(true, false);
      status('Label changed. Check the fit before exporting.');
    };
    label.append(input);
    $('words').append(label);
  });
}
function pick(id) {
  if (!id || id === 'ground') return;
  selected = id;
  display(false);
  status('Check the outline and any labels against the original PNG.');
}
function tint(name) {
  clearUndo();
  const o = current();
  colour(o, name);
  const change = (edits[key][selected] ??= {});
  change.colour = name;
  display();
  status('Colour changed for ' + label(o) + '.');
}
async function open(index, restoreSelection = false) {
  clearUndo();
  $('ai-edit').disabled = true;
  const stamp = ++version;
  const [id, , title] = cases[index];
  $('loading').hidden = false;
  $('export').disabled = $('original').disabled = $('inspector').inert = true;
  $('tracing').replaceChildren();
  compare(false);
  try {
    if (!cache.has(id)) {
      const data = await loadDrawing('./studies/' + id + '.svz');
      if (stamp !== version) return;
      data.graph.title = title;
      cache.set(id, data);
      drawings.set(id, structuredClone(data));
    }
    active = drawings.get(id);
    key = id;
    isolated = false;
    restoreEdits();
    for (const [i, b] of [...$('index').children].entries()) b.setAttribute('aria-pressed', i === index);
    $('number').textContent = 'Fig. ' + (index + 1);
    $('title').textContent = title;
    $('credit').href = active.source;
    $('source').src = './studies/' + id + '.png';
    $('source').alt = title + ' before reconstruction';
    const layers = active.graph.layers.filter((o) => o.id !== 'ground');
    const labels = layers.filter((o) => o.marks.some((m) => m.text));
    selected = (labels.find((o) => o.marks.every((m) => m.text)) || labels[0] || layers[0]).id;
    if (restoreSelection && layers.some((o) => o.id === saved.selected)) selected = saved.selected;
    $('selected').replaceChildren(...layers.map((o) => new Option(label(o), o.id)));
    $('count').textContent = layers.length + ' objects';
    $('loading').hidden = true;
    display();
    $('export').disabled = $('original').disabled = $('inspector').inert = false;
    $('ai-edit').disabled = false;
    status(
      id === 'carnot'
        ? 'Subscripts appear as plain text. Compare the notation with the original before reuse.'
        : 'Select a shape or label to edit it.',
    );
  } catch (e) {
    if (version === stamp) {
      $('loading').hidden = false;
      $('loading').textContent = 'Could not open this drawing. Reload to retry.';
      console.error(e);
    }
  }
}
for (const [i, [id, short, title]] of cases.entries()) {
  const b = document.createElement('button'),
    img = new Image();
  img.alt = '';
  img.src = './studies/' + id + '.png';
  b.setAttribute('aria-label', title);
  b.title = title;
  b.append(img, short);
  b.onclick = () => open(i);
  $('index').append(b);
}
for (const name of palette) {
  const b = document.createElement('button');
  b.title = name[0].toUpperCase() + name.slice(1);
  b.className = 'tone';
  b.style.setProperty('--tone', '#' + swatches[name]);
  b.setAttribute('aria-label', b.title);
  b.onclick = () => tint(name);
  $('paints').append(b);
}
$('about').onclick = () => $('guide').showModal();
$('original').onclick = () => compare($('source').hidden);
$('selected').onchange = (e) => pick(e.target.value);
$('tracing').onclick = (e) => pick(e.target.closest('g')?.id);
$('isolate').onclick = () => {
  isolated = !isolated;
  display(false);
};
$('reset').onclick = () => {
  clearUndo();
  const n = active.graph.layers.indexOf(current());
  delete edits[key][selected];
  active.graph.layers[n] = structuredClone(cache.get(key).graph.layers[n]);
  display();
  status('Object restored.');
};
$('export').onclick = () => {
  document.querySelector('[value=full]').checked = !isolated;
  $('only').checked = isolated;
  $('download').showModal();
};
for (const b of document.querySelectorAll('[data-format]')) {
  b.onclick = async () => {
    const d = $('download');
    if (d.hasAttribute('aria-busy')) return;
    d.setAttribute('aria-busy', 'true');
    $('saving').textContent = 'Preparing download…';
    try {
      const data = $('only').checked ? exportedDetail() : active.graph;
      const filename = await downloadFile(
        data,
        b.dataset.format,
        key + ($('only').checked ? '-' + selected : ''),
      );
      status('Prepared ' + filename + ' in this browser.');
      d.close();
      $('saving').textContent = 'Files are built in this browser.';
    } catch (error) {
      $('saving').textContent = error.message;
    } finally {
      d.removeAttribute('aria-busy');
    }
  };
}
function describeStudy() {
  const { w, h, title, layers } = active.graph;
  return {
    kind: 'study',
    title,
    width: w,
    height: h,
    selected,
    layers: layers
      .filter((o) => o.id !== 'ground')
      .map((o) => {
        const { x, y, w, h } = o.frame;
        const art = o.marks.find((m) => !m.text) || o.marks[0];
        return {
          id: o.id,
          label: label(o),
          bounds: [x, y, w, h].map(Math.round),
          color: '#' + (art.fill || art.stroke),
          labels: o.marks.filter((m) => m.text).map((m) => m.text),
        };
      }),
  };
}
function showStudy(graph, changes, focus, message) {
  active.graph = graph;
  edits[key] = changes;
  selected = focus;
  isolated = false;
  const layers = graph.layers.filter((o) => o.id !== 'ground');
  $('selected').replaceChildren(...layers.map((o) => new Option(label(o), o.id)));
  display();
  status(message);
}
function prepareStudy(proposals) {
  const next = structuredClone(active.graph);
  const changes = structuredClone(edits[key]);
  for (const edit of proposals) {
    const layer = next.layers.find((o) => o.id === edit.id);
    const change = (changes[edit.id] ??= {});
    if (edit.color) {
      colour(layer, edit.color);
      change.colour = edit.color;
    }
    if (edit.labels) {
      layer.marks.filter((m) => m.text).forEach((mark, i) => updateText(layer, mark, edit.labels[i]));
      change.labels = layer.marks.map((m) => m.text || null);
    }
  }
  if (JSON.stringify(next) === JSON.stringify(active.graph))
    throw Error('The proposed edit leaves the figure unchanged.');
  return {
    render: () => vector(next),
    apply: () => {
      backup = { graph: active.graph, changes: edits[key], selected };
      showStudy(
        next,
        changes,
        proposals[0].id,
        'Edit applied. Check the result against the original PNG.',
      );
      $('undo-ai').hidden = false;
    },
  };
}
$('undo-ai').onclick = () => {
  if (!backup) return;
  showStudy(backup.graph, backup.changes, backup.selected, 'Edit undone.');
  clearUndo();
};
installAssistant({
  begin: () => compare(false),
  describe: describeStudy,
  render: () => vector(active.graph),
  prepare: prepareStudy,
});
window.addEventListener('pagehide', () => saveTab('studies', { key, edits, selected }));
open(
  Math.max(
    0,
    cases.findIndex(([id]) => id === saved.key),
  ),
  true,
).then(openAssistantFromLink);
