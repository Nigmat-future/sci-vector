import { distance } from './measure.js';
import { layer, lettering, polygon } from '../crystal/looks.js';

const minus = (a, b) => a.map((x, i) => x - b[i]);
const dot = (a, b) => a.reduce((n, x, i) => n + x * b[i], 0);
const cross = ([a, b, c], [x, y, z]) => [b * z - c * y, c * x - a * z, a * y - b * x];
function unit(v) {
  const length = Math.hypot(...v);
  if (length < 1e-9) throw Error('Undefined angle for coincident or collinear sites.');
  return v.map((x) => x / length);
}
const degrees = (a) => (a * 180) / Math.PI;
const angle = (a, b) => degrees(Math.atan2(Math.hypot(...cross(a, b)), dot(a, b)));

export function measure(atoms, ids, digits = 2) {
  if (ids.length < 2 || ids.length > 4 || new Set(ids).size !== ids.length)
    throw Error('Select two, three or four different atoms in order.');
  const [a, b, c, d] = ids.map((i) => atoms[i].slice(2));
  if (!c) return distance(atoms, ids[0], ids[1]).toFixed(digits) + ' Å';
  const v = unit(minus(c, b));
  if (!d) return angle(unit(minus(a, b)), v).toFixed(1) + '°';
  const n = unit(cross(minus(b, a), v)),
    m = unit(cross(v, minus(d, c)));
  return degrees(Math.atan2(dot(cross(n, m), v), dot(n, m))).toFixed(1) + '°';
}

// Recognise only near-ideal angular patterns with one metal. Each opposite
// pair defines a missing edge of the corresponding square or octahedron.
export function geometry({ atoms, center, sphere }) {
  const ids = [...(sphere || [])].filter((i) => i !== center);
  if (![4, 6].includes(ids.length)) return null;
  const origin = atoms[center].slice(2);
  const rays = ids.map((i) => unit(minus(atoms[i].slice(2), origin)));
  const angles = rays.map((a) => rays.map((b) => angle(a, b)));
  const pairs = angles.flatMap((row, i) => row.slice(i + 1));
  if (ids.length === 4 && pairs.every((a) => Math.abs(a - 109.47) <= 16))
    return { name: 'Tetrahedral', faces: ids.map((i) => ids.filter((j) => j !== i)) };
  if (
    !pairs.every((a) => Math.abs(a - 90) <= 18 || a >= 160) ||
    angles.some((row) => row.filter((a) => a >= 160).length !== 1)
  )
    return null;
  const axes = angles
    .map((row, i) => [ids[i], ids[row.findIndex((a) => a >= 160)]])
    .filter(([a, b]) => a < b);
  if (ids.length === 4) {
    const [[a, c], [b, d]] = axes;
    return { name: 'Square planar', faces: [[a, b, c, d]] };
  }
  const faces = axes.reduce((all, axis) => all.flatMap((face) => axis.map((i) => [...face, i])), [[]]);
  return { name: 'Octahedral', faces };
}

