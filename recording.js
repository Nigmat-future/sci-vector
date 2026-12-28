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
