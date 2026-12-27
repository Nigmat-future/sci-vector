import { catalog, plateAddress, readPlate } from './catalog.js';
import { vector } from './drawing.js';
import { forDisplay } from './import-graph.js';
import { downloadFile } from './files.js';
import { studioAction } from './bridge.js';

const $ = (id) => document.getElementById(id);
let current, request = 0;
const status = (s) => { $('status').textContent = s; };
studioAction({
  follow: $('share'),
  report: status,
  artwork() {
    const { graph, record, look, item } = current;
    const title = [graph.title, look, record.assembly && 'Assembly ' + record.assembly, record.doi]
      .filter(Boolean).join(' · ');
    return { graph: { ...graph, title }, source: 'Gallery - ' + item.id };
  },
});
const serial = (i) => String(i + 1).padStart(2, '0');
function link(label, url) {
  const a = document.createElement('a');
  a.textContent = label;
  a.href = url;
  return a;
}
function sources({ record, item, look, graph }) {
  const info = $('sources');
  info.replaceChildren();
  if (record.pdb) {
    info.append(link('PDB ' + record.pdb + ' ↗', 'https://www.rcsb.org/structure/' + record.pdb));
    if (record.assembly) info.append(' · Assembly ' + record.assembly);
    if (record.doi) info.append(' · ', link('Article ↗', 'https://doi.org/' + record.doi));
    if (look) info.append(' · ', link('Rotate in Molecules ↗', 'molecules.html?id=' + item.id + '&look=' + look));
  } else info.append('Original schematic · Positions and sizes are illustrative.');
  const note = document.createElement('p');
  note.textContent = [record.note, record.composition || record.surface].filter(Boolean).join(' ');
  info.append(note);
  status(graph.layers.filter((l) => l.marks.length).length + ' editable layers · ' + graph.w + ' × ' + graph.h);
}
function ready(on) {
  $('print').setAttribute('aria-busy', String(!on));
  for (const button of document.querySelectorAll('.tools button')) button.disabled = !on;
  for (const key of ['remix', 'connected']) if (!on) $(key).removeAttribute('href');
}
async function show(id, look) {
  const n = ++request;
  ready(false);
  status('Drawing…');
  try {
    const entry = await readPlate(id, look);
    if (n !== request) return;
    const { item, graph, page } = entry;
    const svg = vector(forDisplay(graph));
    for (const g of svg.querySelectorAll('g')) g.removeAttribute('id');
    $('print').replaceChildren(svg);
    $('print').style.backgroundColor = '#' + (page || 'FCFCF8');
    $('name').textContent = item.name;
    $('style').hidden = !entry.look;
    if (entry.look) $('looks').value = entry.look;
    [...$('index').children].forEach((button, i) => {
      button.setAttribute('aria-pressed', String(button.dataset.id === id));
      if (button.dataset.id === id) $('number').textContent = 'Plate ' + serial(i);
    });
    const query = plateAddress(id, entry.look);
    history.replaceState(null, '', query);
    $('remix').href = 'import.html' + query;
    $('connected').href = 'connected.html' + query;
    document.title = item.name + ' · Sci Vector gallery';
    current = entry;
    sources(entry);
    ready(true);
  } catch (error) {
    status(error.message);
    if (current?.look) $('looks').value = current.look;
  }
}
async function start() {
  ready(false);
  const { entries, looks } = await catalog();
  $('total').textContent = entries.length + ' plates';
  for (const [value, name] of looks) $('looks').add(new Option(name, value));
  $('looks').onchange = () => show(current.item.id, $('looks').value);
  entries.forEach((item, i) => {
    const row = document.createElement('button');
    row.dataset.id = item.id;
    const thumb = new Image();
    thumb.src = (item.look ? 'molecules/' : 'plates/') + item.id.toLowerCase() + '.png';
    thumb.alt = '';
    const label = document.createElement('span');
    label.textContent = item.name;
    const type = document.createElement('small');
    type.textContent = item.type || item.id;
    row.append(serial(i), thumb, label, type);
    row.onclick = () => {
      if (matchMedia('(max-width: 880px)').matches) $('number').scrollIntoView({ block: 'start' });
      show(item.id, item.look);
    };
    $('index').append(row);
  });
  const q = new URLSearchParams(location.search);
  await show(q.get('plate') || entries[0].id, q.get('look'));
}
for (const button of document.querySelectorAll('[data-format]')) {
  button.onclick = async () => {
    const { graph, item, look } = current;
    const n = request;
    button.disabled = true;
    try {
      const file = await downloadFile(forDisplay(graph), button.dataset.format, [item.id, look].filter(Boolean).join('-'));
      if (n === request) status('Prepared ' + file + '.');
    } catch (error) {
      if (n === request) status(error.message);
    } finally {
      if (n === request) button.disabled = false;
    }
  };
}
$('share').onclick = async () => {
  try {
    await navigator.clipboard.writeText(location.href);
    status('Link copied with the current plate and style.');
  } catch { status('Copy the link from the address bar.'); }
};
start().catch((e) => status(e.message));
