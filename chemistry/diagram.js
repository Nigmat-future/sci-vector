// Translate OpenChemLib's primitives into native, editable Sci Vector marks.
// Nothing from an SVG string is inserted into the document as markup.
import { outer } from '../drawing.js';

export const pens = [
  {
    id: 'elements',
    name: 'Elements',
    page: 'F5F3ED',
    ink: '20324A',
    width: 0.83,
    labels: ['CF422F', '235CC3', '107962', 'A56708', '8351B4'],
  },
  { id: 'journal', name: 'Journal', page: 'FFFFFF', ink: '12151A', width: 0.67 },
  {
    id: 'sketch',
    name: 'Sketch',
    page: 'FFF5DB',
    ink: '214A87',
    width: 0.61,
    labels: ['B43628', '1B5894', '187467', '9A6719', '7150A0'],
  },
  { id: 'print', name: 'Letterpress', page: 'FFE4D9', ink: '8D292A', width: 1.07, bold: true, serif: true },
  {
    id: 'blueprint',
    name: 'Blueprint',
    page: '164292',
    ink: 'F2F9FF',
    width: 0.64,
    labels: ['FFE7AC', '8FFAF0', 'BDFFA9', 'FFF48F', 'F4CFFF'],
  },
  {
    id: 'night',
    name: 'Darkfield',
    page: '0B1427',
    ink: 'BED2EC',
    width: 0.9,
    bold: true,
    labels: ['FF8B75', '63EAED', '86EEAA', 'FFD550', 'ECB1F1'],
  },
];
const w = 1400,
  h = 920;
const ctx = document.createElement('canvas').getContext('2d');
const q = (n) => Math.round(n * 100) / 100;
const polygon = (pts) => [...pts.map((p, i) => [i ? 'L' : 'M', p]), ['Z']];

function circle(x, y, r) {
  const p = (a, b) => [q(x + r * a), q(y + r * b)],
    u = 0.552285;
  return [
    ['M', p(1, 0)],
    ['C', p(1, u), p(u, 1), p(0, 1)],
    ['C', p(-u, 1), p(-1, u), p(-1, 0)],
    ['C', p(-1, -u), p(-u, -1), p(0, -1)],
    ['C', p(u, -1), p(1, -u), p(1, 0)],
    ['Z'],
  ];
}
function paintIndex(node) {
  const rgb = node.getAttribute('fill')?.match(/\d+/g)?.map(Number);
  if (!rgb || Math.max(...rgb) === Math.min(...rgb)) return -1;
  const [r, g, b] = rgb;
  if (g > r && g > b) return 2;
  if (b > r && b > g) return r > 90 ? 4 : 1;
  return g > 100 ? 3 : 0;
}
function path(name, ops, fill, stroke = null, width = 1, opacity = 1) {
  const pts = ops.flatMap((op) => op.slice(1));
  const x = pts.map((p) => p[0]),
    y = pts.map((p) => p[1]);
  const box = {
    x: Math.min(...x),
    y: Math.min(...y),
    w: Math.max(...x) - Math.min(...x),
    h: Math.max(...y) - Math.min(...y),
  };
  return { name, ops, box, stroke, fill, width: q(width), opacity };
}
function label(node, n, pen, fill) {
  const text = node.textContent,
    size = n('font-size');
  // Use the supplied baseline and left side, while native text boxes are centred.
  ctx.font = size + 'px Arial';
  const width = ctx.measureText(text).width;
  const x = n('x') + width / 2,
    y = n('y') - 0.348 * size;
  const box = { x: q(x - width * 0.62), y: q(y - size * 0.57), w: q(width * 1.24), h: q(size * 1.14) };
  return {
    name: 'Label ' + text,
    text,
    box,
    size,
    fill,
    bold: !!pen.bold,
    family: pen.serif ? 'serif' : 'sans',
    width: 1,
    opacity: 1,
    ops: [],
  };
}
function penLine(a, b, stroke, width, sketch) {
  const start = ['M', a];
  const dx = b[0] - a[0],
    dy = b[1] - a[1];
  if (!sketch || Math.hypot(dx, dy) < width * 6)
    return [path('Bond', [start, ['L', b]], null, stroke, width)];
  // Both strokes meet the exact endpoints. Keep stereo hatches and short lines straight.
  const offset = Math.sin(a[0] + b[1]) * 0.021;
  const at = (t, d) => [q(a[0] + dx * t - dy * d), q(a[1] + dy * t + dx * d)];
  return [
    path('Ink', [start, ['C', at(0.3, offset), at(0.74, -offset), b]], null, stroke, width),
    path('Pencil', [start, ['C', at(0.2, -0.037), at(0.79, 0.029), b]], null, stroke, width * 0.32, 0.54),
  ];
}

