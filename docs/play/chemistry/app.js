import { outer } from '../drawing.js';
import { overBudget, studioAction, sourceSettings } from '../bridge.js';
import { downloadFile } from '../files.js';
import { still, about, times, vector } from '../crystal/projection.js';
import { readDiagram, drawDiagram, pens } from './diagram.js';
import { classify, lookup, compute, examples } from './lookup.js';
import { complexes, referenceFor, loadReference, checkedComplex } from './complexes.js';
import { library, suggestions } from './ligand-names.js';

import { checkMolecule, checkedLayout } from './validate.js';

const $ = (id) => document.getElementById(id);
const press = (button, on) => button.setAttribute('aria-pressed', String(on));
const twoDigits = (n) => String(n).padStart(2, '0');
const viewNames = { '2d': '2D structure', ball: 'Ball-and-stick', space: 'Space-filling' };
const inputs = {
  name: ['Compound name', 'Compound or metal complex, e.g. carboplatin', 'text'],
  cid: ['PubChem CID', 'Enter a PubChem CID, e.g. 2244', 'numeric'],
  ccd: ['wwPDB ligand ID', 'Metal ligand ID, e.g. HEC · wwPDB', 'text'],
  smiles: ['SMILES', 'Paste SMILES, e.g. CCO · processed locally', 'text'],
};
let mode = 'name',
  view = '2d',
  pen = 0,
  material = 0,
  turn = still,
  focus = '';
let record, model, modelTools, current, request, drag, frame, samples, editor, sketchJob;
function cleanEdits() {
  return { colors: {}, bonds: {}, radii: {}, alpha: {}, labels: {}, hidden: [], measures: [], poly: false };
}

let edits = cleanEdits(),
  inspect;
const stage = $('stage');
const flat = () => view === '2d';
const linked = () => !flat() && $('plate').checked;
const sheetWidth = () => (linked() ? Number($('plateWidth').value) : undefined);
function drawPlate(title, clear, mini) {
  const panels = [];
  if (record.plain)
    panels.push([
      '2D structure',
      drawDiagram($('cip').checked ? record.stereo : record.plain, pens[pen], {
        title,
        weight: Number($('weight').value) / 100,
        clear,
      }),
    ]);
  for (const [label, space, shell] of [
    ['Ball-and-stick', false, false],
    ['Space-filling', true, false],
    ['Coordination sphere', false, true],
  ]) {
    if (shell && !record.reference) continue;
    const part = modelTools.prepareModel(record.spatial, $('hydrogen').checked, shell, edits.hidden);
    if (!part.ids.length) continue;
    panels.push([
      label,
      modelTools.drawModel(part, style(), { title, turn, space, clear, focus, edits, mini }),
    ]);
  }
  return modelTools.plate(panels, sheetWidth(), title + ' · Linked figure · ' + sheetWidth() + ' mm', clear);
}
const style = () => (flat() ? pens[pen] : modelTools.materials[material]);
const sourceName = () =>
  record.ccd
    ? record.reference.source
    : record.cid
      ? 'PubChem CID ' + record.cid
      : record.edited
        ? 'Local sketch'
        : 'Local SMILES';
const editable = () => Boolean(record?.smiles);
async function loadModelTools() {
  try {
    modelTools ??= await import('./model.js');
    inspect ??= modelTools.inspector(() => display(view));
  } catch {
    throw Error('Could not load the 3D drawing tools. Reload to try again.');
  }
}

