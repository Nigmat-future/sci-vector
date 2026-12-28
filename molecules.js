import { loadDrawing, vector, dye, outer } from './drawing.js';
import { overBudget, studioAction, sourceSettings } from './bridge.js';
import { downloadFile } from './files.js';
import { swatches } from './commands.js';
import { still, times, about, forEngine, sketch } from './turn.js';

const $ = (id) => document.getElementById(id);
const tones = ['ink', 'blue', 'teal', 'vermilion', 'amber', 'purple'];
const pdb = /^[0-9][A-Z0-9]{3}$/;
const uniprot = /^([OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9]([A-Z][A-Z0-9]{2}[0-9]){1,2})$/;
const drawings = new Map();
const saved = await sourceSettings('molecules');
const incoming = new URLSearchParams(saved?.parts ?? location.hash.slice(1));
let restoreLink;
// Large graphs contain thousands of curves. Keep a few recent views, not every
// structure visited during a session.
function remember(key, drawing) {
  drawings.set(key, drawing);
  if (drawings.size > 5) drawings.delete(drawings.keys().next().value);
}
let latest = 0, opening;
let shelf, looks, now, selected, worker, busy, queued;
let spotlight = false;
let turning = still;

const status = (text, error = false) => {
  $('status').textContent = text;
  $('status').classList.toggle('error', error);
};
const press = (el, on) => el.setAttribute('aria-pressed', String(on));
const dim = (hex) => 0.3 * parseInt(hex.slice(0, 2), 16) + 0.59 * parseInt(hex.slice(2, 4), 16) + 0.11 * parseInt(hex.slice(4), 16) < 122;
const megabytes = (n) => (n / 1048576).toFixed(n < 1e7 ? 1 : 0);
const same = (turn) => turn.every((v, i) => Math.abs(v - still[i]) < 1e-6);

