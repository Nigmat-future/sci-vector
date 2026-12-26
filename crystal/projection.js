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
        const x=m.box.x+m.box.w/2, y=m.box.y+m.box.h/2;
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