function status(message = '', error = false) {
  $('status').textContent = message;
  $('status').classList.toggle('error', error);
}
function sourceRecipe() {
  const { cid, ccd, smiles, title, formula, weight: mass, charge, spatial } = record;
  return {
    kind: 'viewer',
    app: 'chemistry',
    cid,
    ccd,
    smiles,
    title,
    formula,
    mass,
    charge,
    edited: !!record.edited,
    reference: !!record.reference,
    spatial: spatial ? { atoms: spatial.atoms, edges: spatial.edges, optimized: !!spatial.optimized } : null,
    view,
    pen,
    material,
    turn,
    focus,
    edits,
    width: Number($('plateWidth').value),
    weight: Number($('weight').value),
    plate: linked(),
    hydrogen: $('hydrogen').checked,
    shell: $('shell').checked,
    cip: $('cip').checked,
    clear: $('clear').checked,
  };
}
async function restoreSource(r) {
  const signal = new AbortController().signal;
  let info = { cid: r.cid, smiles: r.smiles, title: r.title, edited: r.edited, spatial: r.spatial };
  if (r.spatial) await loadModelTools();
  if (r.ccd) {
    const { ligandRecord, matchesFormula } = await import('./ligand.js');
    const spatial = checkedComplex(r.spatial.atoms, r.spatial.edges);
    if (!matchesFormula(spatial, r.formula))
      throw Error('Saved ligand formula does not match its coordinates.');
    info = ligandRecord(r.ccd, spatial, {
      name: r.title,
      formula: r.formula,
      charge: r.charge,
      weight: r.mass,
    });
  } else {
    if (r.reference) {
      const ref = complexes.find((item) => item.cid === r.cid);
      if (!ref) throw Error('Unknown saved reference.');
      info = await loadReference(ref, signal);
      if (
        JSON.stringify(info.spatial.atoms) !== JSON.stringify(r.spatial.atoms) ||
        JSON.stringify(info.spatial.edges) !== JSON.stringify(r.spatial.edges)
      )
        throw Error('Reference coordinates have changed. Keep the saved drawing and review the new source.');
    }
    info = ready(info, await compute(info.smiles, '2d', signal));
  }
  if (!pens[r.pen] || (r.spatial && !modelTools.materials[r.material])) throw Error('Unknown drawing style.');
  show(info, r.view, r);
  status('Review this view and choose Update in Studio.');
}
studioAction({
  follow: $('export'),
  report: status,
  artwork() {
    if (!current) paint();
    const source = sourceName();
    const label = flat()
      ? source
      : record.reference
        ? record.reference.source +
          (record.cid ? ' - CID ' + record.cid : '') +
          (model.shell ? ' - sphere' : '')
        : source + ' - computed 3D';
    if (!overBudget(current) || flat())
      return { graph: current, source: label, widthMM: sheetWidth(), recipe: sourceRecipe() };
    if (
      !confirm(
        'This model exceeds the Studio limit. Use a lighter rendering? ' +
          'It keeps the projection and atom positions but reduces shading and may omit element labels.',
      )
    )
      return;
    const graph = linked()
      ? drawPlate(current.title, $('clear').checked, true)
      : modelTools.drawModel(model, style(), {
          title: current.title + ' · Simplified rendering',
          turn,
          space: view === 'space',
          clear: $('clear').checked,
          focus,
          edits,
          mini: true,
        });
    return { graph, source: label + ' - simplified', widthMM: sheetWidth(), recipe: sourceRecipe() };
  },
});
function inputMode(next, clear = false) {
  mode = next;
  for (const button of $('modes').children) press(button, button.dataset.mode === mode);
  const [label, placeholder, inputMode] = inputs[mode];
  const field = $('entry');
  field.setAttribute('aria-label', label);
  field.placeholder = placeholder;
  field.inputMode = inputMode;
  if (clear) {
    field.value = '';
    field.focus();
  }
}

