// A separate page keeps remote providers out of the offline editor's policy.
import { installAssistant } from './assistant.js';
import { vector } from './drawing.js';
import { forDisplay, validateGraph, validText } from './import-graph.js';

const $ = (id) => document.getElementById(id);

function proposal(tools, edits) {
  const graph = tools.exported();
  const changes = new Map(edits.map((e) => [e.id, e]));
  let changed = false;
  const layers = graph.layers.map((layer) => {
    const edit = changes.get(layer.id);
    if (!edit) return layer;
    let label = layer.label, i = 0;
    const paths = layer.marks.some((m) => !m.text);
    const marks = layer.marks.map((m) => {
      const next = { ...m };
      if (edit.color && (!paths || !m.text)) {
        for (const key of ['fill', 'stroke']) if (m[key]) next[key] = edit.color;
      }
      if (edit.labels && m.text) {
        next.text = edit.labels[i++];
        if (!validText(next.text)) throw Error('Invalid label.');
        if (label === m.text) label = next.text;
        if (next.text !== m.text) {
          const ctx = document.createElement('canvas').getContext('2d');
          ctx.font = (m.bold ? 'bold ' : '') + m.size + 'px ' + (m.family === 'serif' ? 'serif' : 'sans-serif');
          next.size = m.size * Math.min(1, m.box.w / Math.max(1, ctx.measureText(next.text).width));
        }
      }
      if (m.fill !== next.fill || m.stroke !== next.stroke || m.text !== next.text) changed = true;
      return next;
    });
    return { ...layer, label, marks };
  });
  if (!changed) throw Error('The proposed edit leaves the figure unchanged.');
  const result = validateGraph({ ...graph, layers });
  return { render: () => vector(forDisplay(result)), apply: () => tools.apply(result, edits[0].id) };
}


async function start() {
  const response = await fetch('./import.html');
  if (!response.ok) throw Error('Could not open the figure editor.');
  const template = new DOMParser().parseFromString(await response.text(), 'text/html');
  document.body.replaceChildren(...template.body.children);
  $('mode').textContent = 'No autosave';
  $('notice').textContent = 'Open a Studio graph or CSV / TSV file. Private projects open in the local editor.';
  $('file').accept = '.json,application/json,.csv,.tsv';
  $('file').setAttribute('aria-label', 'Studio graph or data table');
  $('privacy').textContent = 'No autosave. Check shared data before sending an AI request.';
  $('opt-in').textContent = 'Use the local editor ↗';
  $('opt-in').href = 'import.html';
  const trigger = document.createElement('button');
  trigger.id = 'ai-edit';
  trigger.textContent = 'AI edit';
  trigger.setAttribute('aria-haspopup', 'dialog');
  trigger.type = 'button';
  $('ai-setup').replaceWith(trigger);
  const { modelTools } = await import('./import.js');
  const tools = modelTools();
  const open = bindAssistant(tools);
}

function bindAssistant(tools) {
  const describe = () => {
    const { w, h, title, layers } = tools.exported();
    return {
      kind: 'study', title, width: w, height: h, selected: tools.selected(),
      layers: layers.filter((l) => l.marks.length).map((l) => {
        const art = l.marks.find((m) => !m.text) || l.marks[0];
        const { x, y, w, h } = l.frame;
        return { id: l.id, label: l.label || l.id, color: '#' + (art.fill || art.stroke),
          bounds: [x, y, w, h].map(Math.round), labels: l.marks.filter((m) => m.text).map((m) => m.text) };
      }),
    };
  };
  return installAssistant({
    begin: () => {}, describe, render: () => vector(forDisplay(tools.exported())),
    instruction: () => tools.instruction(),
    prepare: (edits) => proposal(tools, edits),
  });
}


// Open only at the Studio user's request. The local editor retains the graph,
// history and project. The provider and pairing clients run in this document.
if (location.hash === '#edit-panel' && window.frameElement?.id === 'model-frame') {
  document.documentElement.classList.add('inside-studio');
  const trigger = document.createElement('button');
  trigger.id = 'ai-edit';
  trigger.hidden = true;
  document.body.replaceChildren(trigger);
  window.bindStudio = (tools, done) => {
    const open = bindAssistant(tools);
    $('assistant').addEventListener('close', done);
    return () => open();
  };
} else start().catch((e) => { document.body.textContent = e.message; });
