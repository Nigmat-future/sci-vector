// Compare a returned slide with the drawing that was sent. Pure geometry and text:
// nothing here touches the project. Lengths are EMU unless a name says "graph".
import { slideUnit } from './pptx.js';

// Office rounds coordinates on save (measured: 1 EMU in PowerPoint, 339 in WPS).
// 0.1 pt is well above that and below anything one can place by hand.
const slack = 1270;
const mm = 36000;
const same = (a, b, d) => Math.abs(a - b) <= d;
const tidy = (s) => (s || '').replace(/[\u00a0\u2009\u202f]/g, ' ').replace(/[ \t]+/g, ' ').replace(/ *\n */g, '\n').trim();
const mode = (values, d) => {
  let best = null, count = 0;
  for (const v of new Set(values)) {
    const n = values.filter((w) => same(v, w, d)).length;
    if (n > count || (n === count && Math.abs(v - 1) < Math.abs(best - 1))) [best, count] = [v, n];
  }
  return best;
};

// r = s b + o. Keep the pair of points that most others agree with, so a few
// shapes moved by hand cannot drag the frame with them.
export function consensus(pairs, tolerance, scale = 1) {
  if (!pairs.length) return null;
  const sorted = pairs.slice().sort((a, b) => a[0] - b[0]);
  const span = sorted.at(-1)[0] - sorted[0][0];
  const inliers = (s, o) => pairs.reduce((n, [b, r]) => n + same(s * b + o, r, tolerance), 0);
  let best = null;
  const consider = (s, o) => {
    if (!(Math.abs(s) > 0.02 && Math.abs(s) < 50)) return;
    const n = inliers(s, o);
    if (!best || n > best.n || (n === best.n && Math.abs(s - scale) < Math.abs(best.s - scale))) best = { s, o, n };
  };
  const n = sorted.length, strides = n <= 24 ? Array.from({ length: n - 1 }, (_, i) => i + 1)
    : [n >> 1, n >> 2, n - 1, (n * 3) >> 2, 7];
  for (const stride of strides) {
    const skip = Math.max(1, Math.floor(n / 80));
    for (let i = 0; i + stride < n; i += skip) {
      const [a, p] = sorted[i], [b, q] = sorted[i + stride];
      if (b - a > Math.max(span * 0.04, 8 * tolerance)) consider((q - p) / (b - a), p - a * (q - p) / (b - a));
    }
  }
  // A single point, or a column of equal ones, only fixes the offset.
  if (!best) for (const [b, r] of sorted) consider(scale, r - scale * b);
  if (!best) return null;
  const good = pairs.filter(([b, r]) => same(best.s * b + best.o, r, tolerance));
  const mb = good.reduce((t, [b]) => t + b, 0) / good.length, mr = good.reduce((t, [, r]) => t + r, 0) / good.length;
  const vv = good.reduce((t, [b]) => t + (b - mb) ** 2, 0);
  if (vv > (span * 0.02) ** 2 && vv > 0) {
    const s = good.reduce((t, [b, r]) => t + (b - mb) * (r - mr), 0) / vv;
    if (inliers(s, mr - s * mb) >= best.n) return { s, o: mr - s * mb, n: best.n, of: pairs.length };
  }
  return { ...best, of: pairs.length };
}

function sentShapes({ graph, width }) {
  const unit = slideUnit(graph, width), emu = (v) => Math.round(v * unit), list = [];
  graph.layers.forEach((layer, part) => layer.marks.forEach((mark, i) => {
    const { box } = mark, x = emu(box.x), y = emu(box.y), w = Math.max(1, emu(box.w)), h = Math.max(1, emu(box.h));
    list.push({ n: list.length, part, mark: i, m: mark, cx: x + w / 2, cy: y + h / 2, w, h,
      size: mark.text ? Math.max(100, Math.min(400000, Math.round(mark.size * unit / 127))) : 0,
      line: !mark.text && mark.stroke && mark.width !== 0 ? Math.max(1, emu(mark.width ?? 1)) : 0 });
  }));
  return { unit, list };
}

function turned(p, angle) {
  if (!angle) return p;
  const t = -angle * Math.PI / 180, c = Math.cos(t), s = Math.sin(t);
  const rest = ((p.angle - angle + 540) % 360) - 180;
  return { ...p, cx: p.cx * c - p.cy * s, cy: p.cx * s + p.cy * c, angle: Math.abs(rest) < 0.02 ? 0 : rest };
}

