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

// Always use the source coordinates. The camera and display radii have no physical units.
export function distance(atoms, a, b) {
  return Math.hypot(...minus(atoms[a].slice(2), atoms[b].slice(2)));
}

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
  function caption(id, text, x, y, color) {
    const w = (0.62 * text.length + 0.2) * 28;
    const cx = Math.max(w / 2 + 10, Math.min(graph.w - w / 2 - 10, x));
    const candidates = [0, -40, 40, -80, 80, -120, 120]
      .map((d) => y + d)
      .filter((c) => c >= 22 && c <= graph.h - 22);
    const cy =
      candidates.find((c) =>
        occupied.every(([a, b, r]) => Math.abs(a - cx) > (r + w) / 2 || Math.abs(b - c) > 36),
      ) ??
      candidates[0] ??
      Math.max(22, Math.min(graph.h - 22, y));
    occupied.push([cx, cy, w]);
    const plate = [
      [-1, -1],
      [1, -1],
      [1, 1],
      [-1, 1],
    ].map(([a, b]) => [cx + a * (w / 2 + 5), cy + b * 18]);
    layer(graph, id + '-back', 'label', text + ' · backing')(
      'Backing',
      polygon(plate),
      'FFFFFF',
      null,
      1,
      0.92,
    );
    lettering(layer(graph, id, 'label', text), 'Label', text, cx, cy, 28, color, 'sans', true);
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
    caption('reading-' + i, value, mean(0), mean(1) - 32, '962F10');
  });
}
