import { loadDrawing } from './drawing.js';
import { saveBlob } from './files.js';
import { studioAction } from './bridge.js';
import { sectionGraph } from './visual-graphs.js';

const $ = (id) => document.getElementById(id);
const cuts = [...$('cuts').children], styles = [...$('styles').children];
const downloads = document.querySelectorAll('[data-format]');
const params = new URLSearchParams(location.search);
const cache = new Map();
let cut = cuts.find((b) => b.value === params.get('cut'))?.value || 'deep';
let style = styles.find((b) => b.value === params.get('style'))?.value || 'focused';
let revision = 0, active, saving = false;
studioAction({
  follow: downloads[0],
  artwork: () => ({
    graph: sectionGraph(active.chunks, active.finish),
    source: 'Sections - ' + active.name + ' - ' + active.finish,
  }),
  report: (message) => { $('saving').textContent = message; },
});

function enableDownloads() {
  for (const button of downloads) button.disabled = !active || saving;
}

async function show() {
  const current = ++revision;
  const name = cut, finish = style;
  for (const b of cuts) b.setAttribute('aria-pressed', b.value === name);
  for (const b of styles) b.setAttribute('aria-pressed', b.value === finish);
  active = null;
  enableDownloads();
  $('inspect').disabled = true;
  $('view').setAttribute('aria-busy', 'true');
  $('frame').hidden = true;
  $('loading').textContent = 'Opening the ' + name + ' cut…';
  $('visibility').textContent = 'Observation field';
  $('observation').textContent = 'The circle tracks the same field in all three cuts.';
  $('retry').hidden = true;
  if (!saving) $('saving').textContent = '';
  let url;
  try {
    if (!cache.has(name)) {
      const loaded = loadDrawing('./section-plates/' + name + '.svz');
      cache.set(name, loaded);
      loaded.catch(() => cache.delete(name));
    }
    const { frame, paths, styles } = await cache.get(name);
    if (revision !== current) return;
    const chunks = styles[finish].map((part) => typeof part === 'number' ? paths[part] : part);
    const file = new Blob(chunks, { type: 'image/svg+xml' });
    const image = new Image();
    image.alt = name[0].toUpperCase() + name.slice(1) + ' vesicle cut with 3× detail. ' + frame.status + '.';
    url = URL.createObjectURL(file);
    image.src = url;
    await image.decode();
    if (revision !== current) return;
    $('frame').replaceChildren(image);
    $('frame').hidden = false;
    $('view').classList.toggle('original', finish === 'original');
    $('loading').textContent = '';
    $('inspect').disabled = false;
    $('visibility').textContent = frame.status;
    $('observation').textContent = frame.marker_source_xy
      ? 'The dark dot marks the part of cargo 06 exposed at the lower rim. Compare the same field in the middle cut.'
      : 'The membrane covers cargo 06. Choose Deep to see it appear in the same 3× field.';
    active = { file, name, finish, chunks };
  } catch {
    if (revision !== current) return;
    cache.delete(name);
    $('loading').textContent = 'Could not open this cut.';
    $('retry').hidden = false;
  } finally {
    if (url) URL.revokeObjectURL(url);
    if (revision === current) {
      $('view').setAttribute('aria-busy', 'false');
      enableDownloads();
    }
  }
}

for (const button of [...cuts, ...styles]) {
  button.onclick = () => {
    if (cuts.includes(button)) cut = button.value;
    else style = button.value;
    history.replaceState(null, '', '?' + new URLSearchParams({ cut, style }));
    show();
  };
}
$('retry').onclick = show;
$('inspect').onclick = () => {
  const zoom = $('view').classList.toggle('enlarged');
  $('inspect').setAttribute('aria-pressed', zoom);
  $('inspect').textContent = zoom ? 'Whole plate' : 'Enlarge detail';
};

async function save(type) {
  const { file, name, finish } = active;
  if (type === 'svg') {
    saveBlob(file, 'vesicle-' + name + '.svg');
    return;
  }
  saving = true;
  enableDownloads();
  const deck = type === 'pptx';
  const path = deck ? finish + '.pptx' : name + '-' + finish + '.pdf';
  $('saving').textContent = deck ? 'Opening three slides…' : 'Opening the ' + name + ' cut…';
  try {
    const response = await fetch('./section-plates/' + path);
    if (!response.ok) throw new Error();
    const blob = await response.blob();
    const signature = await blob.slice(0, 4).text();
    if (deck ? !signature.startsWith('PK') : signature !== '%PDF') throw new Error();
    saveBlob(blob, deck ? 'vesicle-sections.pptx' : 'vesicle-' + name + '.pdf');
    $('saving').textContent = '';
  } catch {
    $('saving').textContent = 'Could not download the file. Check your connection and try again.';
  } finally {
    saving = false;
    enableDownloads();
  }
}
for (const button of downloads) button.onclick = () => save(button.dataset.format);
show();
