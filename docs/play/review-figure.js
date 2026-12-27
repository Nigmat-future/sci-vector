import { center } from './drawing.js';
import { transform } from './arrange.js';
import { translated, validateGraph } from './import-graph.js';
import { distanceStatus } from './distances.js';
import { table } from './table.js';
import { plot } from './plot.js';

// Discard the original names, owners, links and accessibility strings. They
// can contain identifiers or more significant digits than the printed label.
function publicLayer(layer, n) {
  const marks = layer.marks.filter((m) => m.opacity !== 0).map(({ owner, ...m }, i) =>
    ({ ...m, name: m.text || 'Shape ' + (i + 1) }));
  return { id: 'part-' + n, role: 'figure', frame: layer.frame, marks,
    label: marks.map((m) => m.text).filter(Boolean).join(' ').slice(0, 1024) || 'Figure part ' + n };
}

function siteIndices(states, source, pair) {
  if (!pair || pair.hidden) return [];
  const atoms = source.recipe.spatial.atoms;
  const indices = [pair.a, pair.b].map((i) => {
    const [name, element] = atoms[i];
    if (atoms.some(([other], j) => other === name && i !== j)) return [];
    const title = name + ' · ' + element;
    return states.flatMap((s, j) => s.study === source && !s.hidden && s.layer.role === 'node' &&
      (s.layer.label === title || (source.recipe.plate && /^[A-D] · /.test(s.layer.label) &&
        s.layer.label.slice(4) === title)) ? [j] : []);
  });
  if (indices.some((a) => !a.length || a.length > (source.recipe.plate ? 4 : 1))) return [];
  return indices.flat();
}

function reading(row, column, digits, full) {
  if (full) return String(row[column]);
  if (column === 'value') return row.display;
  return Number.isInteger(digits) ? row[column].toFixed(digits) : String(row[column]);
}
const quote = (s) => '"' + s.replaceAll('"', '""') + '"';

// Replot from authorised readings. Even hidden rows, an old fixed axis, a
// profile path, or whisker endpoints could otherwise reveal withheld values.
function redraw(recipe, rows, intervals, full) {
  const columns = intervals ? ['value', 'low', 'high'] : ['value'];
  const csv = [['id', 'label', ...columns, ...(rows[0].unit ? ['unit'] : [])].join(',')];
  const colors = [];
  rows.forEach((row, i) => {
    const values = columns.map((column) => reading(row, column, recipe.digits, full));
    if (!full && Number.isInteger(recipe.digits) && values.some((v, j) =>
      Number(v) !== Number(row[columns[j]].toFixed(recipe.digits)) || (!Number(v) && row[columns[j]])))
      throw Error('A small reading needs more precision. Rescale the units before sharing.');
    const id = 'r' + i;
    if (row.color) colors.push([id, row.color]);
    csv.push([id, quote(row.label), ...values, ...(row.unit ? [quote(row.unit)] : [])].join(','));
  });
  const shared = { kind: 'plot', csv: csv.join('\n'), colors, heading: recipe.heading,
    interval: recipe.interval, style: recipe.style, digits: 'source', min: '', max: '' };
  const { start, end } = table(shared);
  return { graph: plot(shared).graph, columns, start, end };
}

// Name each part of a chart by its data row. Only the private project sees this.
function chartParts(key, layers, rows) {
  return layers.map((l) => {
    const [, part, n, detail] = l.id.match(/^(heading|baseline|profile|grid|tick|row)(?:-(\d+))?(?:-(label|value))?$/);
    if (part === 'row') return { chart: key, part: detail || 'mark', row: rows[n].id,
      ...(!detail && { kinds: l.marks.map((m) => m.name) }) };
    return { chart: key, part, ...(n && { n: Number(n) }) };
  });
}