// The original small CIP letters can cover a dashed wedge when magnified.
// Keep the supplied designation near its centre, but move into an open sector.
function placeStereo(svg, nodes) {
  const stereo = nodes.filter((n) => n.localName === 'text' && n.getAttribute('fill') === 'rgb(160,0,0)');
  if (!stereo.length) return;
  const at = (node, k) => Number(node.getAttribute(k));
  const atoms = [...svg.querySelectorAll('circle.event')].map((n) => [at(n, 'cx'), at(n, 'cy')]);
  const bonds = [...svg.querySelectorAll('line.event')].map((n) => [
    at(n, 'x1'),
    at(n, 'y1'),
    at(n, 'x2'),
    at(n, 'y2'),
  ]);
  const labels = nodes
    .filter((n) => n.localName === 'text' && !stereo.includes(n))
    .map((n) => {
      const s = at(n, 'font-size');
      return [
        at(n, 'x') + 0.34 * s * n.textContent.length,
        at(n, 'y') - 0.35 * s,
        0.38 * s * n.textContent.length,
        0.4 * s,
      ];
    });
  for (const n of stereo) {
    const size = at(n, 'font-size'),
      px = at(n, 'x') + 0.32 * size,
      py = at(n, 'y') - 0.35 * size;
    const centres = /^[EZ]$/i.test(n.textContent)
      ? bonds.map(([x, y, u, v]) => [(x + u) / 2, (y + v) / 2])
      : atoms;
    if (!centres.length) continue;
    const dist = ([x, y]) => Math.hypot(x - px, y - py);
    const [cx, cy] = centres.reduce((a, b) => (dist(a) < dist(b) ? a : b));
    // Candidates are at most 1.28 sizes from the centre. Clearance saturates
    // at 0.56, plus 0.13 for a bond. Farther geometry cannot change the score.
    const reach = 2 * size;
    const nearBonds = bonds.filter(
      ([x, y, u, v]) =>
        Math.min(x, u) <= cx + reach &&
        Math.max(x, u) >= cx - reach &&
        Math.min(y, v) <= cy + reach &&
        Math.max(y, v) >= cy - reach,
    );
    const nearLabels = labels.filter(
      ([x, y, rx, ry]) => Math.abs(x - cx) <= reach + rx && Math.abs(y - cy) <= reach + ry,
    );
    let best = -Infinity,
      chosen;
    for (const radius of [0.88, 1.08, 1.28])
      for (let i = 0; i < 24; i++) {
        const x = cx + size * radius * Math.cos((i * Math.PI) / 12),
          y = cy + size * radius * Math.sin((i * Math.PI) / 12);
        let room = Math.min(x, 1280 - x, y, 800 - y);
        for (const [a, b, u, v] of nearBonds) {
          const dx = u - a,
            dy = v - b;
          const t = Math.min(1, Math.max(0, ((x - a) * dx + (y - b) * dy) / (dx * dx + dy * dy || 1)));
          room = Math.min(room, Math.hypot(x - a - dx * t, y - b - dy * t) - 0.13 * size);
        }
        for (const [a, b, rx, ry] of nearLabels) {
          room = Math.min(
            room,
            Math.hypot(Math.max(0, Math.abs(a - x) - rx), Math.max(0, Math.abs(b - y) - ry)),
          );
        }
        const score = Math.min(0.56, room / size) - radius * 0.1 - (dist([x, y]) / size) * 0.06;
        if (score > best) {
          best = score;
          chosen = [x, y];
        }
      }
    const [x, y] = chosen;
    const s = q(size * 0.7);
    ctx.font = s + 'px Arial';
    n.setAttribute('font-size', s);
    n.setAttribute('x', q(x - ctx.measureText(n.textContent).width / 2));
    n.setAttribute('y', q(y + s * 0.348));
    n.setAttribute('fill', 'rgb(48,80,248)');
    labels.push([x, y, s * 0.43, s * 0.43]);
  }
}

export function readDiagram(svg) {
  const doc = new DOMParser().parseFromString(svg, 'image/svg+xml');
  if (doc.documentElement.localName !== 'svg') throw Error('Could not draw this structure.');
  const nodes = [...doc.documentElement.children].filter(
    (n) => n.localName !== 'style' && !n.classList.contains('event'),
  );
  if (!nodes.length || nodes.some((n) => !['text', 'circle', 'polygon', 'line'].includes(n.localName))) {
    throw Error('The structure contains a drawing symbol this editor cannot export faithfully.');
  }
  placeStereo(doc, nodes);
  return nodes;
}

export function drawDiagram(nodes, pen, { title, weight = 1, clear = false } = {}) {
  const graph = { format: 'sci-vector.graph/1', w, h, title, layers: [] };
  const put = (id, role, label, marks) =>
    graph.layers.push({ id, role, label, marks, frame: outer(marks) });
  if (!clear)
    put('paper', 'ground', pen.name + ' paper', [
      path(
        'Ground',
        polygon([
          [0, 0],
          [w, 0],
          [w, h],
          [0, h],
        ]),
        pen.page,
      ),
    ]);
  for (const [i, node] of nodes.entries()) {
    const n = (key) =>
      Number(node.getAttribute(key)) +
      (key.startsWith('x') || key === 'cx' ? 60 : key.startsWith('y') || key === 'cy' ? 60 : 0);
    const fill = pen.labels?.[paintIndex(node)] || pen.ink;
    const width = n('stroke-width') * pen.width * weight;
    if (node.localName === 'text') {
      put('label-' + i, 'label', node.textContent, [label(node, n, pen, fill)]);
    } else if (node.localName === 'circle') {
      put('dot-' + i, 'node', 'Radical', [path('Dot', circle(n('cx'), n('cy'), n('r')), fill)]);
    } else if (node.localName === 'polygon') {
      const pts = node
        .getAttribute('points')
        .trim()
        .split(/\s+/)
        .map((pair) => pair.split(',').map((v) => +v + 60));
      put('wedge-' + i, 'bond', 'Stereo bond', [path('Wedge', polygon(pts), fill, fill, width)]);
    } else {
      const a = [n('x1'), n('y1')],
        b = [n('x2'), n('y2')];
      put('bond-' + i, 'bond', 'Bond', penLine(a, b, pen.ink, width, pen.id === 'sketch'));
    }
  }
  return graph;
}
