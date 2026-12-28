// Keep the original CSV with the object. Reparse it at project and edit boundaries.
export const plotSample = {
  kind: 'plot',
  digits: 'source',
  style: 'points',
  heading: 'Example response',
  min: '',
  max: '',
  csv: 'id,label,value,low,high,unit\nA,Control,4.2,3.6,4.9,mg/L\nB,Group 1,5.8,5.0,6.4,mg/L\nC,Group 2,7.1,6.3,8.2,mg/L',
};

const check = (ok, message) => {
  if (!ok) throw Error(message);
};
const clean = (value, n) => typeof value === 'string' && value.length <= n && !/[\x00-\x1f\x7f]/.test(value);
function number(value, field) {
  check(
    /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(value) &&
      Number.isFinite(+value) &&
      Math.abs(+value) <= 1e12 &&
      (Math.abs(+value) >= 1e-12 || !/[1-9]/.test(value.split(/[eE]/)[0])),
    'Enter a finite number for ' + field + ' (zero or magnitude 10⁻¹² to 10¹²).',
  );
  return +value;
}

// RFC-style quoted fields and escaped quotes. Newlines in a label cannot be
// represented by a single editable text mark, so reject them explicitly.
export function records(csv, delimiter = ',', requireHeader = true) {
  check(typeof csv === 'string' && csv.length <= 65536 && new TextEncoder().encode(csv).length <= 65536, 'Use up to 64 KiB of CSV text.');
  const rows = [];
  for (const line of csv.replace(/^\uFEFF/, '').split(/\r\n?|\n/)) {
    if (!line.trim()) continue;
    const row = [];
    let i = 0;
    do {
      let value = '';
      if (line[i] === '"') {
        i++;
        while (true) {
          check(i < line.length, 'Unclosed quote or multiline label in row ' + (rows.length + 1) + '.');
          if (line[i] !== '"') {
            value += line[i++];
            continue;
          }
          i++;
          if (line[i] !== '"') break;
          value += '"';
          i++;
        }
        check(i === line.length || line[i] === delimiter, 'Unexpected text after a quoted field.');
      } else {
        while (i < line.length && line[i] !== delimiter) {
          check(line[i] !== '"', 'Quote the entire field to include quotation marks.');
          value += line[i++];
        }
      }
      row.push(value.trim());
      check(row.length <= 6, 'Expected up to six columns. Quote labels containing commas.');
      i++;
    } while (i <= line.length);
    rows.push(row);
    check(rows.length <= 33, 'Use at most 32 data rows.');
  }
  check(rows.length >= (requireHeader ? 2 : 1), 'Include a header and at least one data row.');
  return rows;
}
export function table(recipe) {
  const { kind, style, csv, heading, min, max } = recipe;
  check(
    kind === 'plot' &&
      ['points', 'bars', 'lollipop', 'profile'].includes(style) &&
      Object.keys(recipe).every((k) => Object.hasOwn(plotSample, k) || ['distance', 'colors', 'interval', 'citation'].includes(k)),
    'Invalid chart settings.',
  );
  check(recipe.digits === undefined || ['source', 2, 3].includes(recipe.digits), 'Invalid display precision.');
  check(recipe.citation === undefined || clean(recipe.citation, 160), 'Invalid chart source.');
  check(recipe.interval === undefined || ['95% CI', 'SD', 'SE', 'Range'].includes(recipe.interval),
    'Invalid interval description.');
  const accents = recipe.colors ?? [];
  check(Array.isArray(accents) && accents.length <= 32 && accents.every((p) => Array.isArray(p) &&
    p.length === 2 && clean(p[0], 48) && p[0] && clean(p[1], 6) && /^[0-9A-F]{6}$/.test(p[1])),
    'Invalid row colours.');
  const colors = new Map(accents);
  check(colors.size === accents.length, 'Duplicate row colour IDs.');
  if (recipe.distance !== undefined) {
    const link = recipe.distance;
    check(link && style === 'points' && [2, 3].includes(recipe.digits) &&
      clean(link.key, 36) && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(link.key) &&
      clean(link.model, 150000) && clean(link.source, 96) && typeof link.includeHidden === 'boolean' &&
      Object.keys(link).length === 4, 'Invalid distance link.');
  }
  check(clean(heading, 48) && heading.trim(), 'Use a title of 1–48 characters.');
  check(clean(min, 24) && clean(max, 24), 'Invalid axis bounds.');
  const [fields, ...data] = records(csv);
  const keys = fields.map((f) => f.toLowerCase());
  check(
    keys.includes('value') &&
      keys.includes('label') &&
      keys.includes('low') === keys.includes('high') &&
      new Set(keys).size === keys.length &&
      keys.every((k) => ['id', 'label', 'value', 'low', 'high', 'unit'].includes(k)),
    'Use label,value with optional id, paired low,high and unit columns.',
  );
  const ids = new Set();
  const rows = data.map((row, i) => {
    const at = 'row ' + (i + 2);
    check(row.length === keys.length, 'Check column count in ' + at + '.');
    const get = (key) => row[keys.indexOf(key)];
    const label = get('label'),
      id = get('id') ?? label,
      unit = get('unit') ?? '';
    check(id && clean(id, 48) && label && clean(label, 32), 'Missing or long label or ID in ' + at + '.');
    check(!ids.has(id), 'Duplicate row ID “' + id + '”. Use unique IDs.');
    ids.add(id);
    check(clean(unit, 16) && (!keys.includes('unit') || unit), 'Missing or long unit in ' + at + '.');
    const value = number(get('value'), at);
    const low = keys.includes('low') ? number(get('low'), 'low in ' + at) : value;
    const high = keys.includes('high') ? number(get('high'), 'high in ' + at) : value;
    check(low <= value && value <= high, 'Expected low ≤ value ≤ high in ' + at + '.');
    const raw = get('value');
    let display = String(value);
    if (recipe.digits === 'source' && raw.length <= 24) display = raw;
    if (Number.isInteger(recipe.digits)) {
      const fixed = value.toFixed(recipe.digits);
      // Keep non-zero values distinguishable from zero.
      if (Number(fixed) || !value) display = fixed;
    }
    return { id, label, value, display, low, high, unit, color: colors.get(id) };
  });
  const unit = rows[0].unit;
  check(
    rows.every((row) => row.unit === unit),
    'Use one unit throughout the chart.',
  );
  if (recipe.distance) check(unit === 'Å' && !keys.includes('low') && rows.length <= 16 &&
    rows.every((r) => /^d\d+-\d+$/.test(r.id) && r.value >= 0), 'Invalid distance readings.');
  const low = Math.min(...rows.map((r) => r.low)),
    high = Math.max(...rows.map((r) => r.high));
  const pad = (high - low || Math.abs(high) || 1) * 0.1;
  check(style !== 'profile' || rows.length > 1, 'An ordered profile needs at least two rows.');
  const bars = style === 'bars' || style === 'lollipop';
  const a = min.trim() ? number(min.trim(), 'axis minimum') : bars && low >= 0 ? 0 : low - pad;
  const b = max.trim() ? number(max.trim(), 'axis maximum') : bars && high <= 0 ? 0 : high + pad;
  let start = bars && !min.trim() ? Math.min(0, a) : a;
  let end = bars && !max.trim() ? Math.max(0, b) : b;
  if (start === 0 && end === 0 && !max.trim()) end = 1;
  check(start < end && start <= low && end >= high, 'The axis must include all values and intervals.');
  check(!bars || (start <= 0 && end >= 0), 'Bars and lollipop stems must include zero.');
  // Use round publication ticks on automatic axes. Manual bounds stay exact.
  if (!min.trim() && !max.trim()) {
    const raw = (end - start) / 4;
    const base = 10 ** Math.floor(Math.log10(raw));
    for (const multiple of [1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 12.5, 15, 20]) {
      const step = multiple * base;
      if (step < raw) continue;
      const lower = Math.floor(start / step) * step;
      const upper = lower + 4 * step;
      if (upper < end || lower > low) continue;
      if (bars && high <= 0 && low < 0) {
        start = -4 * step;
        end = 0;
      } else {
        start = lower;
        end = upper;
      }
      break;
    }
  }
  let ticks;
  for (let digits = 4; digits <= 12; digits++) {
    ticks = Array.from({ length: 5 }, (_, i) => {
      const v = start + ((end - start) * i) / 4;
      return String(Math.abs(v) < (end - start) * 1e-14 ? 0 : Number(v.toPrecision(digits)));
    });
    if (new Set(ticks).size === 5) break;
  }
  check(new Set(ticks).size === 5, 'Values are too close to label distinctly. Rescale the units.');
  return { rows, start, end, ticks, unit, intervals: keys.includes('low'), identified: keys.includes('id') };
}