function preview(graph) {
  const pic = vector(graph);
  const marks = graph.layers.filter((layer) => layer.id !== 'paper').flatMap((layer) => layer.marks);
  const { x, y, w, h } = outer(marks);
  const margin = Math.max(w, h) * 0.078;
  pic.setAttribute('viewBox', [x - margin, y - margin, w + 2 * margin, h + 2 * margin].join(' '));
  pic.querySelectorAll('[id]').forEach((el) => el.removeAttribute('id'));
  pic.setAttribute('aria-hidden', 'true');
  return pic;
}
function thumbnails() {
  const looks = $('looks');
  const items = flat() ? pens : modelTools.materials;
  looks.classList.toggle('materials', !flat());
  looks.replaceChildren(
    ...items.map((f, i) => {
      const button = document.createElement('button'),
        thumb = document.createElement('span');
      button.className = 'look';
      button.dataset.look = f.id;
      thumb.className = 'thumb';
      thumb.style.background = '#' + f.page;
      const card = flat() ? drawDiagram(samples[2].plain, f, { title: f.name }) : modelTools.tile(f);
      thumb.append(preview(card));
      button.append(thumb, document.createTextNode(f.name));
      button.onclick = () => {
        if (f === style()) return;
        if (flat()) pen = i;
        else material = i;
        paint();
        legend();
      };
      return button;
    }),
  );
}
function legend() {
  if (flat()) return;
  const elements = [...new Set(model.atoms.map((a) => a[1]))].sort();
  $('legend').replaceChildren(
    ...elements.map((e) => {
      const button = document.createElement('button'),
        dot = document.createElement('i');
      dot.style.backgroundColor = '#' + modelTools.swatch(style(), e);
      button.title = 'Spotlight ' + e;
      button.append(dot, document.createTextNode(e));
      press(button, focus === e);
      button.onclick = () => {
        focus = focus === e ? '' : e;
        for (const b of $('legend').children) press(b, b.textContent === focus);
        paint();
      };
      return button;
    }),
  );
}
function paint(quick = false) {
  if (!record) return;
  cancelAnimationFrame(frame);
  frame = 0;
  const active = flat() ? pen : material,
    f = style(),
    clear = $('clear').checked;
  const ref = record.reference;
  const method = flat()
    ? null
    : ref
      ? [ref.method, ref.detail, model.shell && 'Coordination sphere only'].filter(Boolean).join(' · ')
      : 'Computed conformer · OpenChemLib' + (record.spatial.optimized ? ' + MMFF94s' : '');
  const title = [
    (record.name || record.title).slice(0, 180),
    sourceName(),
    !flat() && !record.ccd && ref?.source,
    method,
    linked() ? 'Linked figure' : viewNames[view],
    f.name,
  ]
    .filter(Boolean)
    .join(' · ');
  const sites = [];
  const graph = linked()
    ? drawPlate(title, clear, quick)
    : flat()
      ? drawDiagram($('cip').checked ? record.stereo : record.plain, f, {
          title,
          weight: Number($('weight').value) / 100,
          clear,
        })
      : modelTools.drawModel(model, f, {
          title,
          turn,
          space: view === 'space',
          clear,
          focus,
          edits,
          sites,
          mini: quick,
        });
  inspect?.clearOverlay();
  const svg = vector(graph, '', quick && $('art').firstElementChild);
  if (quick) return;
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', title);
  $('art').replaceChildren(svg);
  current = graph;
  if (!flat() && !linked()) inspect.bind(model, edits, sites);
  const num = twoDigits(active + 1);
  $('count').textContent = num + ' / ' + twoDigits($('looks').childElementCount);
  [...$('looks').children].forEach((b, i) => press(b, i === active));
  $('finish').textContent = f.name;
  $('hint').textContent = flat() ? '' : linked() ? 'Drag to turn' : 'Click to select · Drag to turn';
  $('defaultWeight').textContent = $('weight').value + '%';
  $('method').textContent = flat()
    ? record.reason ||
      (record.isotope
        ? 'Isotopes are shown on the drawing.'
        : record.unspecified
          ? 'Some stereochemistry is unspecified.'
          : '')
    : method +
      (!ref && record.unspecified
        ? ' · One possible stereoisomer'
        : view === 'space'
          ? ' · Approx. van der Waals radii'
          : '');
  if (ref) {
    if (flat()) $('method').textContent = '2D fragments · 3D coordination from ';
    if (!record.ccd) {
      const link = document.createElement('a');
      link.href = ref.href;
      link.textContent = ref.source + ' ↗';
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      if (flat()) $('method').append(link);
      else $('method').prepend(link, ' · ');
    }
  } else if (flat() && record.suggestCif) {
    const link = document.createElement('a');
    link.href = 'crystals.html';
    link.textContent = 'Open Crystals ↗';
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    $('method').append(' ', link);
  }
  stage.style.setProperty('--surface', '#' + f.page);
  stage.style.setProperty('--tone', '#' + f.ink);
  stage.classList.toggle('transparent', clear);
  stage.classList.toggle('dark', parseInt(f.page.slice(0, 2), 16) < 90);
}

