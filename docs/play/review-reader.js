import { vector } from './drawing.js';
import { forDisplay } from './import-graph.js';

function element(tag, text, cls) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

export function legend(current, parts) {
  const caption = element('p', '', 'legend');
  for (const part of parts) {
    if (typeof part === 'string') caption.append(part);
    else {
      const chip = element('button', part.display);
      chip.dataset.field = current.fields.indexOf(part);
      chip.setAttribute('aria-label', part.label + ' · ' + part.display);
      caption.append(chip);
    }
  }
  return caption;
}

// This same DOM becomes the standalone file. Never serialise a recipe, a
// private reference, or a project into a script or HTML attribute.
export function reader(current, parts) {
  const section = element('section', '', 'reader');
  const art = vector(forDisplay(current.graph));
  const groups = art.querySelectorAll('g');
  const detail = element('p', '', 'detail-line');
  detail.setAttribute('role', 'status');
  const fields = element('div', '', 'readings');
  current.fields.forEach((f, i) => {
    const row = element('button');
    row.dataset.field = i;
    row.dataset.parts = f.parts.join(',');
    row.dataset.sites = f.sites.join(',');
    row.append(element('span', f.label), element('strong', f.display), element('small', f.source));
    fields.append(row);
    if (f.ref.column !== 'value') return;
    for (const n of [...f.parts, ...f.sites]) {
      const g = groups[n];
      g.dataset.targets = [g.dataset.targets, i].filter((x) => x !== undefined).join(',');
    }
  });
  const paper = element('div', '', 'paper-view');
  paper.append(art, legend(current, parts), detail);
  section.append(paper, fields);
  return section;
}

// Self-contained for file:// use. The accessible list and plain SVG remain
// readable with scripting disabled. Shared atoms require an explicit choice.
export function activate(root, onPick) {
  const svg = root.querySelector('svg');
  const groups = svg.querySelectorAll('g');
  const rows = [...root.querySelectorAll('.readings button')];
  const detail = root.querySelector('.detail-line');
  const entry = document.querySelector('#comment-text');
  let selected = null;
  const label = (row) => [...row.children].map((s) => s.textContent).join(' · ');
  function highlight(elements, circle) {
    const boxes = elements.map((i) => groups[i].getBBox());
    const x = Math.min(...boxes.map((b) => b.x)), y = Math.min(...boxes.map((b) => b.y));
    const w = Math.max(...boxes.map((b) => b.x + b.width)) - x;
    const h = Math.max(...boxes.map((b) => b.y + b.height)) - y;
    const pad = svg.viewBox.baseVal.width / 180;
    const mark = document.createElementNS(svg.namespaceURI, circle ? 'circle' : 'rect');
    const attrs = circle ? { cx: x + w / 2, cy: y + h / 2, r: Math.max(w, h) / 2 + pad } :
      { x: x - pad, y: y - pad, width: w + pad * 2, height: h + pad * 2, rx: pad };
    for (const [k, v] of Object.entries(attrs)) mark.setAttribute(k, v);
    mark.setAttribute('class', 'trace');
    mark.setAttribute('pointer-events', 'none');
    svg.append(mark);
  }
  function pick(i) {
    if (entry?.value.trim() && selected !== i) {
      entry.focus();
      return;
    }
    selected = i;
    const row = rows[i];
    if (entry) entry.disabled = false;
    const container = row.parentNode;
    const top = row.getBoundingClientRect().top - container.getBoundingClientRect().top;
    if (top < 0) container.scrollTop += top;
    else if (top + row.offsetHeight > container.clientHeight)
      container.scrollTop += top + row.offsetHeight - container.clientHeight;
    svg.querySelectorAll('.trace').forEach((n) => n.remove());
    for (const b of root.querySelectorAll('button[data-field]')) b.setAttribute('aria-pressed', Number(b.dataset.field) === i);
    highlight(row.dataset.parts.split(','), false);
    if (row.dataset.sites) for (const n of row.dataset.sites.split(',')) highlight([n], true);
    detail.textContent = label(row);
    if (onPick) onPick(i);
    const target = document.querySelector('#comment-target');
    if (target) target.textContent = detail.textContent;
  }
  root.onclick = (e) => {
    const b = e.target.closest('button[data-field]');
    if (b) pick(Number(b.dataset.field));
  };
  svg.onclick = (e) => {
    const choices = e.target.closest('g')?.dataset.targets?.split(',');
    if (!choices || entry?.value.trim()) return;
    if (choices.length === 1) return pick(Number(choices[0]));
    if (entry) {
      entry.disabled = true;
      document.querySelector('#comment-target').textContent = 'Choose a reading for this atom before commenting.';
    }
    detail.textContent = 'Shared atom. Choose a reading ';
    for (const n of choices) {
      const button = document.createElement('button');
      button.textContent = label(rows[n]);
      button.onclick = () => pick(Number(n));
      detail.append(button);
    }
  };
  if (rows.length) pick(0);
  if (!entry) return pick;
  const notes = [];
  const list = document.querySelector('#comments');
  const save = document.querySelector('#return');
  const author = document.querySelector('#reviewer');
  const add = document.querySelector('#add-note');
  function refresh() {
    list.replaceChildren();
    for (const item of notes) {
      const li = document.createElement('li');
      li.textContent = label(rows[item.field]) + '\n' + item.author + ' · ' + item.text + ' ';
      const remove = document.createElement('button');
      remove.textContent = 'Remove';
      remove.onclick = () => { notes.splice(notes.indexOf(item), 1); refresh(); };
      li.append(remove);
      list.append(li);
    }
    save.disabled = !notes.length || !!entry.value.trim();
    save.textContent = 'Download comments.json (' + notes.length + ')';
    add.disabled = !entry.value.trim() || notes.length >= 100;
  }
  entry.oninput = refresh;
  add.onclick = () => {
    if (!entry.value.trim() || notes.length >= 100) return;
    notes.push({ id: crypto.randomUUID(), field: selected, author: author.value.trim(), text: entry.value.trim() });
    entry.value = '';
    refresh();
  };
  save.onclick = () => {
    const data = { format: 'sci-vector.comments/1', edition: root.dataset.edition, comments: notes };
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([JSON.stringify(data)], { type: 'application/json' }));
    a.download = 'comments.json';
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 60000);
  };
  refresh();
  document.querySelector('#respond').hidden = false;
  return pick;
}

