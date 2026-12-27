// Render and export the same paths. Only the release artwork is decoded here.
const svgNS = 'http://www.w3.org/2000/svg';
export function svg(tag, attrs = {}) {
  const el = document.createElementNS(svgNS, tag);
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
  return el;
}

function box([x, y, w, h]) {
  return { x, y, w, h };
}

export async function loadDrawing(url) {
  const response = await fetch(url);
  if (!response.ok) throw Error('The drawing could not be loaded. Please reload.');
  const stream = response.body.pipeThrough(new DecompressionStream('gzip'));
  return new Response(stream).json();
}

export async function specimen() {
  const scene = await loadDrawing('./vesicle.svz');
  for (const layer of scene.layers) {
    layer.frame = box(layer.frame);
    layer.marks = layer.paths.map(([name, fill, stroke, width, opacity, bounds, ops, deltas]) => {
      let x = 0,
        y = 0,
        i = 0,
        d = '';
      for (const c of ops) {
        d += c;
        for (let j = 0; j < (c === 'C' ? 3 : c === 'Z' ? 0 : 1); j++) {
          x += deltas[i++];
          y += deltas[i++];
          d += (j ? ' ' : '') + x / 100 + ' ' + y / 100;
        }
      }
      return { name, fill, stroke, width, opacity, box: box(bounds), d };
    });
    delete layer.paths;
  }
  return scene;
}

function rgb(value) {
  return [0, 2, 4].map((i) => parseInt(value.slice(i, i + 2), 16));
}
function tone(value) {
  const channels = rgb(value);
  const hi = Math.max(...channels),
    lo = Math.min(...channels),
    sum = hi + lo;
  return [sum / 510, hi === lo ? 0 : (hi - lo) / Math.min(sum, 510 - sum)];
}
function mix(a, b, w) {
  const to = rgb(b);
  return rgb(a)
    .map((v, i) =>
      Math.round(v + (to[i] - v) * w)
        .toString(16)
        .padStart(2, '0'),
    )
    .join('')
    .toUpperCase();
}
// Preserve paper, deep ink and relative highlights, as in studio/pigment.py.
export function dye(source, base, target) {
  if (!target || !source || target === base) return source;
  if (base === source) return target;
  const [l, s] = tone(source),
    [mid, sat] = tone(base);
  if ((s < 0.14 && sat > 0.17) || l < 0.105 || l > 0.96) return source;
  return l < mid
    ? mix('07101C', target, l / mid)
    : mix(target, 'FFFDFA', (l - mid) / Math.max(0.0001, 1 - mid));
}
export function paint(layer, mark, i, state) {
  const single = state.inks[i];
  const colour = (v) => v && (single || dye(v, layer.base, state.color));
  return [colour(mark.fill), colour(mark.stroke)];
}
function recolor(node, layer, i, state) {
  const [fill, stroke] = paint(layer, layer.marks[i], i, state);
  node.setAttribute('fill', fill ? '#' + fill : 'none');
  if (stroke) node.setAttribute('stroke', '#' + stroke);
}
export function group(layer, state) {
  const g = svg('g', { 'data-id': layer.id });
  for (const [i, m] of layer.marks.entries()) {
    const path = svg('path', { d: m.d, 'data-part': i });
    if (m.stroke) path.setAttribute('stroke-width', m.width);
    if (m.opacity !== 1) path.setAttribute('opacity', m.opacity);
    recolor(path, layer, i, state);
    g.append(path);
  }
  return g;
}
export function repaint(g, layer, state) {
  for (let i = 0; i < g.children.length; i++) recolor(g.children[i], layer, i, state);
}

