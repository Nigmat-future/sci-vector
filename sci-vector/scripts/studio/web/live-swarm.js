// Direct a team of agents on one shared canvas. Each cursor is a separate session
// of the user's own Codex or Claude Code client.
import { Board, agentColor, element } from './live-board.js';

const states = { waiting: 'Waiting', thinking: 'Thinking', drawing: 'Drawing', looking: 'Looking', done: 'Done',
  failed: 'Failed', stopped: 'Stopped' };
const EXAMPLE = 'The immune system attacks a tumour. Many teal T cells with fine microvilli press against a large ' +
  'crimson tumour, with glowing contact zones, collagen fibres and a torn blood vessel. Dark and cinematic.';
const clock = (s) => Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0');
const many = (n, thing) => n.toLocaleString('en') + ' ' + thing + (n === 1 ? '' : 's');

function shell(title) {
  const dialog = element('dialog', 'live');
  dialog.setAttribute('aria-label', 'Cursor swarm');
  const bar = element('header', 'live-bar');
  const mark = element('img');
  mark.src = new URL('./wordmark.svg', import.meta.url).href;
  mark.alt = 'Sci Vector';
  const name = element('strong', '', title);
  const info = element('span', 'live-info');
  info.setAttribute('role', 'status');
  const actions = element('div', 'live-actions');
  bar.append(mark, name, info, actions);
  const body = element('div', 'live-body');
  dialog.append(bar, body);
  document.body.append(dialog);
  return { dialog, name, info, actions, body };
}
function press(label, fn, cls = '') {
  const b = element('button', cls, label);
  b.type = 'button';
  b.onclick = fn;
  return b;
}

// The stage and roster shared by a live session and a recording.
function theatre(ui, session, base) {
  ui.body.replaceChildren();
  const room = element('div', 'live-room');
  const stage = element('div', 'live-stage');
  stage.style.setProperty('--aspect', session.width / session.height);
  room.append(stage);
  const roster = element('ol', 'live-roster');
  roster.setAttribute('aria-label', 'Agents');
  const rows = new Map(session.names.map((name, i) => {
    const row = element('li');
    row.style.setProperty('--pen', agentColor(i));
    const job = element('span', '', 'Waiting'), done = element('i');
    row.append(element('b', '', name), job, done);
    roster.append(row);
    return [name, { row, job, done, strokes: 0 }];
  }));
  ui.body.append(room, roster);
  const reset = () => {
    for (const r of rows.values()) {
      r.strokes = 0;
      r.row.dataset.state = 'waiting';
      r.job.textContent = 'Waiting';
      r.done.style.scale = '0 1';
    }
  };
  const board = new Board(stage, {
    w: session.width, h: session.height, names: session.names, base,
    onevent(e) {
      if (e.kind === 'plan') ui.name.textContent = e.title;
      const r = rows.get(e.agent);
      if (!r) return;
      if (e.kind === 'state') {
        r.row.dataset.state = e.state;
        if (e.state !== 'drawing') r.job.textContent = states[e.state] || '';
        if (e.summary) r.row.title = e.summary;
      } else if (e.kind === 'draw') {
        r.strokes++;
        r.job.textContent = e.label;
        r.done.style.scale = Math.min(1, r.strokes / session.budget) + ' 1';
      }
    },
  });
  reset();
  return { board, reset };
}

// Watch a log at any speed. Used after a session and for saved recordings.
function replay(ui, view, events, rate, finished) {
  const start = Math.max(0, (events.find((e) => e.kind === 'plan')?.t ?? 0) - 0.5);
  const end = events.at(-1).t + 0.5;
  const from = performance.now();
  let frame = 0;
  view.reset();
  view.board.reset();
  const tick = (now) => {
    const t = start + (now - from) / 1000 * rate;
    view.board.advance(events, Math.min(t, end + 4));
    ui.info.textContent = 'Replay ' + rate + '×   ' + clock(Math.min(t, end) - start) + ' / ' + clock(end - start);
    if (t < end + 1) frame = requestAnimationFrame(tick);
    else finished?.();
  };
  frame = requestAnimationFrame(tick);
  return () => cancelAnimationFrame(frame);
}

export function showRecording({ session, events }, base, page = false) {
  const ui = shell('Cursor swarm');
  const view = theatre(ui, session, base);
  let stop = () => {};
  const rate = element('select');
  rate.setAttribute('aria-label', 'Replay speed');
  for (const n of [1, 4, 8, 16]) rate.add(new Option(n + '×', n));
  rate.value = '8';
  const play = () => { stop(); stop = replay(ui, view, events, Number(rate.value)); };
  rate.onchange = play;
  ui.actions.append(rate, press('Replay', play));
  if (page) ui.dialog.oncancel = (e) => e.preventDefault();
  else ui.actions.append(press('Close', () => ui.dialog.close()));
  ui.dialog.onclose = () => { stop(); ui.dialog.remove(); };
  ui.dialog.showModal();
  play();
}