// One row per subject and pigment. Chains drawn alike share a row, so two copies
// of a histone change together and four coloured channel subunits stay separate.
const subject = (label) => label.replace(/, chain .*$/, '');
function group(drawing, flat) {
  const rows = new Map(),
    names = new Map();
  for (const { label, color, shown } of drawing.parts) {
    const name = subject(label),
      key = flat ? name + color : name;
    if (!rows.has(key)) rows.set(key, { name, color, labels: [], shown: 0 });
    rows.get(key).labels.push(label);
    rows.get(key).shown += shown;
    names.set(name, (names.get(name) || new Set()).add(key));
  }
  const owner = new Map();
  for (const [key, row] of rows) {
    const alone = names.get(row.name).size === 1;
    row.title = alone ? row.name : row.labels.length > 1 ? row.name + ', ' + row.shown + ' chains' : row.labels[0];
    for (const label of row.labels) owner.set(label, key);
    if (!owner.has(row.name)) owner.set(row.name, key);
  }
  return { rows, owner };
}
function collect(drawing, look) {
  // Darkfield names a subject in each section but not the chain.
  const { rows, owner } = group(drawing, look !== 'darkfield');
  const parts = new Map();
  const find = (layer, mark) => {
    if (layer.role !== 'node') return null;
    const label = layer.id.startsWith('section-') ? mark.name.replace(/^[^,]+, /, '') : layer.label;
    return owner.get(label) ?? owner.get(subject(label)) ?? null;
  };
  for (const layer of drawing.graph.layers)
    for (const mark of layer.marks) {
      const key = find(layer, mark);
      if (!key) continue;
      if (!parts.has(key)) parts.set(key, { ...rows.get(key), inks: new Map() });
      const { inks } = parts.get(key);
      // Lines carry the colour on a dark ground. Paper and highlights never do.
      const ink = look === 'darkfield' ? mark.stroke : mark.fill || mark.stroke;
      if (ink && !/^F[4-F]F[4-F]/.test(ink)) inks.set(ink, (inks.get(ink) || 0) + 1);
    }
  // A flat drawing uses three tones of one pigment. Start from the one nearest to it.
  const rgb = (hex) => [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const gap = (a, b) => Math.hypot(...rgb(a).map((v, i) => v - rgb(b)[i]));
  for (const part of parts.values())
    part.base = [...part.inks.keys()].sort((a, b) => gap(a, part.color) - gap(b, part.color))[0] || part.color;
  return { parts, partOf: find, owner: ({ label }) => owner.get(label) };
}
const colourOf = (key) => now.colours[key] || now.parts.get(key)?.base || '8C95A3';

// The spotlight follows the selection. Without one it falls on the featured parts.
function lit() {
  if (!spotlight) return null;
  const keys = selected ? [selected] : now.drawing.accent.map((label) => now.owner({ label })).filter((key) => now.parts.has(key));
  return keys.length ? new Set(keys) : now.parts.size === 1 ? new Set(now.parts.keys()) : null;
}
function painted() {
  const graph = structuredClone(now.drawing.graph),
    focus = lit();
  for (const layer of graph.layers)
    for (const mark of layer.marks) {
      const name = now.partOf(layer, mark),
        target = now.colours[name];
      if (focus && name && !(target && focus.has(name))) {
        for (const side of ['fill', 'stroke'])
          mark[side] = now.drawing.spotlight[mark[side]]?.[+focus.has(name)] ?? mark[side];
        continue;
      }
      if (!target) continue;
      const { base } = now.parts.get(name);
      mark.fill = dye(mark.fill, base, target);
      mark.stroke = dye(mark.stroke, base, target);
    }
  return graph;
}
function studioView() {
  if (!same(turning) || [opening, busy?.ticket, queued?.ticket].includes(latest))
    throw Error('Finish drawing this view first, or press Esc to return to the last drawing.');
  const source = (now.id.length === 4 ? 'PDB ' : 'AlphaFold prediction ') + now.id;
  const recipe = {kind:'viewer',app:'molecules',query:location.search,parts:location.hash.slice(1)};
  const { graph, trace, record } = now.drawing;
  const title = [graph.title, source, now.look, record.doi].filter(Boolean).join(' · ');
  if (!overBudget(graph)) return { graph: { ...painted(), title }, source, recipe };
  // The same sampled centre lines as the local turn preview, in this view's coordinates.
  if (!confirm('This drawing exceeds the Studio limit. Send a sampled backbone only? ' +
      'It omits surfaces, atomic detail, depth shading and Spotlight. Use Export for the full drawing.')) return;
  const layers = trace.filter((part) => part.line.length > 1).map((part, i) => {
    const ops = part.line.map(([x, y], j) => [j ? 'L' : 'M', [x, y]]);
    const box = outer(part.line.map(([x, y]) => ({ box: { x, y, w: 0, h: 0 } })));
    const stroke = now.colours[now.owner(part)] || part.color;
    const mark = { name: 'Sampled backbone', box, fill: null, width: 3, stroke, ops };
    return { id: 'trace-' + i, role: 'node', label: part.label, frame: box, marks: [mark] };
  });
  return {
    graph: { ...graph, title: title + ' · Sampled backbone only', layers },
    source: source + ' - backbone only', recipe,
  };
}
studioAction({ follow: $('export'), report: status, artwork: studioView });
function paint() {
  const art = vector(painted());
  art.setAttribute('role', 'img');
  art.querySelector('title').remove();
  art.setAttribute('aria-label', now.title + ', ' + now.look + ' drawing');
  const layers = now.drawing.graph.layers;
  [...art.querySelectorAll('g')].forEach((g, i) => {
    g.removeAttribute('id');
    g.removeAttribute('aria-label');
    [...g.children].forEach((path, j) => {
      const name = now.partOf(layers[i], layers[i].marks[j]);
      if (name) path.dataset.part = name;
      else path.style.pointerEvents = 'none';
    });
  });
  $('art').replaceChildren(art);
  focus();
}
function focus() {
  $('art').classList.toggle('faint', Boolean(selected) && !spotlight);
  for (const path of $('art').querySelectorAll('[data-part]'))
    path.classList.toggle('chosen', path.dataset.part === selected);
  for (const row of $('parts').children) {
    press(row, row.dataset.part === selected);
    row.style.setProperty('--tone', '#' + colourOf(row.dataset.part));
  }
  $('inks').inert = !selected;
  $('inks').style.opacity = selected ? 1 : 0.35;
  $('reset').disabled = !Object.keys(now.colours).length;
  address();
}
function choose(name) {
  selected = name === selected ? null : name;
  if (spotlight) paint();
  else focus();
  if (selected) status(now.parts.get(selected).title + ' selected. Pick a colour below.');
  else status('Select a part to change its colour.');
}

function heading(text) {
  // Most deposited titles are in capitals. Keep mixed-case ones as written.
  const t = text.trim();
  return /[a-z]/.test(t) ? t : t[0] + t.slice(1).toLowerCase();
}
function address() {
  const q = new URLSearchParams({ id: now.id, look: now.look });
  if (!same(now.turn)) q.set('turn', now.turn.map((v) => v.toFixed(4)).join(','));
  // Edits travel in the fragment. A host only needs the public entry and view.
  const edits = new URLSearchParams();
  if (spotlight) edits.set('focus', '1');
  // Use part identities rather than row offsets. A different ordering must never recolour a neighbour.
  if (selected) edits.set('selected', selected);
  for (const key of now.parts.keys())
    if (Object.hasOwn(now.colours, key)) edits.set('ink.' + key, now.colours[key]);
  history.replaceState(null, '', '?' + q + (edits.size ? '#' + edits : ''));
}
function show(drawing, { id, look, turn, name, colours = {} }) {
  const { record } = drawing;
  look = record.look || look;
  now = { drawing, id, look, turn, name, colours, title: name || heading(record.title || id) };
  Object.assign(now, collect(drawing, look));
  if (restoreLink?.id === id && (!restoreLink.look || restoreLink.look === look)) {
    restoreLink = null;
    spotlight = incoming.get('focus') === '1';
    press($('spotlight'), spotlight);
    for (const key of now.parts.keys()) {
      if (incoming.get('selected') === key) selected = key;
      const colour = incoming.get('ink.' + key);
      if (/^[0-9A-F]{6}$/.test(colour)) now.colours[key] = colour;
    }
  }
  if (selected && !now.parts.has(selected)) selected = null;
  $('code').textContent = id;
  $('title').textContent = $('title').title = now.title;
  document.title = now.title + ' · Sci Vector';
  $('plate').style.setProperty('--ground', '#' + drawing.page);
  $('plate').classList.toggle('dark', dim(drawing.page));
  $('parts').replaceChildren(
    ...[...now.parts].map(([key, { title, shown }]) => {
      const row = document.createElement('button'),
        dot = document.createElement('i'),
        size = document.createElement('small');
      row.dataset.part = key;
      if (shown > 1 && !title.endsWith(' chains')) size.textContent = '× ' + shown;
      row.append(dot, title, size);
      row.onclick = () => choose(key);
      return row;
    }),
  );
  for (const b of $('looks').children) press(b, b.dataset.look === look);
  for (const b of $('shelf').children) press(b, b.dataset.id === id);
  cite(record, id);
  paint();
  settle();
  $('export').disabled = false;
}
function cite(record, id) {
  const link = (text, href) => {
    const a = document.createElement('a');
    Object.assign(a, { textContent: text, href, target: '_blank', rel: 'noopener' });
    return a;
  };
  const predicted = id.length !== 4;
  const entry = predicted
    ? link('AlphaFold DB ' + id, 'https://alphafold.ebi.ac.uk/entry/' + id)
    : link('PDB ' + id, 'https://www.rcsb.org/structure/' + id);
  $('source').replaceChildren(predicted ? 'Predicted, not solved. ' : 'Coordinates: ', entry);
  if (record.doi) $('source').append('. Cite ', link(record.doi, 'https://doi.org/' + record.doi));
  if (record.note) $('source').append('. ' + record.note);
}

// Turning
function settle() {
  cancelAnimationFrame(frame);
  turning = still;
  $('plate').classList.remove('turning', 'waiting', 'held');
  $('backbone').hidden = $('redraw').hidden = true;
}
function preview() {
  $('backbone').hidden = false;
  $('plate').classList.add('turning');
  sketch($('backbone'), now.drawing.trace, turning, {
    size: now.drawing.graph.w,
    paper: '#' + now.drawing.page,
    colour: (part) => colourOf(now.owner(part)),
  });
}
function released() {
  $('plate').classList.remove('held');
  if (same(turning)) return settle();
  // The first own view needs the engine. Ask before downloading it.
  if (worker) redraw();
  else {
    $('redraw').hidden = false;
    status('Draw this view to download the engine once, about ' + $('weight').textContent + ' MB. Press Esc to go back.');
  }
}
const redraw = () => request({ id: now.id, look: now.look, turn: times(turning, now.turn), name: now.name, ticket: ++latest });
let frame;
$('plate').onpointerdown = (e) => {
  if (!now || e.button || e.target.closest('button')) return;
  const start = [e.clientX, e.clientY],
    from = turning,
    { width, height } = $('plate').getBoundingClientRect(),
    reach = 190 / Math.min(width, height);
  let moved = false;
  const move = (e) => {
    const dx = e.clientX - start[0],
      dy = e.clientY - start[1];
    if (!moved && Math.hypot(dx, dy) < 5) return;
    if (!moved) $('plate').setPointerCapture(e.pointerId);
    moved = true;
    $('plate').classList.add('held');
    turning = times(about([-dy, dx, 0], Math.hypot(dx, dy) * reach), from);
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(preview);
  };
  const stop = (e) => {
    $('plate').removeEventListener('pointermove', move);
    $('plate').removeEventListener('pointerup', stop);
    $('plate').removeEventListener('pointercancel', stop);
    if (moved) released();
    else if (e.type === 'pointerup') choose(document.elementFromPoint(...start)?.dataset?.part ?? null);
  };
  $('plate').addEventListener('pointermove', move);
  $('plate').addEventListener('pointerup', stop);
  $('plate').addEventListener('pointercancel', stop);
};
const keys = {
  ArrowLeft: [0, -1, 0],
  ArrowRight: [0, 1, 0],
  ArrowUp: [1, 0, 0],
  ArrowDown: [-1, 0, 0],
};
$('plate').onkeydown = (e) => {
  if (!now || e.target !== $('plate')) return;
  if (keys[e.key]) {
    e.preventDefault();
    turning = times(about(e.shiftKey ? [0, 0, keys[e.key][1] || keys[e.key][0]] : keys[e.key], 15), turning);
    preview();
    $('redraw').hidden = false;
    status('Press Enter to draw this view, or Esc to go back.');
  } else if (e.key === 'Enter' && !same(turning)) redraw();
  else if (e.key === 'Escape') {
    ++latest;
    queued = null;
    $('progress').hidden = true;
    settle();
    status('');
  }
};
$('redraw').onclick = redraw;
new ResizeObserver(() => now && !$('backbone').hidden && preview()).observe($('plate'));

// Drawing
const words = { starting: 'Starting the engine…', drawing: 'Drawing…' };
function progress({ stage, loaded }) {
  const bar = $('progress'),
    whole = +$('weight').textContent * 1048576;
  bar.hidden = false;
  bar.removeAttribute('value');
  if (stage === 'engine') {
    status('Downloading the drawing engine, ' + megabytes(loaded) + ' of about ' + $('weight').textContent + ' MB. Only once.');
    bar.value = Math.min(0.98, loaded / whole);
  } else if (stage === 'coordinates') status('Fetching the coordinates' + (loaded > 2e6 ? ', ' + megabytes(loaded) + ' MB' : '') + '…');
  else status(words[stage]);
}
function engine() {
  if (worker) return worker;
  worker = new Worker('engine-worker.js', { type: 'module' });
  worker.onmessage = ({ data }) => {
    if (data.stage) {
      if (busy?.ticket === latest) progress(data);
      return;
    }
    const job = busy;
    busy = null;
    if (queued?.ticket === latest) {
      const next = queued;
      queued = null;
      return request(next);
    }
    if (job.ticket !== latest) return;
    $('progress').hidden = true;
    $('plate').classList.remove('waiting');
    if (data.error) {
      settle();
      return status(data.error, true);
    }
    const key = [job.id, data.drawing.record.look].join();
    if (same(job.turn)) remember(key, data.drawing);
    show(data.drawing, { ...job, colours: job.id === now?.id ? now.colours : {} });
    status('Drag to turn it, or select a part to change its colour.');
  };
  worker.onerror = () => {
    const stale = (queued || busy)?.ticket !== latest;
    worker.terminate();
    worker = busy = queued = null;
    if (stale) return;
    settle();
    $('progress').hidden = true;
    status('The drawing engine could not start in this browser. Reload, or use the structures command.', true);
  };
  return worker;
}
function request(job) {
  // Python cannot be interrupted, so keep only the latest wish.
  if (busy) {
    queued = job;
    return;
  }
  busy = job;
  $('redraw').hidden = true;
  if (now?.id !== job.id) $('plate').classList.add('waiting');
  progress({ stage: worker ? 'drawing' : 'engine', loaded: 0 });
  engine().postMessage({ id: job.id, look: job.look, turn: same(job.turn) ? null : forEngine(job.turn) });
}
async function open({ id, look, turn = still }) {
  const ticket = ++latest;
  queued = null;
  $('progress').hidden = true;
  settle();
  const item = shelf.find((s) => s.id === id || s.uniprot === id);
  const name = item?.name;
  const colours = now?.id === id ? now.colours : {};
  if (now && now.id !== id) selected = null;
  if (item && same(turn) && !drawings.has([id, look].join())) {
    opening = ticket;
    status('Opening ' + name + '…');
    try {
      const view = await loadDrawing('./molecules/' + id.toLowerCase() + '-' + look + '.svz');
      if (ticket !== latest) return;
      remember([id, look].join(), view);
    } catch (error) {
      if (ticket === latest) throw error;
      return;
    } finally {
      if (opening === ticket) opening = null;
    }
  }
  const ready = drawings.get([id, look].join());
  if (ready && same(turn)) {
    show(ready, { id, look, turn, name, colours });
    status('Drag to turn it, or select a part to change its colour.');
  } else request({ id, look, turn, name, ticket });
}
const fail = (error) => {
  console.error(error);
  status(error.message, true);
};

$('ask').onsubmit = (e) => {
  e.preventDefault();
  let id = $('entry').value.trim().toUpperCase().replace(/^AF-|-F1$/g, '');
  const named = shelf.find((s) => s.name.toUpperCase() === id);
  if (named) id = named.id;
  if (!pdb.test(id) && !uniprot.test(id))
    return status('Enter a four-character PDB ID such as 1EMA, or a UniProt accession such as P42212.', true);
  open({ id, look: shelf.find((s) => s.id === id)?.look || 'auto' }).catch(fail);
};
$('export').onclick = () => $('download').showModal();
$('about').onclick = () => $('guide').showModal();
$('share-view').onclick = async () => {
  try {
    await navigator.clipboard.writeText(location.href);
    $('saving').textContent = 'Link copied. The view, Spotlight and visible colours are included.';
  } catch { $('saving').textContent = 'Copy this view from the address bar.'; }
};
$('compose-figure').onclick = () => {
  if (!globalThis.BroadcastChannel || !crypto.randomUUID) {
    $('saving').textContent = 'Download a Studio graph and open it in the local editor.';
    return;
  }
  const graph = painted();
  const key = crypto.randomUUID();
  const channel = new BroadcastChannel('sci-vector-' + key);
  const timeout = setTimeout(() => {
    channel.close();
    $('saving').textContent = 'The new tab did not answer. Allow pop-ups or download a Studio graph.';
  }, 20000);
  channel.onmessage = ({ data }) => {
    if (data !== 'ready') return;
    clearTimeout(timeout);
    channel.postMessage(graph);
    channel.close();
    $('download').close();
  };
  $('saving').textContent = 'Opening a copy in another tab…';
  window.open('import.html#receive=' + key, '_blank', 'noopener');
};
$('reset').onclick = () => {
  now.colours = {};
  paint();
  status('Original colours restored.');
};
$('spotlight').onclick = () => {
  spotlight = !spotlight;
  press($('spotlight'), spotlight);
  if (!now) return;
  paint();
  status(!spotlight ? 'All colours are back.' : lit() ? 'Select another part to move the spotlight.' : 'Select a part to put it in the spotlight.');
};
function dyeSelected(hex) {
  if (!selected) return;
  now.colours[selected] = hex.replace('#', '').toUpperCase();
  paint();
}
for (const name of tones) {
  const b = document.createElement('button');
  const hex = swatches[name] || '34507A';
  b.className = 'tone';
  b.style.setProperty('--tone', '#' + hex);
  b.title = name[0].toUpperCase() + name.slice(1);
  b.setAttribute('aria-label', b.title);
  b.onclick = () => dyeSelected(hex);
  $('inks').append(b);
}
const custom = document.createElement('label');
custom.className = 'mix';
custom.title = 'Any colour';
custom.innerHTML = '<span aria-hidden="true">+</span><input type="color" aria-label="Any colour" value="#1d42ab">';
custom.firstElementChild.nextElementSibling.oninput = (e) => dyeSelected(e.target.value);
$('inks').append(custom);

for (const b of document.querySelectorAll('[data-format]'))
  b.onclick = async () => {
    const d = $('download');
    if (d.hasAttribute('aria-busy')) return;
    d.setAttribute('aria-busy', 'true');
    $('saving').textContent = 'Preparing download…';
    try {
      const file = await downloadFile(painted(), b.dataset.format, now.id.toLowerCase() + '-' + now.look);
      status('Prepared ' + file + ' in this browser.');
      d.close();
      $('saving').textContent = 'Files are built in this browser.';
    } catch (error) {
      $('saving').textContent = error.message;
    } finally {
      d.removeAttribute('aria-busy');
    }
  };

async function begin() {
  ({ shelf, looks } = await (await fetch('./molecules/shelf.json')).json());
  for (const item of shelf) {
    const b = document.createElement('button'),
      img = new Image();
    img.alt = '';
    img.src = './molecules/' + item.id.toLowerCase() + '.png';
    b.dataset.id = item.id;
    b.title = item.name;
    b.append(img, item.name);
    b.onclick = () => open({ id: item.id, look: item.look }).catch(fail);
    $('shelf').append(b);
  }
  for (const [look, name] of looks) {
    const b = document.createElement('button');
    b.dataset.look = look;
    b.textContent = name;
    b.onclick = () => now && open({ id: now.id, look, turn: now.turn }).catch(fail);
    $('looks').append(b);
  }
  const q = new URLSearchParams(saved?.query ?? location.search);
  const id = (q.get('id') || '').toUpperCase();
  const look = looks.some(([k]) => k === q.get('look')) ? q.get('look') : null;
  const turn = (q.get('turn') || '').split(',').map(Number);
  const length = turn.length === 4 ? Math.hypot(...turn) : 0;
  const valid = turn.length === 4 && length > 0.5 && length < 2;
  const first = shelf[0];
  if (incoming.size) restoreLink = { id: id || first.id, look };
  if (saved) {
    if (!(pdb.test(id) || uniprot.test(id)) || !look) throw Error('Invalid molecule settings.');
    await open({id,look,turn:valid ? turn.map(v => v/length) : still});
    return;
  }
  const direct = !valid && id === first.id && look;
  await open({ id: first.id, look: direct || first.look });
  if (direct) return;
  if (latest === 1 && (pdb.test(id) || uniprot.test(id)) && (id !== first.id || look || valid)) {
    const item = shelf.find((s) => s.id === id);
    await open({ id, look: look || item?.look || 'auto', turn: valid ? turn.map((v) => v / length) : still });
  }
}
begin().catch(fail);
