import {
  specimen,
  svg,
  group,
  repaint,
  location,
  matrix,
  detailPlan,
  unfold,
  center,
  graph,
  outer,
} from './drawing.js';
import { blank, swatches, interpret } from './commands.js';
import { downloadFile, readTab, saveTab } from './files.js';
import { installAssistant, openAssistantFromLink } from './assistant.js';
import { studioAction } from './bridge.js';

const $ = (id) => document.getElementById(id);
const helpMessage = 'Drag a layer or type an edit. Press Enter to preview.';
const undo = [],
  redo = [],
  art = new Map();
let scene,
  states,
  selected = 'receptor-2',
  part = -1,
  spread = 0,
  enlarged,
  plan,
  preview,
  drag,
  frame;
const layers = new Map();
const layer = () => layers.get(selected);
const shown = () => preview?.next || states;
const copy = () => structuredClone(states);
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const pressed = (el, on) => el.setAttribute('aria-pressed', String(on));
function note(text = helpMessage, error = false) {
  $('status').textContent = text;
  $('status').classList.toggle('error', error);
}
function initial() {
  const result = Object.fromEntries(scene.layers.map((o) => [o.id, blank()]));
  result['receptor-2'].color = swatches.blue;
  return result;
}
function remember(before) {
  undo.push(before);
  if (undo.length > 100) undo.shift();
  redo.length = 0;
}
function limits(o, s) {
  const [k, x, y] = location(o, { ...s, x: 0, y: 0 });
  const b = o.bounds;
  return [
    Math.ceil(-x - b.x * k),
    Math.floor(scene.w - x - (b.x + b.w) * k),
    Math.ceil(-y - b.y * k),
    Math.floor(scene.h - y - (b.y + b.h) * k),
  ];
}
function validate(next) {
  const live = scene.layers.filter((o) => o.id !== 'paper' && !next[o.id].hidden);
  if (!live.length) throw Error('Keep at least one layer visible.');
  for (const o of scene.layers) {
    if (o.id === 'paper') continue;
    const s = next[o.id];
    const [left, right, top, bottom] = limits(o, s);
    if (s.x < left || s.x > right || s.y < top || s.y > bottom)
      throw Error(o.label + ' would extend beyond the page. Try a smaller change.');
  }
}
function commit(next, text) {
  cancel(false);
  try {
    validate(next);
  } catch (e) {
    draw();
    note(e.message, true);
    return;
  }
  if (!eq(states, next)) {
    remember(states);
    states = next;
  }
  draw();
  note(text);
}
function back(from, to, label) {
  cancel();
  if (!from.length) return;
  to.push(states);
  states = from.pop();
  part = -1;
  draw();
  note(label);
}
function select(id) {
  if (!layers.has(id) || id === 'paper') return;
  cancel();
  if (id !== selected) {
    selected = id;
    stop();
    spread = 0;
    enlarged = null;
  }
  part = -1;
  draw();
}
function stepping(offset) {
  const menu = $('subject'),
    n = menu.length;
  select(menu.options[(menu.selectedIndex + n + offset) % n].value);
}
function stop() {
  cancelAnimationFrame(frame);
  frame = 0;
}
function pose(t) {
  spread = t;
  $('reset').disabled = !t && eq(states, initial());
  $('amount').value = Math.round(t * 1000);
  $('amount').setAttribute('aria-valuetext', Math.round(t * 100) + '% unfolded');
  $('unfold').textContent = t > 0.5 ? 'Fold' : 'Unfold';
  unfold(enlarged, plan, t);
}
function expand(open) {
  const panel = $('loupe').closest('.detail');
  if (panel.classList.contains('open') === open) return;
  panel.classList.toggle('open', open);
  if (open && matchMedia('(max-width:800px)').matches) panel.scrollIntoView({ block: 'nearest' });
}
function animate() {
  if (frame) {
    stop();
    return;
  }
  const from = spread,
    to = spread > 0.5 ? 0 : 1;
  if (to === 1) expand(true);
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
    pose(to);
    expand(!!to);
    return;
  }
  const start = performance.now();
  function tick(time) {
    const f = clamp((time - start) / 1450, 0, 1);
    pose(from + (to - from) * (0.5 - 0.5 * Math.cos(Math.PI * f)));
    if (f < 1) frame = requestAnimationFrame(tick);
    else {
      stop();
      expand(!!to);
    }
  }
  frame = requestAnimationFrame(tick);
}
function detail(data) {
  const o = layer(),
    s = data[selected];
  if (!enlarged || enlarged.dataset.id !== selected) {
    stop();
    spread = 0;
    enlarged = group(o, s);
    plan = detailPlan(o);
    $('closeup').replaceChildren(enlarged);
    $('part').replaceChildren(
      new Option('Whole layer', '-1'),
      ...o.marks.map((m, i) => new Option(i + 1 + ' · ' + m.name, String(i))),
    );
    $('amount-label').textContent = o.marks.length + ' shapes';
    pose(0);
    expand(false);
  } else if (enlarged._paint !== s) repaint(enlarged, o, s);
  enlarged._paint = s;
  enlarged.querySelector('.picked')?.classList.remove('picked');
  enlarged.children[part]?.classList.add('picked');
  $('subject').value = selected;
  $('part').value = part;
  const shade = part < 0 ? s.color || o.base : s.inks[part] || null;
  for (const el of document.querySelectorAll('.tone')) pressed(el, el.dataset.hex === shade);
  $('custom').value = '#' + (shade || o.marks[part]?.fill || o.marks[part]?.stroke || o.base);
  $('hide').textContent = s.hidden ? 'Show' : 'Hide';
  $('hide').setAttribute('aria-label', s.hidden ? 'Show layer' : 'Hide layer');
  $('loupe').classList.toggle('missing', s.hidden);
  $('show').hidden = !s.hidden;
  $('show').disabled = Boolean(preview);
  for (const id of ['unfold', 'amount', 'part', 'inks']) $(id).inert = s.hidden || Boolean(preview);
  $('hide').disabled = Boolean(preview);
  $('restore').disabled = part < 0 ? !s.color && !Object.keys(s.inks).length : !s.inks[part];
}
function guide(data) {
  const s = data[selected],
    o = layer();
  $('guides').replaceChildren();
  if (s.hidden) return;
  const [cx, cy] = center(o.frame);
  const x = cx + s.x,
    y = cy + s.y,
    right = x >= 710;
  const end = right ? 1360 : 60;
  const nearEdge = x < 380 || x > 1000;
  const dy = nearEdge
    ? (y < 340 ? 1 : -1) * (o.frame.h * s.scale * 0.52 + 36)
    : (y < 500 ? 1 : -1) * (o.frame.h > 450 ? 120 : 48);
  const ey = clamp(y + dy, 84, 1085);
  const elbow = right ? Math.min(1100, x + 135) : Math.max(320, x - 135);
  const d = 'M' + x + ' ' + y + 'L' + elbow + ' ' + ey + 'H' + end;
  const attrs = { d, fill: 'none', 'vector-effect': 'non-scaling-stroke' };
  const label = svg('text', {
    x: end,
    y: ey - 19,
    'text-anchor': right ? 'end' : 'start',
    fill: 'var(--ink)',
    'font-family': 'var(--serif)',
    'font-size': Math.max(42, 12 / ($('scene').getScreenCTM()?.a || 1)),
    'font-weight': 500,
    'font-style': 'italic',
    'paint-order': 'stroke',
    'stroke-width': 9,
    stroke: 'var(--paper)',
  });
  label.textContent = o.label;
  $('guides').append(
    svg('path', { ...attrs, stroke: 'var(--paper)', 'stroke-width': 3 }),
    svg('path', { ...attrs, stroke: 'var(--ink)', 'stroke-width': 1 }),
    svg('circle', { cx: x, cy: y, r: 8, stroke: 'var(--paper)', 'stroke-width': 3, fill: 'var(--blue)' }),
    label,
  );
}
function draw() {
  const data = shown();
  for (const [id, node] of art) {
    const o = layers.get(id),
      s = data[id];
    node.setAttribute('transform', matrix(location(o, s)));
    node.style.display = s.hidden ? 'none' : '';
    const colors = JSON.stringify([s.color, s.inks]);
    if (colors !== node.dataset.colors) {
      repaint(node, o, s);
      node.dataset.colors = colors;
    }
  }
  detail(data);
  guide(data);
  $('undo').disabled = !undo.length;
  $('redo').disabled = !redo.length;
  $('reset').disabled = eq(states, initial()) && spread === 0;
  $('export').disabled = Boolean(preview);
  $('ai-edit').disabled = Boolean(preview);
  $('cancel').hidden = !preview;
  $('run').textContent = preview ? 'Apply' : 'Preview';
}
function ink(value) {
  const data = copy(),
    s = data[selected];
  if (part < 0) {
    s.color = value;
    s.inks = {};
  } else if (value) s.inks[part] = value;
  else delete s.inks[part];
  commit(
    data,
    layer().label + (part < 0 ? '' : ' · shape ' + (part + 1)) + (value ? ' recoloured.' : ' restored.'),
  );
}
function toggle() {
  const data = copy(),
    s = data[selected];
  s.hidden = !s.hidden;
  commit(data, layer().label + (s.hidden ? ' hidden.' : ' visible.'));
}
function cancel(repaint = true) {
  if (!preview) return;
  const restore = preview.before;
  preview = null;
  if (repaint) {
    restoreView(restore);
    note();
  }
}
const view = () => ({ selected, part, spread });
function restoreView(saved) {
  stop();
  selected = saved.selected;
  part = saved.part;
  draw();
  pose(saved.spread);
  expand(spread > 0);
}
function edit(e) {
  e.preventDefault();
  if (preview) {
    const { next, changes } = preview;
    $('prompt').value = '';
    commit(
      next,
      changes.length === 1
        ? layers.get(changes[0]).label + ' changed.'
        : changes.length + ' layers changed.',
    );
    return;
  }
  const prompt = $('prompt').value.trim() || $('prompt').placeholder;
  try {
    const result = interpret(prompt, states, selected);
    validate(result.next);
    stop();
    preview = { ...result, before: view() };
    selected = result.changes[0];
    part = -1;
    draw();
    note(
      'Preview · ' +
        result.changes.map((id) => layers.get(id).label).join(', ') +
        '. Apply or press Esc to cancel.',
    );
  } catch (error) {
    note(error.message, true);
  }
}
function point(e) {
  return new DOMPoint(e.clientX, e.clientY).matrixTransform($('scene').getScreenCTM().inverse());
}
function begin(e) {
  if (!e.isPrimary || e.button !== 0 || drag || preview) return;
  const node = e.target.closest('[data-id]');
  if (!node) return;
  select(node.dataset.id);
  $('scene').focus({ preventScroll: true });
  $('scene').setPointerCapture(e.pointerId);
  drag = { node, origin: point(e), x: states[selected].x, y: states[selected].y, id: e.pointerId };
  node.classList.add('is-held');
}
function move(e) {
  if (!drag || e.pointerId !== drag.id) return;
  const p = point(e);
  const [left, right, top, bottom] = limits(layer(), states[selected]);
  const x = clamp(Math.round(drag.x + p.x - drag.origin.x), left, right);
  const y = clamp(Math.round(drag.y + p.y - drag.origin.y), top, bottom);
  const s = { ...states[selected], x, y };
  drag.node.setAttribute('transform', matrix(location(layer(), s)));
  guide({ [selected]: s });
  drag.end = s;
}
function end(e) {
  if (!drag || e.pointerId !== drag.id) return;
  drag.node.classList.remove('is-held');
  const value = drag.end;
  drag = null;
  if (e.type === 'pointerup' && value)
    commit({ ...states, [selected]: value }, layer().label + ' moved.');
  else draw();
}
function keys(e) {
  if (e.isComposing || e.defaultPrevented || drag || document.querySelector('dialog[open]')) return;
  if (e.key === 'Escape' && preview) {
    cancel();
    return;
  }
  if (e.target.closest('input,select,textarea')) return;
  if (e.metaKey || e.ctrlKey) {
    if (e.key.toLowerCase() === 'z') {
      e.preventDefault();
      $(e.shiftKey ? 'redo' : 'undo').click();
    }
    return;
  }
  if (preview) return;
  const dir = { ArrowLeft: [-1, 0], ArrowUp: [0, -1], ArrowRight: [1, 0], ArrowDown: [0, 1] }[e.key];
  if (!dir || states[selected].hidden) return;
  e.preventDefault();
  const data = copy(),
    d = e.shiftKey ? 10 : 1;
  data[selected].x += dir[0] * d;
  data[selected].y += dir[1] * d;
  commit(data, layer().label + ' moved.');
}
function describeExport() {
  $('export-note').textContent = $('only').checked
    ? layer().label + ' in its current arrangement. ' + layer().marks.length + ' shapes.'
    : 'The visible layers of the vesicle. Selection guides are omitted.';
}
async function save(type) {
  const dialog = $('download');
  if (dialog.getAttribute('aria-busy') === 'true') return;
  const id = $('only').checked ? selected : null;
  dialog.setAttribute('aria-busy', 'true');
  $('saving').textContent = 'Preparing ' + type.toUpperCase() + '…';
  const buttons = dialog.querySelectorAll('button,input');
  buttons.forEach((b) => (b.disabled = true));
  try {
    const data = graph(scene, states, id, spread);
    const name = await downloadFile(data, type, id || 'vesicle');
    $('saving').textContent = 'Files are built in this browser.';
    dialog.close();
    note('Prepared ' + name + ' in your browser.');
  } catch (err) {
    $('saving').textContent = err.message || 'Export failed. Please try a different format.';
  } finally {
    dialog.removeAttribute('aria-busy');
    buttons.forEach((b) => (b.disabled = false));
  }
}
function describeFigure() {
  const entries = [];
  for (const [id] of art) {
    const o = layers.get(id),
      state = states[id];
    const [k, x, y] = location(o, state),
      box = o.bounds;
    entries.push({
      id,
      label: o.label,
      hidden: state.hidden,
      color: '#' + (state.color || o.base),
      bounds: [box.x * k + x, box.y * k + y, box.w * k, box.h * k].map((n) => Math.round(n)),
    });
  }
  return {
    kind: 'drawing',
    title: scene.title,
    width: scene.w,
    height: scene.h,
    selected,
    layers: entries,
  };
}
function proofFigure(data = states) {
  const figure = svg('svg', {
    width: scene.w,
    height: scene.h,
    viewBox: '0 0 ' + scene.w + ' ' + scene.h,
    'stroke-linejoin': 'round',
    'stroke-linecap': 'round',
  });
  for (const [id] of art) {
    const o = layers.get(id),
      state = data[id];
    if (state.hidden) continue;
    const node = group(o, state);
    node.setAttribute('transform', matrix(location(o, state)));
    figure.append(node);
  }
  return figure;
}
function prepareFigure(edits) {
  const next = copy();
  for (const edit of edits) {
    const state = next[edit.id];
    if (edit.color) state.color = edit.color;
    state.x += (edit.right ?? 0) - (edit.left ?? 0);
    state.y += (edit.down ?? 0) - (edit.up ?? 0);
    state.scale *= edit.scale ?? 1;
    if (state.scale < 0.3 || state.scale > 2.5) throw Error('Keep the final size between 30% and 250%.');
    state.hidden = edit.hidden ?? state.hidden;
  }
  validate(next);
  if (eq(states, next)) throw Error('The proposed edit leaves the figure unchanged.');
  return {
    render: () => proofFigure(next),
    apply: () => {
      selected = edits[0].id;
      part = -1;
      $('prompt').value = '';
      commit(next, 'Edit applied. Undo restores the previous figure.');
    },
  };
}
function listen() {
  studioAction({
    follow: $('export'),
    report: note,
    artwork() {
      stop();
      const detail = !states[selected].hidden && (spread > 0 || part >= 0);
      const data = graph(scene, states, detail ? selected : null, spread);
      return { graph: data, source: detail ? 'Vesicle detail' : 'Vesicle' };
    },
  });
  installAssistant({
    begin: stop,
    describe: describeFigure,
    render: proofFigure,
    prepare: prepareFigure,
  });
  $('prev').onclick = () => stepping(-1);
  $('next').onclick = () => stepping(1);
  $('subject').onchange = (e) => select(e.target.value);
  $('part').onchange = (e) => {
    part = Number(e.target.value);
    detail(shown());
  };
  $('closeup').onclick = (e) => {
    if (preview) return;
    stop();
    part = e.target.hasAttribute('data-part') ? Number(e.target.dataset.part) : -1;
    detail(shown());
    note(
      part < 0
        ? helpMessage
        : layer().marks[part].name +
            ' · Shape ' +
            (part + 1) +
            '. Choose a colour to change just this stroke.',
    );
  };
  $('undo').onclick = () => back(undo, redo, 'Change undone.');
  $('redo').onclick = () => back(redo, undo, 'Change restored.');
  $('reset').onclick = () => {
    select('receptor-2');
    stop();
    pose(0);
    expand(false);
    commit(initial(), 'Original drawing restored.');
  };
  $('hide').onclick = $('show').onclick = toggle;
  $('unfold').onclick = animate;
  $('amount').oninput = (e) => {
    stop();
    pose(Number(e.target.value) / 1000);
  };
  $('amount').onchange = () => expand(spread > 0);
  $('restore').onclick = () => ink(null);
  $('custom').onchange = (e) => ink(e.target.value.slice(1).toUpperCase());
  $('edit').onsubmit = edit;
  $('prompt').oninput = () => cancel();
  $('cancel').onclick = () => cancel();
  $('scene').onpointerdown = begin;
  $('scene').onpointermove = move;
  $('scene').onpointerup = $('scene').onlostpointercapture = $('scene').onpointercancel = end;
  document.addEventListener('keydown', keys);
  $('export').onclick = () => {
    stop();
    $('only').disabled = states[selected].hidden;
    $('only').checked = !states[selected].hidden && (spread > 0 || part >= 0);
    if (!$('only').checked) document.querySelector('[value=full]').checked = true;
    describeExport();
    $('download').showModal();
  };
  $('download').onchange = describeExport;
  $('download').oncancel = (e) => {
    if ($('download').hasAttribute('aria-busy')) e.preventDefault();
  };
  for (const b of document.querySelectorAll('[data-format]')) b.onclick = () => save(b.dataset.format);
}
async function boot() {
  $('help').onclick = () => $('guide').showModal();
  for (const b of document.querySelectorAll('#examples button'))
    b.onclick = () => {
      $('guide').close();
      cancel();
      $('prompt').value = b.textContent;
      $('prompt').focus();
      $('edit').requestSubmit();
    };
  scene = await specimen();
  states = initial();
  for (const o of scene.layers) {
    layers.set(o.id, o);
    if (o.id === 'paper') continue;
    o.bounds = outer(o.marks);
    $('subject').append(new Option(o.label, o.id));
    const node = group(o, states[o.id]);
    art.set(o.id, node);
    $('layers').append(node);
  }
  for (const name of ['blue', 'vermilion', 'amber', 'green', 'teal', 'purple']) {
    const b = document.createElement('button');
    b.className = 'tone';
    b.title = name[0].toUpperCase() + name.slice(1);
    b.setAttribute('aria-label', b.title);
    b.dataset.hex = swatches[name];
    b.style.setProperty('--tone', '#' + swatches[name]);
    b.onclick = () => ink(swatches[name]);
    $('inks').insertBefore(b, $('inks').querySelector('.mix'));
  }
  listen();
  const saved = readTab('vesicle');
  if (saved && art.has(saved.view?.selected)) {
    try {
      validate(saved.states);
      states = saved.states;
      restoreView(saved.view);
      undo.push(...saved.undo);
      redo.push(...saved.redo);
    } catch {
      states = initial();
      selected = 'receptor-2';
      part = -1;
      enlarged = null;
    }
  }
  draw();
  window.addEventListener('pagehide', () =>
    saveTab('vesicle', { states, undo, redo, view: preview?.before || view() }),
  );
  new ResizeObserver(() => guide(shown())).observe($('scene'));
  $('loading').hidden = true;
  $('desk').inert = false;
  $('desk').setAttribute('aria-busy', 'false');
  openAssistantFromLink();
}
boot().catch((e) => {
  $('loading').textContent = e.message || 'Reload the drawing to try again.';
});