// Locate a set of shapes as one rigid object. Text boxes only vote with their centre.
function locate(items, scale = 1) {
  const angle = mode(items.map((s) => Math.round(s.got.place.angle * 50) / 50), 0.03) || 0;
  const pairs = { x: [], y: [] };
  for (const s of items) {
    const p = turned(s.got.place, angle);
    if (p.angle) continue;
    if (s.m.text) {
      pairs.x.push([s.cx, p.cx]);
      pairs.y.push([s.cy, p.cy]);
    } else {
      const m = p.mirrored ? -1 : 1;
      pairs.x.push([s.cx - s.w / 2, p.cx - m * p.w / 2], [s.cx + s.w / 2, p.cx + m * p.w / 2]);
      pairs.y.push([s.cy - s.h / 2, p.cy - p.h / 2], [s.cy + s.h / 2, p.cy + p.h / 2]);
    }
  }
  const tolerance = slack * Math.max(1, Math.abs(scale));
  const x = consensus(pairs.x, tolerance, scale), y = consensus(pairs.y, tolerance, x ? Math.abs(x.s) : scale);
  return x && y ? { x, y, angle } : null;
}
const back = (fit, place) => {
  const p = turned(place, fit.angle);
  return { cx: (p.cx - fit.x.o) / fit.x.s, cy: (p.cy - fit.y.o) / fit.y.s,
    w: p.w / Math.abs(fit.x.s), h: p.h / Math.abs(fit.y.s), angle: p.angle, mirrored: p.mirrored };
};

const unmoved = { x: { s: 1, o: 0 }, y: { s: 1, o: 0 }, angle: 0 };
function agrees(items, fit) {
  const d = slack * Math.max(1, Math.abs(fit.x.s));
  return items.filter((s) => {
    const p = turned(s.got.place, fit.angle);
    return !p.angle && same(fit.x.s * s.cx + fit.x.o, p.cx, d) && same(fit.y.s * s.cy + fit.y.o, p.cy, d);
  }).length;
}

const sentPaint = (m, channel) => m[channel] ? { hex: m[channel].toUpperCase(), alpha: m.opacity ?? 1 } : null;
const samePaint = (a, b) => a ? !!b && a.hex === b.hex && same(a.alpha, b.alpha, 0.006) : !b;
function reshaped(s) {
  if (s.m.text) return !!s.got.preset && s.got.preset !== 'rect';
  const { path } = s.got, { ops, box } = s.m;
  if (!path || path.length !== ops.length) return true;
  const w = Math.max(1, Math.round(box.w * 1000)), h = Math.max(1, Math.round(box.h * 1000));
  return ops.some(([op, ...pts], i) => op !== path[i][0] || pts.length !== path[i].length - 1 || pts.some(([x, y], j) =>
    !same(Math.round((x - box.x) * 1000) / w, path[i][j + 1][0], 0.004) ||
    !same(Math.round((y - box.y) * 1000) / h, path[i][j + 1][1], 0.004)));
}
const serif = /times|georgia|garamond|cambria|palatino|bookman|century|serif|song|sun|宋|仿|楷/i;
const cjk = /yahei|hei|gothic|noto sans (cjk|sc|tc|jp|kr)|pingfang|deng|雅黑|黑体|等线|[\u4e00-\u9fff]/i;
const familyOf = (face) => /sans/i.test(face) && !cjk.test(face) ? 'sans' : cjk.test(face) ? 'cjk' : serif.test(face) ? 'serif' : 'sans';
const usual = { serif: 'Georgia', cjk: 'Microsoft YaHei', sans: 'Arial' };
const digits = (s) => (s.match(/\d+(?:[.,]\d+)*/g) || []).join('|');

const chartInk = { Bar: 'fill', Stem: 'stroke', Value: 'fill', 'Zero value': 'stroke' };

// Which slides can hold this drawing, and which shapes are missing or repeated there.
export function occurrences(deck, slide, picks = {}) {
  const { unit, list } = sentShapes(deck);
  const copies = new Map();
  for (const s of slide.shapes) if (s.token === deck.token && list[s.n]) {
    if (!copies.has(s.n)) copies.set(s.n, []);
    copies.get(s.n).push(s);
  }
  const repeats = [], missing = [], found = [], extras = slide.extras.slice();
  for (const s of list) {
    const all = copies.get(s.n) || [];
    const pick = all.length > 1 ? picks[s.n] : 0;
    if (all.length > 1) repeats.push({ n: s.n, part: s.part, mark: s.mark, copies: all, pick });
    all.forEach((c, i) => { if (all.length > 1 && i !== pick && pick !== undefined) extras.push({ kind: c.text ? 'text' : 'shape', ...c }); });
    if (all.length && all[pick]?.place) found.push({ ...s, got: all[pick] });
    else if (!all.length) missing.push(s);
  }
  return { unit, list, found, repeats, missing, extras };
}

