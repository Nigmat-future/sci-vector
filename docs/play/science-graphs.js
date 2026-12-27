// Reuse the crystal renderer's native graph paths, including cubic ellipses.
import { ellipse, layer, mix } from './crystal/looks.js';

const { PI, sin, cos, sqrt } = Math;
const round = (x) => Math.round(x * 1000) / 1000;
const point = (x, y) => [round(x), round(y)];
const line = (a, b) => [['M', a], ['L', b]];
const page = (title, w, h) => ({ format: 'sci-vector.graph/1', title, w, h, layers: [] });

function moire(recipe) {
  const { spacing, diameter } = recipe;
  const angle = recipe.angle ?? 360 / PI * Math.asin(spacing / (2 * recipe.period));
  const theta = angle * PI / 180;
  const period = recipe.period ?? (angle === 0 ? null : spacing / (2 * sin(theta / 2)));
  const twist = round(angle) + '°';
  const result = recipe.period ? 'Twist angle θ ≈ ' + twist :
    period === null ? 'Aligned · No finite period' : 'Theoretical period L ≈ ' + period.toFixed(3) + ' nm';
  const length = period ? 'L ≈ ' + period.toFixed(3) + ' nm' : 'Aligned';
  const graph = page('Moiré · ' + twist + ' · a = ' + spacing + ' nm · ' + length, 1000, 1000);
  // Work in lattice units. A circular crop is invariant under rotation, so
  // exactly the same sites sit on both sheets even at the edge of the field.
  const radius = diameter / (2 * spacing), scale = 470 / radius;
  const pitch = sqrt(3) / 2, rows = Math.floor(radius / pitch);
  const base = layer(graph, 'lower', 'node', 'Lower lattice · a = ' + spacing + ' nm');
  const top = layer(graph, 'upper', 'node', 'Upper lattice · ' + twist);
  const c = cos(theta), s = sin(theta), dot = scale * 0.282;
  for (let j = -rows; j <= rows; j++) {
    const y = j * pitch, half = sqrt(Math.max(0, radius ** 2 - y ** 2));
    const offset = Math.abs(j % 2) / 2;
    const fixed = [], turned = [];
    for (let x = Math.ceil(-half - offset - 1e-10) + offset; x <= half + 1e-10; x++) {
      fixed.push(...ellipse(500 + scale * x, 500 + scale * y, dot));
      turned.push(...ellipse(500 + scale * (c * x - s * y), 500 + scale * (s * x + c * y), dot));
    }
    if (!fixed.length) continue;
    const name = 'Lattice row ' + j;
    base(name, fixed, '15364D');
    top(name, turned, 'C84E24', null, 1, 0.83);
  }
  // A nearest maximum of the beat envelope is at 30° + θ/2 in page coordinates.
  const fits = period !== null && period / spacing + 0.6 < radius;
  if (fits) {
    const direction = PI / 6 + theta / 2, distance = scale * period / spacing;
    const end = point(500 + distance * cos(direction), 500 + distance * sin(direction));
    const ruler = layer(graph, 'period', 'extra', length);
    const path = [...line([500, 500], end), ...ellipse(500, 500, 10), ...ellipse(...end, 10)];
    ruler('Period halo', path, 'FFFFFF', 'FFFFFF', 12);
    ruler('Envelope period L', path, 'FFFFFF', '172439', 5);
  }
  const note = !period ? 'The two layers coincide.' : fits
    ? 'The line joins adjacent envelope maxima.' : 'One period from the centre extends beyond the marker area.';
  const caption = 'L = a / [2 sin(θ/2)]. ' + note + ' Two ideal triangular lattices. The circular crop is schematic.';
  return { graph, result, caption, geometry: { angle, period } };
}

// Split at the extrema. The editor includes Bézier handles in the selection
// box, so a single segment spanning an extremum would inflate the bounds.
function arc(x, y, rx, ry, start, end) {
  const at = (a, t = 0) => point(x + rx * (cos(a) - t * sin(a)), y + ry * (sin(a) + t * cos(a)));
  const path = [['M', at(start)]];
  const quadrant = PI / 2;
  let a = start;
  for (let i = Math.floor(start / quadrant) + 1; a < end; i++) {
    const b = Math.min(end, i * quadrant), k = 4 / 3 * Math.tan((b - a) / 4);
    path.push(['C', at(a, k), at(b, -k), at(b)]);
    a = b;
  }
  return path;
}