function publicLink() {
  const link = new URL(location.pathname, location.origin);
  if (record.cid) link.searchParams.set('cid', record.cid);
  if (record.ccd) link.searchParams.set('ccd', record.ccd);
  if (record.reference && !flat()) link.searchParams.set('view', view);
  return link;
}
function display(next) {
  const changed = flat() !== (next === '2d');
  drag = null;
  stage.classList.remove('held');
  view = next;
  if (flat()) {
    model = null;
    $('plate').checked = false;
  } else {
    const prepare = () =>
      modelTools.prepareModel(record.spatial, $('hydrogen').checked, $('shell').checked, edits.hidden);
    model = prepare();
    if (!model.ids.length) {
      edits.hidden = [];
      model = prepare();
      status('All visible atoms were hidden. Restored individual atom visibility.');
    }
  }
  $('plateRow').hidden = flat();
  $('plateWidth').disabled = !linked();
  $('inspect').hidden = flat() || linked();
  const params = new URLSearchParams(location.search);
  if (params.has('cid') || params.has('ccd')) history.replaceState(null, '', publicLink());
  for (const button of $('views').querySelectorAll('button')) {
    press(button, !linked() && button.dataset.view === view);
    button.disabled = button.dataset.view === '2d' ? !!record.ccd : !!record.reason;
    button.title = button.disabled ? record.reason || 'This CCD reference provides 3D only.' : '';
  }
  $('shellRow').hidden = flat() || !record.reference || linked();
  $('hydrogenRow').hidden = !!record.reference && (!record.spatial.hasH || !!model?.shell);
  $('reset').hidden = $('modelOptions').hidden = flat();
  $('cipRow').hidden = $('lineWeight').hidden = !flat();
  stage.classList.toggle('spatial', !flat());
  stage.tabIndex = flat() ? -1 : 0;
  stage.setAttribute(
    'aria-label',
    flat() ? '2D diagram' : 'Drag or use the arrow keys to rotate. Double-click to reset.',
  );
  if (changed || !$('looks').childElementCount) thumbnails();
  legend();
  paint();
}

