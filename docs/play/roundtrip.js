// Send a figure to PowerPoint or WPS, then merge the returned file. Everything runs
// in this tab. Nothing is written to the project before the author presses Merge.
import { downloadFile } from './files.js';
import { forDisplay } from './import-graph.js';
import { graphOf } from './arrange.js';
import { outer, vector, svg } from './drawing.js';
import { emptyReview, unconfirm } from './review-state.js';
import { prepareFigure } from './review-figure.js';
import { slideUnit } from './pptx.js';
import { table } from './table.js';
import { make, row, control, plain } from './review.js';
import { readDeck } from './roundtrip-read.js';
import { compareSlide, occurrences } from './roundtrip-diff.js';
import { mergeChanges, propose, readingOf, situate, standingOf } from './roundtrip-merge.js';

const maxShapes = 4000, outvoted = 'Another version was chosen';
const day = (time) => new Date(time).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' });
const plural = (n, word) => n + ' ' + word + (n === 1 ? '' : 's');
const clip = (s, n) => s.length > n ? s.slice(0, n - 1) + '…' : s;
const who = (person) => person.name.trim() || person.file;
// Typing a name relabels it everywhere without rebuilding the dialog.
const signed = (people, list) => list.flatMap((i, n) => {
  const el = make('span', who(people[i]));
  el.dataset.who = i;
  return n ? [' and ', el] : [el];
});

function tick(label, on = false) {
  const box = make('input');
  box.type = 'checkbox';
  box.checked = on;
  const field = make('label', '', 'pick');
  const words = make('span');
  words.append(...(Array.isArray(label) ? label : [label]));
  field.append(box, words);
  return { box, field, words };
}
function swatch(hex) {
  const chip = make('i', '', 'chip');
  chip.style.setProperty('--tone', '#' + hex);
  return chip;
}

async function fingerprint(token, result) {
  const round = (v) => typeof v === 'number' ? Math.round(v * 100) / 100 : v;
  const facts = [token, result.changes.map((c) => [c.target, c.value]), result.held.map((h) => [h.target, h.notes, h.drawn, h.printed, h.renamed]),
    result.added.map((a) => a.text)];
  const bytes = new TextEncoder().encode(JSON.stringify(facts, (_, v) => round(v)));
  return [...new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))].map((b) => b.toString(16).padStart(2, '0')).join('');
}

// Layer names and sources stay private. A reply names what the co-author can see.
function visible(parts, deck) {
  const layers = parts.map((i) => deck.graph.layers[i]), words = layers[0].marks.filter((m) => m.text).map((m) => m.text).join(' ');
  if (layers.length === 1 && words) return '“' + clip(words, 60) + '”';
  const box = outer(layers.flatMap((l) => l.marks.map((m) => ({ width: 1, ...m }))));
  const third = (v, names) => names[v < 1 / 3 ? 0 : v > 2 / 3 ? 2 : 1];
  const place = [third((box.y + box.h / 2) / deck.graph.h, ['upper', '', 'lower']), third((box.x + box.w / 2) / deck.graph.w, ['left', 'centre', 'right'])];
  return (layers.length > 1 ? 'object' : 'shape') + ', ' + place.filter(Boolean).join(' ');
}
function spoken(n, deck) {
  if (!n.parts.length || ['title', 'row', 'text', 'type', 'new'].includes(n.kind) || n.parts.every((i) => deck.parts[i].chart)) return n.label;
  return ({ place: 'Position · ', ink: 'Colour · ', line: 'Line weight · ', gone: 'Missing · ' }[n.kind] || '') + visible(n.parts, deck);
}

export function questionFor(entry, reading, deck) {
  if (!reading) return spoken(entry, deck) + ': ' + entry.notes.join('. ') + '. What should this show?';
  const unit = reading.unit ? ' ' + reading.unit : '';
  const seen = [entry.drawn && 'the point is drawn at ' + entry.drawn + unit, entry.printed && 'the reading says ' + entry.printed,
    entry.renamed && 'the row label says ' + entry.renamed].filter(Boolean);
  return reading.label + ': ' + (seen.length ? seen.join(' and ') : entry.notes.join('. ').toLowerCase()) + '. The data we sent give ' +
    reading.sent + unit + '. Which value should we use, and where does it come from?';
}

// Say only what was decided, and check each merged item against the figure again.
export function draftReply(record, site) {
  const line = (n) => '- ' + spoken(n, site.deck) + (n.before || n.after ? ': ' + [n.before, n.after].filter(Boolean).join(' → ') : '');
  const merged = [], later = [], kept = [], asked = [], fresh = [], lost = [];
  for (const n of record.items) {
    if (n.state === 'asked') asked.push('- ' + n.note);
    else if (n.kind === 'new') fresh.push(line(n) + ' (' + n.note + ')');
    else if (n.state === 'noted') lost.push(line(n));
    // Other reasons, such as a hidden layer, are for the author only.
    else if (n.state === 'kept') kept.push(line(n) + (n.kind === 'data' || n.note === outvoted ? ' (' + n.note + ')' : ''));
    else (standingOf(site, n).same ? merged : later).push(line(n));
  }
  const part = (title, items) => items.length ? [title + '\n' + items.join('\n')] : [];
  return ['Thank you for editing the figure. This is what happened to each change.', ...part('Merged', merged),
    ...part('Merged, then changed again', later), ...part('Questions', asked), ...part('Kept as it was', kept),
    ...part('New text', fresh), ...part('Could not be transferred', lost)].join('\n\n');
}