// Alternate invaginations from opposite sides. The matrix has one continuous
// boundary, so the space inside each fold joins the intermembrane space.
function matrixPath(x, y, rx, ry, folds, depth) {
  const at = (u, v) => point(x + u * rx, y + v * ry);
  const lobes = Array.from({ length: folds }, (_, i) => {
    const u = (i / (folds - 1) - 0.5) * 1.48;
    const side = i % 2 ? 1 : -1;
    const centre = side * Math.acos(u);
    const half = Math.min(0.095, 0.64 / folds) / sqrt(1 - u * u);
    return { u, side, centre, half };
  }).sort((a, b) => a.centre - b.centre);
  let start = -PI;
  const ops = [['M', at(-1, 0)]];
  for (const { u, side, centre, half } of lobes) {
    const a = centre - half, b = centre + half;
    ops.push(...arc(x, y, rx, ry, start, a).slice(1));
    const top = sin(centre), tip = top * (1 - 2 * depth / 100);
    const neck = (cos(a) - cos(b)) * 0.34;
    const edge = tip + side * Math.min(0.13, Math.abs(top - tip) * 0.32);
    const bend = u * 0.05, reach = edge - top;
    ops.push(
      ['C', at(u + neck * 0.6, top), at(u + neck * 0.5, top), at(u + neck * 0.54, top + reach * 0.2)],
      ['C', at(u + neck, top + reach * 0.62), at(u + neck - bend, edge - reach * 0.18), at(u + neck - bend, edge)],
      ['C', at(u + neck - bend, tip), at(u + neck * 0.45 - bend, tip), at(u - bend, tip)],
      ['C', at(u - neck * 0.45 - bend, tip), at(u - neck - bend, tip), at(u - neck - bend, edge)],
      ['C', at(u - neck - bend, edge - reach * 0.18), at(u - neck, top + reach * 0.62), at(u - neck * 0.54, top + reach * 0.2)],
      ['C', at(u - neck * 0.5, top), at(u - neck * 0.6, top), at(cos(b), sin(b))],
    );
    start = b;
  }
  return ops.concat(arc(x, y, rx, ry, start, PI).slice(1), [['Z']]);
}