function ready(info, { svg, cip, ...drawing }) {
  const stereo = readDiagram(cip);
  const unspecified = stereo.some((node) => node.localName === 'text' && node.textContent === '?');
  const plain = svg === cip ? stereo : readDiagram(svg);
  if (info.reference) {
    const elements = info.spatial.atoms.map((a) => a[1]).filter((e) => e !== 'H');
    if (
      elements.sort().join() !==
      drawing.symbols
        .filter((e) => e !== 'H')
        .sort()
        .join()
    )
      throw Error('The structure does not match this reference.');
    drawing.reason = '';
    drawing.suggestCif = false;
  }
  return { ...info, ...drawing, plain, stereo, unspecified };
}
function show(next, initial = '2d', saved = null) {
  record = next;
  edits = cleanEdits();
  $('plate').checked = false;
  focus = '';
  turn = still;
  $('shell').checked = false;
  if (saved) {
    ({ turn, focus, pen, material, edits } = saved);
    for (const id of ['plate', 'shell', 'hydrogen', 'cip', 'clear']) $(id).checked = saved[id];
    $('weight').value = saved.weight;
    $('plateWidth').value = saved.width;
  }
  $('subject').textContent = record.title;
  $('subject').title = record.name || record.title;
  $('structure').hidden = !editable();
  $('notation').textContent = record.smiles || '';
  const q = record.charge;
  $('formula').title = q === null ? 'Formal charge unspecified in the wwPDB dictionary' : '';
  $('formula').textContent =
    record.formula.replace(/\d/g, (n) => '₀₁₂₃₄₅₆₇₈₉'[n]) +
    (q
      ? (Math.abs(q) === 1 ? '' : String(Math.abs(q)).replace(/\d/g, (n) => '⁰¹²³⁴⁵⁶⁷⁸⁹'[n])) +
        (q > 0 ? '⁺' : '⁻')
      : '');
  $('mass').textContent = Number.isFinite(record.weight) ? record.weight.toFixed(2) + ' g/mol' : '';
  $('mass').title = record.ccd
    ? 'Molar mass from the wwPDB dictionary'
    : 'Molar mass calculated from the structure';
  $('source').removeAttribute('href');
  $('share').hidden = !record.cid && !record.ccd;
  $('share').textContent = 'Copy link';
  $('source').textContent = sourceName() + ($('share').hidden ? '' : ' ↗');
  if (record.ccd) $('source').href = record.reference.href;
  else if (record.cid) $('source').href = 'https://pubchem.ncbi.nlm.nih.gov/compound/' + record.cid;
  for (const b of document.querySelectorAll('#samples button, #complexes button'))
    press(b, Number(b.dataset.cid) === record.cid);
  display(initial);
  $('edit').disabled = !editable();
  $('export').disabled = false;
}
function cancel() {
  request?.abort();
  request = null;
  $('matches').hidden = true;
  $('cancel').hidden = true;
  $('export').disabled = !record;
  $('edit').disabled = !editable();
  stage.removeAttribute('aria-busy');
  status();
}
$('cancel').onclick = cancel;
async function work(message, run) {
  cancel();
  const task = new AbortController();
  request = task;
  $('cancel').hidden = false;
  $('edit').disabled = $('export').disabled = true;
  stage.setAttribute('aria-busy', 'true');
  status(message);
  try {
    await run(task.signal);
    if (!task.signal.aborted) status();
  } catch (error) {
    if (task.signal.aborted) return;
    const problem =
      error.name === 'TimeoutError'
        ? 'The PubChem request timed out.'
        : error instanceof TypeError
          ? 'Cannot reach PubChem. Check your connection or paste SMILES.'
          : error.message;
    status(problem + (record ? ' Still showing ' + record.title + '.' : ''), true);
  } finally {
    if (request === task) {
      $('cancel').hidden = true;
      stage.removeAttribute('aria-busy');
      $('edit').disabled = !editable();
      $('export').disabled = !record;
      request = null;
    }
  }
}
function offerMatches(items, ambiguous = false) {
  const list = $('matches');
  list.hidden = !items.length;
  if (list.hidden) return;
  const label = document.createElement('strong');
  label.textContent = ambiguous ? 'Choose a matching 3D structure' : 'Metal complexes · 3D';
  list.replaceChildren(label);
  for (const item of items) {
    const button = document.createElement('button');
    const name = document.createElement('span');
    const detail = document.createElement('small');
    const title = item.title || item.name;
    name.textContent = title;
    detail.textContent = [
      item.formula,
      item.metal + ' · ' + item.contacts + ' contacts',
      item.source || 'CCD ' + item.id,
    ]
      .filter(Boolean)
      .join(' · ');
    button.append(name, detail);
    button.onclick = () => {
      $('entry').focus();
      find({ mode: 'name', value: title, matches: [item] });
    };
    list.append(button);
  }
}

