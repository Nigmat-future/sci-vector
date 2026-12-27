import { outer, center } from './drawing.js';
import { extent, frame, insert, fit } from './arrange.js';
import { translated } from './import-graph.js';

const frameOf = (marks) => outer(marks.map((m) => ({ width: 1, ...m })));
const boxOf = (pts) => {
  const xs = pts.map((p) => p[0]),
    ys = pts.map((p) => p[1]);
  const x = Math.min(...xs),
    y = Math.min(...ys);
  return { x, y, w: Math.max(...xs) - x, h: Math.max(...ys) - y };
};

// Use the curve extrema, not the control polygon, for selection and hit guides.
function bounds(ops) {
  let x = Infinity,
    y = Infinity,
    r = -Infinity,
    b = -Infinity,
    last,
    first;
  function add([u, v]) {
    x = Math.min(u, x);
    y = Math.min(v, y);
    r = Math.max(r, u);
    b = Math.max(b, v);
  }
  for (const [code, p, q, z] of ops) {
    if (code === 'Z') {
      last = first;
      continue;
    }
    if (code === 'M') first = p;
    if (code === 'C') {
      const at = (t, i) =>
        last[i] * (1 - t) ** 3 + 3 * p[i] * t * (1 - t) ** 2 + 3 * q[i] * t * t * (1 - t) + z[i] * t ** 3;
      for (const i of [0, 1]) {
        const a = z[i] - 3 * q[i] + 3 * p[i] - last[i],
          d = 2 * (q[i] - 2 * p[i] + last[i]),
          c = p[i] - last[i];
        const det = d * d - 4 * a * c;
        if (det < 0) continue;
        const roots =
          Math.abs(a) < 1e-10 ? [-c / d] : [(-d + Math.sqrt(det)) / (2 * a), (-d - Math.sqrt(det)) / (2 * a)];
        for (const t of roots) if (t > 0 && t < 1) add([at(t, 0), at(t, 1)]);
      }
    }
    last = z || p;
    add(last);
  }
  return { x, y, w: r - x, h: b - y };
}

// Graph/1 keeps text horizontal. Rotate the centres, preserving editable runs.
export function transformSelection(page, states, selection, k, degrees, pivot) {
  const active = [...selection].map((i) => states[i]);
  const [cx, cy] = pivot || center(extent(active));
  const rad = (degrees * Math.PI) / 180,
    c = k * Math.cos(rad),
    s = k * Math.sin(rad);
  const point = ([x, y]) => [cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c];
  const next = states.map((item, i) => {
    if (!selection.has(i)) return item;
    const layer = translated(item);
    const marks = layer.marks.map((m) => {
      if (m.text) {
        const [x, y] = point(center(m.box)),
          w = m.box.w * k,
          h = m.box.h * k;
        return { ...m, box: { x: x - w / 2, y: y - h / 2, w, h }, size: m.size * k };
      }
      const ops = m.ops.map(([op, ...pts]) => [op, ...pts.map(point)]);
      return { ...m, ops, box: bounds(ops), ...(m.stroke ? { width: (m.width ?? 1) * k } : {}) };
    });
    return { ...item, layer: { ...layer, marks, frame: frameOf(marks) }, x: 0, y: 0 };
  });
  const f = extent([...selection].map((i) => next[i]));
  if (f.x < -0.01 || f.y < -0.01 || f.x + f.w > page.w + 0.01 || f.y + f.h > page.h + 0.01)
    throw Error('The selection would leave the page. Move it inward or reduce the scale.');
  return { states: next };
}

export function distribute(states, selection, axis) {
  if (selection.size < 3) throw Error('Select at least three layers for equal spacing.');
  const size = axis === 'x' ? 'w' : 'h';
  const parts = [...selection].map((i) => ({ i, f: frame(states[i]) })).sort((a, b) => a.f[axis] - b.f[axis]);
  const first = parts[0].f,
    last = parts.at(-1).f;
  const gap =
    (last[axis] + last[size] - first[axis] - parts.reduce((n, p) => n + p.f[size], 0)) / (parts.length - 1);
  if (gap < 0) throw Error('Spread the outer layers farther apart first.');
  const next = states.slice();
  let pos = first[axis];
  for (const { i, f } of parts) {
    next[i] = { ...states[i], [axis]: states[i][axis] + pos - f[axis] };
    pos += f[size] + gap;
  }
  return { states: next };
}

export function panels(page, states, selection) {
  // A scientific object or inserted plate is one panel, even when it contains
  // many independent layers. Refuse incomplete sets instead of splitting them.
  const parts = new Map();
  const key = (s) => s.study || s.batch || s;
  states.forEach((s, i) => {
    if (!selection.has(i)) return;
    if (!parts.has(key(s))) parts.set(key(s), []);
    parts.get(key(s)).push(i);
  });
  if (states.some((s, i) => s.layer.marks.length && parts.has(key(s)) && !selection.has(i)))
    throw Error('Select every layer of each inserted figure first. Use Ctrl or ⌘ + A to select all artwork.');
  if (parts.size < 2 || parts.size > 12)
    throw Error('Select 2–12 figures, objects or groups to arrange as panels.');
  const cols = Math.max(1, Math.round(Math.sqrt((parts.size * page.w) / page.h)));
  const n = Math.min(cols, parts.size),
    rows = Math.ceil(parts.size / n);
  const w = page.w / n,
    h = page.h / rows;
  const next = states.slice();
  for (const [cell, indices] of [...parts.values()].entries()) {
    const group = indices.map((i) => states[i]);
    const to = { x: ((cell % n) + 0.05) * w, y: (Math.floor(cell / n) + 0.05) * h, w: 0.9 * w, h: 0.9 * h };
    const fitted = fit(group.map(translated), extent(group), to);
    indices.forEach((i, j) => (next[i] = { ...states[i], layer: fitted[j], x: 0, y: 0 }));
  }
  return { states: next };
}

