// Turn a crystal on the page. Coordinates are x right, y down, z toward the viewer.
export const still = [0, 0, 0, 1];

export function times([a, b, c, d], [x, y, z, w]) {
  return [
    d * x + a * w + b * z - c * y,
    d * y - a * z + b * w + c * x,
    d * z + a * y - b * x + c * w,
    d * w - a * x - b * y - c * z,
  ];
}
export function about([x, y, z], degrees) {
  const half = (degrees * Math.PI) / 360,
    n = Math.hypot(x, y, z) || 1,
    s = Math.sin(half) / n;
  return [x * s, y * s, z * s, Math.cos(half)];
}

function matrix([x, y, z, w]) {
  return [
    1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
    2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
    2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y),
  ]; // prettier-ignore
}

export function rotate(points, turn, centre) {
  const m = matrix(turn),
    [cx, cy] = centre;
  return points.map(([x, y, z]) => {
    const a = x - cx,
      b = y - cy;
    return [
      cx + m[0] * a + m[1] * b + m[2] * z,
      cy + m[3] * a + m[4] * b + m[5] * z,
      m[6] * a + m[7] * b + m[8] * z,
    ];
  });
}
// Crystal preview uses the same cubic path convention as the Molecules page.
const svgNS = 'http://www.w3.org/2000/svg';
export function svg(tag, attrs = {}) {
  const el = document.createElementNS(svgNS, tag);
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
  return el;
}

// A dense structure contains thousands of paths. Append the existing graph
// coordinates directly, without building temporary arrays for each command.
function pathData(ops) {
  let d = '';
  for (const op of ops) {
    d += op[0];
    for (let i = 1; i < op.length; i++) {
      if (i > 1) d += ' ';
      d += op[i][0] + ' ' + op[i][1];
    }
  }
  return d;
}

function markElement(m, old) {
  if (m.text) {
    const x = m.box.x + m.box.w / 2, y = m.box.y + m.box.h / 2;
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
    return t;
  }
  const path = old?.localName === 'path' ? old : document.createElementNS(svgNS, 'path');
  path.setAttribute('d', pathData(m.ops));
  path.setAttribute('fill', m.fill ? '#' + m.fill : 'none');
  if (m.stroke) {
    path.setAttribute('stroke', '#' + m.stroke);
    path.setAttribute('stroke-width', m.width);
  } else if (old) {
    path.removeAttribute('stroke');
    path.removeAttribute('stroke-width');
  }
  if (m.opacity !== 1) path.setAttribute('opacity', m.opacity);
  else if (old) path.removeAttribute('opacity');
  return path;
}

function removeRemaining(node) {
  while (node) {
    const next = node.nextElementSibling;
    node.remove();
    node = next;
  }
}

// During a drag or resize the specimen, labels and viewport are fixed, but
// depth order and mark counts can change. Match layers by ID, marks by order.
export function vector(data, prefix = '', previous = null) {
  const s = previous || svg('svg', {
    width: data.w,
    height: data.h,
    viewBox: '0 0 ' + data.w + ' ' + data.h,
    'stroke-linejoin': 'round',
    'stroke-linecap': 'round',
  });
  if (!previous) {
    const heading = svg('title');
    heading.textContent = data.title;
    s.append(heading);
  }
  let next = previous ? s.firstElementChild.nextElementSibling : null;
  const groups = new Map();
  for (let g = next; g; g = g.nextElementSibling) groups.set(g.id, g);
  for (const layer of data.layers) {
    const id = prefix + layer.id;
    let g = groups.get(id);
    if (!g) {
      g = document.createElementNS(svgNS, 'g');
      g.id = id;
      g.setAttribute('aria-label', layer.label);
    }
    let old = g.firstElementChild;
    for (const m of layer.marks) {
      const el = markElement(m, old);
      if (!old) g.append(el);
      else if (old !== el) old.replaceWith(el);
      old = el.nextElementSibling;
    }
    removeRemaining(old);
    if (g === next) next = g.nextElementSibling;
    else if (next) s.insertBefore(g, next);
    else s.append(g);
  }
  removeRemaining(next);
  return s;
}
