import { plotSample, plotRecipe, changes, table } from './table.js';
import { launchSource } from './bridge.js';
import { viewerRecipe, viewers } from './source-state.js';
import { vector } from './drawing.js';
import { validateGraph } from './import-graph.js';

// The same field definitions constrain both controls and recipes read from a project.
const number = (label, initial, min, max, step = 1) => ({ label, initial, min, max, step });
const choice = (label, options) => ({ label, initial: Object.keys(options)[0], options });
const material = choice('Material', { pearl: 'Pearl', clay: 'Matte clay', ink: 'Linework' });
const cut = number('Cut depth (% of radius)', 64, 38, 100);
const period = number('Period L (nm)', 3.5, 0.957, 344, 0.001);
const minimumPeriod = (a) => Math.ceil(1000 * a / (2 * Math.sin(Math.PI / 30))) / 1000;
const camera = {
  yaw: number('Turn (°)', 0, -180, 180),
  pitch: number('Tilt (°)', 0, -90, 90),
};
const objects = {
  plot: {
    title:'Data chart · CSV',
    fields: { style: choice('Chart type', {
      points: 'Dot plot', bars: 'Horizontal bars', lollipop: 'Lollipop', profile: 'Ordered profile',
    }) },
  },
  moire: {
    title: 'Moiré lattice',
    fields: {
      angle: number('Twist angle (°)', 5, 0, 12, 0.1),
      spacing: number('Lattice spacing a (nm)', 0.3, 0.2, 0.6, 0.001),
      diameter: number('Field diameter (nm)', 12, 6, 14, 0.5),
    },
  },
  vesicle: {
    title: 'Vesicle section',
    fields: { material, cut, membrane: number('Membrane width (%)', 10, 6, 18), cargo: number('Cargo particles', 13, 0, 24) },
  },
  mitochondrion: {
    title: 'Mitochondrion section',
    fields: { material, cut, folds: number('Cristae', 7, 3, 11), depth: number('Fold depth (%)', 54, 20, 78) },
  },
  protein: {
    title: 'Protein backbone',
    fields: {
      pdb: choice('PDB entry', { '1A3N': '1A3N · Hemoglobin', '1BL8': '1BL8 · KcsA channel', '1IGT': '1IGT · Antibody' }),
      style: choice('Backbone', { tube: 'Tube', trace: 'Fine trace', beads: 'Beaded trace' }),
      chain: choice('Highlight', { all: 'All chains', A: 'Chain A', B: 'Chain B', C: 'Chain C', D: 'Chain D' }),
      residue: number('Residue in trace (0 hides)', 0, 0, 444),
      ...camera,
    },
  },
  crystal: {
    title: 'Crystal structure',
    fields: {
      cod: choice('COD entry', { '2300557': '2300557 · Sucrose', '7050897': '7050897 · Aspirin' }),
      view: choice('View', { packing: 'Crystal packing', molecule: 'Molecule', thermal: 'Thermal ellipsoids' }),
      style: choice('Style', { porcelain: 'Porcelain', ink: 'Notation', facet: 'Facets' }),
      hydrogen: choice('Hydrogen atoms', { hide: 'Hide', show: 'Show' }),
      focus: choice('Highlight element', { all: 'All atoms', O: 'Oxygen', C: 'Carbon' }),
      ...camera,
    },
  },
};

function defaults(kind) {
  if (kind === "plot") return { ...plotSample };
  const recipe = { kind };
  for (const [key, field] of Object.entries(objects[kind].fields)) recipe[key] = field.initial;
  return recipe;
}