// A group owns a range of marks for each component. Geometry remains in graph/1.
export function members(items) {
  return items.map(({ layer: l, source }) => ({
    label: l.label,
    role: l.role,
    count: l.marks.length,
    source: source || '',
    owners: l.marks.map((m) => m.owner || ''),
    id: l.id,
    plane: l.plane || 0,
  }));
}
export function separate(page, states, index, parts) {
  if (!parts) throw Error('Choose a group created in this workspace.');
  const whole = translated(states[index]),
    rest = states.filter((_, i) => i !== index);
  if (
    rest.some(({ layer: l }) =>
      [l.source, l.target, l.owner, ...l.marks.map((m) => m.owner)].includes(whole.id)
    )
  )
    throw Error('Keep the group intact while another layer references it.');
  let j = 0;
  const items = parts.map((p) => {
    const marks = whole.marks.slice(j, j + p.count).map((m, i) => ({ ...m, owner: p.owners[i] }));
    j += p.count;
    return { id: p.id, label: p.label, role: p.role, plane: p.plane, marks, frame: frameOf(marks) };
  });
  const added = insert(page, states, items, false).states.slice(states.length);
  rest.splice(index, 0, ...added);
  return { states: rest, indices: added.map((_, n) => index + n) };
}

export function arrow([x, y], [u, v], bend, tip, width, ink) {
  const len = Math.hypot(u - x, v - y);
  if (len < 1) throw Error('Move the endpoints apart.');
  const dx = u - x,
    dy = v - y,
    k = bend / 100;
  const a = [x + dx / 3 - dy * k, y + dy / 3 + dx * k],
    b = [x + (2 * dx) / 3 - dy * k, y + (2 * dy) / 3 + dx * k];
  const ops = [
    ['M', [x, y]],
    ['C', a, b, [u, v]],
  ];
  const angle = Math.atan2(v - b[1], u - b[0]);
  const size = Math.min(len * 0.22, Math.max(len * 0.044, width * 5));
  const back = tip === 'point' ? size : 0,
    half = tip === 'point' ? size * 0.48 : size * 0.66;
  const wing = (sign) => [
    u - back * Math.cos(angle) + sign * half * Math.sin(angle),
    v - back * Math.sin(angle) - sign * half * Math.cos(angle),
  ];
  const marks = [{ name: 'Shaft', fill: null, stroke: ink, width, ops, box: bounds(ops) }];
  if (tip !== 'none') {
    const points = [wing(1), [u, v], wing(-1)];
    marks.push({
      name: tip === 'bar' ? 'Bar' : 'Head',
      stroke: ink,
      fill: tip === 'bar' ? null : ink,
      width,
      box: boxOf(points),
      ops: points.map((p, i) => [i ? 'L' : 'M', p]).concat(tip === 'bar' ? [] : [['Z']]),
    });
  }
  return { id: 'arrow', label: 'Arrow', role: 'studio-arrow', frame: frameOf(marks), marks };
}

export function arrowSettings(layer) {
  if (layer.role !== 'studio-arrow' || layer.marks[0]?.ops?.[1]?.[0] !== 'C') return null;
  const [[, start], [, point, , end]] = layer.marks[0].ops;
  const dx = end[0] - start[0],
    dy = end[1] - start[1];
  const bend = Math.round(
    (100 * ((point[1] - start[1]) * dx - (point[0] - start[0]) * dy)) / (dx * dx + dy * dy)
  );
  return { start, end, bend, tip: layer.marks.length === 1 ? 'none' : layer.marks[1].fill ? 'point' : 'bar' };
}

export function guideTargets(page, states, selection, hidden) {
  const coords = [new Set([0, page.w / 2, page.w]), new Set([0, page.h / 2, page.h])];
  states.forEach((s, i) => {
    if (selection.has(i) || hidden.has(s.layer.id) || !s.layer.marks.length) return;
    const f = frame(s);
    for (const t of [0, 0.5, 1]) {
      coords[0].add(f.x + t * f.w);
      coords[1].add(f.y + t * f.h);
    }
  });
  return coords.map((list) => [...list].sort((a, b) => a - b));
}
export function magnets(f, dx, dy, targets, threshold) {
  const guides = [];
  const offset = [dx, dy].map((d, i) => {
    let delta = threshold,
      found;
    for (const t of [0, 0.5, 1]) {
      const pos = d + (i ? f.y + t * f.h : f.x + t * f.w);
      for (const line of targets[i]) {
        if (line > pos + threshold) break;
        if (Math.abs(line - pos) < Math.abs(delta)) {
          delta = line - pos;
          found = line;
        }
      }
    }
    guides[i] = found;
    return found === undefined ? d : d + delta;
  });
  return { offset, guides };
}
