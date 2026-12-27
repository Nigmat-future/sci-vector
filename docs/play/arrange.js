import { outer } from './drawing.js';
import { translated, validateGraph } from './import-graph.js';

export const stateOf = (layer) => ({ layer, base: layer, x: 0, y: 0 });
const material = (s) => s.layer.marks.length;
const boxOf = (l) => outer(l.marks.map((m) => ({ width: 1, ...m })));
export function frame({ layer, x, y }) {
  const b = boxOf(layer);
  return { ...b, x: b.x + x, y: b.y + y };
}
export function extent(items) {
  return outer(items.filter(material).map((s) => ({ box: frame(s) })));
}
export function graphOf(page, states) {
  return validateGraph({ ...page, layers: states.map(translated) });
}
export function transform(layer, k, x, y) {
  const box = (b) => ({ x: b.x * k + x, y: b.y * k + y, w: b.w * k, h: b.h * k });
  const marks = layer.marks.map((m) => {
    const next = { ...m, box: box(m.box) };
    if (m.stroke) next.width = (m.width ?? 1) * k;
    if (m.text) next.size = m.size * k;
    if (m.ops) next.ops = m.ops.map(([op, ...pts]) => [op, ...pts.map(([a, b]) => [a * k + x, b * k + y])]);
    return next;
  });
  return { ...layer, marks, frame: box(layer.frame) };
}
export function fit(layers, from, to) {
  const k = Math.min(to.w / (from.w || 1), to.h / (from.h || 1));
  const x = to.x + to.w / 2 - (from.x + from.w / 2) * k;
  const y = to.y + to.h / 2 - (from.y + from.h / 2) * k;
  return layers.map((l) => transform(l, k, x, y));
}

// Allocate fresh IDs as a batch so internal connectors follow the duplicate.
function independent(layers, states) {
  const used = new Set(states.map((s) => s.layer.id));
  const ids = new Map();
  // Never hand out the ID of a layer that was deleted. A returned slide may still refer to it.
  const fresh = () => 'insert-' + Array.from(crypto.getRandomValues(new Uint8Array(5)), (n) => n.toString(16).padStart(2, '0')).join('');
  for (const l of layers) {
    let key;
    do key = fresh(); while (used.has(key));
    used.add(key);
    ids.set(l.id, key);
  }
  const ref = (id) => ids.get(id) ?? id;
  return layers.map((l) => ({
    ...l, id: ref(l.id), owner: ref(l.owner), source: ref(l.source), target: ref(l.target),
    marks: l.marks.map((m) => ({ ...m, owner: ref(m.owner) })),
  }));
}
export function titleLayer(w, h, title, top = false) {
  const size = Math.min(w / Math.max(7, title.length), h / 15);
  const box = { x: w * .06, y: h * (top ? .06 : .43), w: w * .88, h: size * 1.34 };
  return {
    id: 'title', role: 'extra', label: title, frame: box,
    marks: [{ box, name: 'Label', text: title, size, family: 'serif', fill: '171E2E' }],
  };
}
export function insert(page, states, layers, fitToPage = true) {
  const { w, h } = page;
  if (fitToPage) {
    layers = fit(layers, extent(layers.map(stateOf)), { x: w * .19, y: h * .21, w: w * .62, h: h * .62 });
  }
  const added = independent(layers, states).map(stateOf);
  const indices = added.flatMap((s, i) => material(s) ? [states.length + i] : []);
  return { states: states.concat(added), indices };
}
export function resize(page, states, w, h, title) {
  const next = { ...page, w, h, title };
  if (page.w === w && page.h === h) return { page: next, states };
  const moved = fit(states.map(translated), { x: 0, y: 0, w: page.w, h: page.h }, { x: 0, y: 0, w, h });
  return { page: next, states: moved.map((layer,i) => ({ ...states[i], ...stateOf(layer) })) };
}
export function arrange(page, states, selection, op) {
  const chosen = states.filter((_, i) => selection.has(i));
  const rest = states.filter((_, i) => !selection.has(i));
  const box = extent(chosen);
  const indices = [...selection];
  if (op === 'duplicate') {
    const offset = Math.max(0, Math.min(18, page.w - box.x - box.w, page.h - box.y - box.h));
    return insert(page, states, chosen.map((s) => translated({ ...s, x: s.x + offset, y: s.y + offset })), false);
  }
  if (op === 'front' || op === 'back') {
    const next = op === 'front' ? [...rest, ...chosen] : [...chosen, ...rest];
    return { states: next, indices: indices.map((i) => next.indexOf(states[i])) };
  }
  if (op === 'remove' || op === 'merge') {
    const ids = new Set(chosen.map((s) => s.layer.id));
    const linked = (l) => [l.source, l.target, l.owner].some((id) => ids.has(id));
    if (rest.some(({ layer }) => linked(layer) || layer.marks.some((m) => ids.has(m.owner))))
      throw Error('Another layer references this selection. Include the dependent layers first.');
    if (op === 'remove') {
      const first = rest.findIndex(s=>!s.hidden&&material(s));
      if (first < 0) throw Error('Keep at least one visible layer on the page.');
      return { states: rest, indices: [first] };
    }
    if (chosen.length < 2) throw Error('Select at least two layers to group.');
    if (chosen.some(({ layer: l }) => l.source || l.target || l.owner))
      throw Error('Keep linked objects separate to preserve their references.');
    const layer = {
      id: chosen[0].layer.id, role: 'node', label: 'Group · ' + chosen[0].layer.label,
      frame: box, marks: chosen.flatMap((s) => translated(s).marks),
    };
    layer.marks = layer.marks.map((m) => ids.has(m.owner) ? { ...m, owner: layer.id } : m);
    const at = Math.max(...indices) + 1 - indices.length;
    rest.splice(at, 0, stateOf(layer));
    return { states: rest, indices: [at] };
  }
  if (op === 'larger' || op === 'smaller') {
    const k = op === 'larger' ? 1.1 : 0.9;
    const w = box.w * k, h = box.h * k;
    if (w > page.w || h > page.h) throw Error('Increase the page size or choose a smaller selection.');
    const x = Math.max(0, Math.min(page.w - w, box.x + (box.w - w) / 2));
    const y = Math.max(0, Math.min(page.h - h, box.y + (box.h - h) / 2));
    const next = states.map((s, i) => selection.has(i) ?
      { ...s, layer: transform(translated(s), k, x - box.x * k, y - box.y * k), x: 0, y: 0 } : s);
    return { states: next, indices };
  }
  const across = ['left', 'center', 'right'].includes(op);
  const origin = across ? 'x' : 'y', size = across ? 'w' : 'h';
  const ratio = { left: 0, top: 0, center: .5, middle: .5, right: 1, bottom: 1 }[op];
  const anchor = (b) => b[origin] + b[size] * ratio;
  const target = chosen.length === 1 ? { ...page, x: 0, y: 0 } : box;
  return {
    states: states.map((s, i) => selection.has(i) ?
      { ...s, [origin]: s[origin] + anchor(target) - anchor(frame(s)) } : s),
    indices,
  };
}
