// Three-way merge: the sent drawing, the returned edits and the project as it is now.
import { translated, validText } from './import-graph.js';
import { transform, insert, extent } from './arrange.js';
import { center, outer } from './drawing.js';
import { validateRecipe } from './science.js';
import { prepareFigure } from './review-figure.js';
import { table } from './table.js';
import { plot } from './plot.js';

// { k, x, y } maps p to k p + (x, y).
const still = { k: 1, x: 0, y: 0 };
const chain = (a, b) => ({ k: a.k * b.k, x: a.k * b.x + a.x, y: a.k * b.y + a.y });
const undo = ({ k, x, y }) => ({ k: 1 / k, x: -x / k, y: -y / k });
const boxAt = ({ k, x, y }, b) => ({ x: b.x * k + x, y: b.y * k + y, w: b.w * k, h: b.h * k });
const equal = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// How an unchanged-looking layer has moved. Letters reveal a position but no scale.
function posture(before, after, scale) {
  const i = before.findIndex((m) => !m.text && Math.max(m.box.w, m.box.h) > 0.5);
  const side = i >= 0 && (before[i].box.w > before[i].box.h ? 'w' : 'h');
  const k = side ? after[i].box[side] / before[i].box[side] : scale;
  const j = Math.max(i, 0), [a, b] = center(before[j].box), [c, d] = center(after[j].box);
  return { k, x: c - k * a, y: d - k * b };
}

let context;
function widthOf(text, size, bold, family) {
  context ||= document.createElement('canvas').getContext('2d');
  context.font = (bold ? 'bold ' : '') + size + 'px ' + (family === 'serif' ? 'Georgia,serif' : 'Arial,sans-serif');
  return context.measureText(text).width * 1.08;
}

export function situate(deck, { graph, states }) {
  const current = prepareFigure({ graph, states }, deck.full);
  const { parts } = deck, sent = deck.graph.layers;
  const at = new Map(states.map((s, i) => [s.layer.id, i]));
  const near = Math.max(graph.w, graph.h) * 2e-4;
  const members = (key) => states.flatMap((s, i) => s.study?.key === key ? [i] : []);
  const where = parts.map((p, i) => {
    if (p.chart) return {};
    let index = at.get(p.layer);
    if (index === undefined || states[index].layer.role !== p.role || states[index].study?.key !== p.study) index = undefined;
    if (index === undefined && p.study) {
      const twin = current.parts.find((q) => q.study === p.study && q.role === p.role && q.label === p.label && q.n === p.n);
      if (twin) index = at.get(twin.layer);
    }
    if (index === undefined) return { reason: 'No longer in your project' };
    const { marks } = states[index].layer;
    const own = p.marks ? p.marks.map((n) => marks[n]) : marks;
    if (own.length !== sent[i].marks.length || own.some((m, j) => !m || !m.text !== !sent[i].marks[j].text))
      return { index, reason: 'Grouped or redrawn since you sent it' };
    if (states[index].hidden) return { index, hidden: true, reason: 'Hidden in your project' };
    return { index, ...(states[index].locked && { reason: 'Locked in your project' }) };
  });
  const marksOf = (i, list = states) => {
    const { marks } = translated(list[where[i].index]);
    return parts[i].marks ? parts[i].marks.map((n) => marks[n]) : marks;
  };
  const sentBox = (ids) => outer(ids.flatMap((i) => sent[i].marks.map((m) => ({ width: 1, ...m }))));
  const studyParts = (key) => parts.flatMap((p, i) => p.study === key ? [i] : []);
  const studyNow = (key) => {
    const visible = members(key).map((i) => states[i]).filter((s) => !s.hidden && s.layer.marks.length);
    return visible.length ? extent(visible) : null;
  };
  // Where an object is now, relative to where it was sent.
  function standing(kind, id, scale) {
    if (kind === 'chart') {
      const now = current.charts.get(id)?.shape, was = deck.charts.find((c) => c.key === id);
      return now && was ? chain(now.place, undo(was.place)) : null;
    }
    if (kind === 'study') {
      const was = sentBox(studyParts(id)), now = studyNow(id);
      if (!now) return null;
      const k = Math.min(now.w / (was.w || 1), now.h / (was.h || 1));
      return { k, x: now.x + now.w / 2 - k * (was.x + was.w / 2), y: now.y + now.h / 2 - k * (was.y + was.h / 2) };
    }
    return where[id].index === undefined || /Grouped/.test(where[id].reason) ? null : posture(sent[id].marks, marksOf(id), scale);
  }
  const apart = (a, b, box) => {
    const p = boxAt(a, box), q = boxAt(b, box);
    return Math.abs(p.x - q.x) > near || Math.abs(p.y - q.y) > near ||
      Math.abs(p.x + p.w - q.x - q.w) > near || Math.abs(p.y + p.h - q.y - q.h) > near;
  };
  // A new page size rescales everything without being an edit to any one object.
  let page = still;
  if (graph.w !== deck.graph.w || graph.h !== deck.graph.h) {
    const k = Math.min(graph.w / deck.graph.w, graph.h / deck.graph.h);
    const fitted = { k, x: (graph.w - deck.graph.w * k) / 2, y: (graph.h - deck.graph.h * k) / 2 };
    const votes = (g) => deck.charts.filter((c) => {
      const now = standing('chart', c.key);
      return now && !apart(now, g, { x: 0, y: 0, w: deck.graph.w, h: deck.graph.h });
    }).length * 5 + parts.filter((p, i) => {
      const now = !p.chart && standing('layer', i, g.k);
      return now && !apart(now, g, sentBox([i]));
    }).length;
    page = votes(still) > votes(fitted) ? still : fitted;
  }
  return { deck, graph, states, current, where, marksOf, members, standing, apart, page, sentBox, studyParts };
}