export function validateRecipe(recipe) {
  if (recipe?.kind === 'plot') return plotRecipe(recipe);
  if (recipe?.kind === 'viewer') return viewerRecipe(recipe);
  if (!recipe || typeof recipe !== 'object' || Array.isArray(recipe) ||
      !Object.hasOwn(recipe, 'kind') || typeof recipe.kind !== 'string' || !Object.hasOwn(objects, recipe.kind))
    throw Error('Unknown scientific object.');
  const { kind } = recipe, result = { kind };
  let { fields } = objects[kind];
  // A recipe stores the independent variable only. Never accept conflicting
  // angle and period, or a period that would require more than 12° of twist.
  if (kind === 'moire' && Object.hasOwn(recipe, 'period')) {
    fields = { period, spacing: fields.spacing, diameter: fields.diameter };
  }
  if (Object.keys(recipe).some((key) => key !== 'kind' && !Object.hasOwn(fields, key)))
    throw Error('Unexpected scientific object parameters.');
  for (const [key, field] of Object.entries(fields)) {
    const { options, min, max, step, label } = field;
    const provided = Object.hasOwn(recipe, key);
    if (!provided && key !== 'residue' && key !== 'focus') throw Error('Missing ' + label + '.');
    const value = provided ? recipe[key] : field.initial;
    if (options) {
      if (typeof value !== 'string' || !Object.hasOwn(options, value)) throw Error('Invalid ' + label + '.');
    } else {
      // All numeric fields use at most three decimal places.
      if (!Number.isFinite(value) || value < min || value > max ||
          Math.round(value / step) * (step * 1000) / 1000 !== value)
        throw Error(label + ' must be between ' + min + ' and ' + max + ' in steps of ' + step + '.');
    }
    result[key] = value;
  }
  if (kind === 'moire' && result.period < minimumPeriod(result.spacing))
    throw Error('Use a period of at least ' + minimumPeriod(result.spacing) + ' nm to keep the twist within 12°.');
  return result;
}

function element(tag, className = '', text = '') {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;
  return node;
}

function menu(name, options, value) {
  const select = element('select');
  select.name = name;
  for (const [id, title] of Object.entries(options)) select.add(new Option(title, id));
  select.value = value;
  return select;
}

function control(name, field, value, change) {
  const row = element('div', 'science-field');
  const label = element('label', '', field.label);
  row.append(label);
  if (field.options) {
    const select = menu(name, field.options, value);
    label.append(select);
    select.onchange = () => change(name, select.value);
  } else {
    const { min, max, step } = field;
    const slider = element('input'), input = element('input');
    Object.assign(slider, { type: 'range', min, max, step, value });
    slider.setAttribute('aria-label', field.label + ' slider');
    Object.assign(input, { name, type: 'number', min, max, step, value, required: true });
    label.append(input);
    if (name !== 'period') row.append(slider);
    slider.oninput = () => {
      input.value = slider.value;
      change(name, slider.valueAsNumber);
    };
    input.oninput = () => {
      if (input.validity.valid) slider.value = input.value;
      change(name, input.valueAsNumber);
    };
  }
  return row;
}

