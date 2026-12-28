// The key is only a view of the layer list. It never rewrites groups or export order.
import { graph as specimenGraph, outer, specimen, svg, vector } from './drawing.js';
import { blank, swatches } from './commands.js';
import { chartRow } from './table.js';
import { forDisplay } from './import-graph.js';

const exampleGroups = {
  'receptor-1': 0, 'receptor-2': 0, 'receptor-3': 0, 'receptor-4': 0, 'receptor-5': 0,
  shell: 1, rim: 1, rna: 2, lumen: 3,
};
const keyNames = ['Receptors', 'Lipid bilayer', 'RNA strand', 'Lumen'];

export function isSection(states) {
  return states.some(s => s.layer.id === 'sv-section-title') &&
    states.some(s => Object.hasOwn(exampleGroups, s.layer.id));
}

export function figureRows(states) {
  const groups = new Map();
  const section = isSection(states);
  states.forEach((s, i) => {
    const { id, role, label, marks } = s.layer;
    if (!marks.length || role === 'background' || role === 'ground' || ['paper', 'ground'].includes(id)) return;
    if (section && id.startsWith('sv-section-')) return;
    const part = section && Object.hasOwn(exampleGroups, id) ? exampleGroups[id] : null;
    const data = chartRow(s);
    const group = part !== null ? part : data || s.study || (s.batch ? 'batch:' + s.batch : 'layer:' + id);
    if (!groups.has(group)) groups.set(group, {
      title: part !== null ? keyNames[part] : data ? data.label
        : s.study?.recipe.kind === 'plot' ? s.study.recipe.heading + ' · axes'
        : ((s.study || s.batch) && s.source) || label || id,
      data,
      order: part ?? groups.size + (section ? 4 : 0),
      indices: [],
    });
    groups.get(group).indices.push(i);
  });
  const rows = [...groups.values()];
  // Put the artwork before ancillary text without changing the layer stack.
  if (!section) {
    const rank = row => {
      const first = states[row.indices[0]];
      return first.study || first.batch || first.layer.role === 'node' ? 0 : 1;
    };
    rows.sort((a, b) => rank(a) - rank(b));
    rows.forEach((row, i) => { row.order = i; });
  }
  for (const row of rows) {
    if (row.data) row.indices.sort((a, b) => Number(states[b].layer.role === 'data') - Number(states[a].layer.role === 'data'));
    row.letter = row.order < 26 ? String.fromCharCode(97 + row.order) : String(row.order + 1);
    if (section && row.order === 0)
      row.indices.sort((a, b) => states[a].layer.id.localeCompare(states[b].layer.id));
    if (section && row.order === 1)
      row.indices.sort((a, b) => Number(states[b].layer.id === 'rim') - Number(states[a].layer.id === 'rim'));
  }
  return rows;
}

export function thumbnail(layer, node) {
  const { x, y, w, h } = layer.frame;
  const pad = Math.max(1, w, h) * .06;
  const image = svg('svg', {
    viewBox: [x - pad, y - pad, w + 2 * pad, h + 2 * pad].join(' '),
    class: 'thumbnail', 'aria-hidden': 'true',
  });
  const group = node ? node.cloneNode(true)
    : vector(forDisplay({ w: 1, h: 1, title: '', layers: [layer] })).querySelector('g');
  for (const attr of ['id', 'transform', 'display', 'class', 'data-index', 'data-key']) group.removeAttribute(attr);
  image.append(group);
  return image;
}

// Build the editable starter from the same paths as the public vesicle study.
// Its lettering and leaders are ordinary graph marks, including in PowerPoint.
export async function sectionExample() {
  const source = await specimen();
  const scale = .83;
  const transforms = Object.fromEntries(source.layers.map(({ id, frame }) => [id, {
    ...blank(), hidden: id === 'paper', scale,
    x: 216 + (scale - 1) * (frame.x + frame.w / 2),
    y: -2 + (scale - 1) * (frame.y + frame.h / 2),
    color: id === 'receptor-2' ? swatches.blue : null,
  }]));
  const page = specimenGraph(source, transforms);
  page.w = 1600;
  page.h = 1000;
  const ink = '19283C', blue = '244BB8';
  const text = (words, x, y, w, size, family = 'sans', fill = ink, bold = false) => ({
    text: words, name: words, box: { x, y: y - .848 * size, w, h: size }, size, family, fill, bold,
  });
  function line(points, stroke = ink, width = 1.8) {
    const xs = points.map(p => p[0]), ys = points.map(p => p[1]);
    const x = Math.min(...xs), y = Math.min(...ys);
    return {
      name: 'Leader', fill: null, stroke, width,
      box: { x, y, w: Math.max(...xs) - x, h: Math.max(...ys) - y },
      ops: points.map((p, i) => [i ? 'L' : 'M', p]),
    };
  }
  function annotation(id, label, marks, owner = '') {
    page.layers.push({ id: 'sv-section-' + id, label, role: 'extra', owner, marks, frame: outer(marks) });
  }
  annotation('title', 'Figure title', [
    text('Fig. 1', 72, 96, 78, 34, 'serif', blue), line([[168, 84], [231, 84]], blue),
    text('The vesicle', 68, 172, 318, 68, 'serif', ink, true),
    text('A cutaway view', 71, 225, 242, 36, 'serif', '536071'),
  ]);
  annotation('note', 'Figure note', [text('Schematic illustration · Not to scale', 70, 942, 331, 21, 'sans', '626D78')]);
  const labels = [
    ['a', 'Receptors', 'receptor-2', 1268, 186, 1245, 1151, 1029, 147],
    ['b', 'Lipid bilayer', 'rim', 71, 477, 307, 394, 605, 399],
    ['c', 'RNA strand', 'rna', 1268, 398, 1245, 1151, 1032, 372],
    ['d', 'Lumen', 'lumen', 1268, 761, 1245, 1151, 1029, 542],
  ];
  for (const [letter, name, owner, x, y, start, bend, tx, ty] of labels) {
    const points = [[start, y - 11], [bend, y - 11], [tx, ty]];
    const dot = Array.from({ length: 16 }, (_, n) =>
      [tx + 6 * Math.cos(n * Math.PI / 8), ty + 6 * Math.sin(n * Math.PI / 8)]);
    const tip = line(dot, 'FFFEFA', 2.4);
    tip.fill = ink;
    tip.ops.push(['Z']);
    annotation(letter, name + ' label', [
      line(points, 'FFFEFA', 4.5), line(points), tip,
      text(letter, x, y, 21, 40, 'serif'), text(name, x + 42, y - 1, name.length * 14.8, 29.5),
    ], owner);
  }
  return page;
}