function chartIssue(site, key) {
  const chart = site.current.charts.get(key);
  if (!chart) return 'This chart is no longer in your project';
  if (chart.issue) return chart.issue;
  return chart.locked ? 'Locked in your project' : '';
}
const [placed, objectOf] = [(t) => t.startsWith('place:'), (t) => {
  const [, kind, id, mark] = t.split(':');
  return { kind, id: kind === 'layer' ? Number(id) : id, mark: mark === undefined ? null : Number(mark) };
}];

// The reach of a move: which layers change and by how much.
function motion(site, change, list = site.states) {
  const { kind, id, mark } = objectOf(change.target);
  const goal = chain(site.page, change.value);
  if (kind === 'chart' || kind === 'study') {
    const now = site.standing(kind, id);
    return { steps: site.members(id).map((index) => ({ index, by: chain(goal, undo(now)) })), goal };
  }
  const parts = kind === 'batch' ? change.parts.filter((i) => !site.where[i].reason) : [id];
  return { goal, steps: parts.map((i) => {
    const before = site.deck.graph.layers[i].marks, after = site.marksOf(i, list);
    const now = mark === null ? posture(before, after, site.page.k) : posture([before[mark]], [after[mark]], site.page.k);
    return { index: site.where[i].index, by: chain(goal, undo(now)),
      ...(mark !== null && { mark: site.deck.parts[i].marks?.[mark] ?? mark }) };
  }) };
}
function moved(layer, by, mark) {
  if (mark === undefined) return transform(layer, by.k, by.x, by.y);
  const marks = layer.marks.slice();
  [marks[mark]] = transform({ ...layer, marks: [marks[mark]] }, by.k, by.x, by.y).marks;
  return { ...layer, marks, frame: outer(marks.map((m) => ({ width: 1, ...m }))) };
}

