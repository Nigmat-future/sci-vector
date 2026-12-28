import { records, plotRecipe } from './table.js';
import { plot } from './plot.js';
import { vector } from './drawing.js';
import { forDisplay } from './import-graph.js';

const $ = id => document.getElementById(id);
const escape = text => /[",]/.test(text) ? '"' + text.replaceAll('"', '""') + '"' : text;

// Use the same validated recipe for preview, creation, and future source edits.
function tableRecipe(text, style, header) {
  const rows = records(text, text.includes('\t') ? '\t' : ',', false);
  const first = rows[0];
  const fields = first.map(name => name.toLowerCase());
  const standard = fields.includes('label') && fields.includes('value');
  if (!standard && first.length !== 2)
    throw Error('Use two columns, or name columns label,value with optional id,low,high,unit.');
  const hasHeader = standard || (header ?? !Number.isFinite(Number(first[1])));
  const heading = !standard && hasHeader ? first[1] : 'Value';
  if (!standard) rows.splice(0, hasHeader ? 1 : 0, ['label', 'value']);
  const csv = rows.map(row => row.map(escape).join(',')).join('\n');
  const recipe = plotRecipe({ kind: 'plot', style, digits: 'source', csv, heading, min: '', max: '' });
  return { recipe, hasHeader, standard, count: rows.length - 1 };
}

export function chartStart(create) {
  const input = $('table-data'), file = $('table-file'), result = $('table-view');
  const button = $('draw-table'), info = $('chart-status'), header = $('heading-row');
  const style = $('chart-type'), back = $('edit-table');
  const initial = info.textContent;
  let ready, revision = 0, headerOverride;
  function showData(error) {
    ready = null;
    result.replaceChildren();
    input.hidden = false;
    button.disabled = back.hidden = result.hidden = $('heading-option').hidden = true;
    info.classList.toggle('error', !!error);
    info.textContent = error || initial;
  }
  function update(preview) {
    revision++;
    showData();
    if (!input.value.trim()) return;
    try {
      const { recipe, count, standard, hasHeader } = tableRecipe(input.value, style.value, headerOverride);
      const { graph } = plot(recipe);
      ready = { graph, recipe };
      header.checked = hasHeader;
      $('heading-option').hidden = standard;
      button.disabled = false;
      const source = !standard && hasHeader ? 'First row used as header · ' : '';
      info.textContent = source + count + (count === 1 ? ' data row' : ' data rows') + ' · ' + graph.title;
      if (!preview) return;
      const art = vector(forDisplay(graph));
      art.querySelectorAll('[id]').forEach(node => node.removeAttribute('id'));
      art.setAttribute('role', 'img');
      art.setAttribute('aria-label', graph.title);
      result.append(art);
      input.hidden = true;
      back.hidden = result.hidden = false;
    } catch (err) {
      showData(err.message);
      if (headerOverride !== undefined) $('heading-option').hidden = false;
    }
  }
  async function load(source, insert, notice) {
    const ticket = ++revision;
    if (!insert) {
      showData();
      headerOverride = undefined;
      info.textContent = 'Reading table…';
    }
    try {
      if (source.size > 65536) throw Error('Choose a CSV or TSV file up to 64 KiB.');
      const text = new TextDecoder('utf-8', { fatal: true }).decode(await source.arrayBuffer());
      if (ticket !== revision) return;
      if (!text.trim()) throw Error('The file has no data rows.');
      if (insert) return insert(tableRecipe(text, 'points').recipe);
      input.value = text;
      update(true);
    } catch (e) {
      if (ticket !== revision) return;
      const message = e instanceof TypeError ? 'Choose a UTF-8 CSV or TSV file.' : e.message;
      if (insert) notice(message, true);
      else showData(message);
    }
  }
  input.oninput = e => {
    const paste = e.inputType === 'insertFromPaste';
    if (paste || !input.value.trim()) headerOverride = undefined;
    update(paste);
  };
  $('load-table').onclick = () => file.click();
  file.onchange = () => {
    const source = file.files[0];
    file.value = '';
    if (source) load(source);
  };
  header.onchange = () => {
    headerOverride = header.checked;
    update(true);
  };
  style.onchange = () => update(true);
  back.onclick = () => {
    result.hidden = back.hidden = true;
    input.hidden = false;
    input.focus();
  };
  button.onclick = async () => {
    if (!ready) return;
    const { graph, recipe } = ready;
    if (await create(graph, recipe)) {
      headerOverride = undefined;
      input.value = '';
      showData();
    }
  };
  return { load };
}
