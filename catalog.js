import { loadDrawing } from './drawing.js';
import { validateGraph } from './import-graph.js';

let listing;
export async function catalog() {
  if (listing) return listing;
  const response = await fetch('./molecules/shelf.json');
  if (!response.ok) throw Error('Could not open the collection.');
  const { shelf, looks } = await response.json();
  const plates = [
    { id: 'paired', name: 'Nucleosome in two views', type: 'Plate' },
    { id: 'membrane', name: 'A vesicle above a bilayer', type: 'Schematic' },
    { id: 'leaf', name: 'Inside a leaf', type: 'Schematic' },
  ];
  listing = { entries: [...shelf, ...plates], looks };
  return listing;
}

// Only filenames from our published collection can be requested by a link.
export async function readPlate(id, style) {
  const { entries, looks } = await catalog();
  const item = entries.find((s) => s.id === id);
  if (!item) throw Error('Unknown drawing. Choose a plate from the gallery.');
  const look = item.look && (style || item.look);
  if (look && !looks.some(([k]) => k === look)) throw Error('Unknown drawing style.');
  const asset = look ? 'molecules/' + item.id.toLowerCase() + '-' + look : 'plates/' + item.id;
  const { graph, record, page } = await loadDrawing('./' + asset + '.svz');
  return { graph: validateGraph(graph), record, item, look, page };
}

export function plateAddress(id, look) {
  const query = new URLSearchParams({ plate: id });
  if (look) query.set('look', look);
  return '?' + query;
}
