import { pinTable, distanceStatus } from './distances.js';
import { table, changes } from './table.js';
import { plot } from './plot.js';
import { vector } from './drawing.js';
import { saveBlob } from './files.js';

function node(tag, text = '', name = '') {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = name;
  return el;
}
function button(label, run, name) {
  const el = node('button', label, name);
  el.type = 'button';
  el.onclick = run;
  return el;
}
function toggle(label, on) {
  const field = node('label', label, 'plot-review');
  const box = node('input');
  box.type = 'checkbox';
  box.checked = on;
  field.prepend(box);
  return { field, box };
}
function preview(recipe) {
  const image = node('div', '', 'science-image');
  const svg = vector(plot(recipe).graph);
  svg.querySelectorAll('[id]').forEach((n) => n.removeAttribute('id'));
  svg.setAttribute('aria-label', recipe.heading);
  image.append(svg);
  return image;
}

export function distanceControls(entry, apply, notice) {
  const { study, source, token, locate, detach, jump } = entry;
  const chart = study.recipe.distance ? study.recipe : null;
  const root = node('div', '', 'distance-tools');
  const body = node('div');
  const info = node('p', '', 'science-caption');
  const model = chart ? source : study;
  const state = chart ? distanceStatus(chart, model) : null;
  const hidden = toggle('Include hidden endpoints', chart?.distance.includeHidden ?? false);
  const wasFixed = Boolean(chart?.min || chart?.max);
  let fixed = wasFixed;
  const axis = button('', () => { fixed = !fixed; render(); }, 'axis-lock');
  const layout = toggle('Arrange structure and chart together', true);
  const error = (message) => {
    info.className = 'science-warning';
    info.textContent = message;
  };
  const download = (recipe) => {
    // Only generated numeric rows are downloaded. Rebuild safe columns from the parsed values.
    const rows = table(recipe).rows.map((row) => {
      const label = /^[=+@-]/.test(row.label) ? "'" + row.label : row.label;
      return row.id + ',"' + label.replaceAll('"', '""') + '",' + row.value + ',Å';
    });
    saveBlob(new Blob(['\uFEFFid,label,value,unit\r\n' + rows.join('\r\n') + '\r\n'],
      { type: 'text/csv;charset=utf-8' }), 'distances.csv');
  };
  function render() {
    body.replaceChildren();
    info.className = 'science-caption';
    if (chart) {
      axis.textContent = fixed ? 'Use automatic limits' : 'Fix current axis limits';
      body.append(axis);
    }
    try {
      const data = pinTable(model, chart, hidden.box.checked, fixed);
      const { rows, digits, recipe, angles, duplicates } = data;
      const notes = [data.source, digits + ' decimal places'];
      if (angles) notes.push(angles + ' angular readings excluded');
      if (duplicates) notes.push(duplicates + ' duplicate pairs ignored');
      info.textContent = notes.join(' · ');
      if (!rows.length) {
        if (chart) error('No pinned distances remain. The previous chart has been kept.');
        body.append(node('p', 'In Chemistry, pick two atoms and choose Add measurement.'));
        return;
      }
      if (rows.some((row) => row.hidden) || hidden.box.checked) body.append(hidden.field);
      const list = node('div', '', 'distance-rows');
      for (const row of rows) {
        const item = button('', () => locate(model, row));
        item.append(node('span', row.label + (row.hidden ? ' · hidden' : '')),
          node('strong', row.value.toFixed(digits) + ' Å'));
        item.title = 'Locate both atoms in the structure';
        item.disabled = row.hidden;
        list.append(item);
      }
      body.append(list);
      if (!recipe) {
        error('All endpoints are hidden. Include them explicitly or reveal the sites.');
        return;
      }
      const notesList = chart ? changes(chart, recipe) : [];
      if (chart && fixed !== wasFixed)
        notesList.push(fixed ? 'Keep these axis limits for revisions' : 'Use automatic axis limits');
      if (chart && digits !== chart.digits) notesList.push('Precision → ' + digits + ' decimals');
      if (chart && recipe.distance.source !== chart.distance.source)
        notesList.push('Source → ' + recipe.distance.source);
      if (chart && hidden.box.checked !== chart.distance.includeHidden)
        notesList.push(hidden.box.checked ? 'Include hidden endpoints' : 'Omit hidden endpoints');
      if (chart && !notesList.length) {
        body.append(node('p', 'Pinned distances match this chart.'));
        return;
      }
      body.append(preview(recipe));
      let check;
      if (chart) {
        const diff = node('ul', '', 'plot-diff');
        diff.append(...notesList.map((line) => node('li', line)));
        check = toggle('I checked these changes', false);
        body.append(diff, check.field);
      } else body.append(layout.field);
      const commit = button(chart ? 'Update distances' : 'Insert distance plot', () => {
        if (commit.disabled || !root.isConnected) return;
        try {
          if (entry.edited && chart && !confirm('Replace hand edits to this chart?')) return;
          apply(plot(recipe).graph, recipe, token, !chart && layout.box.checked);
        } catch (err) { notice(err.message, true); }
      }, 'solid');
      commit.disabled = !!check;
      if (check) check.box.onchange = () => { commit.disabled = !check.box.checked; };
      body.append(commit);
      if (!chart) body.append(button('Download distances · CSV', () => download(recipe)));
    } catch (err) { error(err.message); }
  }
  hidden.box.onchange = render;
  if (chart) {
    root.append(node('strong', 'Linked distances · Å'));
    if (state.issue) root.append(node('p', state.issue + ' Last applied values kept.', 'science-warning'));
    if (entry.edited) root.append(node('p', 'This chart has hand edits. Review them before rebuilding.', 'science-warning'));
    root.append(info, body);
    if (model) render();
    if (source) root.append(button('Select structure', () => jump(source)));
    root.append(button('Download saved rows · CSV', () => download(chart)));
    root.append(button('Detach as independent chart', () => {
      if (confirm('Keep this drawing and its saved values without future source updates?')) detach(token);
    }));
  } else {
    const open = node('details');
    const count = model.recipe.edits.measures.filter((m) => m.length === 2).length;
    open.append(node('summary', 'Plot pinned distances (' + count + ')'), info, body);
    open.ontoggle = () => { if (open.open) render(); };
    root.append(open);
    for (const link of entry.charts) {
      const { issue } = distanceStatus(link.recipe, model);
      root.append(button(issue ? 'Review changed distances' : 'Select distance chart', () => jump(link)));
    }
  }
  return root;
}
