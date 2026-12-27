import { outer } from '../drawing.js';
import { overBudget, studioAction } from '../bridge.js';
import { downloadFile } from '../files.js';
import { still, about, times, vector } from '../crystal/projection.js';
import { readDiagram, drawDiagram, pens } from './diagram.js';
import { classify, lookup, compute, examples } from './lookup.js';

import { checkMolecule, checkedLayout } from './validate.js';

const $ = (id) => document.getElementById(id);
const press = (button, on) => button.setAttribute('aria-pressed', String(on));
const twoDigits = (n) => String(n).padStart(2, '0');
const viewNames = { '2d': '2D structure', ball: 'Ball-and-stick', space: 'Space-filling' };
const inputs = {
  name: ['Compound name', 'Search PubChem by name', 'text'],
  cid: ['PubChem CID', 'Enter a PubChem CID, e.g. 2244', 'numeric'],
  smiles: ['SMILES', 'Paste SMILES, e.g. CCO · processed locally', 'text'],
};
let mode = 'name',
  view = '2d',
  pen = 0,
  material = 0,
  turn = still,
  focus = '';
let record, model, modelTools, current, request, drag, frame, samples, editor, sketchJob;
const stage = $('stage');
const flat = () => view === '2d';
const style = () => (flat() ? pens[pen] : modelTools.materials[material]);