function find(query, initial) {
  if (query.matches?.length > 1) {
    cancel();
    offerMatches(query.matches, true);
    $('matches').querySelector('button').focus();
    return;
  }
  const local = query.mode === 'smiles';
  const reference = referenceFor(query);
  const ccd = query.mode === 'ccd';
  const entry = ccd ? library.get(query.value) : !reference && query.matches?.[0];
  inputMode(query.mode);
  $('entry').value = query.value;
  const message =
    reference || entry
      ? 'Loading reference coordinates…'
      : ccd
        ? 'Looking up the ligand at RCSB PDB…'
        : local
          ? 'Drawing locally…'
          : 'Looking up the compound at PubChem…';
  return work(message, async (signal) => {
    const timed = local ? signal : AbortSignal.any([signal, AbortSignal.timeout(15000)]);
    if (entry || ccd) {
      let ligand;
      try {
        const { loadIndexed, loadLigand } = await import('./ligand.js');
        ligand = entry ? await loadIndexed(entry, timed) : await loadLigand(query.value, timed);
      } catch (error) {
        if (entry) throw Error('Could not load this 3D reference. Reload the page and try again.');
        if (error.name === 'TimeoutError') throw Error('The wwPDB request timed out.');
        if (error instanceof TypeError)
          throw Error('Could not load the wwPDB ligand. Check your connection.');
        throw error;
      }
      await loadModelTools();
      signal.throwIfAborted();
      show(ligand, initial === 'space' ? 'space' : 'ball');
      return;
    }
    const info = reference ? await loadReference(reference, timed) : await lookup(query, timed);
    if (reference) await loadModelTools();
    const drawing = await compute(info.smiles, '2d', signal);
    signal.throwIfAborted();
    show(ready(info, drawing), reference ? initial || 'ball' : '2d');
  });
}
for (const button of $('modes').children)
  button.onclick = () => {
    cancel();
    inputMode(button.dataset.mode, true);
  };
$('entry').oninput = () => {
  cancel();
  if (mode === 'name') offerMatches(suggestions($('entry').value));
};
for (const node of [$('entry'), $('matches')])
  node.addEventListener('keydown', (event) => {
    if ($('matches').hidden || event.isComposing) return;
    if (event.key === 'Escape') {
      $('matches').hidden = true;
      $('entry').focus();
    } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      const buttons = [$('entry'), ...$('matches').querySelectorAll('button')];
      const next = buttons.indexOf(event.target) + (event.key === 'ArrowDown' ? 1 : -1);
      buttons[(next + buttons.length) % buttons.length].focus();
    }
  });
$('lookup').onsubmit = (e) => {
  e.preventDefault();
  try {
    find(classify($('entry').value, mode));
  } catch (error) {
    status(error.message, true);
  }
};
for (const button of $('views').querySelectorAll('button'))
  button.onclick = () => {
    const next = button.dataset.view;
    if (!record) return;
    if (next === '2d' || record.spatial) {
      cancel();
      if (linked()) {
        $('plate').checked = false;
        display(next);
      } else if (next !== view) display(next);
      return;
    }
    work('Computing a 3D conformer locally. Large models can take up to 90 seconds…', async (signal) => {
      await loadModelTools();
      const spatial = await compute(record.smiles, '3d', signal);
      signal.throwIfAborted();
      record.spatial = spatial;
      display(next);
    });
  };