// Build into a detached draft. Changing a control or selection invalidates all
// pending previews, including any still waiting for a bundled structure.
function editor(initial, entry, commit) {
  const { kind } = initial;
  const draft = { ...initial };
  const root = element('div', 'science-editor');
  const view = element('div', 'science-view');
  const image = element('div', 'science-image');
  const result = element('strong', 'science-result');
  const caption = element('p', 'science-caption');
  const controls = element('div', 'science-controls');
  const message = element('p', 'science-message');
  const apply = element('button', 'solid', entry ? 'Apply changes' : 'Insert object');
  apply.type = 'button';
  message.setAttribute('role', 'status');
  result.setAttribute('aria-live', 'polite');
  view.append(image, result, caption);
  root.append(view, controls);
  let revision = 0, scheduled, ready;
  function change(key, value) {
    draft[key] = value;
    refresh();
  }
  for (const [key, field] of Object.entries(objects[kind].fields)) {
    if (key !== 'angle') {
      controls.append(control(key, field, draft[key], change));
      continue;
    }
    const driver = choice('Set by', { angle: 'Twist angle', period: 'Period L' });
    const input = element('div');
    const selected = Object.hasOwn(draft, 'period') ? 'period' : 'angle';
    function setDriver(name) {
      const setting = name === 'angle' ? field : period;
      input.replaceChildren(control(name, setting, draft[name], change));
    }
    controls.append(control('driver', driver, selected, (_, name) => {
      const next = ready?.geometry?.[name];
      delete draft.angle;
      delete draft.period;
      if (name === 'angle') draft.angle = Math.max(0.1, Number((next ?? field.initial).toFixed(1)));
      else draft.period = Math.max(minimumPeriod(draft.spacing) || 0, Number((next ?? period.initial).toFixed(3)));
      setDriver(name);
      refresh();
    }), input);
    setDriver(selected);
  }
  const diff = element('ul','plot-diff');
  const review = element('label','plot-review','I checked these changes');
  const checked = element('input');
  checked.type = 'checkbox';
  review.prepend(checked);
  review.hidden = true;
  let updateRows;
  if (kind === 'plot') {
    const input = (key,title,limit) => {
      const label = element('label','plot-input',title);
      const field = element(key==='csv' ? 'textarea' : 'input');
      Object.assign(field,{ name:key,value:draft[key] ?? '',maxLength:limit });
      field.oninput = () => change(key,field.value);
      label.append(field);
      controls.append(label);
      return field;
    };
    input('heading','Chart title',48);
    input('citation','Public source or dataset version (optional)',160);
    const file = element('input');
    Object.assign(file,{ type:'file',accept:'.csv,text/csv' });
    file.setAttribute('aria-label','Load local CSV');
    const help = element('p','','Local CSV · label,value with optional id, low and high, unit. Use stable IDs for updates. Up to 32 rows.');
    controls.append(help,file);
    const csv = input('csv','CSV data',65536);
    csv.spellcheck = false;
    csv.rows = 5;
    let load = 0;
    csv.oninput = () => { load++; change('csv',csv.value); };
    file.onchange = async () => {
      const source = file.files[0];
      if (!source) return;
      file.value = '';
      const id = ++load;
      change('csv','');
      csv.value = '';
      try {
        if (source.size > 65536) throw Error('Use a CSV file up to 64 KiB.');
        const value = new TextDecoder('utf-8',{fatal:true}).decode(await source.arrayBuffer());
        if (id!==load || !root.isConnected) return;
        csv.value = value;
        change('csv',value);
      } catch (error) {
        if (id!==load || !root.isConnected) return;
        cancelAnimationFrame(scheduled);
        image.replaceChildren();
        image.setAttribute('aria-busy','false');
        message.textContent = source.size>65536 ? error.message : 'Could not read a UTF-8 CSV file.';
      }
    };
    const min = input('min', 'Axis minimum', 24);
    const max = input('max', 'Axis maximum', 24);
    min.placeholder = max.placeholder = 'Auto';
    const axis = element('button', 'axis-lock');
    axis.type = 'button';
    axis.onclick = () => {
      if (min.value || max.value) min.value = max.value = '';
      else {
        const { start, end } = table(draft);
        min.value = String(start);
        max.value = String(end);
      }
      Object.assign(draft, { min: min.value, max: max.value });
      refresh();
    };
    const format = control('digits', choice('Values', {
      source: 'As entered', compact: 'Compact', 2: '2 decimals', 3: '3 decimals',
    }), draft.digits ?? 'compact', (_, value) => {
      if (value === 'compact') delete draft.digits;
      else draft.digits = value === 'source' ? value : Number(value);
      refresh();
    });
    const intervals = control('interval', choice('Intervals', {
      none: 'Unspecified', '95% CI': '95% CI', SD: 'SD', SE: 'SE', Range: 'Range',
    }), draft.interval ?? 'none', (_, value) => {
      if (value === 'none') delete draft.interval;
      else draft.interval = value;
      refresh();
    });
    const accents = element('details', 'row-colors');
    const colors = element('div');
    accents.append(element('summary', '', 'Row colours by ID'), colors);
    let rowKey;
    updateRows = (recipe) => {
      axis.textContent = draft.min || draft.max ? 'Use automatic limits' : 'Fix current axis limits';
      axis.disabled = !recipe && !draft.min && !draft.max;
      accents.hidden = !recipe;
      if (!recipe) return;
      const data = table(recipe);
      intervals.hidden = !data.intervals;
      const key = JSON.stringify(data.rows.map((r) => [r.id, r.label]));
      if (key === rowKey) return;
      rowKey = key;
      colors.replaceChildren();
      for (const row of data.rows) {
        const line = element('div');
        const title = element('label', '', row.id === row.label ? row.label : row.id + ' · ' + row.label);
        const swatch = element('input');
        Object.assign(swatch, { type: 'color', value: '#' + (row.color || '14716F') });
        const clear = element('button', '', 'Reset');
        clear.type = 'button';
        clear.disabled = !row.color;
        clear.setAttribute('aria-label', 'Reset colour for ' + row.id);
        const set = (value) => {
          const active = new Set(table(draft).rows.map((r) => r.id));
          const values = new Map((draft.colors || []).filter(([id]) => active.has(id)));
          if (value) values.set(row.id, value);
          else values.delete(row.id);
          if (values.size) draft.colors = [...values];
          else delete draft.colors;
          clear.disabled = !value;
          swatch.value = '#' + (value || '14716F');
          refresh();
        };
        swatch.onchange = () => set(swatch.value.slice(1).toUpperCase());
        clear.onclick = () => set(null);
        title.prepend(swatch);
        line.append(title, clear);
        colors.append(line);
      }
    };
    controls.append(axis, format, intervals, accents, diff, review);
    checked.onchange = () => { apply.disabled = !checked.checked || !ready; };
  }
  if (entry?.edited) {
    controls.append(element('p', 'science-warning', 'Applying will overwrite hand edits to this object. You can undo the change.'));
    apply.textContent = 'Replace hand edits';
  }
  controls.append(message, apply);
  function refresh() {
    const ticket = ++revision;
    cancelAnimationFrame(scheduled);
    ready = null;
    checked.checked = false;
    review.hidden = true;
    diff.replaceChildren();
    apply.disabled = true;
    message.textContent = '';
    if (updateRows) updateRows(null);
    image.setAttribute('aria-busy', 'true');
    scheduled = requestAnimationFrame(async () => {
      if (!root.isConnected) return;
      try {
        const recipe = validateRecipe(draft);
        const { generate } = await import('./science-graphs.js');
        if (ticket !== revision || !root.isConnected) return;
        const output = await generate(recipe);
        if (ticket !== revision || !root.isConnected) return;
        const graph = validateGraph(output.graph);
        const artwork = vector(graph);
        artwork.querySelectorAll('[id]').forEach((node) => node.removeAttribute('id'));
        artwork.setAttribute('role', 'img');
        artwork.setAttribute('aria-label', graph.title);
        image.replaceChildren(artwork);
        result.textContent = output.result;
        if (output.source) {
          const link = element('a', '', output.result + ' ↗');
          Object.assign(link, { href: output.source, target: '_blank', rel: 'noopener noreferrer' });
          result.replaceChildren(link);
        }
        caption.textContent = output.caption;
        if (updateRows) updateRows(recipe);
        ready = { graph, recipe, geometry: output.geometry };
        apply.disabled = !!entry && !entry.edited && JSON.stringify(recipe) === JSON.stringify(initial);
        if (entry && kind==='plot') {
          const notes = changes(initial,recipe);
          if (notes.length) {
            diff.replaceChildren(...notes.map(line => element('li','',line)));
            review.hidden = false;
            apply.disabled = true;
          }
        }
      } catch (error) {
        if (ticket !== revision || !root.isConnected) return;
        image.replaceChildren();
        result.textContent = caption.textContent = '';
        message.textContent = error.message;
      } finally {
        if (ticket === revision) image.removeAttribute('aria-busy');
      }
    });
  }
  apply.onclick = () => {
    if (!ready || !root.isConnected || apply.disabled) return;
    try {
      if (commit(ready.graph, ready.recipe)) apply.disabled = true;
      else message.textContent = 'Could not apply this object. Check the selection and figure limits.';
    } catch (error) {
      message.textContent = error.message;
    }
  };
  refresh();
  return root;
}

