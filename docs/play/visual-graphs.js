import { ellipse, layer, lettering, polygon } from './crystal/looks.js';

const format = 'sci-vector.graph/1';

// The fixed section plates are Studio's own SVG exports. Decode their absolute
// commands, metadata and centred live text, never a user-supplied SVG document.
function sectionPath(d) {
  const ops = [];
  for (const [, command, values] of d.matchAll(/([MLCZ])([^MLCZ]*)/g)) {
    const op = [command];
    const points = values.trim().split(/\s+/);
    for (let i = 0; i + 1 < points.length; i += 2) op.push([Number(points[i]), Number(points[i + 1])]);
    ops.push(op);
  }
  return ops;
}

export function sectionGraph(chunks, finish) {
  const svg = new DOMParser().parseFromString(chunks.join(''), 'image/svg+xml').documentElement;
  if (svg.localName !== 'svg') throw Error('Could not read the section plate.');
  const [, , w, h] = svg.getAttribute('viewBox').split(' ').map(Number);
  const title = svg.querySelector('title').textContent + ' · ' + finish;
  const graph = { format, w, h, title, layers: [] };
  for (const g of svg.querySelectorAll('g')) {
    const draw = layer(graph, g.id, g.getAttribute('ph-role'), g.getAttribute('ph-label'));
    for (const node of g.children) {
      const attr = (key) => node.getAttribute(key);
      const color = (key) => attr(key)?.startsWith('#') ? attr(key).slice(1) : null;
      const name = attr('data-sv-part');
      if (node.localName === 'path') {
        draw(name, sectionPath(attr('d')), color('fill'), color('stroke'),
          Number(attr('stroke-width') ?? 1), Number(attr('opacity') ?? 1));
      } else if (node.localName === 'text') {
        const size = Number(attr('font-size'));
        lettering(draw, name, node.textContent, Number(attr('x')), Number(attr('y')) - .348 * size,
          size, color('fill'), attr('font-family') === 'Georgia' ? 'serif' : 'sans', attr('font-weight') === '700');
      } else throw Error('Unsupported section artwork.');
      if (attr('ph-owner')) draw.group.marks.at(-1).owner = attr('ph-owner');
    }
    const [x, y, width, height] = g.getAttribute('data-sv-frame').split(' ').map(Number);
    draw.group.frame = { x, y, w: width, h: height };
    draw.group.plane = Number(g.getAttribute('data-sv-plane'));
  }
  return graph;
}

// The graph format has no clip paths. Intersect each boundary dot with the
// circular aperture using cubic arcs, so its edge survives a transparent export.
function clippedDot(x, y, r, cx, cy, radius) {
  const d = Math.hypot(x - cx, y - cy);
  if (d >= radius + r) return [];
  if (d <= radius - r) return ellipse(x, y, r);
  const ops = [];
  const angle = Math.atan2(y - cy, x - cx);
  function arc(a, b, size, mid, other) {
    const half = Math.acos((d * d + size * size - other * other) / (2 * d * size));
    const count = Math.ceil(4 * half / Math.PI);
    const step = 2 * half / count, k = 4 / 3 * Math.tan(step / 4);
    const at = (t, slope = 0) => [
      a + size * (Math.cos(t) - slope * Math.sin(t)),
      b + size * (Math.sin(t) + slope * Math.cos(t)),
    ];
    if (!ops.length) ops.push(['M', at(mid - half)]);
    for (let i = 0; i < count; i++) {
      const t = mid - half + i * step;
      ops.push(['C', at(t, k), at(t + step, -k), at(t + step)]);
    }
  }
  arc(x, y, r, angle + Math.PI, radius);
  arc(cx, cy, radius, angle, r);
  ops.push(['Z']);
  return ops;
}

export function moireGraph(model, degrees, visible, plate) {
  const twist = degrees.toFixed(1) + '°';
  const title = 'Moiré · ' + plate.getAttribute('aria-label') + ' · equal spacing';
  const graph = { format, title, w: 1560, h: 1000, layers: [] };
  const paper = 'F8F6ED', ink = model.lower;
  // The public viewBox is -25 -25 78 50. Use 20 drawing units per dot spacing.
  const unit = 20, centre = 25 * unit, cx = 63 * unit, cy = 23 * unit, radius = 12 * unit;
  const ground = layer(graph, 'paper', 'ground', 'Paper');
  ground('Ground', polygon([[0, 0], [graph.w, 0], [graph.w, graph.h], [0, graph.h]]), paper);
  function lattice(id, detail) {
    if (visible !== 'both' && visible !== id) return;
    const upper = id === 'upper';
    const angle = upper ? degrees * Math.PI / 180 : 0;
    const scale = detail ? 4 * unit : unit;
    const label = upper ? 'Upper lattice · ' + twist : 'Lower lattice · 0°';
    const draw = layer(graph, detail ? 'detail-' + id : id, 'node', (detail ? '4× ' : '') + label);
    for (const [y, half] of model.rows) {
      const ops = [];
      for (let x = -half; x <= half; x++) {
        const dx = scale * (x * Math.cos(angle) - y * Math.sin(angle));
        const dy = scale * (x * Math.sin(angle) + y * Math.cos(angle));
        const r = model.dot * scale;
        ops.push(...(detail ? clippedDot(cx + dx, cy + dy, r, cx, cy, radius)
          : ellipse(centre + dx, centre + dy, r)));
      }
      if (ops.length) draw('Row ' + y.toFixed(3), ops, model[id], null, 1, upper ? model.opacity : 1);
    }
  }
  lattice('lower', false);
  lattice('upper', false);
  // Copy the actual scale marker. It is absent for a single lattice, at zero
  // twist and when the envelope spacing is too large for the field.
  const ruler = plate.querySelector('.moire-ruler');
  if (ruler.getAttribute('display') !== 'none') {
    const [a, b] = [...ruler.querySelectorAll(':scope > circle')].map((dot) =>
      ['cx', 'cy'].map((key) => centre + unit * Number(dot.getAttribute(key))));
    const draw = layer(graph, 'ruler', 'extra', 'Envelope spacing L');
    const line = [['M', a], ['L', b]];
    draw('Halo', line, null, paper, .53 * unit);
    draw('Envelope length', line, null, ink, .24 * unit);
    for (const p of [a, b]) draw('Maximum', ellipse(...p, .56 * unit), ink, paper, .22 * unit);
    const x = (a[0] + b[0]) / 2 - 2 * unit, y = (a[1] + b[1]) / 2;
    draw('Backing', ellipse(x, y, 1.46 * unit), paper);
    lettering(draw, 'Length symbol', 'L', x, y, 2.35 * unit, ink, 'serif', true);
  }
  const guide = layer(graph, 'field', 'extra', 'Observation field');
  const leader = [['M', [centre + 60, centre]], ['L', [960, centre]], ['L', [cx - radius, cy]]];
  for (const [stroke, width] of [[paper, .53], [ink, .17]]) {
    guide('Leader', leader, null, stroke, width * unit);
    guide('Field', ellipse(centre, centre, 3 * unit), null, stroke, width * unit);
  }
  lattice('lower', true);
  lattice('upper', true);
  layer(graph, 'aperture', 'extra', 'Detail boundary')('Ring', ellipse(cx, cy, radius), null, ink, .17 * unit);
  const caption = layer(graph, 'caption', 'label', 'Detail magnification');
  lettering(caption, 'Magnification', '4× detail', cx, cy + 15.34 * unit, 1.9 * unit, ink);
  return graph;
}