function buildChart(study, indices, states, studies, full, number) {
  const { recipe: r, key } = study;
  const { rows, intervals, identified } = table(r);
  const source = studies.get(r.distance?.key);
  const link = r.distance && distanceStatus(r, source);
  if (link?.issue) throw Error(link.issue);
  const original = plot(r).graph.layers;
  const members = indices.map((i) => states[i]);
  if (members.length !== original.length || original.some((layer, i) =>
    layer.label !== members[i].layer.label || layer.role !== members[i].layer.role ||
    layer.marks.some((m, j) => m.text !== members[i].layer.marks[j]?.text)))
    throw Error('Chart layers changed. Rebuild from the verified data before sharing.');
  const hidden = new Set();
  const start = original.length - 3 * rows.length;
  if (members.slice(0, start).some((s) => s.hidden))
    throw Error('Show the chart title and axes or hide the entire chart.');
  const visible = rows.filter((row, i) => {
    const j = start + 3 * i;
    if (members.slice(j, j + 3).some((s) => s.hidden || s.layer.marks.some((m) => m.opacity === 0)))
      hidden.add(row.id);
    return !hidden.has(row.id);
  });
  if (!visible.length) throw Error('All chart readings hidden. Hide the chart or show a row.');
  const { graph, columns, start: low, end: high } = redraw(r, visible, intervals, full);
  const head = translated(members[0]).marks[0];
  const [x, y] = center(head.box);
  const k = head.size / graph.layers[0].marks[0].size;
  const [a, b] = center(graph.layers[0].marks[0].box);
  const place = { k, x: x - a * k, y: y - b * k };
  const layers = graph.layers.map((l) => transform(l, k, place.x, place.y));
  const shape = { key, heading: r.heading, suffix: graph.title.slice(r.heading.trim().length), place,
    unit: rows[0].unit, start: low, end: high, style: r.style,
    rows: visible.map((row) => ({ id: row.id, label: row.label, color: row.color || '',
      display: reading(row, 'value', r.digits, full) })) };
  const offset = layers.length - visible.length * 3;
  const citation = r.distance ? r.distance.source.replace(/^CCD /, 'wwPDB CCD ') : r.citation || 'Author CSV';
  const origin = JSON.stringify([r.distance?.key, citation]);
  const precision = Number.isInteger(r.digits) ? r.digits + ' decimals' : 'source precision';
  const description = [citation, full ? 'full numeric values' : precision, intervals && (r.interval || 'supplied endpoints')]
    .filter(Boolean).join(' · ');
  const fields = [];
  const seen = new Set();
  let overlaps = false;
  visible.forEach((row, i) => {
    const value = Number(reading(row, 'value', r.digits, full));
    overlaps ||= seen.has(value);
    seen.add(value);
    if (!identified) return;
    const j = offset + i * 3;
    const pos = rows.indexOf(row);
    const pair = link?.rows.find((p) => p.id === row.id);
    const signature = JSON.stringify([row.label, row.value, row.display, row.unit, row.low, row.high,
      r.digits, intervals, r.interval]);
    for (const column of columns) {
      const duplicate = visible.some((other) => other !== row && other.label === row.label);
      const label = 'Plot ' + number + ' · ' + r.heading + ' · ' + row.label +
        (duplicate ? ' · row ' + (i + 1) : '') + (column === 'value' ? '' : ' · ' + column);
      const display = reading(row, column, r.digits, full) + (row.unit ? ' ' + row.unit : '');
      fields.push({ ref: { key, id: row.id, column, origin, signature }, label, display, heading: r.heading,
        row: pos + 1, source: description, parts: [j, j + 1, j + 2],
        sites: siteIndices(states, source, pair), index: indices[start + pos * 3 + 1], pair, sourceStudy: source });
    }
  });
  return { layers, fields, hidden, overlaps, identified, locked: members.some((s) => s.locked),
    shape, parts: chartParts(key, graph.layers, visible) };
}

export function prepareFigure({ graph, states }, full = false) {
  const studies = new Map(), groups = new Map(), charts = new Map();
  states.forEach(({ study }, i) => {
    if (!study) return;
    studies.set(study.key, study);
    if (study.recipe.kind !== 'plot') return;
    if (!groups.has(study.key)) groups.set(study.key, []);
    groups.get(study.key).push(i);
  });
  const layers = [], parts = [], fields = [], issues = [], warnings = [], mapped = new Map();
  const add = (layer, part) => {
    layers.push(publicLayer(layer, layers.length + 1));
    parts.push(part);
  };
  // A rebuilt object gets new layer IDs, so also record what each part is called.
  const repeats = new Map();
  const partOf = ({ study, batch, layer: { id, role, label, marks } }) => {
    const name = JSON.stringify([study?.key, role, label]);
    const n = repeats.get(name) || 0;
    repeats.set(name, n + 1);
    const kept = marks.flatMap((m, i) => m.opacity === 0 ? [] : [i]);
    return { layer: id, role, label, n, ...(study && { study: study.key }), ...(batch && { batch }),
      ...(kept.length < marks.length && { marks: kept }) };
  };
  let number = 0;
  states.forEach((s, i) => {
    const key = s.study?.key, indices = groups.get(key);
    if (!indices) {
      if (!s.hidden && s.layer.marks.some((m) => m.opacity !== 0)) {
        mapped.set(i, layers.length);
        add(translated(s), partOf(s));
      }
      return;
    }
    if (i !== indices[0]) return;
    if (indices.every((n) => states[n].hidden)) {
      charts.set(key, { issue: 'Chart hidden' });
      return;
    }
    const name = s.study.recipe.heading;
    try {
      const chart = buildChart(s.study, indices, states, studies, full, ++number);
      charts.set(key, chart);
      if (chart.overlaps) warnings.push(name + ' · Multiple rows share a plotted value. Check the row labels.');
      if (!chart.identified) warnings.push(name + ' · Static only. Add unique CSV IDs to enable linked fields.');
      if (!full && !Number.isInteger(s.study.recipe.digits))
        warnings.push(name + ' · Source precision includes full values and any endpoints. Set 2 or 3 decimals to restrict sharing.');
      if (chart.hidden.size) warnings.push(name + ' · Hidden rows omitted. Remaining rows reflowed.');
      if (indices.some((n) => states[n].edited)) warnings.push(name + ' · Chart redrawn from data. Verify hand edits.');
      if (chart.fields.some((f) => f.pair && !f.sites.length)) warnings.push(name + ' · Some atoms cannot be located.');
      for (const f of chart.fields) fields.push({ ...f, parts: f.parts.map((p) => p + layers.length) });
      chart.layers.forEach((l, j) => add(l, chart.parts[j]));
    } catch (err) {
      charts.set(key, { issue: err.message });
      issues.push(name + ' · ' + err.message);
    }
  });
  for (const field of fields) field.sites = field.sites.map((i) => mapped.get(i)).filter(Number.isInteger);
  if (fields.length > 288) issues.push('Use at most 288 review fields.');
  const drawing = { format: graph.format, w: graph.w, h: graph.h, title: 'Scientific figure', layers };
  if (!issues.length) validateGraph(drawing);
  return { graph: drawing, parts, charts, fields, warnings, issues, full };
}

export function editionOf(current, caption, width) {
  const fields = current.fields.map(({ ref, label, display, heading, row, source, parts, sites }) =>
    ({ ref, label, display, heading, row, source, parts, sites }));
  return { id: crypto.randomUUID(), graph: current.graph, fields, caption, full: current.full, width };
}
