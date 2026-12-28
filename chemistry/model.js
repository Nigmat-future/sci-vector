export { inspector } from './inspect.js';
export { plate } from './plate.js';
import { annotate } from './analysis.js';
import { finishes, positions, render, extra } from '../crystal/looks.js';
import { rotate, about, times } from '../crystal/projection.js';
import { metals } from './complexes.js';

const glass = {
  ...finishes[0],
  id: 'glass',
  name: 'Glass',
  page: 'E1F0F3',
  ink: '162F47',
  radius: 1.43,
  palette: { ...finishes[0].palette, C: '206697', N: '3B46CE', O: 'E34454', H: '99D6E1', rod: '6490A4' },
};
export const materials = [finishes[0], glass, finishes[10], ...finishes.slice(1, 10), finishes[11]];
const radii = {
  H: 1.2,
  B: 1.92,
  C: 1.7,
  N: 1.55,
  O: 1.52,
  F: 1.47,
  Si: 2.1,
  P: 1.8,
  S: 1.8,
  Cl: 1.75,
  Br: 1.85,
  I: 1.98,
};
const palette = { ...extra, B: 'C16C68', Si: '9F8466' };
for (const [element, [radius, color]] of Object.entries(metals)) {
  radii[element] = radius;
  palette[element] = color;
}
export const swatch = (f, e) => f.palette[e] || palette[e] || '6198A4';

const difference = (a, b) => a.map((n, i) => n - b[i]);
const dot = (a, b) => a.reduce((s, n, i) => s + n * b[i], 0);
const cross = ([a, b, c], [x, y, z]) => [b * z - c * y, c * x - a * z, a * y - b * x];
const unit = (a) => a.map((n) => n / Math.hypot(...a));
function furthest(points, from) {
  return points.reduce((best, p) =>
    Math.hypot(...difference(p, from)) > Math.hypot(...difference(best, from)) ? p : best,
  );
}

// Align the long axis with the sheet and bring the broad face into view.
// Cross products keep the camera right-handed, including for chiral compounds.
function frame(atoms) {
  const pts = atoms.filter((a) => a[1] !== 'H').map((a) => a.slice(2));
  if (pts.length < 2)
    return [
      [1, 0, 0],
      [0, 1, 0],
      [0, 0, 1],
    ];
  const origin = furthest(pts, pts[0]);
  const x = unit(difference(furthest(pts, origin), origin));
  const normal = pts.map((p) => cross(x, difference(p, origin)));
  let z = furthest(normal, [0, 0, 0]);
  if (Math.hypot(...z) < 0.01) z = cross(x, Math.abs(x[1]) < 0.8 ? [0, 1, 0] : [1, 0, 0]);
  z = unit(z);
  return [x, cross(z, x), z];
}