// One proposed change against the project as it stands.
export function standingOf(site, change) {
  const { deck, current, where } = site, { kind, value, target } = change;
  const [, key, ...rest] = target.split(':');
  if (change.stop) return { reason: change.stop, mine: {} };
  if (kind === 'title' || kind === 'row') {
    const reason = chartIssue(site, key), was = deck.charts.find((c) => c.key === key);
    const now = current.charts.get(key)?.shape;
    if (!now) return { reason, mine: {} };
    if (kind === 'title') return { reason, same: now.heading === value, mine: { changed: now.heading !== was.heading, text: now.heading } };
    const id = rest.join(':'), row = now.rows.find((r) => r.id === id);
    if (!row) return { reason: reason || 'This row is hidden or no longer in the chart', mine: {} };
    const old = was.rows.find((r) => r.id === id).color;
    return { reason, same: row.color === value, mine: { changed: row.color !== old, text: row.color || change.before } };
  }
  if (kind === 'place') {
    const object = objectOf(target), box = site.sentBox(change.parts);
    let reason = object.kind === 'chart' ? chartIssue(site, object.id) : '';
    if (object.kind === 'layer') reason = where[object.id].reason;
    if (object.kind === 'batch' && change.parts.every((i) => where[i].reason)) reason = where[change.parts[0]].reason;
    if (object.kind === 'study') {
      const states = site.members(object.id).map((i) => site.states[i]);
      reason = !states.length ? 'No longer in your project' : states.some((s) => s.locked) ? 'Locked in your project'
        : states.every((s) => s.hidden) ? 'Hidden in your project' : '';
    }
    if (reason) return { reason, mine: {} };
    const { steps, goal } = motion(site, change);
    if (steps.some(({ index }) => site.states[index].locked)) return { reason: 'Locked in your project', mine: {} };
    const now = object.mark !== null ? posture([deck.graph.layers[object.id].marks[object.mark]], [site.marksOf(object.id)[object.mark]], site.page.k)
      : site.standing(object.kind === 'batch' ? 'layer' : object.kind, object.kind === 'batch' ? change.parts.find((i) => !where[i].reason) : object.id, site.page.k);
    const mine = { changed: site.apart(now, site.page, box), text: 'Your current position' };
    const same = !site.apart(now, goal, box);
    // Leave the page as it is. An object pushed past its edge needs the author.
    const states = steps.map(({ index }) => site.states[index]).filter((s) => !s.hidden && s.layer.marks.length);
    const ahead = steps.map(({ index, by, mark }) => ({ ...site.states[index], x: 0, y: 0, layer: moved(translated(site.states[index]), by, mark) }))
      .filter((s) => !s.hidden && s.layer.marks.length);
    const outside = (b) => Math.max(0, -b.x, -b.y, b.x + b.w - site.graph.w, b.y + b.h - site.graph.h);
    const over = outside(extent(ahead));
    if (!same && over > 1 && over > outside(extent(states)) + 1)
      return { reason: 'This would run off your page. Enlarge the page first', mine };
    let small = '';
    const sizes = ahead.flatMap((s) => s.layer.marks.filter((m) => m.text).map((m) => m.size));
    if (sizes.length && goal.k < 0.995) small = Math.min(...sizes);
    return { same, mine, small };
  }
  const i = change.parts[0], { index, hidden } = where[i];
  if (kind === 'gone') return hidden || index === undefined ? { same: true, mine: {} } : { reason: where[i].reason, mine: { changed: false, text: 'Visible' } };
  if (where[i].reason) return { reason: where[i].reason, mine: {} };
  const was = deck.graph.layers[i].marks, now = site.marksOf(i);
  const scale = posture(was, now, site.page.k).k;
  const close = (a, b) => Math.abs(a / b - 1) < 0.004;
  if (kind === 'text') return { same: now[change.mark].text === value, mine: { changed: now[change.mark].text !== was[change.mark].text, text: now[change.mark].text } };
  if (kind === 'ink') {
    const look = (m, u) => (m[u.channel] || '').toUpperCase(), solid = (m) => m.opacity ?? 1;
    return { same: value.every((u) => look(now[u.mark], u) === (u.hex || '') && Math.abs(solid(now[u.mark]) - u.alpha) < 0.006),
      mine: { changed: value.some((u) => look(now[u.mark], u) !== look(was[u.mark], u) || solid(now[u.mark]) !== solid(was[u.mark])),
        text: look(now[value[0].mark], value[0]) || 'None' } };
  }
  if (kind === 'line') return { same: value.every((u) => close(now[u.mark].width ?? 1, (was[u.mark].width ?? 1) * u.k * scale)),
    mine: { changed: value.some((u) => !close(now[u.mark].width ?? 1, (was[u.mark].width ?? 1) * scale)), text: 'Your line weight' } };
  if (kind === 'type') {
    const a = was[change.mark], b = now[change.mark];
    const shape = (m, size) => [size, !!m.bold, m.family || 'sans'];
    const goal = shape({ ...a, ...value }, a.size * (value.k || 1) * scale), old = shape(a, a.size * scale), mine = shape(b, b.size);
    const alike = (p, q) => close(p[0], q[0]) && p[1] === q[1] && p[2] === q[2];
    return { same: alike(mine, goal), mine: { changed: !alike(mine, old), text: 'Your lettering' } };
  }
  return { reason: 'Unknown change', mine: {} };
}

