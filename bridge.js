import { viewerRecipe } from './source-state.js';
import { validateGraph } from './import-graph.js';

// A source may send only to the window that launched it, or to a new editor
// that it opened itself. No document, address or channel name goes into storage.
const sources = new WeakMap();
const origin = location.origin;
const ready = 'sci-vector:source-ready';
const target = 'sci-vector:studio';
const blocked = 'Allow pop-ups for this site and try again.';
const expired = 'Studio did not answer. Check the other tab before trying again.';

// Decide whether to offer a source-specific alternative before opening a tab.
// validateGraph is always authoritative at both ends of the transfer.
export function overBudget({ layers }) {
  let marks = 0, commands = 0;
  if (layers.length > 4000) return true;
  for (const layer of layers) {
    marks += layer.marks.length;
    for (const mark of layer.marks) commands += mark.ops?.length || 0;
    if (marks > 30000 || commands > 500000) return true;
  }
  return false;
}

export function launchSource(page, insert = false) {
  if (!/^(?:\.\/)?(?:crystals|chemistry|molecules|sections|moire|gallery|studies|index)\.html(?:\?[^#]*)?$/.test(page))
    throw Error('Unknown artwork source.');
  const tab = window.open(new URL(page, import.meta.url), '_blank');
  if (!tab) throw Error(blocked);
  sources.set(tab, { insert: Boolean(insert) });
  return tab;
}

export function reviseSource(recipe, token) {
  const saved = viewerRecipe(recipe);
  const tab = window.open(new URL(saved.app + '.html#revise', import.meta.url), '_blank');
  if (!tab) throw Error(blocked);
  sources.set(tab, { recipe:saved, token });
}

// Send the private source only to the tab created by reviseSource. Nothing
// from the source is encoded in the URL, local storage or a broadcast channel.
export async function sourceSettings(app) {
  if (location.hash !== '#revise' || !window.opener) return null;
  const { port1,port2 } = new MessageChannel();
  const result = new Promise((resolve,reject) => {
    const timer = setTimeout(() => { port1.close(); reject(Error(expired)); }, 15000);
    port1.onmessage = ({data}) => {
      clearTimeout(timer);
      port1.close();
      try {
        if (viewerRecipe(data).app !== app) throw Error('The source type changed.');
        resolve(data);
      } catch (error) { reject(error); }
    };
  });
  window.opener.postMessage('sci-vector:read-source',origin,[port2]);
  return result;
}

export function receiveArtwork(callback) {
  function connect(tab, { insert=false, token, recipe: original }, standalone) {
    const { port1, port2 } = new MessageChannel();
    port1.onmessage = async ({ data, ports: [reply] }) => {
      if (!reply) return;
      try {
        const { graph, source, widthMM, recipe } = data;
        if (recipe) viewerRecipe(recipe);
        if (token && original.app !== recipe?.app) throw Error('Source mismatch.');
        if (widthMM != null && ![89,183].includes(widthMM)) throw Error('Invalid publication width.');
        if (typeof source !== 'string' || !/^[A-Za-z][A-Za-z0-9 ._-]{0,63}$/.test(source))
          throw Error('Invalid artwork source.');
        await callback({ graph: validateGraph(graph), source, insert, widthMM, recipe, token });
        reply.postMessage(null);
      } catch (error) {
        reply.postMessage(error.message || 'Studio could not open the drawing.');
      } finally {
        reply.close();
        if (standalone) port1.close();
      }
    };
    tab.postMessage({ type: target, insert, standalone, revising: !!token }, origin, [port2]);
  }
  window.addEventListener('message', (e) => {
    if (e.origin !== origin || !sources.has(e.source)) return;
    const launch = sources.get(e.source);
    if (e.data === 'sci-vector:read-source' && launch.recipe && e.ports[0]) {
      e.ports[0].postMessage(launch.recipe);
      e.ports[0].close();
    }
    if (e.data === ready) connect(e.source, launch, false);
  });
  // The separate #receive=<UUID> route remains available to existing senders.
  if (location.hash === '#artwork' && window.opener) {
    history.replaceState(null, '', location.pathname + location.search);
    connect(window.opener, {}, true);
  }
}

function newEditor() {
  const tab = window.open(new URL('import.html#artwork', import.meta.url), '_blank');
  if (!tab) throw Error(blocked);
  return new Promise((resolve, reject) => {
    const timeout = setTimeout(() => {
      window.removeEventListener('message', listen);
      reject(Error(expired));
    }, 20000);
    function listen(e) {
      if (e.origin !== origin || e.source !== tab || e.data?.type !== target ||
          !e.data.standalone || !e.ports[0]) return;
      clearTimeout(timeout);
      window.removeEventListener('message', listen);
      resolve(e.ports[0]);
    }
    window.addEventListener('message', listen);
  });
}

function deliver(port, artwork) {
  return new Promise((resolve, reject) => {
    const { port1, port2 } = new MessageChannel();
    const timeout = setTimeout(() => {
      port1.close();
      reject(Error(expired));
    }, 30000);
    port1.onmessage = ({ data }) => {
      clearTimeout(timeout);
      port1.close();
      if (data) reject(Error(data));
      else resolve();
    };
    port.postMessage(artwork, [port2]);
  });
}

// Match the readiness of the native export controls, including redraws that
// finish while Studio is opening. Only take the snapshot on an explicit click.
export function studioAction({ button = document.getElementById('studio'), follow, artwork, report }) {
  let destination, busy = false;
  button.title = 'Open editable layers in a new Studio tab';
  const update = () => { button.disabled = busy || Boolean(follow?.disabled); };
  if (follow) new MutationObserver(update).observe(follow, { attributes: true, attributeFilter: ['disabled'] });
  update();
  if (window.opener) {
    window.addEventListener('message', (e) => {
      if (e.origin !== origin || e.source !== window.opener || e.data?.type !== target ||
          e.data.standalone || !e.ports[0]) return;
      destination = e.ports[0];
      button.title = 'Open editable layers in the original Studio tab';
      if (e.data.revising) {
        button.textContent = 'Update in Studio';
        button.title = 'Replace this object in its original position';
        button.classList.add('revise');
      } else if (e.data.insert) {
        button.textContent = 'Insert into Figure';
        button.title = 'Add editable layers to the figure in the original Studio tab';
        button.classList.add('insert');
      }
    });
    window.opener.postMessage(ready, origin);
  }
  async function send({ graph, source, widthMM, recipe }) {
    if (busy) return;
    busy = true;
    update();
    try {
      validateGraph(graph);
      if (destination && (!window.opener || window.opener.closed)) {
        destination.close();
        destination = null;
        button.classList.remove('insert','revise');
        button.textContent = 'Open in Studio';
        button.title = 'Open editable layers in a new Studio tab';
        throw Error('The original Studio tab closed. Choose Open in Studio to open a new copy.');
      }
      const port = destination || await newEditor();
      await deliver(port, { graph, source, widthMM, recipe });
      if (destination) window.opener?.focus();
      else port.close();
    } finally {
      busy = false;
      update();
    }
  }
  if (artwork) button.onclick = async () => {
    try {
      const drawing = artwork();
      if (!drawing) return;
      report('Sending editable layers to Studio…');
      await send(drawing);
      report(button.classList.contains('revise') ? 'Updated in Studio. Reopen there for another revision.' :
        button.classList.contains('insert') ? 'Layers inserted into your figure.' : 'Opened in Studio.');
    } catch (error) {
      report(error.message, true);
    }
  };
  return send;
}