export function compareSlide(deck, slide, picks) {
  const { unit, list, found, repeats, missing, extras } = occurrences(deck, slide, picks);
  if (repeats.length > Math.max(6, list.length / 4))
    throw Error('This slide holds more than one copy of the figure. Keep one copy per slide and choose the file again.');
  if (found.length < Math.max(1, list.length * 0.4))
    throw Error('Only ' + found.length + ' of ' + list.length + ' shapes can be recognised. Another app may have removed their IDs, ' +
      'or the figure was pasted as a picture. Ask for the PowerPoint or WPS file itself.');
  const { parts, charts, graph } = deck;
  const changes = [], held = [], loose = [], notices = [];
  const byPart = new Map();
  for (const s of found) {
    if (!byPart.has(s.part)) byPart.set(s.part, []);
    byPart.get(s.part).push(s);
  }
  const panels = new Map();
  parts.forEach((p, i) => {
    const key = p.chart ? 'chart:' + p.chart : p.study ? 'study:' + p.study : p.batch ? 'batch:' + p.batch : 'layer:' + i;
    if (!panels.has(key)) panels.set(key, { key, parts: [], items: [] });
    panels.get(key).parts.push(i);
    panels.get(key).items.push(...(byPart.get(i) || []));
  });

  // The whole figure may sit anywhere on a slide of any size. If one object is
  // exactly where it was, it anchors the rest. Otherwise the largest agreement does.
  const solid = [...panels.values()].filter((p) => p.items.length > 2);
  const rested = [...panels.values()].filter((p) => p.items.length && agrees(p.items, unmoved) === p.items.length).length;
  const samePage = same(slide.size[0], graph.w * unit, 0.01 * slide.size[0]) && same(slide.size[1], graph.h * unit, 0.01 * slide.size[1]);
  let frame = rested > (samePage ? 0 : 1) || solid.some((p) => agrees(p.items, unmoved) > p.items.length * 0.6) ? unmoved : null;
  if (!frame) {
    let most = 0;
    for (const items of [found, ...solid.map((p) => p.items)]) {
      const fit = locate(items);
      const n = fit ? agrees(found, fit) : 0;
      if (n > most) [frame, most] = [fit, n];
    }
  }
  frame ||= locate(found) || unmoved;
  const zoom = Math.abs(frame.x.s);
  const near = slack * Math.max(1, zoom) / zoom;
  for (const s of found) s.now = back(frame, s.got.place);
  if (frame.angle || frame.x.s < 0) notices.push('The whole figure was rotated or mirrored on the slide. Studio keeps it upright.');
  if (!same(frame.x.s / frame.y.s, 1, 0.01)) notices.push('The whole figure was stretched on the slide. Studio keeps its proportions.');

  // Scaling a group in PowerPoint or WPS leaves type and line widths alone. A ratio
  // shared by the whole figure is therefore a side effect, not an edit.
  const texts = found.filter((s) => s.m.text && s.got.size), lines = found.filter((s) => s.line && s.got.stroke);
  const typeRatio = mode(texts.map((s) => s.got.size / s.size), 0.012) || 1;
  const lineRatio = mode(lines.map((s) => s.got.width / s.line), 0.02) || 1;
  if (texts.length && !same(typeRatio / zoom, 1, 0.03))
    notices.push('On this slide the type is ' + (typeRatio / zoom).toFixed(2) + '× its original size relative to the artwork. ' +
      'Scaling a group in PowerPoint or WPS does not scale text. Studio keeps your proportions.');

  const nameOf = (i) => parts[i].label || graph.layers[i].label;
  const chartOf = (key) => charts.find((c) => c.key === key);
  const boxOf = (items) => {
    const l = Math.min(...items.map((s) => s.cx - s.w / 2)), r = Math.max(...items.map((s) => s.cx + s.w / 2));
    const t = Math.min(...items.map((s) => s.cy - s.h / 2)), b = Math.max(...items.map((s) => s.cy + s.h / 2));
    return { l, r, t, b };
  };
  const all = (partIds) => list.filter((s) => partIds.includes(s.part));
  const shift = (t, items) => {
    const { l, r, t: top, b } = boxOf(items), x = (l + r) / 2, y = (top + b) / 2;
    const dx = (t.kx * x + t.dx - x) / mm, dy = (t.ky * y + t.dy - y) / mm;
    return [Math.abs(dx) >= 0.05 && Math.abs(dx).toFixed(1) + ' mm ' + (dx > 0 ? 'right' : 'left'),
      Math.abs(dy) >= 0.05 && Math.abs(dy).toFixed(1) + ' mm ' + (dy > 0 ? 'down' : 'up'),
      !same(t.kx, 1, 0.003) && 'scaled to ' + Math.round(t.kx * 100) + '%'].filter(Boolean).join(', ') || 'moved slightly';
  };
  const relative = (fit) => ({ kx: fit.x.s / frame.x.s, ky: fit.y.s / frame.y.s,
    dx: (fit.x.o - frame.x.o) / frame.x.s, dy: (fit.y.o - frame.y.o) / frame.y.s, turn: fit.angle - frame.angle });
  const displaced = (t, items) => {
    const { l, r, t: top, b } = boxOf(items);
    return [l, r].some((v) => !same(t.kx * v + t.dx, v, 1.5 * near)) || [top, b].some((v) => !same(t.ky * v + t.dy, v, 1.5 * near));
  };
  // Studio has one scale per object, no rotation and no mirror image.
  function move(target, label, t, partIds, items = all(partIds), extra = {}) {
    if (t.turn || t.kx < 0) return loose.push({ label, text: 'Rotated or mirrored', parts: partIds });
    if (!displaced(t, items)) return;
    if (!same(t.kx / t.ky, 1, 0.012)) return loose.push({ label, text: 'Stretched in one direction', parts: partIds });
    const k = same(t.kx, 1, 0.002) && same(t.ky, 1, 0.002) ? 1 : Math.round((t.kx + t.ky) * 500) / 1000;
    const { l, r, t: top, b } = boxOf(items), x = (l + r) / 2, y = (top + b) / 2;
    const value = { k, x: (t.kx * x + t.dx - k * x) / unit, y: (t.ky * y + t.dy - k * y) / unit };
    changes.push({ target, kind: 'place', label: 'Position · ' + label, before: '', after: shift(t, items), value, parts: partIds, ...extra });
  }

  function chartPanel(panel) {
    const chart = chartOf(panel.key.slice(6));
    const label = chart.heading, items = panel.items;
    const grids = items.filter((s) => parts[s.part].part === 'grid');
    const own = grids.length >= 3 ? locate(grids, zoom) : null;
    const steady = own && own.x.n >= 6 && own.y.n >= 6 ? own : null;
    const data = (id, extra) => {
      let entry = held.find((h) => h.target === 'data:' + chart.key + ':' + id);
      if (!entry) held.push(entry = { target: 'data:' + chart.key + ':' + id, chart: chart.key, row: id === 'axis' ? null : id,
        label, notes: [], parts: [] });
      const { note, part, ...rest } = extra;
      if (note) entry.notes.push(note);
      if (part !== undefined && !entry.parts.includes(part)) entry.parts.push(part);
      Object.assign(entry, rest);
    };
    const tint = new Map();
    if (steady) {
      move('place:' + panel.key, label, relative(steady), panel.parts);
    } else data('axis', { note: 'Too few grid lines are left in place, so the drawn values cannot be checked.', part: panel.parts[0] });
    const grid = (n) => list.find((s) => parts[s.part].chart === chart.key && parts[s.part].part === 'grid' && parts[s.part].n === n).cx;
    const g0 = grid(0), g4 = grid(4), pitch = 80 * chart.place.k * unit;
    const valueAt = (x) => chart.start + (x - g0) / (g4 - g0) * (chart.end - chart.start);
    const written = (v, display) => {
      const places = (display.split('.')[1] || '').replace(/e.*/i, '').length;
      const text = v.toFixed(Math.min(places, 12));
      return Number(text) === Number(display) ? v.toFixed(Math.min(places + 2, 14)) : text;
    };
    for (const s of items) {
      const p = parts[s.part], row = chart.rows.find((r) => r.id === p.row);
      const id = row ? row.id : 'axis', kind = p.kinds?.[s.mark];
      const at = steady && back(steady, s.got.place);
      const dx = at ? at.cx - s.cx : 0, dy = at ? at.cy - s.cy : 0;
      const spun = at && (at.angle || at.mirrored);
      if (p.part === 'mark') {
        if (spun) data(id, { note: 'Marker rotated', part: s.part });
        else if (at) {
          const edges = kind !== 'Value' && kind !== 'Zero value';
          const wide = edges ? [at.cx - at.w / 2 - (s.cx - s.w / 2), at.cx + at.w / 2 - (s.cx + s.w / 2)] : [dx];
          const ends = wide.map((d) => !same(d, 0, 1.5 * near));
          if (ends.some(Boolean)) {
            const point = kind === 'Value' || kind === 'Zero value';
            const x = point ? at.cx : ends[1] ? at.cx + at.w / 2 : at.cx - at.w / 2;
            if (point) data(id, { drawn: written(valueAt(x), row.display), note: 'Point moved along the axis', part: s.part });
            else data(id, { note: kind + ' ends at ' + written(valueAt(x), row.display) + (chart.unit && ' ' + chart.unit), part: s.part });
          }
          if (!same(dy, 0, 1.5 * near)) data(id, { part: s.part,
            note: Math.abs(dy) > pitch / 2 ? 'Marker now sits on another row' : 'Marker moved off its row' });
        }
        if (reshaped(s)) data(id, { note: 'Marker outline changed', part: s.part });
        const channel = chartInk[kind];
        const was = channel && sentPaint(s.m, channel), is = channel && s.got[channel];
        if (channel && !samePaint(was, is)) {
          if (!tint.has(id)) tint.set(id, []);
          tint.get(id).push({ is, was, part: s.part });
        } else if (['fill', 'stroke'].some((c) => !samePaint(sentPaint(s.m, c), s.got[c])))
          loose.push({ label: label + ' · ' + row.label, text: 'Outline or interval colour', parts: [s.part] });
      } else if (s.m.text) {
        const text = tidy(s.got.text), was = tidy(s.m.text);
        if (p.part === 'heading') title(s, chart, text, was, data);
        else if (text !== was) {
          if (p.part === 'value') data(id, { printed: text || '(empty)', note: 'Reading retyped', part: s.part });
          else if (p.part === 'label') data(id, { renamed: text || '(empty)', note: 'Row label retyped', part: s.part });
          else data('axis', { note: 'Axis number ' + was + ' → ' + (text || '(empty)'), part: s.part });
        }
        if (at && p.part !== 'heading') {
          const far = p.part === 'tick' ? Math.abs(dx) > (g4 - g0) / 10 : Math.abs(dy) > pitch * 0.45;
          if (far) data(id, { part: s.part, note: p.part === 'tick' ? 'Axis number ' + was + ' moved to another place'
            : (p.part === 'value' ? 'Reading' : 'Row label') + ' now sits beside another row' });
          else if (spun || !same(dx, 0, 2 * near) || !same(dy, 0, 2 * near))
            loose.push({ label, text: 'Position of “' + was + '”', parts: [s.part] });
        }
        styling(s, label);
      } else {
        const name = { grid: 'Grid line', baseline: 'Zero line', profile: 'Profile line' }[p.part];
        const width = at && [at.cx - at.w / 2 - s.cx + s.w / 2, at.cx + at.w / 2 - s.cx - s.w / 2,
          at.cy - at.h / 2 - s.cy + s.h / 2, at.cy + at.h / 2 - s.cy - s.h / 2];
        if (at && (spun || width.some((d) => !same(d, 0, 1.5 * near)))) data('axis', { note: name + ' moved', part: s.part });
        if (reshaped(s)) data('axis', { note: name + ' reshaped', part: s.part });
        if (!samePaint(sentPaint(s.m, 'stroke'), s.got.stroke)) loose.push({ label, text: name + ' colour', parts: [s.part] });
      }
      for (const text of s.got.odd) loose.push({ label, text, parts: [s.part] });
      if (s.line && s.got.stroke && !same(s.got.width / s.line / lineRatio, 1, 0.03))
        loose.push({ label, text: 'Line weight', parts: [s.part] });
    }
    for (const [id, marks] of tint) {
      const row = chart.rows.find((r) => r.id === id);
      const hexes = [...new Set(marks.map((m) => m.is?.hex))];
      const line = 'Colour · ' + row.label + (charts.length > 1 ? ' · ' + label : ''), partIds = [...new Set(marks.map((m) => m.part))];
      if (hexes.length > 1 || !hexes[0] || marks.some((m) => m.is.alpha < 0.995))
        loose.push({ label: line, text: hexes.length > 1 ? 'Several colours in one row' : 'Transparent or missing colour', parts: partIds });
      else changes.push({ target: 'row:' + chart.key + ':' + id, kind: 'row', label: line, before: marks[0].was?.hex || '',
        after: hexes[0], value: hexes[0], swatch: true, parts: partIds });
    }
  }

  function title(s, chart, text, was, data) {
    if (text === was) return;
    const one = text.replace(/\s+/g, ' ');
    const change = { target: 'title:' + chart.key, kind: 'title', label: 'Chart title', before: chart.heading, parts: [s.part] };
    let heading = null, note = '';
    if (chart.suffix && one.endsWith(chart.suffix.trim())) heading = one.slice(0, -chart.suffix.trim().length).trim();
    else if (!chart.suffix) heading = one;
    else if (!/[([]/.test(one)) {
      heading = one;
      note = 'Studio keeps “' + chart.suffix.trim() + '” after the title.';
    }
    if (!heading) data('axis', { note: 'Title now reads “' + (one || '(empty)') + '”. Check its unit against your data.', part: s.part });
    else changes.push({ ...change, after: heading, value: heading, note,
      ...(heading.length > 48 && { stop: 'Titles hold up to 48 characters. Shorten it in the chart settings.' }) });
  }

  // Lettering that a redrawn chart cannot keep.
  function styling(s, label) {
    const g = s.got;
    if (!g.text.trim()) return;
    if (!samePaint(sentPaint(s.m, 'fill'), g.ink) || (g.bold !== undefined && g.bold !== !!s.m.bold) ||
        (g.size && !same(g.size / s.size / typeRatio, 1, 0.02)) || otherFace(s))
      loose.push({ label, text: 'Lettering of “' + tidy(s.m.text) + '”', parts: [s.part] });
  }
  function otherFace({ got: { face }, m }) {
    return !!face && face !== usual[m.family || 'sans'] && !(face === 'Times New Roman' && m.family === 'serif');
  }

  // Colour, weight and type of ordinary layers and scientific objects.
  function looks(i, fixed) {
    const items = byPart.get(i) || [], label = nameOf(i), inks = [], widths = [];
    for (const s of items) {
      const g = s.got;
      if (s.m.text) {
        const text = tidy(g.text), was = tidy(s.m.text);
        if (text !== was) {
          if (fixed) held.push({ target: 'data:part:' + i + ':' + s.mark, label, part: i, notes: ['Label or reading retyped'],
            sent: was, printed: text || '(empty)', parts: [i] });
          else if (!text) loose.push({ label, text: 'Text deleted', parts: [i] });
          else changes.push({ target: 'text:' + i + ':' + s.mark, kind: 'text', label: 'Text', before: s.m.text, after: text, value: text,
            parts: [i], mark: s.mark, ...(digits(text) !== digits(was) && { caution: 'A number changed. Check it before merging.' }) });
        }
        if (text) {
          const ratio = g.size ? g.size / s.size / typeRatio : 1;
          const value = { ...(!same(ratio, 1, 0.02) && { k: ratio }), ...(g.bold !== undefined && g.bold !== !!s.m.bold && { bold: g.bold }) };
          if (otherFace(s)) {
            if (familyOf(g.face) !== (s.m.family || 'sans')) value.family = familyOf(g.face);
            else loose.push({ label, text: 'Font ' + g.face, parts: [i] });
          }
          if (Object.keys(value).length) {
            const show = (k, bold, family) => (s.size * k / 100).toFixed(1).replace(/\.0$/, '') + ' pt' + (bold ? ' bold' : '') +
              (family === 'serif' ? ' serif' : '');
            changes.push({ target: 'type:' + i + ':' + s.mark, kind: 'type', label: 'Lettering · “' + was + '”', value, parts: [i], mark: s.mark,
              before: show(1, s.m.bold, s.m.family), after: show(value.k || 1, value.bold ?? s.m.bold, value.family || s.m.family) });
          }
          if (g.ink !== undefined && !samePaint(sentPaint(s.m, 'fill'), g.ink)) inks.push({ s, channel: 'fill', is: g.ink });
        }
        if (g.fill || g.stroke) loose.push({ label, text: 'Text box fill or outline', parts: [i] });
        if (reshaped(s)) loose.push({ label, text: 'Text box shape', parts: [i] });
      } else {
        for (const channel of ['fill', 'stroke']) {
          const was = channel === 'stroke' && !s.line ? null : sentPaint(s.m, channel);
          if (!samePaint(was, g[channel])) inks.push({ s, channel, is: g[channel] });
        }
        if (s.line && g.stroke && !same(g.width / s.line / lineRatio, 1, 0.03))
          widths.push({ mark: s.mark, k: g.width / s.line / lineRatio });
        if (reshaped(s)) loose.push({ label, text: 'Edited outline', parts: [i] });
      }
      for (const text of g.odd) loose.push({ label, text, parts: [i] });
    }
    const usable = [];
    for (const { s, channel, is } of inks) {
      const other = channel === 'fill' ? 'stroke' : 'fill';
      const paired = !s.m.text && s.m[other];
      const alpha = is?.alpha ?? 1, was = s.m.opacity ?? 1;
      // One mark has one opacity. A half-transparent fill inside a solid line has no equivalent.
      if ((!is && !paired) || (is && !same(alpha, was, 0.006) && paired && !same(s.got[other]?.alpha ?? 1, alpha, 0.006)) ||
          s.got.odd.some((o) => /fill|colour|style/.test(o))) loose.push({ label, text: 'Colour or transparency', parts: [i] });
      else usable.push({ mark: s.mark, channel, hex: is?.hex ?? null, alpha });
    }
    if (usable.length) {
      const before = usable.map((u) => graph.layers[i].marks[u.mark][u.channel]).find(Boolean) || '';
      const hexes = [...new Set(usable.map((u) => u.hex))];
      changes.push({ target: 'ink:' + i, kind: 'ink', label: 'Colour · ' + label, before: before.toUpperCase(), after: hexes.length === 1 ? hexes[0] || 'None' : hexes.length + ' colours',
        swatch: hexes.length === 1 && !!hexes[0], value: usable, parts: [i] });
    }
    if (widths.length) changes.push({ target: 'line:' + i, kind: 'line', label: 'Line weight · ' + label, before: '',
      after: 'set to ' + Math.round(widths[0].k * 100) + '%', value: widths, parts: [i] });
  }

  // One layer against the figure. Text boxes do not reveal a scale, so a layer of
  // separate letters is only moved as a whole when all of them agree.
  function layerMove(i) {
    const items = byPart.get(i) || [];
    if (!items.length) return;
    const step = (s) => {
      const k = s.m.text ? [1, 1] : [s.w > 40 * near ? s.now.w / s.w : 0, s.h > 40 * near ? s.now.h / s.h : 0];
      const kx = (k[0] || k[1] || 1) * (s.now.mirrored ? -1 : 1), ky = k[1] || k[0] || 1;
      return { kx, ky, dx: s.now.cx - kx * s.cx, dy: s.now.cy - ky * s.cy, turn: s.now.angle };
    };
    const steps = items.map(step), scaled = steps.find((t, j) => !items[j].m.text) || steps[0];
    const fits = (t) => items.every((s) => same(t.kx * s.cx + t.dx, s.now.cx, 2 * near) && same(t.ky * s.cy + t.dy, s.now.cy, 2 * near));
    if (steps.every((t) => t.turn === scaled.turn) && fits(scaled)) return move('place:layer:' + i, nameOf(i), scaled, [i], items);
    items.forEach((s, j) => move('place:layer:' + i + ':' + s.mark, s.m.text ? '“' + tidy(s.m.text) + '”' : nameOf(i), steps[j], [i], [s], { mark: s.mark }));
  }

  for (const panel of panels.values()) {
    if (panel.key.startsWith('chart:')) {
      chartPanel(panel);
      continue;
    }
    const fixed = panel.key.startsWith('study:');
    if (panel.key.startsWith('layer:')) layerMove(panel.parts[0]);
    else {
      const fit = locate(panel.items, zoom);
      if (fit) {
        const d = slack * Math.max(1, Math.abs(fit.x.s)) * 1.5;
        const strays = panel.parts.filter((i) => (byPart.get(i) || []).some((s) => {
          const p = turned(s.got.place, fit.angle);
          return p.angle || !same(fit.x.s * s.cx + fit.x.o, p.cx, d) || !same(fit.y.s * s.cy + fit.y.o, p.cy, d) ||
            (!s.m.text && (!same(Math.abs(fit.x.s) * s.w, p.w, 2 * d) || !same(Math.abs(fit.y.s) * s.h, p.h, 2 * d)));
        }));
        const rigid = strays.length <= panel.parts.length * 0.4;
        const kept = fixed || !rigid ? panel.parts : panel.parts.filter((i) => !strays.includes(i));
        const label = fixed ? 'Scientific object' : 'Inserted artwork';
        if (rigid || fixed) move('place:' + panel.key, label, relative(fit), kept, all(kept), { object: panel.key.slice(6) });
        if (fixed) {
          for (const i of strays) held.push({ target: 'data:part:' + i + ':place', label: nameOf(i), part: i,
            notes: ['Moved or resized inside the scientific drawing'], parts: [i] });
        } else for (const i of rigid ? strays : panel.parts) layerMove(i);
      }
    }
    for (const i of panel.parts) looks(i, fixed);
  }

  // An absent ID can mean a deleted shape or an app that dropped it. Never decide which.
  const absent = new Map();
  for (const s of missing) {
    if (!absent.has(s.part)) absent.set(s.part, []);
    absent.get(s.part).push(s);
  }
  for (const [i, lost] of absent) {
    const p = parts[i], count = graph.layers[i].marks.length, whole = lost.length === count;
    const label = nameOf(i), partial = lost.length + ' of ' + count + ' shapes are not in the returned file';
    if (p.chart) {
      const chart = chartOf(p.chart), id = p.row ?? 'axis', target = 'data:' + p.chart + ':' + id;
      let entry = held.find((h) => h.target === target);
      if (!entry) held.push(entry = { target, chart: p.chart, row: p.row ?? null, label: chart.heading, notes: [], parts: [] });
      entry.notes.push(({ heading: 'Title', grid: 'Grid line', tick: 'Axis number', baseline: 'Zero line', profile: 'Profile line',
        label: 'Row label', mark: 'Marker', value: 'Reading' })[p.part] + ' is not in the returned file');
      entry.parts.push(i);
    } else if (p.study) held.push({ target: 'data:part:' + i + ':gone', label, part: i, notes: [partial], parts: [i] });
    else if (whole) changes.push({ target: 'gone:' + i, kind: 'gone', label: 'Missing · ' + label, before: '', after: 'not in the returned file', value: true,
      parts: [i], caution: 'Deleted, or its ID was lost. Merging hides the layer in your project.' });
    else loose.push({ label, text: partial, parts: [i] });
  }

  const area = boxOf(list), padX = (area.r - area.l) * 0.12, padY = (area.b - area.t) * 0.12;
  const added = [], elsewhere = [];
  for (const e of extras) {
    const now = e.place && back(frame, e.place);
    const inside = now && now.cx > area.l - padX && now.cx < area.r + padX && now.cy > area.t - padY && now.cy < area.b + padY;
    const box = now && { x: (now.cx - now.w / 2) / unit, y: (now.cy - now.h / 2) / unit, w: now.w / unit, h: now.h / unit };
    if (now && e.kind === 'text') added.push({ target: 'new:' + added.length, text: tidy(e.text).slice(0, 400), box, outside: !inside,
      size: (e.size || 1200) * 127 / unit / typeRatio, fill: e.ink?.hex || '182F42', bold: !!e.bold });
    else elsewhere.push({ kind: e.kind, inside: !!inside, box });
  }
  // A remark in the margin matters too. The slide's own title usually does not, so it comes last.
  added.sort((a, b) => a.outside - b.outside);
  if (slide.comments) notices.push(slide.comments + ' PowerPoint comment' + (slide.comments > 1 ? 's are' : ' is') + ' on this slide. Read ' +
    (slide.comments > 1 ? 'them' : 'it') + ' in PowerPoint. Studio does not import ' + (slide.comments > 1 ? 'them.' : 'it.'));

  // Tell each loss once per object.
  const kept = new Map();
  for (const l of loose) {
    const id = l.label + '\n' + l.text;
    if (kept.has(id)) kept.get(id).parts.push(...l.parts);
    else kept.set(id, { ...l, parts: l.parts.slice() });
  }
  return { changes, held, loose: [...kept.values()], notices, added, elsewhere, repeats, missing: missing.length, total: list.length,
    matched: found.length, picture: picture(deck, found, unit, typeRatio, added) };
}

// The returned slide in the author's own page coordinates, for a side-by-side view.
function picture({ graph }, found, unit, typeRatio, added) {
  const layers = graph.layers.map((l, i) => ({ ...l, marks: found.filter((s) => s.part === i).map((s) => {
    const { now, got, m } = s, a = now.angle * Math.PI / 180, cos = Math.cos(a), sin = Math.sin(a);
    const cx = now.cx / unit, cy = now.cy / unit, box = { x: cx - now.w / unit / 2, y: cy - now.h / unit / 2, w: now.w / unit, h: now.h / unit };
    const opacity = (got.ink || got.fill || got.stroke)?.alpha ?? 1;
    if (m.text) return { ...m, box, text: tidy(got.text) || ' ', fill: got.ink?.hex || m.fill, bold: got.bold ?? !!m.bold, opacity,
      size: got.size ? m.size * got.size / s.size / typeRatio : m.size };
    const kx = now.w / s.w * (now.mirrored ? -1 : 1), ky = now.h / s.h, x0 = m.box.x + m.box.w / 2, y0 = m.box.y + m.box.h / 2;
    const ops = m.ops.map(([op, ...pts]) => [op, ...pts.map(([x, y]) => {
      const u = (x - x0) * kx, v = (y - y0) * ky;
      return [cx + u * cos - v * sin, cy + u * sin + v * cos];
    })]);
    return { ...m, box, ops, fill: got.fill?.hex || null, stroke: got.stroke?.hex || null, opacity };
  }) })).map((l) => ({ ...l, marks: l.marks.filter((m) => m.text || m.fill || m.stroke) }));
  added.filter((a) => !a.outside).forEach((a, i) => layers.push({ id: 'new-' + i, role: 'label', label: 'New text', frame: a.box,
    marks: [{ name: 'Text', text: a.text.split('\n')[0] || ' ', box: a.box, size: a.size, fill: a.fill, bold: a.bold, family: 'sans', opacity: 1 }] }));
  return { ...graph, layers };
}