// Inserts receive new layer IDs. Use the same row description as the plot
// writer to identify the row's marks in both new and restored projects.
export function rowDescription({ id, label, value, low, high, unit }, intervals) {
  return id + ' · ' + label + ' · ' + value + (intervals ? ' [' + low + ', ' + high + ']' : '') + ' ' + unit;
}
const rowMaps = new WeakMap();
export function chartRow({ study, layer }) {
  if (study?.recipe.kind !== 'plot' || !['data', 'label'].includes(layer.role)) return;
  if (!rowMaps.has(study)) {
    const { rows, intervals } = table(study.recipe);
    const byLabel = new Map();
    for (const row of rows) {
      const key = rowDescription(row, intervals).trim();
      byLabel.set(key, byLabel.has(key) ? null : row);
    }
    rowMaps.set(study, byLabel);
  }
  return rowMaps.get(study).get(layer.label.trim());
}

export function plotRecipe(r) {
  const { rows, intervals } = table(r);
  const recipe = { ...r };
  if (!intervals) delete recipe.interval;
  if (r.colors) {
    const kept = rows.filter((row) => row.color).map((row) => [row.id, row.color]);
    if (kept.length) recipe.colors = kept;
    else delete recipe.colors;
  }
  return recipe;
}
export function changes(previous, next) {
  const old = table(previous),
    current = table(next),
    notes = [];
  const detail = (row, intervals) =>
    row.label + ' ' + row.value + (intervals ? ' [' + row.low + ', ' + row.high + ']' : '');
  const prior = new Map(old.rows.map((r) => [r.id, r]));
  if (previous.citation !== next.citation) notes.push('Source → ' + (next.citation || 'unspecified'));
  if (old.identified !== current.identified) notes.push(current.identified ? 'Explicit row IDs added' : 'Row IDs removed');
  if (old.unit !== current.unit)
    notes.push(
      'Unit ' + (old.unit || 'none') + ' → ' + (current.unit || 'none') + '. No conversion applied.',
    );
  if (old.start !== current.start || old.end !== current.end)
    notes.push(
      'Axis ' + old.ticks[0] + '…' + old.ticks[4] + ' → ' + current.ticks[0] + '…' + current.ticks[4],
    );
  if (previous.style !== next.style) notes.push('Chart ' + previous.style + ' → ' + next.style);
  if (previous.interval !== next.interval)
    notes.push('Intervals ' + (previous.interval || 'unspecified') + ' → ' + (next.interval || 'unspecified'));
  if (!next.distance && previous.digits !== next.digits)
    notes.push('Value format → ' + (next.digits ?? 'compact'));
  for (const row of current.rows) {
    const was = prior.get(row.id);
    const after = detail(row, current.intervals);
    if (!was) notes.push('Added ' + row.id + ' · ' + after);
    else {
      const before = detail(was, old.intervals);
      if (before !== after) notes.push(row.id + ' · ' + before + ' → ' + after);
      else if (was.display !== row.display)
        notes.push(row.id + ' · display ' + was.display + ' → ' + row.display);
      prior.delete(row.id);
    }
  }
  for (const row of prior.values()) notes.push('Removed ' + row.id + ' · ' + detail(row, old.intervals));
  const kept = old.rows.filter((r) => !prior.has(r.id)).map((r) => r.id);
  if (current.rows.filter((r) => kept.includes(r.id)).some((r, i) => kept[i] !== r.id))
    notes.push('Row order changed.');
  return notes;
}
