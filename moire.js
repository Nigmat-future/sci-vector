import { loadDrawing, svg } from './drawing.js';
import { saveBlob } from './files.js';
import { moirePlate } from './moire-plate.js';
import { studioAction } from './bridge.js';
import { moireGraph } from './visual-graphs.js';

const $ = (id) => document.getElementById(id);
const slider = $('angle'), layers = $('layers'), field = $('lattices');
const download = document.querySelector('[data-format=pptx]');
const params = new URLSearchParams(location.search);

function remember() {
  const layer = layers.querySelector('[aria-pressed=true]').value;
  history.replaceState(null, '', '?' + new URLSearchParams({ angle: slider.value, layer }));
}

async function start() {
  field.setAttribute('aria-busy', 'true');
  $('retry').hidden = true;
  try {
    const response = await fetch('./moire-model.json');
    if (!response.ok) throw new Error();
    const model = await response.json();
    slider.max = model.maxAngle;
    const angle = params.get('angle');
    slider.value = angle && Number.isInteger(Number(angle) * 10) && angle >= 0 && angle <= model.maxAngle
      ? Number(angle) : 5;
    const layer = [...layers.children].find((b) => b.value === params.get('layer'))?.value || 'both';
    for (const option of layers.children) option.setAttribute('aria-pressed', option.value === layer);
    const plate = moirePlate(model, svg, {
      slider, layers, value: $('degrees'), number: $('ratio'),
      explanation: $('explanation'), formula: $('formula'),
    });
    field.replaceChildren(plate);
    studioAction({
      follow: download,
      artwork() {
        const visible = layers.querySelector('[aria-pressed=true]').value;
        const twist = visible === 'lower' ? 0 : slider.valueAsNumber;
        return {
          graph: moireGraph(model, twist, visible, plate),
          source: 'Moire - ' + visible + ' - ' + twist.toFixed(1) + ' deg',
        };
      },
      report: (message) => { $('saving').textContent = message; },
    });
    layers.inert = false;
    slider.addEventListener('change', remember);
    layers.onclick = remember;
    $('restore').onclick = () => {
      slider.value = 5;
      layers.querySelector('[value=both]').click();
    };
    $('restore').disabled = download.disabled = false;
  } catch {
    field.querySelector('p').textContent = 'Could not load the lattices.';
    $('retry').hidden = false;
  } finally {
    field.setAttribute('aria-busy', 'false');
  }
}

download.onclick = async () => {
  const twist = slider.valueAsNumber;
  const angle = twist.toFixed(1);
  download.disabled = true;
  $('saving').textContent = 'Preparing both lattices at ' + angle + '°…';
  try {
    const [{ zipPresentation }, parts] = await Promise.all([import('./pptx.js'), loadDrawing('./moire.svz')]);
    const slide = 'ppt/slides/slide1.xml', notes = 'ppt/notesSlides/notesSlide1.xml';
    parts[slide] = parts[slide].replace('{rotation}', Math.round(twist * 60000));
    parts[notes] = parts[notes].replace('{angle}', angle);
    saveBlob(await zipPresentation(parts), 'moire-' + angle + 'deg.pptx');
    $('saving').textContent = '';
  } catch {
    $('saving').textContent = 'Could not create the slide. Check your connection and try again.';
  } finally {
    download.disabled = false;
  }
};
$('retry').onclick = start;
start();