export function openRoundTrip(studio, files = null) {
  const now = () => studio.read();
  const review = () => now().review || emptyReview();
  const decks = () => review().decks || [];
  const dialog = make('dialog');
  dialog.id = 'round-trip';
  dialog.setAttribute('aria-label', 'PowerPoint round trip');
  const message = make('p', '', 'review-message');
  message.setAttribute('role', 'status');
  const body = make('div');
  const say = (text, error = false) => {
    message.textContent = text;
    message.classList.toggle('error', error);
    if (text) message.scrollIntoView({ block: 'nearest' });
  };
  const action = (fn) => async () => {
    say('');
    try {
      await fn();
    } catch (err) {
      say(err.message, true);
    }
  };
  const button = (text, fn, cls) => {
    const b = make('button', text, cls);
    b.type = 'button';
    let busy = false;
    b.onclick = async () => {
      if (busy) return;
      busy = true;
      await action(fn)();
      busy = false;
    };
    return b;
  };
  const close = button('×', () => dialog.close(), 'exit');
  close.setAttribute('aria-label', 'Close PowerPoint round trip');
  const tabs = { send: button('Send', () => send()), merge: button('Merge returned files', () => merge()), replies: button('Replies', () => replies()) };
  const backup = button('Download private project', studio.backup);
  const show = (name) => {
    for (const [key, b] of Object.entries(tabs)) b.setAttribute('aria-pressed', key === name);
    tabs.replies.disabled = !decks().some((d) => d.returns.length);
    body.replaceChildren();
  };
  const store = (next, text) => studio.apply({ review: next }, text);
  dialog.append(close, make('h2', 'PowerPoint round trip'), row(tabs.send, tabs.merge, tabs.replies, backup), message, body);
  dialog.onclose = () => dialog.remove();

  function drawing(graph, label) {
    const art = vector(forDisplay(graph));
    art.querySelectorAll('[id]').forEach((el) => el.removeAttribute('id'));
    art.setAttribute('role', 'img');
    art.setAttribute('aria-label', label);
    return art;
  }

  function send() {
    show('send');
    const full = tick('Include full numeric chart values and endpoints');
    const stage = make('div', '', 'trip-stage'), notice = make('div', '', 'review-notice'), sent = make('div');
    let figure;
    const go = button('PPTX for edits', async () => {
      const { widthMM } = now();
      if (decks().length >= 8) throw Error('This project keeps 8 sent copies. Remove one you no longer need below.');
      const token = [...crypto.getRandomValues(new Uint8Array(8))].map((b) => b.toString(16).padStart(2, '0')).join('');
      const charts = [...figure.charts.values()].filter((c) => c.shape).map((c) => c.shape);
      const deck = { id: crypto.randomUUID(), token, time: Date.now(), graph: figure.graph, width: widthMM, full: figure.full,
        parts: figure.parts, charts, returns: [] };
      // Record first. A file without its record can never be matched again.
      store({ ...review(), decks: [...decks(), deck] }, 'Sent copy recorded. Save your private project.');
      await downloadFile(forDisplay(figure.graph), 'pptx', 'figure-for-edits', widthMM, token);
      list();
      say('Send figure-for-edits.pptx to your co-author. Now download the private project: a returned file can only be matched with it.');
      backup.focus();
    }, 'solid');
    function draw() {
      figure = prepareFigure(now(), full.box.checked);
      const { widthMM } = now(), problems = figure.issues.slice();
      const shapes = figure.graph.layers.reduce((n, l) => n + l.marks.length, 0);
      const h = widthMM && widthMM * figure.graph.h / figure.graph.w;
      if (h && (h < 25.4 || h > 1422.4)) problems.push('Choose a slide height between 25.4 and 1422.4 mm in Export.');
      if (shapes > maxShapes) problems.push('This figure has ' + shapes + ' shapes. Send up to ' + maxShapes + ' at a time.');
      notice.replaceChildren(...[...problems, ...figure.warnings].map((s) => make('p', s)));
      if (figure.full) notice.append(make('p', 'Full numeric values will be shared, including extra decimals.'));
      go.disabled = !!problems.length;
      stage.replaceChildren(...(figure.issues.length ? [] : [drawing(figure.graph, 'Figure to send')]));
    }
    function list() {
      sent.replaceChildren();
      if (!decks().length) return;
      sent.append(make('h3', 'Sent copies'));
      const items = make('ul', '', 'trip-list');
      for (const d of decks()) {
        const item = make('li');
        item.append(make('span', day(d.time) + ' · ' + plural(d.returns.length, 'return')), button('Remove', () => {
          if (!confirm('Remove this sent copy' + (d.returns.length ? ' with its merge history and replies' : '') +
            '? Files made from it can no longer be merged.')) return;
          store({ ...review(), decks: decks().filter((x) => x.id !== d.id) }, 'Sent copy removed.');
          show('send');
          send();
        }));
        items.append(item);
      }
      sent.append(items);
    }
    full.box.onchange = action(draw);
    body.append(make('p', 'Your co-author edits this file in PowerPoint or WPS as usual, in their own deck if they like. ' +
      'Bring it back here to merge titles, colours and layout. Edits that touch data are held for you.'), stage, notice, full.field,
    make('p', 'Shared: the visible drawing at display precision, with a random ID on each shape. Not shared: hidden layers, extra decimals, ' +
      'layer names and sources. Check every label before sending. A 2D projection can reveal geometry.', 'fine'), row(go), sent);
    draw();
    list();
  }

  let people = [], choices = new Map(), asks = new Map(), modes = new Map();
  const reset = () => { choices = new Map(); asks = new Map(); modes = new Map(); };
  function merge() {
    show('merge');
    const input = make('input');
    input.type = 'file';
    input.multiple = true;
    input.accept = '.pptx,application/vnd.openxmlformats-officedocument.presentationml.presentation';
    input.hidden = true;
    input.onchange = () => {
      const list = [...input.files];
      input.value = '';
      if (list.length) action(() => take(list))();
    };
    const pick = button(people.length ? 'Choose other files…' : 'Choose returned PPTX…', () => input.click(), people.length ? '' : 'solid');
    body.append(input, row(pick));
    if (people.length) compare();
    else body.append(make('p', decks().length
      ? 'Choose one file, or several that come from the same sent copy. The whole deck is read on this computer. Other slides are ignored.'
      : 'Nothing has been sent from this project yet. Start with Send, or open the private project you saved after sending.'));
  }

  async function take(list) {
    if (list.length > 4) throw Error('Compare up to four returned files at once.');
    if (!decks().length) throw Error('This project has no sent copy. Open the private project you saved after sending.');
    say('Reading ' + plural(list.length, 'file') + '…');
    const next = [];
    for (const file of list) {
      const { slides, count } = await readDeck(file);
      if (!dialog.isConnected) return;
      if (!slides.length) throw Error(file.name + ': no Sci Vector shape IDs on ' + plural(count, 'slide') + '. Another app may have removed them, ' +
        'or the file was not made with “PPTX for edits”.');
      const places = slides.flatMap((slide) => decks().filter((d) => slide.shapes.some((s) => s.token === d.token)).map((deck) => ({ slide, deck })));
      if (!places.length) throw Error(file.name + ': sent from another project, or before this project was saved. Open the private project you saved after sending.');
      next.push({ file: file.name, name: '', places, at: 0, picks: {} });
    }
    people = next;
    reset();
    say('');
    merge();
  }

  // Compare every file with the same sent copy, then lay the results side by side.
  function compare() {
    const token = people[0].places[people[0].at].deck.token;
    const header = make('div', '', 'trip-files');
    body.append(header);
    const problems = [];
    for (const [i, person] of people.entries()) {
      const place = person.places[person.at], line = make('div', '', 'trip-file');
      const name = make('input');
      name.maxLength = 60;
      name.placeholder = 'Name for the reply';
      name.value = person.name;
      name.setAttribute('aria-label', 'Who returned ' + person.file);
      name.oninput = () => {
        person.name = name.value.replace(/[\u0000-\u001f]/g, ' ').slice(0, 60);
        body.querySelectorAll('[data-who="' + i + '"]').forEach((el) => { el.textContent = who(person); });
      };
      line.append(make('strong', person.file), name);
      if (person.places.length > 1) {
        const which = make('select');
        which.setAttribute('aria-label', 'Slide in ' + person.file);
        which.append(...person.places.map((p) => new Option('Slide ' + p.slide.number + ' · sent ' + day(p.deck.time))));
        which.selectedIndex = person.at;
        which.onchange = () => { person.at = which.selectedIndex; person.picks = {}; reset(); merge(); };
        line.append(which);
      } else line.append(make('span', 'Slide ' + place.slide.number));
      header.append(line);
      person.error = '';
      try {
        if (place.deck.token !== token) throw Error('This file comes from another sent copy. Merge the two one after the other.');
        person.result = compareSlide(place.deck, place.slide, person.picks);
      } catch (err) {
        person.error = err.message;
        problems.push(person.file + ': ' + err.message);
      }
    }
    if (people.some((p) => p.places.length > 1)) header.append(make('p', 'The figure is on several slides. Choose the edited one.', 'fine'));
    if (problems.length) {
      const list = make('div', '', 'review-notice');
      list.append(...problems.map((s) => make('p', s)));
      return body.append(list);
    }
    const deck = decks().find((d) => d.token === token);
    if (!deck) throw Error('This sent copy was removed from the project.');
    panel(deck);
  }

  function panel(deck) {
    const { graph, states, widthMM } = now();
    const site = situate(deck, { graph, states });
    const rows = propose(site, people.map((p) => p.result));
    const pt = slideUnit(graph, widthMM) / 12700;
    const history = deck.returns.flatMap((r) => r.items.filter((n) => n.state === 'applied').map((n) => ({ ...n, by: r.name })));
    const grid = make('div', '', 'trip-grid'), left = make('div', '', 'trip-art'), right = make('div', '', 'trip-changes');
    grid.append(left, right);

    const pending = rows.filter((r) => !r.done && !r.reason);
    for (const r of pending) if (!choices.has(r.target)) choices.set(r.target, r.conflict || r.caution ? null : 0);
    const pickOf = (r) => { const n = choices.get(r.target); return Number.isInteger(n) ? r.options[n] : null; };
    const chosen = () => pending.map(pickOf).filter((o) => o && !o.same).map((o) => o.change);

    const views = ['Returned', 'Merged', 'Sent'];
    let view = 'Returned', person = 0, focus = null, merged = null;
    const bar = row(), stage = make('div', '', 'trip-stage'), under = make('p', '', 'fine');
    left.append(bar, stage, under);
    const labels = () => news.filter((n) => n.mode === 'label').map((n) => n.item);
    function result() {
      merged ||= mergeChanges(site, chosen(), labels());
      return merged;
    }
    function boxes(target) {
      if (view === 'Merged') {
        const next = result().states, seen = [];
        for (const i of target) {
          const p = deck.parts[i];
          if (!p.chart) { if (site.where[i].index !== undefined) seen.push(next[site.where[i].index]); continue; }
          const members = next.filter((s) => s.study?.key === p.chart);
          if (!members.length) continue;
          const all = table(members[0].study.recipe).rows, from = members.length - 3 * all.length;
          const at = all.findIndex((r) => r.id === p.row);
          if (p.row === undefined) seen.push(...(p.part === 'heading' ? [members[0]] : members.slice(0, from)));
          else if (at >= 0) seen.push(members[from + 3 * at + { label: 0, mark: 1, value: 2 }[p.part]]);
        }
        return seen.filter((s) => s && !s.hidden && s.layer.marks.length).map((s) => {
          const b = outer(s.layer.marks.map((m) => ({ width: 1, ...m })));
          return { ...b, x: b.x + s.x, y: b.y + s.y };
        });
      }
      const source = view === 'Sent' ? deck.graph : people[person].result.picture;
      return target.map((i) => source.layers[i]).filter((l) => l?.marks.length).map((l) => outer(l.marks.map((m) => ({ width: 1, ...m }))));
    }
    function paint() {
      for (const b of bar.children) b.setAttribute('aria-pressed', b.dataset.view === view && (view !== 'Returned' || Number(b.dataset.person) === person));
      let art;
      try {
        const source = view === 'Sent' ? deck.graph : view === 'Returned' ? people[person].result.picture
          : graphOf(graph, result().states.filter((s) => !s.hidden));
        art = drawing(source, view + ' figure');
      } catch (err) {
        return stage.replaceChildren(make('p', err.message));
      }
      const w = view === 'Merged' ? graph.w : deck.graph.w;
      const ring = (b, cls) => {
        const pad = w / 130;
        art.append(svg('rect', { x: b.x - pad, y: b.y - pad, width: b.w + 2 * pad, height: b.h + 2 * pad, class: cls }));
      };
      if (view === 'Returned') {
        for (const e of people[person].result.elsewhere) if (e.inside && e.box) ring(e.box, 'loose');
        for (const h of people[person].result.held) for (const b of boxes(h.parts)) ring(b, 'held');
      }
      if (focus) for (const b of boxes(focus)) ring(b, 'focus');
      art.style.overflow = 'hidden';
      stage.replaceChildren(art);
      under.textContent = view === 'Returned' ? 'Rebuilt from ' + people[person].result.matched + ' of ' + people[person].result.total +
        ' shapes on slide ' + people[person].places[people[person].at].slide.number + '. Fonts and effects may look different in PowerPoint.'
        : view === 'Merged' ? 'What your project will look like. Data points and readings come from your own table.' : 'The copy you sent on ' + day(deck.time) + '.';
    }
    for (const name of views) for (const i of name === 'Returned' ? people.keys() : [0]) {
      const b = button(name, () => { view = name; person = i; paint(); });
      if (name === 'Returned' && people.length > 1) b.append(' · ', ...signed(people, [i]));
      b.dataset.view = name;
      b.dataset.person = i;
      bar.append(b);
    }
    const point = (el, parts) => {
      const on = () => { focus = parts; paint(); };
      el.addEventListener('focusin', on);
      el.addEventListener('pointerenter', on);
    };
    const refresh = () => { merged = null; paint(); footer(); };
    const section = (title, text = '') => {
      const box = make('section');
      box.append(make('h3', title));
      if (text) box.append(make('p', text, 'fine'));
      right.append(box);
      return box;
    };
    const shown = (o, r) => r.swatch && /^[0-9A-F]{6}$/i.test(o) ? [swatch(o), '#' + o] : [clip(o || 'None', 90)];
    const arrow = (r, o) => {
      const line = make('small');
      const from = r.mine.changed ? r.mine.text : r.before;
      line.append(...(from ? [...shown(from, r), ' → '] : []), ...shown(o.after, r));
      return line;
    };
    const hint = (r) => [r.caution, r.note, r.small && 'Smallest text here becomes ' + (r.small * pt).toFixed(1) + ' pt at this output size.' +
      (r.small * pt < 6 ? ' Check readability.' : '')].filter(Boolean).join(' ');

    // A copied ID is ambiguous. Ask, and leave the shape out until somebody answers.
    for (const p of people) {
      if (!p.result.repeats.length) continue;
      const box = section('Which one is the original?', 'These shapes were copied on the slide. Choose the original so it can be compared. The others count as new.');
      const { slide, deck: own } = p.places[p.at];
      for (const r of occurrences(own, slide, p.picks).repeats) {
        const select = make('select'), label = deck.graph.layers[r.part].marks[r.mark].text || own.parts[r.part].label || 'Shape';
        select.setAttribute('aria-label', 'Original of ' + label);
        select.append(new Option('Not compared yet', ''), ...r.copies.map((c, i) => new Option('Copy ' + (i + 1) + (c.text ? ' · ' + clip(c.text, 30) : '') +
          (c.place ? ' · ' + (c.place.cx / 36000).toFixed(1) + ', ' + (c.place.cy / 36000).toFixed(1) + ' mm' : ''), i)));
        select.value = r.pick ?? '';
        select.onchange = () => {
          if (select.value === '') delete p.picks[r.n];
          else p.picks[r.n] = Number(select.value);
          merge();
        };
        box.append(control(clip(label, 60), select));
      }
    }

    const questions = new Map();
    const heldRows = new Map();
    people.forEach((p, i) => p.result.held.forEach((h) => {
      const key = h.target + JSON.stringify([h.notes, h.drawn, h.printed, h.renamed]);
      if (heldRows.has(key)) heldRows.get(key).who.push(i);
      else heldRows.set(key, { ...h, who: [i] });
    }));
    if (heldRows.size) {
      const box = section('Data edits, held back', 'None of these is written to your chart or table. To change a value, edit the source table or the structure.');
      for (const [key, h] of heldRows) {
        const card = make('div', '', 'trip-data'), reading = readingOf(site, h);
        const unit = reading?.unit ? ' ' + reading.unit : '';
        const title = make('strong', reading?.label || clip(h.label, 80));
        if (people.length > 1) title.append(' · ', ...signed(people, h.who));
        card.append(title);
        if (reading && (h.drawn || h.printed)) {
          const dl = make('dl');
          for (const [name, value] of [['Drawn at', h.drawn || reading.sent], ['Written as', h.printed || reading.sent], ['Your data', reading.now ?? 'Row removed']]) {
            const pair = make('div');
            pair.append(make('dt', name), make('dd', value + (value === reading.now ? unit : '')));
            dl.append(pair);
          }
          card.append(dl);
        }
        const extra = [...h.notes, h.renamed && 'Now “' + h.renamed + '”', !reading && h.sent && h.sent + ' → ' + h.printed,
          reading?.changed && 'Your data have changed since you sent ' + reading.sent].filter(Boolean);
        card.append(make('p', extra.join('. ') + '.'));
        const past = asks.get(key), ask = tick('Ask about this in the reply', past?.on), text = make('textarea');
        text.rows = 3;
        text.maxLength = 2000;
        text.value = past?.text ?? questionFor(h, reading, deck);
        text.hidden = !past?.on;
        text.setAttribute('aria-label', 'Question about ' + (reading?.label || h.label));
        const keep = () => asks.set(key, { on: ask.box.checked, text: text.value });
        ask.box.onchange = () => { text.hidden = !ask.box.checked; keep(); footer(); };
        text.oninput = keep;
        questions.set(h, () => ask.box.checked && text.value.trim() ? text.value.trim() : '');
        card.append(ask.field, text);
        if (h.chart || h.part !== undefined) card.append(button('Locate in Studio', () => {
          const index = h.chart ? site.members(h.chart).find((i, n, all) => {
            if (h.row === null) return n === 0;
            const list = table(states[i].study.recipe).rows, at = list.findIndex((r) => r.id === h.row);
            return at >= 0 && n === all.length - 3 * (list.length - at) + 1;
          }) : site.where[h.part].index;
          if (index === undefined) throw Error('This part is no longer in your project.');
          dialog.close();
          studio.locate(index);
        }));
        point(card, h.parts);
        box.append(card);
      }
    }

    const conflicts = pending.filter((r) => r.conflict), simple = pending.filter((r) => !r.conflict);
    if (conflicts.length) {
      const box = section('Choose a version', 'You or somebody else changed the same thing since the figure was sent.');
      for (const [n, r] of conflicts.entries()) {
        const set = make('fieldset', '', 'trip-row');
        const by = history.findLast((h) => h.target === r.target)?.by;
        set.append(make('legend', r.label));
        const radio = (text, value, on) => {
          const label = make('label', '', 'pick'), input = make('input'), words = make('span');
          input.type = 'radio';
          input.name = 'choice-' + n;
          input.checked = on;
          input.onchange = () => { choices.set(r.target, value); refresh(); };
          words.append(...text);
          label.append(input, words);
          set.append(label);
        };
        const own = r.mine.changed ? r.mine.text : r.before;
        radio([(r.mine.changed ? 'Keep yours' + (by ? ', merged from ' + by : '') : 'Keep yours, unchanged') + (own ? ': ' : ''), ...(own ? shown(own, r) : [])],
          'mine', choices.get(r.target) === 'mine');
        r.options.forEach((o, i) => { if (!o.same) radio([...signed(people, o.who), ': ', ...shown(o.after, r)], i, choices.get(r.target) === i); });
        if (hint(r)) set.append(make('small', hint(r)));
        point(set, r.parts);
        box.append(set);
      }
    }

    if (simple.length) {
      const box = section('Appearance and layout');
      const groups = new Map();
      for (const r of simple) {
        const same = ['ink', 'line'].includes(r.kind) ? r.kind + r.before + r.options[0].after + r.caution : r.target;
        if (!groups.has(same)) groups.set(same, []);
        groups.get(same).push(r);
      }
      const ticks = [];
      for (const set of groups.values()) {
        const r = set[0], head = make('b');
        const label = set.length > 1 ? plural(set.length, 'layer') + ' · ' + ({ ink: 'Colour', line: 'Line weight' })[r.kind] : r.label;
        head.append(clip(label, 80), ...(people.length > 1 ? [' · ', ...signed(people, r.options[0].who)] : []));
        const t = tick([head, arrow(r, r.options[0]), ...(hint(r) ? [make('small', hint(r), r.caution || r.small * pt < 6 ? 'warn' : '')] : [])],
          set.every((x) => choices.get(x.target) === 0));
        t.box.onchange = () => { for (const x of set) choices.set(x.target, t.box.checked ? 0 : 'mine'); refresh(); };
        t.field.classList.add('trip-row');
        point(t.field, set.flatMap((x) => x.parts));
        ticks.push(t);
        box.append(t.field);
      }
      if (ticks.length > 3) {
        const every = (on) => () => { for (const r of simple) choices.set(r.target, on ? 0 : 'mine'); ticks.forEach((t) => { t.box.checked = on; }); refresh(); };
        box.append(row(button('Select all', every(true)), button('Select none', every(false))));
      }
    }

    const news = people.flatMap((p, i) => p.result.added.map((item, j) => {
      const key = i + ':' + j + ':' + item.text;
      return { item, who: i, key, mode: modes.get(key) || '' };
    }));
    if (news.length) {
      const box = section('New text on the slide', 'You decide where it belongs. Studio does not guess from its position.');
      const targets = deck.charts.flatMap((c) => c.rows.map((r) => ({ text: r.label + ' · ' + c.heading, parts: deck.parts.flatMap((p, i) => p.chart === c.key && p.row === r.id ? [i] : []) })));
      for (const n of news) {
        const select = make('select'), line = make('div', '', 'trip-row');
        select.setAttribute('aria-label', 'What to do with “' + clip(n.item.text, 40) + '”');
        select.append(new Option('Leave it out', ''), new Option('Add to the figure as a label', 'label'), new Option('Keep as a comment on the figure', 'figure'),
          ...targets.map((t, i) => new Option('Keep as a comment on ' + t.text, i)));
        const settle = () => { n.about = /^\d/.test(n.mode) ? targets[Number(n.mode)] : null; };
        select.value = n.mode;
        settle();
        select.onchange = () => {
          n.mode = select.value;
          modes.set(n.key, n.mode);
          settle();
          focus = n.about?.parts || null;
          refresh();
        };
        const quote = make('b', '“' + clip(n.item.text, 160) + '”');
        if (people.length > 1) quote.append(' · ', ...signed(people, [n.who]));
        line.append(quote,
          ...(n.item.outside ? [make('small', 'Outside the figure')] : []), select);
        box.append(line);
      }
    }

    const stuck = rows.filter((r) => r.reason && !r.done);
    const lost = people.flatMap((p, i) => p.result.loose.map((l) => ({ ...l, who: i })));
    const outside = people.flatMap((p) => p.result.elsewhere.filter((e) => e.inside));
    if (stuck.length || lost.length || outside.length) {
      const box = section('Cannot be merged');
      const list = make('ul', '', 'trip-list');
      for (const r of stuck) {
        const li = make('li');
        li.append(make('span', clip(r.label, 80) + ' · ' + clip(r.options[0].after, 60)), make('small', r.reason));
        point(li, r.parts);
        list.append(li);
      }
      for (const l of lost) {
        const li = make('li', clip(l.label, 70) + ' · ' + l.text);
        point(li, l.parts);
        list.append(li);
      }
      if (outside.length) list.append(make('li', plural(outside.length, 'new shape') + ' without text over the figure (dashed in Returned)'));
      box.append(list);
    }
    const done = rows.filter((r) => r.done);
    if (done.length) section('Already in your project', done.map((r) => clip(r.label, 60)).join(' · '));
    const notices = [...new Set(people.flatMap((p) => p.result.notices))];
    if (notices.length) for (const s of notices) right.append(make('p', s, 'fine'));
    if (!right.children.length) right.append(make('p', 'No edits found. The returned figure matches the copy you sent.'));

    const foot = make('div', '', 'trip-foot'), count = make('p');
    const cancel = button('Cancel', () => { people = []; reset(); merge(); });
    const commit = button('Merge', finish, 'solid');
    foot.append(count, commit, cancel);
    function footer() {
      const open = conflicts.filter((r) => choices.get(r.target) === null).length, n = chosen().length + labels().length;
      const repeated = people.reduce((sum, p) => sum + p.result.repeats.filter((r) => r.pick === undefined).length, 0);
      count.textContent = [n ? plural(n, 'change') + ' to merge' : 'Nothing to merge', heldRows.size && plural(heldRows.size, 'data edit') + ' held back',
        repeated && plural(repeated, 'copied shape') + ' not compared', open && 'choose a version for ' + open].filter(Boolean).join(' · ');
      commit.textContent = n ? 'Merge ' + plural(n, 'change') : 'Record without changes';
      commit.disabled = !!open;
    }

    async function finish() {
      if (now().states !== states || now().graph !== graph) throw Error('The project changed. Choose the files again.');
      const accepted = chosen(), next = mergeChanges(site, accepted, labels());
      verify(deck, graph, states, next.states, accepted, site);
      const time = Date.now(), records = [];
      for (const [i, p] of people.entries()) {
        const items = [], base = { note: '' };
        const hash = (s) => /^[0-9A-F]{6}$/i.test(s) ? '#' + s : s;
        const facts = ({ target, kind, label, before, after, parts, value, mark, swatch: ink }) => ({ target, kind, label: clip(label, 1200),
          before: clip(ink ? hash(before) : before || '', 1200), after: clip(ink ? hash(after) : after || '', 1200), parts, value, ...(mark !== undefined && { mark }) });
        for (const r of rows) {
          const o = r.options.find((x) => x.who.includes(i));
          if (!o) continue;
          const applied = o.same || (!r.reason && pickOf(r) === o);
          const reason = o.reason || (!applied && r.conflict && choices.get(r.target) !== 'mine' ? outvoted : '');
          items.push({ ...base, ...facts(o.change), state: applied ? 'applied' : 'kept', note: reason });
        }
        for (const [h, ask] of questions) {
          if (!h.who.includes(i)) continue;
          const reading = readingOf(site, h), question = ask();
          items.push({ target: clip(h.target, 200), kind: 'data', label: clip(reading?.label || h.label, 1200), parts: h.parts, before: reading?.sent || h.sent || '',
            after: clip([h.drawn && 'drawn at ' + h.drawn, h.printed && 'written as ' + h.printed, h.renamed && 'renamed ' + h.renamed].filter(Boolean).join(', ') || h.notes.join('. '), 1200),
            state: question ? 'asked' : 'kept', note: question || 'Source data kept' });
        }
        for (const n of news) if (n.who === i && (n.mode || !n.item.outside)) items.push({ target: n.item.target, kind: 'new', label: clip('“' + n.item.text + '”' + (n.about ? ' on ' + n.about.text : ''), 1200),
          parts: n.about?.parts || [], before: '', after: '', state: 'noted', note: { '': 'Left out', label: 'Added as a label', figure: 'Kept as a comment on the figure' }[n.mode] ?? 'Kept as a comment on this row' });
        for (const l of p.result.loose) items.push({ target: '', kind: 'loose', label: clip(l.label, 1200), before: '', after: clip(l.text, 1200), parts: l.parts, state: 'noted', note: '' });
        records.push({ id: await fingerprint(deck.token, p.result), name: who(p).slice(0, 60), time, items: items.slice(0, 4000), reply: '', confirmed: false });
      }
      const seen = deck.returns.find((r) => records.some((n) => n.id === r.id));
      if (seen && !confirm('The same edits from ' + seen.name + ' were already reviewed on ' + day(seen.time) + '. Review them again and replace that record?')) return;
      const unique = new Map();
      for (const r of records) {
        const twin = unique.get(r.id);
        unique.set(r.id, twin && twin.name !== r.name ? { ...twin, name: clip(twin.name + ' and ' + r.name, 60) } : r);
      }
      const fresh = [...unique.values()];
      const returns = [...deck.returns.filter((r) => !fresh.some((n) => n.id === r.id)), ...fresh];
      if (returns.length > 24) throw Error('This sent copy already has 24 returns. Send a new copy.');
      const n = accepted.length + labels().length;
      const reopened = n ? unconfirm(review()) : review();
      studio.apply({ states: n ? next.states : states, indices: next.indices,
        review: { ...reopened, decks: reopened.decks.map((d) => d.id === deck.id ? { ...d, returns } : d) } },
      n ? 'Merged ' + plural(n, 'returned change') + '. Undo restores the previous figure.' : 'Return recorded. The figure is unchanged.');
      people = [];
      reset();
      replies(deck.id, fresh[0].id);
      say((n ? 'Merged ' + plural(n, 'change') + '. ' : 'Recorded. ') + 'Undo in Studio restores the previous version. Save the private project.');
    }
    body.append(grid, foot);
    paint();
    footer();
  }

  function replies(deckId, returnId) {
    show('replies');
    const all = decks().flatMap((deck) => deck.returns.map((record) => ({ deck, record }))).sort((a, b) => b.record.time - a.record.time);
    if (!all.length) return body.append(make('p', 'Merge a returned file first.'));
    const index = Math.max(0, all.findIndex(({ deck, record }) => deck.id === deckId && record.id === returnId));
    const { deck, record } = all[index];
    const picker = make('select');
    picker.setAttribute('aria-label', 'Returned file');
    picker.append(...all.map(({ record: r }) => new Option(r.name + ' · ' + day(r.time) + (r.confirmed ? ' · Reply confirmed' : ''))));
    picker.selectedIndex = index;
    picker.onchange = action(() => replies(all[picker.selectedIndex].deck.id, all[picker.selectedIndex].record.id));
    const site = situate(deck, now());
    const list = make('ul', '', 'trip-list');
    const words = { applied: 'Merged', kept: 'Kept as it was', asked: 'Question', noted: 'Noted' };
    for (const n of record.items) {
      const li = make('li'), later = n.state === 'applied' && !standingOf(site, n).same;
      li.append(make('b', later ? 'Merged, then changed' : n.kind === 'loose' ? 'Not transferred' : words[n.state]),
        make('span', clip(n.label, 90) + (n.before || n.after ? ' · ' + [n.before, n.after].filter(Boolean).map((s) => clip(s, 70)).join(' → ') : '')),
        ...(n.note ? [make('small', n.note)] : []));
      list.append(li);
    }
    const area = make('textarea');
    area.rows = 12;
    area.maxLength = 20000;
    area.value = record.reply || draftReply(record, site);
    const checked = tick('I checked this reply against the figure', record.confirmed);
    const text = button('Reply · TXT', () => plain(area.value, 'reply.txt'));
    text.disabled = !record.confirmed;
    const save = button('Save reply', () => {
      if (checked.box.checked && !area.value.trim()) throw Error('Write a reply before confirming it.');
      const next = { ...record, reply: area.value, confirmed: checked.box.checked };
      store({ ...review(), decks: decks().map((d) => d.id === deck.id ? { ...d, returns: d.returns.map((r) => r.id === record.id ? next : r) } : d) },
        'Reply saved in the private project.');
      replies(deck.id, record.id);
      say(next.confirmed ? 'Reply confirmed.' : 'Private draft saved.');
    }, 'solid');
    const again = button('Rewrite from decisions', () => { area.value = draftReply(record, site); checked.box.checked = false; text.disabled = true; });
    checked.box.onchange = () => { text.disabled = true; };
    area.oninput = () => { checked.box.checked = false; text.disabled = true; };
    body.append(picker, list, control('Reply to ' + record.name, area), checked.field, row(save, text, again),
      make('p', 'Changing the figure reopens a confirmed reply, because it may no longer be true.', 'fine'));
  }

  document.body.append(dialog);
  dialog.showModal();
  if (files) action(() => { merge(); return take(files); })();
  else if (decks().length) merge();
  else send();
}

// The last gate before writing. Chart tables must be untouched and every accepted
// change must read back from the new drawing.
export function verify(deck, graph, before, after, accepted, site) {
  const facts = (states) => JSON.stringify([...new Map(states.filter((s) => s.study).map((s) => {
    const { heading, colors, ...rest } = s.study.recipe;
    return [s.study.key, s.study.recipe.kind === 'plot' ? rest : s.study.recipe];
  }))]);
  if (facts(before) !== facts(after)) throw Error('Merge stopped: a data table would change. Nothing was written.');
  const next = situate(deck, { graph, states: after });
  const missed = accepted.find((c) => !standingOf(next, c).same);
  if (missed) throw Error('Merge stopped: “' + missed.label + '” could not be reproduced exactly. Leave it out and try again.');
  const fresh = next.current.issues.find((s) => !site.current.issues.includes(s));
  if (fresh) throw Error('Merge stopped: ' + fresh);
}