export function annotate(graph, model, sites, edits) {
  const { labels, alpha, measures, poly } = edits;
  const at = new Map(model.ids.map((id, i) => [id, sites[i]]));
  const xy = (id) => at.get(id).slice(0, 2);
  for (const group of graph.layers) {
    if (!group.id.startsWith('site-')) continue;
    const id = model.ids[Number(group.id.slice(5)) - 1];
    if (alpha[id] != null) for (const mark of group.marks) mark.opacity *= alpha[id];
  }
  const shape = poly && geometry(model.spatial);
  if (shape && [...model.spatial.sphere].every((id) => at.has(id))) {
    const draw = layer(graph, 'coordination', 'geometry', shape.name + ' · approximate coordination');
    for (const face of shape.faces) {
      const pts = face.map(xy);
      draw('Coordination face', polygon(pts), '419AB6', null, 1, 0.18);
      draw('Coordination edges', polygon(pts), null, '3485A3', 3, 0.76);
    }
    graph.layers.splice(Number(graph.layers[0].id === 'paper'), 0, graph.layers.pop());
  }
  const occupied = [];
  function caption(id, text, x, y, color, reading = false) {
    const size = reading ? 42 : 32;
    const hw = (0.31 * text.length + 0.1) * size + 6, hh = 0.66 * size;
    // Search outwards from the bond centre. Give previous labels priority over atom halos.
    let best = Infinity, cx, cy;
    for (let radius = reading ? 48 : 0; radius <= 300 && best > radius; radius += 24) {
      const count = radius ? 16 : 1;
      for (let i = 0; i < count; i++) {
        const t = (i * Math.PI) / 8;
        const a = Math.max(hw + 5, Math.min(graph.w - hw - 5, x + radius * Math.sin(t)));
        const b = Math.max(hh + 5, Math.min(graph.h - hh - 5, y - radius * Math.cos(t)));
        let cost = Math.hypot(a - x, b - y);
        for (const [u, v, w, h] of occupied)
          if (Math.abs(a - u) < hw + w + 6 && Math.abs(b - v) < hh + h + 6) cost += 10000;
        for (const [u, v, r] of sites) {
          const dx = Math.max(0, Math.abs(a - u) - hw);
          const dy = Math.max(0, Math.abs(b - v) - hh);
          const clearance = r + (reading ? Math.max(14, r * 0.28) : 4);
          if (dx < clearance && dy < clearance)
            cost += 12 * Math.max(0, clearance - Math.hypot(dx, dy));
          if (cost >= best) break;
        }
        if (cost < best) {
          best = cost;
          cx = a;
          cy = b;
        }
      }
    }
    occupied.push([cx, cy, hw, hh]);
    const plate = [
      [cx - hw, cy - hh], [cx + hw, cy - hh],
      [cx + hw, cy + hh], [cx - hw, cy + hh],
    ];
    const draw = layer(graph, id + '-back', 'label', text + ' · backing');
    if (reading && (Math.abs(cx - x) > hw + 10 || Math.abs(cy - y) > hh + 10)) {
      const edge = Math.min(hw / Math.abs(cx - x), hh / Math.abs(cy - y));
      draw('Leader', [['M', [x, y]], ['L', [cx + edge * (x - cx), cy + edge * (y - cy)]]], null, color, 2);
    }
    draw('Backing', polygon(plate), 'FFFFFF', null, 1, 0.94);
    lettering(layer(graph, id, 'label', text), 'Label', text, cx, cy, size, color, 'sans', true);
  }
  for (const [id, [x, y, r]] of at)
    if (labels[id]) caption('atom-label-' + id, labels[id], x, y - r - 20, '142E45');
  measures.forEach((ids, i) => {
    if (!ids.every((id) => at.has(id))) return;
    const value = measure(model.spatial.atoms, ids, edits.digits);
    const name = ids.map((j) => model.spatial.atoms[j][0]).join('–') + ' · ' + value;
    const draw = layer(graph, 'measure-' + i, 'measurement', name);
    const points = ids.map(xy);
    const ops = [];
    points.slice(1).forEach(([x, y], j) => {
      const [u, v] = points[j],
        count = Math.max(1, Math.ceil(Math.hypot(x - u, y - v) / 19));
      const p = (t) => [u + ((x - u) * t) / count, v + ((y - v) * t) / count];
      for (let k = 0; k < count; k++) ops.push(['M', p(k)], ['L', p(k + 0.58)]);
    });
    if (ids.length === 3) {
      const [[a, b], [x, y], [c, d]] = points;
      const t = Math.atan2(b - y, a - x),
        s = Math.atan2(d - y, c - x) - t;
      const sweep = Math.atan2(Math.sin(s), Math.cos(s));
      const r = Math.min(80, Math.hypot(a - x, b - y) * 0.4, Math.hypot(c - x, d - y) * 0.4);
      for (let j = 0; j <= 24; j++) {
        const theta = t + (sweep * j) / 24;
        ops.push([j ? 'L' : 'M', [x + r * Math.cos(theta), y + r * Math.sin(theta)]]);
      }
    }
    draw('Guide', ops, null, 'FFFFFF', 7);
    draw('Guide', ops, null, 'A53915', 3.5);
    const mean = (axis) => points.reduce((s, p) => s + p[axis], 0) / points.length;
    caption('reading-' + i, value, mean(0), mean(1), '962F10', true);
  });
}
