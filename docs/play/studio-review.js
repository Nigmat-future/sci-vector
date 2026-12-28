import { chartRow } from './table.js';
import { parsePaint } from './commands.js';
import { dye, vector } from './drawing.js';
import { graphOf, stateOf, extent, transform } from './arrange.js';
import { forDisplay, translated } from './import-graph.js';
import { thumbnail } from './figure-key.js';

const $ = id => document.getElementById(id);
const label = layer => layer.label || layer.id;
const visible = ({ graph, states }) => graphOf(graph, states.filter(s => !s.hidden));

// Never insert user layer IDs into the page or include editor handles in a proof.
export function proofArt(data) {
  const paper = vector(forDisplay(data));
  for (const node of paper.querySelectorAll('[id]')) node.removeAttribute('id');
  return paper;
}

const aliases = new Map([
  ['rna strand', 'rna'], ['rna链', 'rna'], ['内腔', 'lumen'], ['囊泡内腔', 'lumen'],
  ['脂质双层', 'rim'], ['lipid bilayer', 'rim'], ['bilayer', 'rim'], ['外膜', 'shell'],
]);
const ordinals = 'first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth'.split(' ');
const selectionWords = /^(?:this|selected|selection|it|these|them|selected (?:layer|object)s?|this (?:layer|object)|这个|它们?|选中对象|选中图层|当前图层|选中的对象)$/;
const normalize = value => value.toLowerCase().trim().replace(/\s+/g, ' ');
const example = 'Local commands change colour, position, size or visibility. Choose Local for help or AI edit for colours and existing labels.';

function parse(text) {
  const q = normalize(text).replace(/[。.！!]+$/, '').replace(/^(?:please |请\s*)/, '');
  const action = q.match(/^(hide |show |restore |reset |隐藏|显示|恢复|重置)(.*)$/);
  if (action) {
    const op = action[1].trim();
    return { op: ['hide', '隐藏'].includes(op) ? 'Hide' : ['show', '显示'].includes(op) ? 'Show' : 'Restore',
      name: action[2].trim() || 'this' };
  }
  const shift = q.match(/^(?:move|shift|nudge) (?:(.+?) )?(up|down|left|right) (?:by )?(\d+)(?: ?(?:px|pixels?))?$/)
    || q.match(/^(?:把|将)?(.*?)(?:向|往)?([上下左右])(?:移动|移|挪)?\s*(\d+)(?:\s*(?:px|像素))?$/);
  if (shift) {
    const d = shift[2], n = +shift[3];
    if (n < 1 || n > 32768) throw Error('Choose a positive distance within the page.');
    return { op: 'Move', name: shift[1] || 'this', dx: /left|左/.test(d) ? -n : /right|右/.test(d) ? n : 0,
      dy: /up|上/.test(d) ? -n : /down|下/.test(d) ? n : 0 };
  }
  const scaleCN = q.match(/^(?:把|将)?(.*?)(放大|缩小)(到|至)?\s*(\d+(?:\.\d+)?)%$/);
  const size = scaleCN ? [q, scaleCN[2] === '放大' ? 'enlarge' : 'shrink', scaleCN[1] || 'this', scaleCN[3] && 'to', scaleCN[4]]
    : q.match(/^(enlarge|shrink|scale) (.+?) (?:(by|to) )?(\d+(?:\.\d+)?)%$/);
  if (size) {
    const n = +size[4] / 100;
    const factor = size[3] === 'to' || size[1] === 'scale' ? n : 1 + (size[1] === 'shrink' ? -n : n);
    if (factor < .05 || factor > 10) throw Error('Use a scale from 5% to 1000%.');
    return { op: 'Scale', name: size[2], factor };
  }
  const paint = parsePaint(q);
  if (!paint) throw Error(example);
  if (!paint.hex) throw Error('Choose a colour name, hex, RGB or HSL. The + in Colour opens a custom picker.');
  return { op: 'Colour', name: paint.target, hex: paint.hex };
}