function status(message = '', error = false) {
  $('status').textContent = message;
  $('status').classList.toggle('error', error);
}
studioAction({
  follow: $('export'),
  report: status,
  artwork() {
    if (!current) paint();
    const source = record.cid ? 'PubChem CID ' + record.cid : record.edited ? 'Local sketch' : 'Local SMILES';
    const label = flat() ? source : source + ' - computed 3D';
    if (!overBudget(current) || flat()) return { graph: current, source: label };
    if (!confirm('This conformer exceeds the Studio limit. Use a lighter rendering? ' +
        'It keeps the projection and atom positions but reduces shading and may omit element labels.')) return;
    const graph = modelTools.drawModel(model, style(), {
      title: current.title + ' · Simplified rendering', turn, space: view === 'space',
      clear: $('clear').checked, focus, mini: true,
    });
    return { graph, source: label + ' - simplified' };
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
  const source = record.cid ? 'PubChem CID ' + record.cid : 'Local SMILES';
  const method = flat()
    ? '2D structure'
    : 'Computed conformer · OpenChemLib' + (record.spatial.optimized ? ' + MMFF94s' : '');
  const title = [record.title.slice(0, 180), source, flat() ? null : method, viewNames[view], f.name]
    .filter(Boolean)
    .join(' · ');
  const graph = flat()
    ? drawDiagram($('cip').checked ? record.stereo : record.plain, f, {
        title,
        weight: Number($('weight').value) / 100,
        clear,
      })
    : modelTools.drawModel(model, f, { title, turn, space: view === 'space', clear, focus, mini: quick });
  const svg = vector(graph, '', quick && $('art').firstElementChild);
  if (quick) return;
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', title);
  $('art').replaceChildren(svg);
  current = graph;
  const num = twoDigits(active + 1);
  $('count').textContent = num + ' / ' + twoDigits($('looks').childElementCount);
  [...$('looks').children].forEach((b, i) => press(b, i === active));
  $('finish').textContent = f.name;
  $('hint').textContent = flat() ? '' : 'Drag to turn';
  $('defaultWeight').textContent = $('weight').value + '%';
  $('method').textContent = flat()
    ? record.reason ||
      (record.isotope
        ? 'Isotopes are shown on the drawing.'
        : record.unspecified
          ? 'Some stereochemistry is unspecified.'
          : '')
    : method +
      (record.unspecified
        ? ' · One possible stereoisomer'
        : view === 'space'
          ? ' · Approx. van der Waals radii'
          : '');
  if (flat() && record.suggestCif) {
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
function display(next) {
  const changed = flat() !== (next === '2d');
  drag = null;
  stage.classList.remove('held');
  view = next;
  if (flat()) model = null;
  else if (!model || model.hydrogen !== $('hydrogen').checked)
    model = modelTools.prepareModel(record.spatial, $('hydrogen').checked);
  for (const button of $('views').children) {
    press(button, button.dataset.view === view);
    button.disabled = !!record.reason && button.dataset.view !== '2d';
    button.title = button.disabled ? record.reason : '';
  }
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
  return { ...info, ...drawing, plain, stereo, unspecified };
}
function show(next) {
  record = next;
  focus = '';
  turn = still;
  $('subject').textContent = record.title;
  $('notation').textContent = record.smiles;
  const q = record.charge;
  $('formula').textContent =
    record.formula.replace(/\d/g, (n) => '₀₁₂₃₄₅₆₇₈₉'[n]) +
    (q
      ? (Math.abs(q) === 1 ? '' : String(Math.abs(q)).replace(/\d/g, (n) => '⁰¹²³⁴⁵⁶⁷⁸⁹'[n])) +
        (q > 0 ? '⁺' : '⁻')
      : '');
  $('mass').textContent = Number.isFinite(record.weight) ? record.weight.toFixed(2) + ' g/mol' : '';
  $('mass').title = 'Molar mass calculated from the structure';
  $('source').removeAttribute('href');
  $('share').hidden = !record.cid;
  $('share').textContent = 'Copy link';
  // Never put a local drawing or a pasted string into a URL.
  if (new URLSearchParams(location.search).has('cid')) {
    history.replaceState(null, '', location.pathname + (record.cid ? '?cid=' + record.cid : ''));
  }
  if (record.cid) {
    $('source').textContent = 'PubChem CID ' + record.cid + ' ↗';
    $('source').href = 'https://pubchem.ncbi.nlm.nih.gov/compound/' + record.cid;
  } else $('source').textContent = record.edited ? 'Local sketch' : 'Local SMILES';
  for (const b of $('samples').children) press(b, Number(b.dataset.cid) === record.cid);
  display('2d');
  $('edit').disabled = $('export').disabled = false;
}
function cancel() {
  request?.abort();
  request = null;
  $('cancel').hidden = true;
  $('export').disabled = $('edit').disabled = !record;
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
      $('edit').disabled = $('export').disabled = !record;
      request = null;
    }
  }
}
function find(query) {
  const local = query.mode === 'smiles';
  inputMode(query.mode);
  $('entry').value = query.value;
  return work(local ? 'Drawing locally…' : 'Looking up the compound at PubChem…', async (signal) => {
    const info = await lookup(
      query,
      local ? signal : AbortSignal.any([signal, AbortSignal.timeout(15000)]),
    );
    const drawing = await compute(info.smiles, '2d', signal);
    signal.throwIfAborted();
    show(ready(info, drawing));
  });
}
for (const button of $('modes').children)
  button.onclick = () => {
    cancel();
    inputMode(button.dataset.mode, true);
  };
$('entry').oninput = () => {
  cancel();
};
$('lookup').onsubmit = (e) => {
  e.preventDefault();
  try {
    find(classify($('entry').value, mode));
  } catch (error) {
    status(error.message, true);
  }
};
for (const button of $('views').children)
  button.onclick = () => {
    const next = button.dataset.view;
    if (!record) return;
    if (next === '2d' || record.spatial) {
      cancel();
      if (next !== view) display(next);
      return;
    }
    work('Computing a 3D conformer locally. Large models can take up to 90 seconds…', async (signal) => {
      try {
        modelTools ??= await import('./model.js');
      } catch {
        throw Error('Could not load the 3D drawing tools. Reload to try again.');
      }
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
  drag = { id: e.pointerId, x: e.clientX, y: e.clientY, dx: 0, dy: 0, turn };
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
  turn = times(about([-y, x, 0], Math.hypot(x, y) * 0.4), drag.turn);
  schedule(true);
};
stage.onpointerup =
  stage.onpointercancel =
  stage.onlostpointercapture =
    (e) => {
      if (drag?.id !== e.pointerId) return;
      drag = null;
      stage.classList.remove('held');
      if (!current) paint();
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
$('hydrogen').onchange = () => {
  focus = '';
  display(view);
};
$('share').onclick = async () => {
  if (!record?.cid) return;
  const link = new URL(location.pathname, location.origin);
  link.searchParams.set('cid', record.cid);
  try {
    await navigator.clipboard.writeText(link.href);
    $('share').textContent = 'Link copied';
    setTimeout(() => { $('share').textContent = 'Copy link'; }, 1600);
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
    const file = ['chemistry', record.cid || 'local', view, style().id].join('-');
    try {
      button.disabled = true;
      $('saving').textContent = 'Preparing export…';
      $('saving').textContent = 'Exported ' + (await downloadFile(current, button.dataset.format, file));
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
    const ids = new URLSearchParams(location.search).getAll('cid');
    const cid = ids.length === 1 && /^[1-9]\d{0,9}$/.test(ids[0]) ? ids[0] : null;
    const sample = samples.find((item) => String(item.cid) === cid);
    if (cid && !sample) {
      $('lookup').inert = false;
      await find({ mode: 'cid', value: cid });
    } else {
      if (ids.length && !cid) history.replaceState(null, '', location.pathname);
      show(sample || samples[0]);
      if (ids.length && !cid) status('Invalid compound link. Showing Aspirin.', true);
      else status();
    }
  } catch (error) {
    status(error.message + ' Reload to try again.', true);
  } finally {
    $('lookup').inert = false;
  }
}
start();