function section(recipe) {
  const { material, cut, membrane, cargo, folds, depth } = recipe;
  const mito = recipe.kind === 'mitochondrion';
  const pearl = material === 'pearl', ink = material === 'ink';
  const title = mito ? 'Mitochondrion' : 'Vesicle';
  const graph = page(title + ' · schematic section', mito ? 1280 : 1000, mito ? 650 : 1000);
  const rx = graph.w * 0.46, ry = graph.h * 0.46;
  // Orthographic section of a sphere, stretched along x for the mitochondrion.
  // At height h the section radius is sqrt(1 − h²). Its projected rim is
  // tangent to the visible shell where the cutting plane meets the silhouette.
  const h = 1 - cut / 100, v = 0.7, u = sqrt(1 - v * v);
  const radius = sqrt(1 - h * h), x = graph.w / 2;
  const y = graph.h / 2 - ry * (1 - h * u - radius * v) / 2;
  const cy = y - ry * h * u, edge = y - ry * h / u;
  const rim = (r) => ellipse(x, cy, rx * r, ry * r * v);
  const main = mito ? 'D47245' : '298B95', dark = mito ? '632F30' : '153C56';
  const milk = 'FFFCF0', light = mix(main, milk, 0.78);
  const shell = layer(graph, 'shell', 'node', title + ' · outer surface');
  const steps = ink ? 1 : 32;
  for (let i = 0; i < steps; i++) {
    const t = i / steps, a = rx * (1 - 0.88 * t), b = ry * (1 - 0.88 * t);
    const sx = x - 0.34 * rx * t, sy = y - 0.29 * ry * t;
    if (edge >= sy + b) break;
    const angle = Math.asin(Math.max(-1, (edge - sy) / b));
    const path = arc(sx, sy, a, b, angle, PI - angle).concat([['Z']]);
    const shade = t < 0.45 ? mix(dark, main, 2.2 * t) : mix(main, light, (t - 0.45) * 1.8);
    shell('Shell tone', path, ink ? milk : shade, i ? null : dark, 3);
  }
  const side = Math.asin((edge - y) / ry);
  if (ink || pearl) {
    for (let i = 0; i < (ink ? 12 : 2); i++) {
      const r = 0.98 - i * 0.014;
      shell('Surface contour', arc(x, y, rx * r, ry * r, side + 0.36 + i * 0.055, PI * 0.53 - i * 0.06),
        null, ink ? dark : light, ink ? 1.5 : 4 - i * 2, 0.7);
    }
  }
  const wall = layer(graph, 'membrane', 'node', mito ? 'Outer membrane' : 'Membrane section');
  const inner = sqrt((1 - (mito ? 0.052 : membrane / 100)) ** 2 - h ** 2);
  wall('Membrane edge', rim(radius), ink ? milk : light, dark, 3.5);
  wall('Cut surface', rim(0.982 * radius), ink ? milk : mix(main, light, 0.6), pearl ? milk : main, 3);
  const inside = layer(graph, 'interior', 'node', mito ? 'Intermembrane space' : 'Lumen');
  const base = mito ? 'AF5430' : '367488', pale = mito ? 'F8B875' : 'D6F3EB';
  for (let i = 0; i < steps; i++) {
    const t = i / steps, r = inner * (1 - t * 0.8);
    const shade = mix(base, pale, 1 - (1 - t) ** 3);
    inside('Cavity tone', ellipse(x + rx * t * 0.18, cy + ry * v * t * 0.23, rx * r, ry * r * v),
      ink ? milk : shade, i ? null : dark, 3);
  }
  if (mito) {
    const matrix = layer(graph, 'matrix', 'node', 'Inner membrane · ' + folds + ' cristae');
    const path = matrixPath(x, cy, rx * inner * 0.89, ry * v * inner * 0.85, folds, depth);
    matrix('Matrix', path, ink ? milk : 'FFE7BC', dark, ink ? 5 : 12);
    if (!ink) matrix('Inner membrane', path, null, pearl ? 'FFCA79' : 'E79D56', 6);
    matrix('Matrix side', path, null, ink ? main : milk, 2);
  } else {
    // Symbols on the two cut edges illustrate the bilayer, without suggesting
    // that the number of visible head groups is a molecular measurement.
    const bilayer = layer(graph, 'bilayer', 'node', 'Lipid bilayer · schematic');
    const n = 88, r = Math.min(6, (radius - inner) * rx * 0.17);
    const heads = [], tails = [];
    for (let i = 0; i < n; i++) {
      const a = 2 * PI * i / n;
      const at = (s) => point(x + rx * s * cos(a), cy + ry * s * v * sin(a));
      const start = at(inner + r * 1.4 / rx), end = at(radius - r * 1.4 / rx);
      tails.push(...line(start, end));
      heads.push(...ellipse(...start, r, r * v), ...ellipse(...end, r, r * v));
    }
    bilayer('Lipid tails', tails, null, main, 2);
    bilayer('Head groups', heads, ink ? milk : light, dark, 1.6);
    if (cargo) {
      const particles = layer(graph, 'cargo', 'node', 'Cargo · ' + cargo + ' particles');
      for (let i = 0; i < cargo; i++) {
        const a = i * PI * (3 - sqrt(5));
        const distance = 0.77 * inner * sqrt((i + 0.3) / cargo);
        const px = x + rx * distance * cos(a), py = cy + ry * v * distance * sin(a);
        const size = rx * inner * (0.072 + 0.016 * sin(i * 3.7));
        const label = 'Cargo ' + (i + 1);
        if (!ink) particles(label + ' shadow', ellipse(px + size * 0.25, py + size * 0.48, size * 1.12, size * 0.82), dark, null, 1, 0.26);
        particles(label, ellipse(px, py, size), ink ? milk : 'B34F2C', '70352D', 2);
        if (!ink) particles(label + ' light', ellipse(px - size * 0.14, py - size * 0.18, size * 0.77), 'EF9252');
        if (pearl) particles(label + ' glint', ellipse(px - size * 0.35, py - size * 0.4, size * 0.27), 'FFDEA0');
      }
    }
  }
  const result = 'Schematic · ' + cut + '% cut depth';
  const caption = 'Depth runs from the surface to the centre. ' + (mito
    ? 'Fold depth is a fraction of the local matrix width.'
    : 'Membrane width is a fraction of the outer radius. Cargo symbols show the chosen count.');
  return { graph, result, caption };
}

export async function generate(recipe) {
  if (recipe.kind === 'plot') return (await import('./plot.js')).plot(recipe);
  if (recipe.kind === 'moire') return moire(recipe);
  if (recipe.kind === 'vesicle' || recipe.kind === 'mitochondrion') return section(recipe);
  const { structure } = await import('./science-structures.js');
  return structure(recipe);
}