function targets(name, states, selection) {
  let key = normalize(name);
  if (selectionWords.test(key)) return [...selection];
  const items = states.flatMap((state, i) => {
    const { layer } = state;
    if (!layer.marks.length) return [];
    const row = layer.role === 'data' && chartRow(state);
    const names = row ? [normalize(row.label), normalize(row.id)] : [];
    return [{ i, id: normalize(layer.id), label: normalize(layer.label), names }];
  });
  const unique = matches => {
    if (matches.length > 1) throw Error('Several layers match. Select one and use “this”, or specify a number.');
    if (!matches.length) throw Error('No matching layer. Select it on the canvas and use “this”, or type the layer name.');
    return matches.map(item => item.i);
  };
  const exact = () => items.filter(item => item.label === key || item.id === key || item.names.includes(key));
  let direct = exact();
  if (!direct.length && key.startsWith('the ')) {
    key = key.slice(4);
    if (selectionWords.test(key)) return [...selection];
    direct = exact();
  }
  if (direct.length) return unique(direct);
  const all = /^(?:(?:all|every)(?: the)? |所有|全部)/.test(key);
  key = key.replace(/^(?:(?:all|every)(?: the)? |所有|全部)/, '');
  if (all && /^(layers|objects|图层|对象)$/.test(key)) return items.map(item => item.i);
  const ordinal = key.match(/^(\d+)(?:st|nd|rd|th) (.+)$/)
    || key.match(/^第\s*([一二三四五六七八九十]|\d+)\s*个?\s*(.+)$/);
  const word = ordinals.indexOf(key.split(' ')[0]);
  let number;
  if (ordinal) {
    number = /^\d+$/.test(ordinal[1]) ? +ordinal[1] : '一二三四五六七八九十'.indexOf(ordinal[1]) + 1;
    key = ordinal[2];
  } else if (word >= 0) {
    number = word + 1;
    key = key.slice(key.indexOf(' ') + 1);
  }
  if (number === 0) throw Error('Layer numbers start at 1.');
  if (number && /^(layer|图层)$/.test(key)) {
    const item = items.at(-number);
    return unique(item ? [item] : []);
  }
  if (key === '受体') key = 'receptor';
  const stem = value => value.replace(/[\s_-]*\d+$/, '');
  const roots = [key];
  if (/[^s]s$/.test(key) && key.length > 2) roots.push(key.slice(0, -1));
  if (/\d+$/.test(key)) {
    const flat = value => value.replace(/[\s_-]+/g, '');
    return unique(items.filter(item => [item.label, item.id].some(v => flat(v) === flat(key))));
  }
  const matches = items.filter(item => [item.label, item.id].some(v => roots.includes(stem(v)) || v === aliases.get(key)));
  if (number) {
    const numbered = matches.filter(item => [item.label, item.id].some(v => roots.includes(stem(v)) && +v.match(/\d+$/)?.[0] === number));
    if (numbered.length || matches.some(item => /\d+$/.test(item.label))) return unique(numbered);
    return unique(matches[number - 1] ? [matches[number - 1]] : []);
  }
  if (matches.length && (all || key === 'receptors')) return matches.map(item => item.i);
  return unique(matches);
}

// Use an actual pigment in the artwork as the anchor for highlights and shadows.
export function pigment(marks) {
  // The vesicle drawing has a consistent mid-tone chain under the highlights.
  if (marks[6]?.name === 'Transmembrane chain' && marks[6].stroke) return marks[6].stroke;
  let best, score = -1;
  for (const m of marks) {
    const colour = m.fill || m.stroke;
    if (!colour || m.text) continue;
    const rgb = [0, 2, 4].map(i => parseInt(colour.slice(i, i + 2), 16));
    const intensity = Math.max(...rgb) - Math.min(...rgb);
    if (intensity > score) { score = intensity; best = colour; }
  }
  return best || marks[0].fill;
}
export function tint(layer, colour) {
  const paint = pigment(layer.marks);
  const paths = layer.marks.some(m => !m.text);
  const marks = layer.marks.map(m => {
    if (m.text) return paths ? m : { ...m, fill: colour };
    const next = { ...m };
    for (const key of ['fill', 'stroke']) {
      if (m[key] && (!m.fill || key === 'fill' || layer.marks.length > 1))
        next[key] = dye(m[key], paint, colour);
    }
    return next;
  });
  return { ...layer, marks };
}