export function scienceTools({ panel, insert, replace, notice, revise, insertDistances }) {
  panel.classList.add('science-panel');
  panel.hidden = true;
  const dialog = element('dialog', 'science-dialog');
  const heading = element('h2', '', 'Scientific object');
  dialog.setAttribute('aria-label', heading.textContent);
  const close = element('button', 'exit', '×');
  close.type = 'button';
  close.setAttribute('aria-label', 'Close scientific object');
  close.onclick = () => dialog.close();
  const label = element('label', 'science-kind', 'Object');
  const choices = Object.fromEntries(Object.entries(objects).map(([id, item]) => [id, item.title]));
  const select = menu('kind', choices, 'moire');
  select.autofocus = true;
  label.append(select);
  const body = element('div');
  dialog.append(heading, close, label, body);
  document.body.append(dialog);
  dialog.onclose = () => { if (!dialog.open) body.replaceChildren(); };
  function show(recipe = defaults(select.value)) {
    body.replaceChildren();
    const source = {
      protein: ['molecules.html', 'Look up a PDB ID'],
      crystal: ['crystals.html', 'Open a CIF or COD ID'],
    }[recipe.kind];
    if (source) {
      const hint = element('p', 'science-help fine', 'The entries below are bundled examples. ');
      const open = element('button', 'thin', source[1] + ' ↗');
      open.onclick = () => {
        try {
          launchSource(source[0], true);
          dialog.close();
        } catch (err) { hint.textContent = err.message; hint.append(' ', open); }
      };
      hint.append(open, ', then choose Insert into Figure in the new tab.');
      body.append(hint);
    }
    if (recipe.kind === 'plot' && recipe.csv === plotSample.csv)
      body.append(element('p', 'science-help fine', 'Example data. Replace the CSV and title below to chart your own values.'));
    body.append(editor(recipe, null, (graph, recipe) => {
      if (!dialog.open || !insert(graph, recipe)) return false;
      dialog.close();
      return true;
    }));
  }
  select.onchange = () => show();
  let current = null;
  async function addDistances(entry, commit) {
    try {
      const { distanceControls } = await import('./distance-controls.js');
      if (current === entry.token) panel.append(distanceControls(entry, commit, notice));
    } catch (err) {
      if (current === entry.token) notice(err.message, true);
    }
  }
  return {
    chart(recipe) {
      if (dialog.open) return;
      select.value = 'plot';
      show(recipe);
      dialog.showModal();
      dialog.scrollTop = 0;
    },
    open() {
      if (dialog.open) return;
      show();
      dialog.showModal();
      dialog.scrollTop = 0;
    },
    update(entry) {
      if (!entry) {
        current = null;
        panel.replaceChildren();
        panel.hidden = true;
        return;
      }
      try {
        const recipe = validateRecipe(entry.recipe);
        const { token, edited } = entry;
        if (recipe.distance) {
          if (current === token) return;
          panel.replaceChildren();
          addDistances(entry, replace);
          panel.hidden = false;
          current = token;
          return;
        }
        if (recipe.kind === 'viewer') {
          if (current === token) return;
          const open = element('button','solid','Edit in '+viewers[recipe.app]);
          open.type = 'button';
          open.id = 'revise-source';
          open.onclick = () => revise(recipe,token);
          const detail = element('p','science-caption',edited
            ? 'Hand edits detected. Updating this object requires confirmation.'
            : 'Reopen source settings in a new tab and update this object in place.');
          panel.replaceChildren(open,detail);
          if (recipe.app === 'chemistry' && recipe.spatial && recipe.view !== '2d')
            addDistances(entry, insertDistances);
          panel.hidden = false;
          current = token;
          return;
        }
        const identity = JSON.stringify([token, edited, recipe]);
        if (identity === current) return;
        const details = element('details');
        details.open = true;
        details.append(element('summary', '', objects[recipe.kind].title),
          editor(recipe, entry, (graph, next) => identity === current && replace(graph, next, token)));
        panel.replaceChildren(details);
        panel.hidden = false;
        current = identity;
      } catch (error) {
        current = null;
        panel.replaceChildren();
        panel.hidden = true;
        notice(error.message, true);
      }
    },
  };
}
