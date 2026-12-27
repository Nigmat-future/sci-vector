import { layer, lettering, ellipse, polygon } from './crystal/looks.js';
import { table } from './table.js';

export function plot(recipe) {
  const { rows, start, end, ticks, unit, intervals } = table(recipe);
  const title = recipe.heading.trim() + (unit ? ' (' + unit + ')' : '');
  const w = 1400,
    h = 200 + rows.length * 80;
  const graph = { format: 'sci-vector.graph/1', w, h, title, layers: [] };
  const ink = '182F42',
    teal = '14716F';
  const left = 365,
    right = 1110,
    bottom = h - 78;
  const x = (v) => left + ((v - start) / (end - start)) * (right - left);
  const line = (x1, y1, x2, y2) => [
    ['M', [x1, y1]],
    ['L', [x2, y2]],
  ];
  const text = (id, label, value, cx, cy, size, limit, bold = false) => {
    // Reserve a full em for wide glyphs in bilingual labels.
    const chars = Array.from(value).reduce((n, c) => n + (/[^\x20-\x7e]|[MW]/.test(c) ? 1.05 : 0.67), 0);
    const point = Math.min(size, limit / Math.max(chars, 0.62 * value.length + 0.2));
    const draw = layer(graph, id, 'label', label);
    lettering(draw, 'Text', value, cx, cy, point, ink, /[一-鿿]/.test(value) ? 'cjk' : 'sans', bold);
  };
  text('heading', 'Axis title', title, w / 2, 47, 38, 1320, true);
  ticks.forEach((tick, i) => {
    const pos = left + (i * (right - left)) / 4;
    layer(graph, 'grid-' + i, 'axis', 'Grid ' + tick)('Rule', line(pos, 90, pos, bottom), null, 'D2DBDE', 2);
    text('tick-' + i, 'Tick ' + tick, tick, pos, bottom + 37, 25, 165);
  });
  if (start <= 0 && end >= 0)
    layer(graph, 'baseline', 'axis', 'Zero')('Zero', line(x(0), 90, x(0), bottom), null, '6C8190', 3);
  rows.forEach(({ id, label, value, low, high }, i) => {
    const y = 136 + i * 80,
      pos = x(value),
      prefix = 'row-' + i;
    const desc =
      id + ' · ' + label + ' · ' + value + (intervals ? ' [' + low + ', ' + high + ']' : '') + ' ' + unit;
    text(prefix + '-label', desc, label, 171, y, 29, 318);
    const mark = layer(graph, prefix, 'data', desc);
    if (recipe.style === 'bars' && value !== 0)
      mark(
        'Bar',
        polygon([
          [x(0), y - 18],
          [pos, y - 18],
          [pos, y + 18],
          [x(0), y + 18],
        ]),
        '6CB7B0',
      );
    if (intervals) {
      const a = x(low),
        b = x(high);
      mark(
        'Interval',
        [...line(a, y, b, y), ...line(a, y - 10, a, y + 10), ...line(b, y - 10, b, y + 10)],
        null,
        ink,
        4,
      );
    }
    if (recipe.style === 'points') mark('Value', ellipse(pos, y, 12), teal, 'FFFFFF', 3);
    else if (value === 0) mark('Zero value', line(pos, y - 16, pos, y + 16), null, teal, 5);
    text(prefix + '-value', desc, recipe.digits == null ? String(value) : value.toFixed(recipe.digits), 1262, y, 27, 234, true);
  });
  const result = rows.length + ' rows · ' + ticks[0] + ' to ' + ticks[4] + (unit ? ' ' + unit : '');
  const caption = intervals
    ? 'Whiskers show the supplied low and high endpoints. Define their meaning in your caption.'
    : 'Values as supplied. No uncertainty intervals were provided.';
  return { graph, result, caption };
}