function propose(text, { states, selection, graph }) {
  const { name, op, hex, factor, dx, dy } = parse(text);
  const ids = targets(name, states, selection);
  const next = states.slice();
  const box = extent(ids.map(i => states[i]));
  const cx = box.x + box.w / 2, cy = box.y + box.h / 2;
  for (const i of ids) {
    const s = states[i];
    if (s.locked) throw Error('Unlock ' + label(s.layer) + ' before editing.');
    if (op === 'Hide' || op === 'Show') next[i] = { ...s, hidden: op === 'Hide' };
    else {
      if (s.hidden) throw Error('Show ' + label(s.layer) + ' before editing.');
      if (op === 'Move') next[i] = { ...s, x: s.x + dx, y: s.y + dy };
      else if (op === 'Scale') next[i] = { ...s, x: 0, y: 0,
        layer: transform(translated(s), factor, cx * (1 - factor), cy * (1 - factor)) };
      else next[i] = op === 'Restore' ? { ...s, ...stateOf(s.base) } : { ...s, layer: tint(s.layer, hex) };
    }
  }
  if (op === 'Scale' || op === 'Move') {
    const b = extent(ids.map(i => next[i]));
    if (b.x < 0 || b.y < 0 || b.x + b.w > graph.w || b.y + b.h > graph.h)
      throw Error('That edit would go outside the page. Choose a smaller change.');
  }
  if (ids.every(i => {
    const a = states[i], b = next[i];
    return !!a.hidden === !!b.hidden && a.x === b.x && a.y === b.y &&
      (a.layer === b.layer || JSON.stringify(a.layer) === JSON.stringify(b.layer));
  })) throw Error('The drawing already matches this request.');
  const first = next.findIndex(s => !s.hidden && s.layer.marks.length);
  if (first === -1) throw Error('Keep at least one layer visible.');
  const single = states[ids[0]];
  const target = ids.length > 1 ? ids.length + ' layers' : chartRow(single)?.label || label(single.layer);
  const message = hex ? target + ' → #' + hex : factor ? target + ' × ' + +factor.toFixed(3)
    : op === 'Move' ? target + ' · Δx ' + dx + ', Δy ' + dy : op + ' ' + target;
  const kept = [...selection].filter(i => !next[i].hidden);
  return { states: next, indices: op === 'Hide' ? (kept.length ? kept : [first]) : ids, message };
}

export function localEdit({ read, apply, notice }) {
  const form = $('local-edit'), dialog = $('confirm-edit'), trial = $('trial-art'), input = $('request');
  let applying = false;
  function position() {
    const bar = $('view-tools').getBoundingClientRect();
    const r = form.getBoundingClientRect();
    const compact = bar.width < 810;
    const frame = compact ? bar : r;
    dialog.style.width = Math.min(560, frame.width - 12) + 'px';
    dialog.style.left = frame.left + frame.width / 2 + 'px';
    dialog.style.top = r.top + r.height / 2 + 'px';
  }
  const observer = new ResizeObserver(position);
  form.onsubmit = e => {
    e.preventDefault();
    if (dialog.open) return;
    try {
      const current = read();
      const next = propose(input.value, current);
      const art = proofArt(visible({ graph: current.graph, states: next.states }));
      art.style.cssText = current.drawing.style.cssText;
      trial.replaceChildren(art);
      trial.hidden = false;
      $('edit-description').textContent = next.message;
      applying = false;
      $('apply-edit').onclick = () => {
        applying = true;
        dialog.close();
        if (current.revision !== read().revision) return notice('Drawing changed. Preview the edit again.', true);
        if (apply(next, next.message)) {
          input.value = '';
          $('art').focus({ preventScroll: true });
        }
      };
      notice();
      position();
      observer.observe(form);
      dialog.showModal();
    } catch (error) {
      notice(error.message, true);
      input.focus();
    }
  };
  $('cancel-edit').onclick = () => dialog.close();
  dialog.onclose = () => {
    observer.disconnect();
    trial.hidden = true;
    trial.replaceChildren();
    $('apply-edit').onclick = null;
    if (!applying) notice('Preview cancelled. No edits applied.');
  };
}

function reason(before, after) {
  if (!before) return 'Added';
  if (!after) return 'Removed';
  const tags = [];
  if (!!before.hidden !== !!after.hidden) tags.push(after.hidden ? 'Hidden' : 'Shown');
  if (!!before.locked !== !!after.locked) tags.push(after.locked ? 'Locked' : 'Unlocked');
  if (before.x !== after.x || before.y !== after.y) tags.push('Moved');
  const a = before.layer, b = after.layer;
  if (a !== b && JSON.stringify(a) !== JSON.stringify(b)) {
    if (a.label !== b.label) tags.push('Name');
    if (b.marks.some((m, i) => m.text !== a.marks[i]?.text)) tags.push('Text');
    if (b.marks.some((m, i) => m.fill !== a.marks[i]?.fill || m.stroke !== a.marks[i]?.stroke)) tags.push('Colour');
    if (a.marks.length !== b.marks.length || JSON.stringify(a.frame) !== JSON.stringify(b.frame)) tags.push('Shape');
    if (!tags.length) tags.push('Edited');
  }
  return tags.join(' · ');
}
function differences(original, current) {
  const old = new Map(original.states.map(s => [s.layer.id, s]));
  const items = [];
  const common = [];
  current.states.forEach((after, i) => {
    const before = old.get(after.layer.id);
    const description = reason(before, after);
    if (description) items.push({ before, after, i, description });
    if (before) common.push(after.layer.id);
    old.delete(after.layer.id);
  });
  for (const before of old.values()) items.push({ before, description: 'Removed' });
  const order = original.states.map(s => s.layer.id).filter(id => !old.has(id));
  if (order.some((id, i) => id !== common[i])) items.push({ description: 'Layer order' });
  const page = ({ graph, widthMM }) => [graph.title, graph.w, graph.h, graph.poster, widthMM];
  if (JSON.stringify(page(original)) !== JSON.stringify(page(current))) items.push({ description: 'Page setup' });
  if (original.review !== current.review && JSON.stringify(original.review) !== JSON.stringify(current.review))
    items.push({ description: 'Review settings' });
  return items;
}