// Join what several people returned. Equal wishes become one option.
export function propose(site, people) {
  const rows = new Map();
  people.forEach(({ changes }, who) => {
    for (const found of changes) {
      // The slide does not know what an object is called. The project does.
      const object = /^place:(study|batch):(.+)$/.exec(found.target);
      const owner = object && site.states.find((s) => (object[1] === 'study' ? s.study?.key : s.batch) === object[2])?.source;
      const change = owner ? { ...found, label: 'Position · ' + owner.split(' · ')[0] } : found;
      if (!rows.has(change.target)) rows.set(change.target, { target: change.target, kind: change.kind, label: change.label,
        before: change.before, swatch: change.swatch, parts: change.parts, options: [] });
      const row = rows.get(change.target);
      const alike = (o) => change.kind === 'place' ? !site.apart(o.change.value, change.value, site.sentBox(change.parts)) : equal(o.change.value, change.value);
      const twin = row.options.find(alike);
      if (twin) twin.who.push(who);
      else row.options.push({ who: [who], change, after: change.after, ...standingOf(site, change) });
    }
  });
  for (const row of rows.values()) {
    const open = row.options.filter((o) => !o.same);
    row.mine = row.options[0].mine;
    row.reason = open.find((o) => o.reason)?.reason || '';
    row.done = !open.length;
    row.conflict = !row.done && !row.reason && (open.length > 1 || row.options.length > 1 || !!row.mine.changed);
    row.caution = open.map((o) => o.change.caution).find(Boolean) || '';
    row.note = open.map((o) => o.change.note).find(Boolean) || '';
    row.small = open.map((o) => o.small).find(Boolean) || '';
  }
  return [...rows.values()];
}

// Your own reading beside what the slide says.
export function readingOf(site, entry) {
  if (!entry.chart || entry.row === null) return null;
  const study = site.states.find((s) => s.study?.key === entry.chart)?.study;
  const row = study && table(study.recipe).rows.find((r) => r.id === entry.row);
  const sent = site.deck.charts.find((c) => c.key === entry.chart).rows.find((r) => r.id === entry.row);
  return { label: sent.label, sent: sent.display, unit: site.deck.charts.find((c) => c.key === entry.chart).unit,
    now: row ? String(Number(row.value.toPrecision(6))) : null, changed: !row || row.display !== sent.display && !site.deck.full };
}