export async function showLive({ source, connections, api, apply, quick, limit }) {
  const ui = shell('Cursor swarm');
  let over = false, stopLoop = () => {};
  ui.dialog.onclose = () => { over = true; stopLoop(); ui.dialog.remove(); };
  const close = press('Close', () => ui.dialog.close());
  const running = await api.current();

  function setup(message = '') {
    ui.info.textContent = '';
    ui.name.textContent = 'Cursor swarm';
    ui.actions.replaceChildren(close);
    const form = element('form', 'live-setup');
    const brief = element('textarea');
    brief.rows = 5;
    brief.maxLength = 4000;
    brief.placeholder = EXAMPLE;
    const label = element('label', '', 'What should they draw?');
    label.append(brief);
    const size = element('input');
    Object.assign(size, { type: 'range', min: 2, max: 32, value: 12 });
    const sizeLabel = element('label', '');
    const amount = element('span');
    sizeLabel.append(amount, size);
    const swarm = element('div', 'live-crowd');
    swarm.setAttribute('aria-hidden', 'true');
    const choice = element('fieldset');
    choice.append(element('legend', '', 'Run with'));
    let provider = connections.codex?.error && !connections.claude?.error ? 'claude' : 'codex';
    const go = element('button', 'live-primary');
    const note = element('p', 'live-note');
    const update = () => {
      const top = limit[provider];
      size.max = top;
      const n = Number(size.value);
      amount.textContent = n + ' cursors';
      go.textContent = 'Start ' + n + ' cursors';
      swarm.replaceChildren(...Array.from({ length: n }, (_, i) => {
        const dot = element('i');
        dot.style.setProperty('--pen', agentColor(i));
        return dot;
      }));
      const info = connections[provider];
      go.disabled = !!info.error;
      note.textContent = message || info.error || 'Every cursor is its own ' + info.label + ' agent on your account, ' +
        'so more cursors use more of your allowance. The agents see this canvas and each other’s work. Nothing is saved until you apply it.';
      note.classList.toggle('error', !!(message || info.error));
    };
    for (const key of ['codex', 'claude']) {
      const item = element('label');
      const radio = element('input');
      Object.assign(radio, { type: 'radio', name: 'client', value: key, checked: key === provider });
      radio.onchange = () => { provider = key; message = ''; update(); };
      item.append(radio, connections[key].label);
      choice.append(item);
    }
    size.oninput = update;
    form.append(label, sizeLabel, swarm, choice, note, go);
    if (quick) form.append(press('Use an API or local model for a simple three-part figure', () => {
      ui.dialog.close();
      quick();
    }, 'live-link'));
    form.onsubmit = async (e) => {
      e.preventDefault();
      go.disabled = true;
      try {
        watch(await api.begin({ brief: brief.value.trim() || EXAMPLE, agents: Number(size.value), provider }));
      } catch (error) {
        message = error.message;
        update();
      }
    };
    update();
    ui.body.replaceChildren(form);
    brief.focus();
  }

  function watch(session) {
    const view = theatre(ui, session, source());
    const events = [];
    let offset = null, live = true, error = session.error, frame = 0, lost = false, gone = false;
    const stop = press('Stop', async () => {
      stop.disabled = true;
      await api.stop(session.id);
    });
    ui.actions.replaceChildren(stop, close);
    close.textContent = 'Hide';
    stopLoop = () => { live = false; cancelAnimationFrame(frame); };
    const tick = () => {
      if (offset !== null) {
        // Stay a moment behind the server so every stroke starts on time.
        const now = performance.now() / 1000 + offset - 0.15;
        view.board.advance(events, now);
        const plan = events.find((e) => e.kind === 'plan');
        const active = [...view.board.pens.values()].filter((p) => ['drawing', 'looking', 'thinking'].includes(p.state)).length;
        ui.info.textContent = lost ? 'Connection lost. Trying again…' : plan
          ? clock(now - plan.t) + '   ' + many(active, 'agent') + ' working   ' + many(view.board.count, 'mark')
          : 'Planning one picture for ' + many(session.names.length, 'agent') + '   ' + clock(Math.max(0, now));
        if (!live && view.board.next >= events.length && !view.board.active.size) return ended();
      } else if (!live) return ended();
      if (!over) frame = requestAnimationFrame(tick);
    };
    const poll = async () => {
      let refused = 0;
      while (live && !over) {
        try {
          const data = await api.events(session.id, events.length);
          const seen = data.now - performance.now() / 1000;
          offset = offset === null ? seen : Math.max(offset, seen);
          events.push(...data.events);
          error = data.error;
          lost = false;
          refused = 0;
          if (!data.running && !data.events.length) live = false;
        } catch (e) {
          // A dropped connection never ends the drawing. Only Studio's own answer does.
          lost = e instanceof TypeError;
          if (!lost && ++refused > 2) {
            error = e.message;
            gone = true;
            live = false;
          } else await new Promise((done) => setTimeout(done, 1000));
        }
      }
    };
    const ended = () => {
      close.textContent = 'Close';
      const drawn = events.some((e) => e.kind === 'draw');
      const discard = () => api.discard(session.id).catch(() => {});
      if (!drawn) return (gone ? Promise.resolve() : discard()).then(() => setup(error || 'The agents stopped before drawing.'));
      const finish = () => { ui.info.textContent = error || many(view.board.count, 'mark') + ' by ' + many(session.names.length, 'agent'); };
      finish();
      const again = press('Replay 8×', () => {
        again.disabled = true;
        stopLoop = replay(ui, view, events, 8, () => { again.disabled = false; finish(); });
      });
      const add = press('Apply layers', async () => {
        add.disabled = true;
        try {
          await apply(await api.apply(session.id));
          ui.dialog.close();
        } catch (e) {
          ui.info.textContent = e.message;
          add.disabled = false;
        }
      }, 'live-primary');
      ui.actions.replaceChildren(again, press('Discard', () => discard().then(() => setup())), close, add);
    };
    poll();
    frame = requestAnimationFrame(tick);
  }
  ui.dialog.showModal();
  if (running) watch(running);
  else setup();
}
