import {maxBytes,requireThat} from './cif.js';
import {examples} from './examples.js';
import {library} from './library.js';

const doiPattern = /^(?:https?:\/\/(?:dx\.)?doi\.org\/|doi:\s*)?(10\.5517\/[a-z0-9._-]+)$/i;

function entry(value, database) {
  const input = value.trim();
  const doi = input.match(doiPattern);
  if (doi) return doi[1].toLowerCase();
  const match = input.match(/^(?:(COD|CCDC)[\s:#-]*)?([1-9]\d{0,8})$/i);
  const db = match?.[1]?.toUpperCase() || database;
  requireThat(match && (db === 'CCDC' || match[2].length === 7),
    'Use a seven-digit COD ID, a CCDC number or a CCDC DOI starting with 10.5517/.');
  return db + ' ' + match[2];
}

// Only use identifiers explicitly present in the file. Never infer an archive
// from digits in a filename or silently try a second database.
export function keys(block) {
  const t = block.tags, list = [];
  const dep = t._database_code_depnum_ccdc_archive?.trim().match(/^(?:CCDC[\s:#-]*)?([1-9]\d{0,8})$/i);
  if (dep) list.push('CCDC ' + dep[1]);
  if (/^[1-9]\d{6}$/.test(t._cod_database_code)) list.push('COD ' + t._cod_database_code);
  const doi = t._audit_block_doi?.trim().match(doiPattern);
  if (doi) list.push(doi[1].toLowerCase());
  return list;
}

function recordURL(key) {
  if (key.startsWith('COD ')) return 'https://www.crystallography.net/cod/' + key.slice(4) + '.html';
  if (key.startsWith('CCDC ')) return 'https://www.ccdc.cam.ac.uk/services/structures?pid=ccdc:' + key.slice(5) + '&sid=SciVector';
  return 'https://doi.org/' + key;
}

export function bindFinder($, {current, open, fileText, fetchCod, desktop, direct, warn}) {
  const database = $('database'), field = $('entry'), area = $('sources');
  const shelf = desktop ? null : library($, current, keys, file => load(file.data, '', file.id));
  $('saved').hidden = desktop;
  let request, pending = '';
  function reset() {
    request?.abort();
    request = null;
    pending = '';
    $('notice').hidden = true;
    $('find').disabled = false;
    $('official').removeAttribute('href');
  }
  function begin() {
    reset();
    request = new AbortController();
    return request.signal;
  }
  function say(message, key = '', error = false) {
    $('notice').hidden = false;
    $('result').textContent = message;
    $('result').classList.toggle('error', error);
    $('official').hidden = !key;
    $('useCCDC').hidden = !(error && key.startsWith('COD '));
    if (key) {
      $('official').href = recordURL(key);
      $('official').textContent = key.startsWith('COD ') ? 'Open COD ↗' : 'Open CCDC ↗';
    }
  }
  function changeDatabase() {
    reset();
    const cod = database.value === 'COD';
    field.placeholder = cod ? '7-digit ID' : 'Number or DOI';
    $('find').textContent = cod ? 'Draw' : 'Find';
    field.title = !cod ? 'Find a saved CIF or visit CCDC Access Structures'
      : direct ? 'Request one file from the Crystallography Open Database'
      : 'Look up one public record in the July 2026 COD snapshot on Hugging Face';
  }
  function display(text, key, savedID) {
    open(text, key);
    shelf?.opened(savedID);
    const label = key || keys(current().blocks[current().blockIndex])[0] || '';
    if (label) database.value = label.startsWith('COD ') ? 'COD' : 'CCDC';
    field.value = label.replace(/^(COD|CCDC) /, '');
    changeDatabase();
    if (savedID) say('Opened the saved CIF from this browser.');
  }
  async function load(file, key, savedID) {
    const signal = begin();
    try {
      const text = await fileText(file);
      if (!signal.aborted) display(text, key, savedID);
    } catch (error) {
      if (signal.aborted) return;
      pending = key;
      warn(error);
      say(error.message + (key ? ' Dismiss to open an unrelated file.' : ''), key, true);
    }
  }
  async function find(key) {
    const signal = begin(), cod = key.startsWith('COD '), id = key.slice(4);
    let timer;
    try {
      $('find').disabled = true;
      const {raw, blocks, blockIndex} = current();
      if (keys(blocks[blockIndex]).includes(key)) {
        reset();
        say(key + ' is already open.');
        return;
      }
      if (blocks.some(b => keys(b).includes(key))) {
        open(raw, key);
        field.value = key.replace(/^(COD|CCDC) /, '');
        reset();
        say('Opened ' + key + ' from the current CIF.');
        return;
      }
      const saved = await shelf?.find(key);
      if (signal.aborted) return;
      if (saved) {
        await load(saved.data, key, saved.id);
        return;
      }
      if (cod && Object.hasOwn(examples, id)) {
        display(examples[id], key, 0);
        return;
      }
      if (!cod) {
        pending = key;
        say('For ' + key + ', complete verification at CCDC and drop the downloaded CIF here. Still showing ' + $('code').textContent + '.', key);
        return;
      }
      say('Looking up ' + key + (direct ? ' at COD…' : ' in the July 2026 COD snapshot on Hugging Face…'));
      timer = setTimeout(() => {
        if (signal.aborted) return;
        reset();
        pending = key;
        say('Lookup timed out. Download ' + key + ' and choose Open CIF.', key, true);
      }, 30000);
      const record = await fetchCod(id, signal);
      const text = typeof record === 'string' ? record : record.cif;
      if (signal.aborted) return;
      requireThat(new TextEncoder().encode(text).length <= maxBytes, 'The CIF exceeds 16 MiB.');
      display(text, key);
      const source = record.mirror ? ' from the University of Granada mirror. Check COD for revisions.'
        : direct ? '.' : ' from the July 2026 COD snapshot on Hugging Face. Check COD for revisions.';
      say('Opened ' + key + source, key);
    } catch (error) {
      if (signal.aborted) return;
      pending = key;
      const reason = error instanceof TypeError ? 'Could not reach the database.' : error.message;
      say(reason + ' Download ' + key + ' and choose Open CIF. The drawing is unchanged.', key, true);
    } finally {
      clearTimeout(timer);
      if (!signal.aborted) $('find').disabled = false;
    }
  }
  changeDatabase();
  field.oninput = () => {
    const prefix = field.value.trim().match(/^(COD|CCDC)(?=[\s:#\d-]|$)/i);
    if (prefix) database.value = prefix[1].toUpperCase();
    if (doiPattern.test(field.value.trim())) database.value = 'CCDC';
    changeDatabase();
  };
  database.onchange = () => { field.value = ''; changeDatabase(); field.focus(); };
  $('lookup').onsubmit = event => {
    event.preventDefault();
    reset();
    try { find(entry(field.value, database.value)); }
    catch (error) { say(error.message, '', true); }
  };
  $('useCCDC').onclick = () => {
    const number = pending.slice(4);
    database.value = 'CCDC';
    field.value = number;
    changeDatabase();
    find('CCDC ' + number);
  };
  field.onfocus = () => field.select();
  $('dismiss').onclick = () => { reset(); field.value = ''; };
  $('pick').onclick = () => $('upload').click();
  $('upload').onchange = () => {
    const file = $('upload').files[0];
    $('upload').value = '';
    if (file) load(file, pending);
  };
  for (const button of area.querySelectorAll('[data-cod]')) {
    button.onclick = () => display(examples[button.dataset.cod], 'COD ' + button.dataset.cod, 0);
  }
  const desk = area.parentElement;
  desk.addEventListener('dragover', event => {
    if (event.dataTransfer.types.includes('Files')) {
      event.preventDefault();
      event.dataTransfer.dropEffect = 'copy';
    }
  });
  desk.addEventListener('drop', event => {
    if (!event.dataTransfer.types.includes('Files')) return;
    event.preventDefault();
    event.stopPropagation();
    if (event.dataTransfer.files.length === 1) load(event.dataTransfer.files[0], pending);
    else say('Drop one CIF at a time.', '', true);
  });
  shelf?.opened(0);
  return reset;
}