const style = [
  '*{box-sizing:border-box}body{max-width:1280px;margin:auto;padding:clamp(16px,4vw,56px);background:#f8f8f3;color:#172939;font:16px/1.5 system-ui,sans-serif;overflow-wrap:anywhere}',
  'header{display:flex;justify-content:space-between;border-top:4px double;padding-top:12px;letter-spacing:.08em;font-size:13px;text-transform:uppercase}',
  'h1,h2{font:normal clamp(28px,4vw,46px)/1.1 Georgia,serif;margin:26px 0 14px}h2{font-size:28px}',
  '.reader{display:grid;grid-template-columns:minmax(0,2fr) minmax(260px,1fr);gap:24px;align-items:start}',
  'svg{display:block;background:white;width:100%;height:auto;border:1px solid #c5ceca}g[data-targets]{cursor:pointer}',
  '.trace{fill:#ff712018;stroke:#c84d18;stroke-width:2.5;vector-effect:non-scaling-stroke}',
  'button,input,textarea{font:inherit;color:inherit;padding:10px 12px;border:1px solid #a7b5b2;background:white;max-width:100%;border-radius:5px}',
  'button{cursor:pointer;min-height:44px}button:disabled{opacity:.55;cursor:default}button:focus-visible,button:hover{outline:2px solid #165e79;outline-offset:1px}',
  'button[aria-pressed=true]{border-color:#076964;background:#e0f4ee;color:#07534f}.legend,li{white-space:pre-wrap}.legend{font:21px/1.7 Georgia,serif}',
  '.legend button{font:600 16px system-ui;padding:5px 8px;color:#076964}.readings{display:grid;gap:8px;max-height:65vh;overflow:auto;padding:3px}',
  '.readings button{text-align:left;display:grid;gap:5px;font-size:14px}.readings strong{font-size:19px}.readings small{color:#465b64;font-size:13px}',
  '.detail-line{border-left:3px solid #c84d18;padding-left:12px}.detail-line button{display:block;margin-top:5px}',
  '#respond{border-top:1px solid #a7b5b2;margin-top:24px}input,textarea{display:block;margin:5px 0 14px}textarea{width:100%}#return{background:#075b58;color:white}li{margin:12px 0}',
  '@media(max-width:760px){.reader{grid-template-columns:1fr;gap:4px}.readings{max-height:34vh}header{font-size:11px}}',
  '@media print{.readings{max-height:none}#respond,.trace,.detail-line{display:none}.reader{display:block}}',
].join('\n');

export function standalone(current, parts, edition) {
  const content = reader(current, parts);
  if (edition) content.dataset.edition = edition.id;
  const mode = edition ? 'Review' : 'Explore';
  const nonce = crypto.randomUUID().replaceAll('-', '');
  return new Blob([
    '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; base-uri \'none\'; form-action \'none\'; script-src \'nonce-',
    nonce, '\'; style-src \'nonce-', nonce, '\'"><title>Sci Vector · ', mode, '</title><style nonce="', nonce, '">',
    style, '</style><body><header><strong>Sci Vector</strong><span>', mode, ' · Offline</span></header>',
    '<main><h1>Figure &amp; readings</h1><p>Choose a number, chart row or highlighted site to trace a reading. ',
    current.full ? 'Full numeric values.' : 'Chart values at display precision.', '</p>',
    content.outerHTML,
    edition ? [
      '<section id="respond" hidden><h2>Leave a comment</h2><p id="comment-target"></p>',
      '<label>Name or initials (optional)<input id="reviewer" maxlength="60"></label>',
      '<label>Comment<textarea rows="3" maxlength="2000" id="comment-text"></textarea></label>',
      '<button id="add-note">Add comment</button> <button id="return">Download comments.json</button>',
      '<p>Finish or clear your comment before changing readings. Notes stay in this tab until you close or reload it. ',
      'Download and send the file to the author. Up to 100 comments.</p><ol id="comments"></ol></section>',
    ].join('') : '',
    '</main><script nonce="', nonce, '">(', activate.toString(), ')(document.querySelector(".reader"))</script></body></html>',
  ], { type: 'text/html;charset=utf-8' });
}
