import { fit } from '../arrange.js';
import { layer, lettering, polygon } from '../crystal/looks.js';

// At 10 graph units/mm the captions have the same physical size on both sheets.
export function plate(panels, width, title, clear) {
  const w = width * 10,
    cols = width === 89 ? 1 : 2;
  const rows = Math.ceil(panels.length / cols);
  const cell = (w - 40) / cols,
    height = 580,
    h = rows * height + 40;
  const graph = { format: 'sci-vector.graph/1', title, w, h, layers: [] };
  if (!clear)
    layer(
      graph,
      'paper',
      'ground',
      'Plate paper',
    )(
      'Page',
      polygon([
        [0, 0],
        [w, 0],
        [w, h],
        [0, h],
      ]),
      'FFFFFF',
    );
  panels.forEach(([label, art], i) => {
    const letter = String.fromCharCode(65 + i);
    const x = 20 + (i % cols) * cell,
      y = 20 + Math.floor(i / cols) * height;
    const layers = fit(
      art.layers,
      { x: 0, y: 0, w: art.w, h: art.h },
      { x: x + 10, y: y + 53, w: cell - 20, h: height - 66 },
    );
    for (const part of layers) {
      part.id = letter + '-' + part.id;
      part.label = letter + ' · ' + part.label;
      graph.layers.push(part);
    }
    const text = letter + '   ' + label;
    lettering(
      layer(graph, letter + '-caption', 'label', text),
      'Panel title',
      text,
      x + 16 + (0.62 * text.length + 0.2) * 14,
      y + 27,
      28,
      '152F45',
      'sans',
      true,
    );
  });
  return graph;
}