// Apply chosen changes to a copy. Data never enters here: charts are redrawn from
// the project's own table, and only the layers that differ are replaced.
export function mergeChanges(site, chosen, labels = []) {
  let states = site.states.slice();
  const { deck, where } = site, touched = new Set(), scales = new Map();
  const edit = (index, layer, extra) => {
    states[index] = { ...states[index], layer, x: 0, y: 0, ...extra };
    touched.add(index);
  };
  const order = ['place', 'ink', 'line', 'type', 'text', 'gone'];
  for (const change of chosen.filter((c) => order.includes(c.kind)).sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind))) {
    if (placed(change.target)) {
      const { steps, goal } = motion(site, change, states);
      for (const { index, by, mark } of steps) edit(index, moved(translated(states[index]), by, mark));
      for (const i of change.parts) scales.set(i, goal.k);
      continue;
    }
    const i = change.parts[0], { index } = where[i];
    if (change.kind === 'gone') {
      states[index] = { ...states[index], hidden: true };
      continue;
    }
    const layer = translated(states[index]), marks = layer.marks.slice(), was = deck.graph.layers[i].marks;
    const real = (m) => deck.parts[i].marks?.[m] ?? m;
    const scale = scales.get(i) ?? posture(was, site.marksOf(i, states), site.page.k).k;
    if (change.kind === 'ink') for (const u of change.value) {
      const m = { ...marks[real(u.mark)], [u.channel]: u.hex };
      if (u.hex && Math.abs((m.opacity ?? 1) - u.alpha) > 0.006) m.opacity = u.alpha;
      if (u.channel === 'stroke' && u.hex && !m.width) m.width = site.graph.w / 1400;
      marks[real(u.mark)] = m;
    }
    if (change.kind === 'line') for (const u of change.value)
      marks[real(u.mark)] = { ...marks[real(u.mark)], width: (was[u.mark].width ?? 1) * u.k * scale };
    let { label } = layer;
    if (change.kind === 'text' || change.kind === 'type') {
      const n = real(change.mark), old = marks[n], [cx, cy] = center(old.box);
      const next = { ...old };
      if (change.kind === 'text') {
        if (!validText(change.value) || !change.value.trim()) throw Error('The returned text has unsupported characters.');
        next.text = change.value;
        if (label === old.text) label = change.value;
      } else {
        if (change.value.k) next.size = was[change.mark].size * change.value.k * scale;
        if ('bold' in change.value) next.bold = change.value.bold;
        if (change.value.family) next.family = change.value.family;
      }
      const rows = next.text.split('\n'), widest = Math.max(...rows.map((t) => widthOf(t, next.size, next.bold, next.family)));
      const room = 2 * Math.min(cx, site.graph.w - cx);
      if (widest > room && room > 0) next.size *= room / widest;
      const w = Math.min(widest, room > 0 ? room : widest), h = next.size * 1.34 * rows.length;
      marks[n] = { ...next, box: { x: cx - w / 2, y: cy - h / 2, w, h } };
    }
    edit(index, { ...layer, label, marks, frame: outer(marks.map((m) => ({ width: 1, ...m }))) },
      deck.parts[i].study ? { edited: true } : {});
  }

  const charts = new Map();
  for (const { kind, target, value } of chosen) {
    if (kind !== 'title' && kind !== 'row') continue;
    const [, key, ...rest] = target.split(':');
    if (!charts.has(key)) charts.set(key, {});
    if (kind === 'title') charts.get(key).heading = value;
    else (charts.get(key).colors ||= new Map()).set(rest.join(':'), value);
  }
  for (const [key, { heading, colors }] of charts) {
    const members = site.members(key), { recipe } = states[members[0]].study;
    const next = { ...recipe, ...(heading && { heading }) };
    if (colors) next.colors = [...new Map([...(recipe.colors || []), ...colors])];
    const study = { ...states[members[0]].study, recipe: validateRecipe(next) };
    const before = plot(recipe).graph, after = plot(study.recipe).graph;
    // Keep the chart exactly where it is. Fitting to its outline would shift it with the title.
    let place = site.current.charts.get(key).shape.place;
    const step = chosen.find((c) => c.target === 'place:chart:' + key);
    if (step) place = chain(motion(site, step).steps[0].by, place);
    members.forEach((index, j) => {
      const state = { ...states[index], study, source: after.title.slice(0, 380) };
      if (equal(before.layers[j], after.layers[j])) states[index] = state;
      else {
        const layer = { ...transform(after.layers[j], place.k, place.x, place.y), id: state.layer.id };
        states[index] = { ...state, layer, base: layer, x: 0, y: 0 };
        touched.add(index);
      }
    });
  }

  for (const { text, box, size, fill, bold } of labels) {
    const lines = text.split('\n').filter((t) => t.trim()).slice(0, 12), { k, x, y } = site.page;
    let points = size * k;
    const widest = Math.max(...lines.map((t) => widthOf(t, points, bold, 'sans')));
    points *= Math.min(1, site.graph.w * 0.9 / widest);
    const w = Math.min(widest, site.graph.w * 0.9), h = points * 1.34 * lines.length;
    const inside = (v, span, total) => Math.max(0, Math.min(total - span, v));
    const left = inside((box.x + box.w / 2) * k + x - w / 2, w, site.graph.w);
    const top = inside((box.y + box.h / 2) * k + y - h / 2, h, site.graph.h);
    const marks = lines.map((t, i) => ({ name: 'Label', text: t, size: points, bold, family: 'sans', fill,
      box: { x: left, y: top + i * points * 1.34, w, h: points * 1.34 } }));
    const added = insert(site.graph, states, [{ id: 'note', role: 'extra', label: lines[0], frame: { x: left, y: top, w, h }, marks }], false);
    states = added.states;
    added.indices.forEach((i) => touched.add(i));
  }
  return { states, indices: [...touched].filter((i) => !states[i].hidden && states[i].layer.marks.length) };
}