// Choose the initial camera only once, using all hydrogens even if they are later hidden.
// Penalise near-coincident projections, especially two obscured non-hydrogen atoms.
function camera(spatial) {
  const { atoms } = spatial;
  // Look across both cyclopentadienyl rings, using the ring centroid
  // and Fe to define the sandwich axis.
  if (spatial.edges.some((edge) => edge[2] === 'eta5')) {
    const ring = atoms.filter(([label, e]) => e === 'C' && !label.endsWith("'"));
    const centroid = [2, 3, 4].map((k) => ring.reduce((n, a) => n + a[k], 0) / ring.length);
    const y = unit(difference(centroid, atoms[spatial.center].slice(2)));
    const z = unit(cross(difference(ring[0].slice(2), centroid), y));
    const rings = positions({ atoms, rot: [cross(y, z), y, z] });
    return rotate(rings, times(about([0, 0, 1], -9), about([1, 0, 0], 32)), [0, 0]);
  }
  const base = positions({ atoms, rot: frame(atoms) });
  let best = Infinity,
    points;
  for (const pitch of [14, -14, 0, 32, -32, 53, -53, 77, -77]) {
    for (const yaw of [0, -17, 17, -34, 34]) {
      const turn = times(about([0, 0, 1], -9), times(about([0, 1, 0], yaw), about([1, 0, 0], pitch)));
      const pts = rotate(base, turn, [0, 0]);
      let score = 0.001 * (Math.abs(pitch - 14) + Math.abs(yaw));
      // Avoid projecting two metal contacts onto a single spoke.
      if (spatial.sphere) {
        const [cx, cy] = pts[spatial.center],
          angles = [];
        for (const i of spatial.sphere) {
          if (i === spatial.center) continue;
          const angle = Math.atan2(pts[i][1] - cy, pts[i][0] - cx);
          for (const a of angles) score += 120 * Math.max(0, Math.cos(a - angle) - 0.92);
          angles.push(angle);
        }
      }
      for (let i = 0; i < pts.length && score < best; i++) {
        const [x, y] = pts[i],
          h = atoms[i][1] === 'H';
        for (let j = 0; j < i; j++) {
          const d2 = (x - pts[j][0]) ** 2 + (y - pts[j][1]) ** 2;
          if (d2 > 1.33) continue;
          const hydrogens = Number(h) + Number(atoms[j][1] === 'H');
          const deficit = 1.15 - 0.17 * hydrogens - Math.sqrt(d2);
          const center = i === spatial.center || j === spatial.center;
          const shell = spatial.sphere?.has(i) && spatial.sphere.has(j);
          if (deficit > 0) score += (center ? 120 : shell ? 60 : [8, 3, 1][hydrogens]) * deficit ** 2;
        }
      }
      if (score < best) {
        best = score;
        points = pts;
      }
    }
  }
  return points;
}

export function prepareModel(spatial, hydrogen, shell = false, hidden = []) {
  const { atoms, edges } = spatial,
    indexes = new Map();
  spatial.points ??= camera(spatial);
  const hasHeavy = atoms.some((a) => a[1] !== 'H');
  const shown = atoms.filter((a, i) => {
    if (hidden.includes(i)) return false;
    if (shell && !spatial.sphere.has(i)) return false;
    if (!shell && a[1] === 'H' && !hydrogen && hasHeavy) return false;
    indexes.set(i, indexes.size);
    return true;
  });
  const links = [],
    bondIds = [];
  edges.forEach(([a, b, ...rest], i) => {
    if (!indexes.has(a) || !indexes.has(b)) return;
    bondIds.push(i);
    links.push([indexes.get(a), indexes.get(b), ...rest]);
  });
  return {
    ids: [...indexes.keys()],
    spatial,
    atoms: shown,
    edges: links,
    bondIds,
    points: [...indexes.keys()].map((i) => spatial.points[i]),
    hydrogen,
    shell,
    metalIndex: indexes.get(spatial.center),
  };
}

export function drawModel(
  model,
  material,
  { space = false, turn, title, clear, focus, edits, sites = [], mini = false },
) {
  const points = rotate(model.points, turn, [0, 0]);
  const style = space ? { ...material, radius: 1 } : material;
  const graph = render(space ? { ...model, edges: [] } : model, style, {
    points,
    focus,
    mini,
    title,
    clear,
    w: 1400,
    h: 920,
    fit: 0.935,
    scale: !space && model.edges.some((edge) => edge[2] === 'eta5') ? 0.84 : 1,
    radii: space ? radii : null,
    paint: palette,
    bondColor: edits?.bonds && model.bondIds.map((i) => edits.bonds[i]),
    atomColor: edits && model.ids.map((id) => edits.colors[id]),
    atomScale: edits && model.ids.map((id) => edits.radii[id]),
    onSite: (i, x, y, r) => {
      sites[i] = [x, y, r];
    },
  });
  if (edits) annotate(graph, model, sites, edits);
  return graph;
}
export function tile(material) {
  const sample = {
    name: 'C–N–O',
    atoms: [
      ['N', 'N'],
      ['O', 'O'],
      ['C', 'C'],
    ],
    edges: [
      [0, 1, 'single', 1.44],
      [0, 2, 'single', 1.45],
    ],
  };
  return render(sample, material, {
    w: 320,
    h: 182,
    points: [
      [0, 0.17, 0],
      [1.28, -0.52, -0.15],
      [-1.39, -0.1, 0.2],
    ],
    fit: 1.04,
  });
}
