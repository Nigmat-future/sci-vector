import { loadDrawing } from './drawing.js';
import { about, rotate, times } from './turn.js';
import { ellipse, finishes, layer, mix, positions, render } from './crystal/looks.js';

const turn = ({ yaw, pitch }) => times(about([1, 0, 0], pitch), about([0, 1, 0], yaw));
const samples = new Map();

// Only the small, disconnected 3D backbone traces are needed from a shelf plate.
// Keep actual chain identifiers even when two subunits share a pigment.
async function backbone(pdb) {
  if (!samples.has(pdb)) {
    const url = new URL('./molecules/' + pdb.toLowerCase() + '-ribbon.svz', import.meta.url);
    const request = loadDrawing(url).then(({ trace, record, graph, parts }) => {
      if (record.pdb !== pdb) throw Error('Unexpected PDB record.');
      return { trace, record, parts, centre: [graph.w / 2, graph.h / 2] };
    });
    samples.set(pdb, request);
    request.catch(() => samples.delete(pdb));
  }
  return samples.get(pdb);
}

async function protein(recipe) {
  const { pdb, chain, style } = recipe;
  const { trace, record, parts, centre } = await backbone(pdb);
  const rotation = turn(recipe);
  const paths = trace.map(({ line, label }) => ({
    label, chain: label.split(', chain ')[1], points: rotate(line, rotation, centre),
  }));
  const coords = paths.flatMap((part) => part.points);
  const bounds = [0, 1, 2].map((axis) => {
    const values = coords.map((p) => p[axis]);
    return [Math.min(...values), Math.max(...values)];
  });
  const [[left, right], [top, bottom], [far, near]] = bounds;
  const scale = 1080 / Math.max(right - left, bottom - top);
  const project = (p) => p.slice(0, 2).map((v, i) =>
    Math.round((600 + (v - (bounds[i][0] + bounds[i][1]) / 2) * scale) * 1000) / 1000);
  const result = 'PDB ' + pdb + ' · Assembly ' + record.assembly;
  const graph = { format: 'sci-vector.graph/1', title: result + ' · Backbone ' + style, w: 1200, h: 1200, layers: [] };
  // Batch short sections by depth and chain so the front of a subunit can
  // pass over its neighbour while preserving editable native paths.
  const bands = Array.from({ length: 16 }, () => new Map());
  for (const part of paths) {
    for (let i = 1; i < part.points.length; i++) {
      const a = part.points[i - 1], b = part.points[i];
      const z = ((a[2] + b[2]) / 2 - far) / (near - far || 1);
      const band = bands[Math.round(15 * z)];
      if (!band.has(part.chain)) band.set(part.chain, { label: part.label, lines: [], beads: [] });
      const { lines, beads } = band.get(part.chain);
      lines.push(['M', project(a)], ['L', project(b)]);
      if (style === 'beads') {
        if (i === 1) beads.push(...ellipse(...project(a), 10));
        beads.push(...ellipse(...project(b), 10));
      }
    }
  }
  for (const [index, band] of bands.entries()) {
    const t = index / 15;
    for (const [id, { label, lines, beads }] of band) {
      const draw = layer(graph, 'chain-' + id + '-' + index, 'node', 'PDB ' + pdb + ' · ' + label + ' · depth ' + (index + 1));
      const base = chain === 'all' ? parts.find((p) => p.label === label).color : chain === id ? 'D55425' : 'B6C4CE';
      const color = mix(base, 'FFFFFF', 0.46 * (1 - t));
      const width = (style === 'tube' ? 24 : 8) * (0.72 + 0.28 * t);
      draw('Backbone edge', lines, null, mix(color, '0D2C40', 0.35), width + 3);
      draw('Backbone trace', lines, null, color, width);
      if (style === 'tube') draw('Tube highlight', lines, null, mix(color, 'FFF8E9', 0.34), width * 0.38);
      if (beads.length) draw('Trace points', beads, color, mix(color, '0D2C40', 0.45), 2);
    }
  }
  // Shelf traces contain ordered Cα positions, without author residue IDs.
  // Each of these three entries has one unsampled, continuous trace per chain.
  if (recipe.residue) {
    const chosen = paths.filter(part => chain === 'all' || part.chain === chain);
    const limit = Math.min(...chosen.map(part => part.points.length));
    if (recipe.residue > limit)
      throw Error('Choose an observed residue from 1 to ' + limit + ' for this chain selection.');
    for (const part of chosen) {
      const xy = project(part.points[recipe.residue - 1]);
      const name = 'Chain ' + part.chain + ' · observed residue ' + recipe.residue;
      const draw = layer(graph, 'residue-' + part.chain, 'node', name);
      draw('Cα marker', ellipse(...xy, 17), 'F4B238', '182F52', 4);
    }
  }
  const caption = 'Positions count observed Cα atoms from 1 in each chain. PDB numbering can differ. ' +
    'Bundled backbone traces only. Ligands and side chains are omitted. DOI ' + record.doi;
  return { graph, result, caption, source: 'https://www.rcsb.org/structure/' + pdb };
}

async function crystal(recipe) {
  const [{ examples }, { readBlocks }, { projectBlock }] = await Promise.all([
    import('./crystal/examples.js'), import('./crystal/cif.js'), import('./crystal/views.js'),
  ]);
  const [block] = readBlocks(examples[recipe.cod]);
  const model = projectBlock(block, recipe.hydrogen === 'show');
  const name = { molecule: 'Molecule', packing: 'Crystal packing', thermal: 'Thermal ellipsoids' }[recipe.view];
  const view = model.views.find((v) => v.name === name);
  const style = finishes.find((s) => s.id === recipe.style);
  const points = rotate(positions(view), turn(recipe), [0, 0]);
  const tags = block.tags, group = tags['_symmetry_space_group_name_h-m'];
  const result = model.source + ' · ' + group;
  const title = [model.name, result, name, model.doi].join(' · ');
  // Keep the CIF geometry and symmetry expansion. Omit inferred contacts.
  const focus = recipe.focus === 'all' ? '' : recipe.focus;
  const graph = render(view, style, { points, title, focus, clear: true, contacts: false, fit: 0.85 });
  graph.layers = graph.layers.filter((l) => l.marks.length);
  for (const l of graph.layers) l.label = model.source + ' · ' + l.label;
  const cell = ['a', 'b', 'c'].map((a) => tags['_cell_length_' + a]).join(', ');
  const beta = tags._cell_angle_beta;
  const note = view.shapes ? view.note + ' ' : '';
  const caption = 'a, b, c = ' + cell + ' Å. β = ' + beta + '°. ' + note +
    'Bond lengths in layer names use CIF coordinates. DOI ' + model.doi;
  return { graph, result, caption, source: 'https://www.crystallography.net/cod/' + recipe.cod + '.html' };
}

export function structure(recipe) {
  return recipe.kind === 'protein' ? protein(recipe) : crystal(recipe);
}
