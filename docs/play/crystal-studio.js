import { mount } from './crystal/viewer.js';
import { overBudget, studioAction, sourceSettings } from './bridge.js';

// Large packing views can exceed the editor's layer limit. Keep paint order,
// site labels, bond identities and every cell edge when batching adjacent layers.
function batch(layers) {
  if (layers.length <= 4000) return layers;
  const groups = [layers[0]];
  const count = Math.ceil((layers.length - 1) / 3999);
  for (let i = 1; i < layers.length; i += count) {
    const items = layers.slice(i, i + count);
    const marks = items.flatMap((l) => l.marks.map((m) => ({ ...m, name: l.label + ' · ' + m.name })));
    const boxes = items.map((l) => l.frame);
    const x = Math.min(...boxes.map((b) => b.x)), y = Math.min(...boxes.map((b) => b.y));
    const w = Math.max(...boxes.map((b) => b.x + b.w)) - x;
    const h = Math.max(...boxes.map((b) => b.y + b.h)) - y;
    groups.push({
      id: 'packing-' + i, role: 'node', label: items.map((l) => l.label).join(' / '),
      frame: { x, y, w, h }, marks,
    });
  }
  return groups;
}

export function crystalArtwork(graph) {
  if (!overBudget(graph)) return { graph, source: 'Crystals' };
  const grouped = { ...graph, layers: batch(graph.layers) };
  if (!overBudget(grouped)) {
    if (!confirm('This view has more than 4,000 layers. Group adjacent layers in paint order? ' +
        'All paths and labels will be kept, but some sites and bonds will move together.')) return;
    return { graph: grouped, source: 'Crystals - grouped' };
  }
  // Remove surface decoration only. Keep thermal ellipsoids, their axes,
  // contact patterns, selected-site markers, labels and the entire projection.
  const cosmetic = /^(Light \d+|Refracted light|Highlight|Window|Specular|Gleam|Glaze|Reflected light|Dome|Aura|Dot screen|Hatched curvature|Meridians|Bright side|Reflection)$/;
  const layers = graph.layers.map((layer) => {
    const marks = layer.marks.filter((m) => !cosmetic.test(m.name.replace(/^(?:site|link)-\d+ · /, '')));
    return marks.length ? { ...layer, marks } : layer;
  });
  const reduced = { ...graph, title: graph.title + ' · Simplified finish', layers: batch(layers) };
  if (overBudget(reduced)) throw Error('This view is too large even without shading. Choose a smaller view or export the full graph.');
  if (!confirm('This crystal exceeds the Studio limit. Send a simplified finish? ' +
      'Sites and bonds keep their positions. Some shading and surface patterns are omitted, ' +
      'and adjacent layers may be grouped. Export retains the full view.')) return;
  return { graph: reduced, source: 'Crystals - simplified' };
}

const saved = await sourceSettings('crystals');
export function mountCrystal(host, options) {
  let sending = false;
  const snapshot = mount(host, {
    ...options,
    initial: saved?.cif, settings: saved?.settings,
    async download(graph, ...args) {
      if (!sending) return (await import('./files.js')).downloadFile(graph, ...args);
      const artwork = crystalArtwork(graph);
      if (!artwork) throw Error('Studio transfer cancelled. The full drawing is unchanged.');
      const recipe = {kind:'viewer',app:'crystals',...snapshot()};
      await send({...artwork, recipe, widthMM:recipe.settings.linked?.width});
      return 'editable layers to Studio.';
    },
  });
  const root = host.shadowRoot;
  const style = document.createElement('link');
  style.rel = 'stylesheet';
  style.href = new URL('bridge.css', import.meta.url);
  root.append(style);
  const button = document.createElement('button');
  button.type = 'button';
  button.id = 'studio';
  button.textContent = 'Open in Studio';
  button.setAttribute('aria-description','The private project includes this entire CIF.');
  root.querySelector('.heading').append(button);
  const send = studioAction({ button });
  // The shared viewer owns rotation, comparison, linked views and pending
  // redraws. Its JSON action delivers the current full graph synchronously.
  button.onclick = () => {
    sending = true;
    try { root.querySelector('[data-fmt=json]').click(); }
    finally { sending = false; }
  };
}