function schedule(quick) {
  // Only a full drawing may be exported, including between input and the next frame.
  current = null;
  if (!frame) frame = requestAnimationFrame(() => paint(quick));
}
stage.onpointerdown = (e) => {
  if (flat() || e.button !== 0 || drag || e.target.closest('button')) return;
  drag = { box: e.shiftKey && !linked(), id: e.pointerId, x: e.clientX, y: e.clientY, dx: 0, dy: 0, turn };
  stage.setPointerCapture(e.pointerId);
  stage.classList.add('held');
};
stage.onpointermove = (e) => {
  if (drag?.id !== e.pointerId) return;
  const x = e.clientX - drag.x,
    y = e.clientY - drag.y;
  if (x === drag.dx && y === drag.dy) return;
  drag.dx = x;
  drag.dy = y;
  if (drag.box) return inspect.box(drag);
  turn = times(about([-y, x, 0], Math.hypot(x, y) * 0.4), drag.turn);
  schedule(true);
};
stage.onpointerup =
  stage.onpointercancel =
  stage.onlostpointercapture =
    (e) => {
      if (drag?.id !== e.pointerId) return;
      const pick = e.type === 'pointerup' && Math.hypot(drag.dx, drag.dy) < 4;
      if (drag.box) inspect.box(drag, e.type === 'pointerup' && !pick);
      if (pick) turn = drag.turn;
      drag = null;
      stage.classList.remove('held');
      if (!current) paint();
      if (pick && !linked()) inspect.pick(e);
    };
stage.onkeydown = (e) => {
  if (flat()) return;
  const axis = { ArrowLeft: [0, -1, 0], ArrowRight: [0, 1, 0], ArrowUp: [1, 0, 0], ArrowDown: [-1, 0, 0] }[
    e.key
  ];
  if (!axis) return;
  e.preventDefault();
  turn = times(about(axis, e.shiftKey ? 1 : 5), turn);
  if (e.repeat) schedule(false);
  else paint();
};
$('reset').onclick = stage.ondblclick = () => {
  if (!flat() && turn !== still) {
    turn = still;
    paint();
  }
};
$('clear').onchange = $('cip').onchange = () => paint();
$('weight').oninput = () => schedule(false);
$('weight').onchange = () => {
  if (!current) paint();
};
$('defaultWeight').onclick = () => {
  $('weight').value = 100;
  paint();
};
$('plate').onchange = $('plateWidth').onchange = () => {
  if (linked()) $('shell').checked = false;
  display(view);
};
$('shell').onchange = $('hydrogen').onchange = () => {
  focus = '';
  display(view);
};
$('share').onclick = async () => {
  if (!record?.cid && !record?.ccd) return;
  const link = publicLink();
  try {
    await navigator.clipboard.writeText(link.href);
    $('share').textContent = 'Link copied';
    setTimeout(() => {
      $('share').textContent = 'Copy link';
    }, 1600);
  } catch {
    window.prompt('Copy the public compound link', link.href);
  }
};
$('copy').onclick = async () => {
  if (!record) return;
  try {
    await navigator.clipboard.writeText(record.smiles);
    $('copy').textContent = 'Copied';
    setTimeout(() => {
      $('copy').textContent = 'Copy';
    }, 1600);
  } catch {
    const range = document.createRange();
    range.selectNodeContents($('notation'));
    const selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    status('SMILES selected. Copy the selection using your device.');
  }
};
$('about').onclick = () => $('guide').showModal();
$('export').onclick = () => {
  if (!current) paint();
  $('saving').textContent = current.title;
  $('download').showModal();
};
for (const button of $('choices').children)
  button.onclick = async () => {
    const file = ['chemistry', record.cid || record.ccd || 'local', view, style().id].join('-');
    try {
      button.disabled = true;
      $('saving').textContent = 'Preparing export…';
      $('saving').textContent =
        'Exported ' +
        (await downloadFile(
          current,
          button.dataset.format,
          linked() ? file + '-plate-' + sheetWidth() + 'mm' : file,
          sheetWidth(),
        ));
      $('download').close();
    } catch {
      $('saving').textContent = 'Export failed. Try another format.';
    } finally {
      button.disabled = false;
    }
  };