export function compareDrawing(original, current, edit) {
  const dialog = $('comparison'), sheet = $('comparison-sheet'), slider = $('divider');
  const list = $('differences'), pair = $('pair'), link = $('edit-change');
  const { w, h } = current.graph;
  sheet.style.aspectRatio = w + ' / ' + h;
  sheet.style.setProperty('--ratio', w / h);
  $('original-art').replaceChildren(proofArt(visible(original)));
  $('current-art').replaceChildren(proofArt(visible(current)));
  slider.value = 50;
  slider.oninput = () => sheet.style.setProperty('--split', slider.value + '%');
  slider.oninput();
  const items = differences(original, current);
  $('change-count').textContent = !items.length ? 'No changes since opening.' :
    items.length + (items.length === 1 ? ' changed item' : ' changed items');
  link.hidden = true;
  function inspect(item, button) {
    list.querySelector('[aria-pressed=true]')?.setAttribute('aria-pressed', 'false');
    button.setAttribute('aria-pressed', 'true');
    pair.replaceChildren();
    for (const [title, s] of [['Original', item.before], ['Current', item.after]]) {
      const card = document.createElement('figure'), caption = document.createElement('figcaption');
      caption.textContent = title + (s?.hidden ? ' · Hidden' : '');
      if (s) card.append(thumbnail(s.layer));
      card.append(caption);
      pair.append(card);
    }
    link.hidden = !item.after?.layer.marks.length;
    link.onclick = () => { dialog.close(); edit(item.i); };
  }
  for (const [index, item] of items.entries()) {
    const layer = (item.after || item.before)?.layer;
    const row = document.createElement(layer ? 'button' : 'p');
    if (layer) {
      const caption = document.createElement('span'), detail = document.createElement('small');
      caption.textContent = label(layer);
      detail.textContent = item.description;
      caption.append(detail);
      if (index < 10) row.append(thumbnail(layer));
      row.append(caption);
      row.onclick = () => inspect(item, row);
    } else row.textContent = item.description;
    list.append(row);
  }
  list.querySelector('button')?.click();
  dialog.onclose = () => {
    for (const id of ['differences', 'pair', 'current-art', 'original-art']) $(id).replaceChildren();
    link.onclick = null;
  };
  dialog.showModal();
  dialog.querySelector('.proof-rail').scrollTop = list.scrollTop = 0;
}

// Both column widths use the same reference scale. This is a relative preview,
// not a promise that CSS pixels match physical millimetres on this monitor.
export function printScale(w, h, size, widthMM) {
  const sheet = $('print-preview');
  sheet.style.aspectRatio = w + ' / ' + h;
  sheet.style.setProperty('--ratio', w / h);
  sheet.style.setProperty('--scale', Math.min(1, w / 183));
  const small = size < 6;
  const pt = w * 72 / (sheet.firstElementChild.viewBox.baseVal.width * 25.4);
  for (const text of sheet.querySelectorAll('text')) {
    const flag = Number(text.getAttribute('opacity')) > 0 && Number(text.getAttribute('font-size')) * pt < 6;
    text.classList.toggle('small-type', flag);
  }
  $('print-caption').textContent = w.toFixed(1) + ' × ' + h.toFixed(1) + ' mm · Relative preview' +
    (small ? ' · Text below 6 pt underlined' : '');
  $('print-caption').classList.toggle('warning', small);
  $('proof-size').classList.toggle('warning', small);
  for (const option of document.querySelectorAll('[data-mm]'))
    option.setAttribute('aria-pressed', +option.dataset.mm === widthMM);
}