export function center({ x, y, w, h }) {
  return [x + w / 2, y + h / 2];
}
export function outer(marks) {
  let l = Infinity,
    t = Infinity,
    r = -Infinity,
    b = -Infinity;
  for (const m of marks) {
    const { x, y, w, h } = m.box,
      pad = m.stroke ? m.width / 2 : 0;
    l = Math.min(l, x - pad);
    t = Math.min(t, y - pad);
    r = Math.max(r, x + w + pad);
    b = Math.max(b, y + h + pad);
  }
  return { x: l, y: t, w: r - l, h: b - t };
}
export function location(layer, s) {
  const [cx, cy] = center(layer.frame);
  return [s.scale, s.x + cx * (1 - s.scale), s.y + cy * (1 - s.scale)];
}
export function matrix([k, x, y]) {
  return 'matrix(' + [k, 0, 0, k, x, y].join(' ') + ')';
}
export function detailPlan(layer) {
  const bounds = outer(layer.marks),
    [cx, cy] = center(bounds);
  const scale = Math.min(1200 / bounds.w, 1380 / bounds.h);
  return layer.marks.map((m, i) => {
    const [mx, my] = center(m.box);
    const [x, y, k] = layer.spread[i];
    return { start: [scale, -cx * scale, -cy * scale], end: [k, x - mx * k, y - my * k] };
  });
}
export function position(plan, t) {
  return plan.start.map((v, i) => v + (plan.end[i] - v) * t);
}
export function unfold(g, plan, t) {
  for (let i = 0; i < plan.length; i++)
    g.children[i].setAttribute('transform', matrix(position(plan[i], t)));
}
const q = (v) => Math.round(v * 1e5) / 1e5;
function moveBox(b, [k, x, y]) {
  return { x: q(b.x * k + x), y: q(b.y * k + y), w: q(b.w * k), h: q(b.h * k) };
}
function paths(layer, s, pose) {
  return layer.marks.map((m, i) => {
    const [fill, stroke] = paint(layer, m, i, s);
    const [k, x, y] = pose(i);
    const ops = [];
    for (const match of m.d.matchAll(/([MLCZ])([^MLCZ]*)/g)) {
      const op = [match[1]],
        coords = match[2].trim().split(' ');
      for (let j = 0; j + 1 < coords.length; j += 2)
        op.push([q(+coords[j] * k + x), q(+coords[j + 1] * k + y)]);
      ops.push(op);
    }
    return {
      name: m.name,
      box: moveBox(m.box, [k, x, y]),
      ops,
      fill,
      stroke,
      width: q(m.width * k),
      opacity: m.opacity,
    };
  });
}
export function graph(scene, states, selection, t) {
  const result = { format: 'sci-vector.graph/1', title: scene.title, w: scene.w, h: scene.h, layers: [] };
  if (selection) {
    const layer = scene.layers.find((o) => o.id === selection),
      detail = detailPlan(layer);
    result.title = layer.label;
    result.w = 1440;
    result.h = 1580;
    const marks = paths(layer, states[selection], (i) => {
      const [k, x, y] = position(detail[i], t);
      return [k, x + 720, y + 790];
    });
    if (t === 0)
      result.layers.push({ id: selection, label: layer.label, frame: outer(marks), role: 'node', marks });
    else
      marks.forEach((m, i) =>
        result.layers.push({
          id: 'part-' + String(i + 1).padStart(3, '0'),
          label: m.name,
          frame: m.box,
          role: 'node',
          marks: [m],
        }),
      );
  } else {
    for (const layer of scene.layers) {
      const { id, label, role } = layer,
        state = states[id];
      if (state.hidden) continue;
      const transform = location(layer, state);
      result.layers.push({
        id,
        label,
        role,
        frame: moveBox(layer.frame, transform),
        marks: paths(layer, state, () => transform),
      });
    }
  }
  return result;
}

export function vector(data) {
  const s = svg('svg', {
    width: data.w,
    height: data.h,
    viewBox: '0 0 ' + data.w + ' ' + data.h,
    'stroke-linejoin': 'round',
    'stroke-linecap': 'round',
  });
  const heading = svg('title');
  heading.textContent = data.title;
  s.append(heading);
  for (const layer of data.layers) {
    const g = svg('g', { id: layer.id, 'aria-label': layer.label });
    for (const m of layer.marks) {
      if (m.text) {
        const [x, y] = center(m.box);
        const t = svg('text', {
          x,
          y: y + m.size * 0.348,
          'text-anchor': 'middle',
          fill: '#' + m.fill,
          'font-size': m.size,
          'font-family': m.family === 'serif' ? 'Times New Roman,serif' : 'Arial,sans-serif',
          'font-weight': m.bold ? 700 : 400,
          opacity: m.opacity,
        });
        t.textContent = m.text;
        g.append(t);
        continue;
      }
      const attrs = {
        d: m.ops.map(([op, ...pts]) => op + pts.map((p) => p.join(' ')).join(' ')).join(''),
        fill: m.fill ? '#' + m.fill : 'none',
      };
      if (m.stroke) Object.assign(attrs, { stroke: '#' + m.stroke, 'stroke-width': m.width });
      if (m.opacity !== 1) attrs.opacity = m.opacity;
      g.append(svg('path', attrs));
    }
    s.append(g);
  }
  return s;
}

export function toSVG(data, widthMM) {
  const image = vector(data);
  if (widthMM) {
    image.setAttribute('width', widthMM + 'mm');
    image.setAttribute('height', (widthMM * data.h / data.w) + 'mm');
  }
  return new Blob([new XMLSerializer().serializeToString(image)], { type: 'image/svg+xml' });
}

export async function toPNG(data) {
  const image = new Image(),
    src = URL.createObjectURL(toSVG(data));
  try {
    image.src = src;
    await image.decode();
    const canvas = document.createElement('canvas');
    canvas.width = data.w * 2;
    canvas.height = data.h * 2;
    canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height);
    return await new Promise((resolve, reject) =>
      canvas.toBlob((b) => (b ? resolve(b) : reject(Error('Could not render the PNG.')))),
    );
  } finally {
    URL.revokeObjectURL(src);
  }
}