$('edit').onclick = async () => {
  $('sketchError').textContent = '';
  $('apply').disabled = $('blank').disabled = true;
  $('sketch').showModal();
  try {
    const { CanvasEditor, Molecule } = await import('./ocl/openchemlib.js');
    if (!$('sketch').open) return;
    editor = new CanvasEditor($('editor'), { initialMode: 'molecule' });
    const molecule = Molecule.fromSmiles(record.smiles, { smartsMode: 'smiles' });
    editor.setMolecule(checkedLayout(Molecule, molecule));
    $('apply').disabled = $('blank').disabled = false;
  } catch {
    $('sketchError').textContent = 'The sketch editor could not open. You can still edit SMILES.';
  }
};
$('blank').onclick = () => editor.clearAll();
$('sketch').onclose = () => {
  sketchJob?.abort();
  editor?.destroy();
  editor = null;
  $('editor').replaceChildren();
};
$('apply').onclick = async () => {
  try {
    if (editor.getMode() !== 'molecule') throw Error();
    const molecule = editor.getMolecule();
    checkMolecule(molecule);
    const smiles = molecule.toIsomericSmiles();
    if (!smiles) throw Error();
    $('apply').disabled = true;
    $('sketchError').textContent = '';
    const job = new AbortController();
    sketchJob = job;
    const drawing = await compute(smiles, '2d', job.signal);
    if (job.signal.aborted || !$('sketch').open) return;
    const next = ready({ smiles, edited: true, title: 'Edited structure' }, drawing);
    inputMode('smiles');
    $('entry').value = smiles;
    show(next);
    $('sketch').close();
    status();
  } catch (error) {
    if (error.name !== 'AbortError')
      $('sketchError').textContent = 'Draw a complete molecule and check atom valences before applying.';
  } finally {
    $('apply').disabled = false;
  }
};

async function start() {
  $('lookup').inert = true;
  try {
    const drawings = await compute(
      examples.map((e) => e.smiles),
      'examples',
      new AbortController().signal,
    );
    samples = drawings.map((d, i) => ready(examples[i], d));
    for (const item of samples) {
      const button = document.createElement('button');
      const graph = drawDiagram(item.plain, pens[0], { title: item.title, clear: true });
      const image = preview(graph);
      button.dataset.cid = item.cid;
      button.append(image, document.createTextNode(item.title));
      button.onclick = () => {
        cancel();
        inputMode('name');
        $('entry').value = '';
        show(item);
      };
      $('samples').append(button);
    }
    for (const item of complexes) {
      const button = document.createElement('button'),
        symbol = document.createElement('span');
      symbol.textContent = item.metal;
      button.dataset.cid = item.cid;
      button.append(symbol, document.createTextNode(item.title));
      button.onclick = () => find({ mode: 'name', value: item.title });
      $('complexes').append(button);
    }
    const saved = await sourceSettings('chemistry');
    if (saved) return await restoreSource(saved);
    const params = new URLSearchParams(location.search);
    const ids = params.getAll('cid'),
      codes = params.getAll('ccd');
    const cid = !codes.length && ids.length === 1 && /^[1-9]\d{0,9}$/.test(ids[0]) ? ids[0] : null;
    const ccd =
      !ids.length && codes.length === 1 && /^(?:[A-Z0-9]{3}|[A-Z0-9]{5})$/.test(codes[0]) ? codes[0] : null;
    const sample = samples.find((item) => String(item.cid) === cid);
    if (ccd || (cid && !sample)) {
      $('lookup').inert = false;
      const initial = ['ball', 'space'].includes(params.get('view')) ? params.get('view') : '2d';
      await find({ mode: ccd ? 'ccd' : 'cid', value: ccd || cid }, initial);
    } else {
      const invalid = (ids.length || codes.length) && !cid;
      if (invalid) history.replaceState(null, '', location.pathname);
      show(sample || samples[0]);
      if (invalid) status('Invalid compound link. Showing Aspirin.', true);
      else status();
    }
  } catch (error) {
    status(error.message + ' Reload to try again.', true);
  } finally {
    $('lookup').inert = false;
  }
}
start();
