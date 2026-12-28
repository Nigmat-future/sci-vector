import { validateGraph } from './import-graph.js';
import { saveBlob } from './files.js';

const name = 'sci-vector.play.projects';
const format = 'sci-vector.play-project/1';
const MiB = 1024 * 1024, maxFile = 64 * MiB, maxTotal = 128 * MiB;
const maxProjects = 50, maxVersions = 12;
const empty = () => ({ enabled: null, projects: [] });
const key = () => crypto.getRandomValues(new Uint32Array(4)).join('-');
const bytes = (items) => items.reduce((sum, item) => sum + item.size, 0);
const size = (n) => n < MiB ? Math.ceil(n / 1024) + ' KiB' : (n / MiB).toFixed(1) + ' MiB';
const date = (time) => new Date(time).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'medium' });
const head = (project) => project.versions[0];
const conflict = 'This project changed in another tab. Open its latest version or save a copy.';
const unavailable = 'Local storage is unavailable. You can still download or import a private project.';

// Looking for a previous opt-in must not create a database on a first visit.
async function connect(create) {
  if (!create && indexedDB.databases && !(await indexedDB.databases()).some((d) => d.name === name))
    return null;
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(name, 1);
    request.onupgradeneeded = () => {
      if (create) request.result.createObjectStore('files');
      else {
        request.transaction.abort();
        resolve(null);
      }
    };
    request.onerror = () => reject(request.error);
    request.onblocked = () => reject(Error('Close other project tabs and try again.'));
    request.onsuccess = () => resolve(request.result);
  });
}

function read(db, id) {
  return new Promise((resolve, reject) => {
    const request = db.transaction('files').objectStore('files').get(id);
    request.onerror = () => reject(request.error);
    request.onsuccess = () => resolve(request.result);
  });
}

// Only the small index is read on a write. Check the live head and consent,
// update the index, prune and write the new version in one transaction.
function update(db, change) {
  return new Promise((resolve, reject) => {
    const tx = db.transaction('files', 'readwrite');
    const files = tx.objectStore('files');
    const request = files.get('index');
    let index;
    request.onsuccess = () => {
      index = request.result || empty();
      try {
        change(index, files);
        index.stamp = key();
        files.put(index, 'index');
      } catch (error) {
        tx.abort();
        reject(error);
      }
    };
    tx.onabort = () => reject(tx.error);
    tx.oncomplete = () => resolve(index);
  });
}

function existing(index, ref) {
  const project = index.projects.find((p) => p.id === ref.id);
  if (!project || head(project).id !== ref.version) throw Error(conflict);
  return project;
}

function trimHistory(project, files, count, budget = Infinity) {
  while (project.versions.length > count || bytes(project.versions) > budget)
    files.delete(project.versions.pop().id);
}

function pack({ graph, meta }) {
  const json = JSON.stringify({ format, graph: validateGraph(graph), meta });
  const file = new Blob([json], { type: 'application/json' });
  if (file.size > maxFile) throw Error('Private projects are limited to 64 MiB per version.');
  return file;
}

export { unpack as unpackProject };
async function unpack(file) {
  if (!file || file.size > maxFile) throw Error('Choose a private project up to 64 MiB.');
  let data;
  try {
    data = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer()));
  } catch { throw Error('Could not read a UTF-8 project file.'); }
  if (data?.format !== format || !data.meta || typeof data.meta !== 'object' || Array.isArray(data.meta) ||
    Object.keys(data).some((k) => !['format', 'graph', 'meta'].includes(k)))
    throw Error('Choose a Sci Vector private browser project. Use Open graph for a graph.json.');
  return { graph: validateGraph(data.graph), meta: data.meta };
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

// Rasterise at preview size, even for a 60-megapixel drawing. No image URLs
// or copied SVG IDs enter the document, and hidden layers stay out of previews.
export function preview({ graph, meta }, width, height) {
  const canvas = element('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  const k = Math.min(width / graph.w, height / graph.h);
  ctx.translate((width - k * graph.w) / 2, (height - k * graph.h) / 2);
  ctx.scale(k, k);
  ctx.beginPath();
  ctx.rect(0, 0, graph.w, graph.h);
  ctx.clip();
  ctx.lineCap = ctx.lineJoin = 'round';
  ctx.textAlign = 'center';
  const hidden = new Set(meta.hidden);
  for (const layer of graph.layers) {
    if (hidden.has(layer.id)) continue;
    for (const mark of layer.marks) {
      ctx.globalAlpha = mark.opacity ?? 1;
      if (mark.fill) ctx.fillStyle = '#' + mark.fill;
      if (mark.text) {
        const { x, y, w, h } = mark.box;
        ctx.font = (mark.bold ? 'bold ' : '') + mark.size + 'px ' +
          (mark.family === 'serif' ? 'Times New Roman,serif' : 'Arial,sans-serif');
        ctx.fillText(mark.text, x + w / 2, y + h / 2 + mark.size * .348);
        continue;
      }
      ctx.beginPath();
      for (const [op, a, b, c] of mark.ops) {
        if (op === 'M') ctx.moveTo(...a);
        else if (op === 'L') ctx.lineTo(...a);
        else if (op === 'C') ctx.bezierCurveTo(...a, ...b, ...c);
        else ctx.closePath();
      }
      if (mark.fill) ctx.fill();
      if (mark.stroke && mark.width !== 0) {
        ctx.strokeStyle = '#' + mark.stroke;
        ctx.lineWidth = mark.width ?? 1;
        ctx.stroke();
      }
    }
  }
  return canvas;
}

function sources(meta) {
  return [...new Set(Object.values(meta.sources || {}).filter((s) => typeof s === 'string' && s.trim()))];
}

function compare(before, after) {
  const layers = ({ graph, meta }) => {
    const hidden = new Set(meta.hidden), locked = new Set(meta.locked);
    return new Map(graph.layers.map((l) => [l.id, JSON.stringify([
      l, hidden.has(l.id), locked.has(l.id), meta.sources?.[l.id], meta.groups?.[l.id],
    ])]));
  };
  const a = layers(before), b = layers(after);
  const added = [...b.keys()].filter((id) => !a.has(id)).length;
  const removed = [...a.keys()].filter((id) => !b.has(id)).length;
  const changed = [...a.keys()].filter((id) => b.has(id) && a.get(id) !== b.get(id));
  const page = ({ graph, meta }) => [graph.w, graph.h, graph.title, graph.poster, meta.widthMM];
  const result = [added + ' added', removed + ' removed', changed.length + ' changed'];
  if (JSON.stringify(page(before)) !== JSON.stringify(page(after))) result.push('Page changed');
  if (JSON.stringify(before.meta.review) !== JSON.stringify(after.meta.review)) result.push('Review changed');
  if ([...a.keys()].filter((id) => b.has(id)).join() !== [...b.keys()].filter((id) => a.has(id)).join())
    result.push('Order changed');
  return result.join(' · ');
}

export function createProjects({ snapshot, restore, notice, selection, revisit }) {
  const backup = () => saveBlob(pack(snapshot()), 'figure.project.json');
  const trigger = document.getElementById('projects');
  const state = document.getElementById('project-state');
  const dialog = element('dialog');
  dialog.id = 'project-library';
  dialog.setAttribute('aria-labelledby', 'project-heading');
  dialog.translate = false;
  const heading = element('h2', 'Projects');
  heading.id = 'project-heading';
  const message = element('p', '', 'project-message');
  message.setAttribute('role', 'status');
  const body = element('div');
  const input = element('input');
  input.type = 'file';
  input.accept = '.json,application/json';
  input.hidden = true;
  input.setAttribute('aria-label', 'Private project file');
  const close = element('button', '×', 'exit');
  close.setAttribute('aria-label', 'Close projects');
  close.onclick = () => dialog.close();
  dialog.append(close, heading, message, body, input);
  document.body.append(dialog);
  trigger.setAttribute('aria-haspopup', 'dialog');
  trigger.setAttribute('aria-keyshortcuts', 'Control+s Meta+s');
  trigger.onclick = show;

  let db, current, timer, deadline, channel, consent, blocked = false, restoring = false;
  let index = empty(), queue = Promise.resolve();
  const enabled = () => !!consent && consent === index.enabled;
  const saved = () => !blocked && !!current && current.written === current.edit &&
    index.projects.some((p) => p.id === current.id && p.versions.some((v) => v.id === current.version));
  function status() {
    state.textContent = blocked ? 'Storage unavailable' : !enabled() ? 'Autosave off' :
      !current ? (index.projects.length ? 'Recovery available' : 'Autosave on') :
      current.detached ? 'Autosave paused' : current.error ? 'Save failed' : saved() ? 'Saved locally' : 'Saving…';
    state.classList.toggle('project-error', blocked || (enabled() && !!current?.error));
    const control = state.closest('button');
    if (control) {
      control.title = state.textContent + ' · Projects and local saving';
      control.setAttribute('aria-label', state.textContent + ' · Local saving and project history');
    }
    const privacy = document.getElementById('privacy');
    if (privacy) privacy.textContent = enabled()
      ? 'Local editing · Check for “Saved locally” before closing this tab.'
      : 'Local editing · This tab only. Use Projects to enable recovery on this device.';
  }
  function report(error) {
    const text = error?.name === 'QuotaExceededError'
      ? 'Browser storage is full. Download a private project or delete older saves.'
      : error?.message || unavailable;
    if (dialog.open) message.textContent = text;
    notice(text, true);
    return false;
  }
  // Quota failures, failed imports and cancelled restores leave the queue usable.
  function run(action) {
    queue = queue.then(() => action()).catch(report);
    return queue;
  }
  async function refresh(create = false) {
    try {
      if (!db) {
        db = await connect(create);
        if (db) {
          db.onversionchange = db.onclose = () => {
            db.close();
            db = null;
            blocked = true;
            status();
          };
        }
      }
      index = (db && await read(db, 'index')) || empty();
      // An opt-in in a different tab must not start saving this tab's open work.
      if (consent === undefined || !index.enabled) consent = index.enabled;
      if (current?.id && !index.projects.some((p) => p.id === current.id)) current.detached = true;
      blocked = false;
    } catch {
      index = empty();
      blocked = true;
    }
    status();
  }
  async function write(change) {
    try {
      index = await update(db, change);
    } catch (error) {
      await refresh();
      throw error;
    }
    try { channel?.postMessage('refresh'); } catch { /* The save has committed. */ }
  }

  function cancelTimer() {
    clearTimeout(timer);
    clearTimeout(deadline);
    deadline = null;
  }
  function start(created = false) {
    current = { edit: created ? 1 : 0, written: -1 };
    status();
    return flush();
  }
  function changed() {
    if (!current || restoring) return;
    current.edit++;
    current.resumed = false;
    current.error = null;
    status();
    if (!enabled() || current.detached) return;
    clearTimeout(timer);
    timer = setTimeout(flush, 600);
    deadline ??= setTimeout(flush, 3500);
  }
  function flush() {
    cancelTimer();
    const doc = current;
    return run(() => save(doc));
  }
  async function save(doc, copy = false) {
    if (!doc || doc !== current) return false;
    if (!copy && saved()) return true;
    if (!enabled() || blocked || (doc.detached && !copy)) return false;
    const edit = doc.edit;
    try {
      const data = snapshot();
      if (!data) return false;
      const file = pack(data);
      const { graph, meta } = data;
      const id = copy || !doc.id ? key() : doc.id;
      const version = { id: key(), time: Date.now(), size: file.size };
      const title = graph.title.trim().slice(0, 160) || 'Untitled drawing';
      const notes = sources(meta);
      let thumb;
      try {
        thumb = preview(data, 216, 136).getContext('2d').getImageData(0, 0, 216, 136);
      } catch { /* A disabled canvas must not prevent recovery. */ }
      await write((live, files) => {
        if (live.enabled !== consent) throw Error('Local saving changed in another tab. Check Projects.');
        const item = !copy && doc.id ? existing(live, doc) : { id, versions: [] };
        const rest = live.projects.filter((p) => p.id !== id);
        if (rest.length >= maxProjects)
          throw Error('This browser holds 50 projects. Download and delete an older one to make space.');
        version.number = (head(item)?.number ?? 0) + 1;
        item.versions.unshift(version);
        const budget = maxTotal - bytes(rest) - (thumb?.data.byteLength || 0);
        if (file.size > budget)
          throw Error('The 128 MiB project library is full. Download and delete an older project.');
        trimHistory(item, files, maxVersions, budget);
        item.title = title;
        item.layers = graph.layers.length;
        item.source = notes[0]?.slice(0, 120);
        item.sources = notes.length;
        item.size = bytes(item.versions) + (thumb?.data.byteLength || 0);
        live.projects = [item, ...rest];
        files.put(file, version.id);
        if (selection && doc === current)
          files.put({ id, version: version.id, focus: selection() }, 'recent');
        if (thumb) files.put(thumb, id);
        else files.delete(id);
      });
      Object.assign(doc, { id, version: version.id, written: edit, error: null, detached: false });
      return doc === current && saved();
    } catch (error) {
      doc.error = error;
      throw error;
    } finally { status(); }
  }

  // Selection belongs to the local session, never to the exported graph or history.
  // Only record it while this tab still owns the version it is looking at.
  function remember() {
    if (!selection || !enabled() || restoring || !saved() || current.detached) return;
    const { id, version } = current;
    const focus = selection();
    const token = consent;
    try {
      const files = db.transaction('files', 'readwrite').objectStore('files');
      const request = files.get('index');
      request.onsuccess = () => {
        const live = request.result;
        if (live?.enabled === token && live.projects.some(p => p.id === id && head(p).id === version))
          files.put({ id, version, focus }, 'recent');
      };
    } catch { /* The next full save will also record the selection. */ }
  }
  function resume(idle) {
    return run(async () => {
      if (!enabled() || !index.projects.length || current || !idle()) return;
      const recent = await read(db, 'recent');
      const item = index.projects.find(p => p.id === recent?.id) || index.projects[0];
      const ref = { id: item.id, version: head(item).id, resumed: true };
      const data = await unpack(await read(db, ref.version));
      const live = await read(db, 'index');
      if (current || !idle() || live?.enabled !== consent ||
        !live.projects.some(p => p.id === ref.id && head(p).id === ref.version)) return;
      await open(data, ref, recent?.version === ref.version ? recent.focus : undefined);
    });
  }

  async function open(data, ref, focus) {
    if (!dialog.open && !ref?.resumed) return;
    if (ref && saved() && current.version === ref.version) {
      revisit?.();
      return dialog.close();
    }
    if (current?.edit && !saved() && !confirm('Discard your unsaved edits and open this project?')) return;
    restoring = true;
    try {
      if (!await restore(data, focus)) throw Error('Could not restore this project. Check its graph and layer settings.');
      cancelTimer();
      dialog.close();
      if (ref) {
        current = { ...ref, edit: 0, written: 0 };
        status();
      } else start();
    } finally { restoring = false; }
    if (ref && !ref.resumed) remember();
  }

  function button(label, action, className) {
    const b = element('button', label, className);
    b.type = 'button';
    b.onclick = () => {
      if (dialog.hasAttribute('aria-busy')) return;
      message.textContent = '';
      dialog.setAttribute('aria-busy', 'true');
      run(action).finally(() => dialog.removeAttribute('aria-busy'));
    };
    return b;
  }
  function row(...children) {
    const line = element('div', undefined, 'project-actions');
    line.append(...children);
    return line;
  }
  function list() {
    body.replaceChildren();
    dialog.scrollTop = 0;
    heading.textContent = 'Projects';
    const active = enabled(), observed = index.enabled;
    const actions = row();
    const toggle = button(active ? 'Turn off local saving' : 'Enable local saving', async () => {
      if (!db) await refresh(true);
      if (!db) throw Error(unavailable);
      await write((live, files) => {
        if (active) files.delete('recent');
        if (live.enabled !== observed) throw Error('Storage settings changed. Reopen Projects.');
        live.enabled = active ? null : live.enabled || key();
      });
      consent = index.enabled;
      try {
        if (active) cancelTimer();
        else await save(current);
      } finally {
        status();
        list();
      }
    }, active ? '' : 'solid');
    actions.append(toggle);
    if (active && current) {
      if (!current.detached) actions.append(button('Save now', async () => {
        await save(current);
        list();
      }, 'solid'));
      actions.append(button('Save a copy', async () => {
        await save(current, true);
        list();
      }));
    }
    body.append(element('p', blocked ? unavailable : active
      ? current?.detached ? 'This project was deleted. Save a copy to resume autosave for this drawing.'
        : 'Autosave is on. Studio reopens the last drawing in this browser. Turning it off keeps existing projects.'
      : 'Save this and future figures in this browser, including hidden layers and sources. Studio will reopen the last drawing.',
    'project-note'), actions);
    const files = row(button('Import private project', () => input.click()));
    if (current) files.prepend(button('Download private project', backup));
    body.append(files, element('p',
      'Private files include hidden layers, source data (including CIF, SMILES and chart rows) and settings. Files and browser saves are unencrypted.',
      'project-note'));
    const items = index.projects;
    if (blocked) return;
    const stats = element('div', undefined, 'project-stats');
    stats.append(element('h3', 'On this device'), element('span',
      items.length + ' / 50 projects · ' + size(bytes(items)) + ' / 128 MiB'));
    body.append(stats);
    if (!items.length) {
      body.append(element('p', 'No local projects yet.', 'project-note'));
      return;
    }
    items.forEach((item, i) => {
      const ref = { id: item.id, version: head(item).id };
      const line = element('div', undefined, 'project-entry');
      const canvas = element('canvas');
      canvas.width = 216;
      canvas.height = 136;
      canvas.setAttribute('aria-hidden', 'true');
      read(db, item.id).then((image) => {
        if (image && canvas.isConnected) canvas.getContext('2d').putImageData(image, 0, 0);
      }).catch(() => { canvas.hidden = true; });
      const caption = element('div');
      caption.append(element('h3', item.title), element('p',
        (item.id === current?.id ? 'Current · ' : '') + date(head(item).time) +
        ' · ' + item.layers + ' layers · ' + size(item.size), 'project-note'));
      if (item.source) caption.append(element('p',
        item.source + (item.sources > 1 ? ' · +' + (item.sources - 1) + ' more' : ''), 'project-note'));
      const actions = row(
        button((!current || current.resumed) && !i ? 'Recover last save' : 'Open', async () => {
          await open(await unpack(await read(db, ref.version)), ref);
        }, 'project-primary'),
        button('History (' + item.versions.length + ')', () => history(item)),
        button('Delete', async () => {
          if (!confirm('Delete “' + item.title + '” and all its saved versions from this browser?')) return;
          await write((live, files) => {
            const project = existing(live, ref);
            live.projects = live.projects.filter((p) => p !== project);
            trimHistory(project, files, 0);
            files.delete(project.id);
            const pointer = files.get('recent');
            pointer.onsuccess = () => {
              if (pointer.result?.id === project.id) files.delete('recent');
            };
          });
          if (current?.id === item.id) current.detached = true;
          status();
          list();
        }));
      caption.append(actions);
      line.append(canvas, caption);
      body.append(line);
    });
    const stamp = index.stamp;
    body.append(element('p',
      'Up to 12 versions per project. Older versions may expire to fit. Download a backup before clearing browser data.',
      'project-note'), button('Delete all local projects', async () => {
      if (!confirm('Delete every local project and version in this browser and turn off local saving?')) return;
      await write((live, files) => {
        if (stamp !== live.stamp) throw Error('Projects changed in another tab. Reopen Projects.');
        files.clear();
        Object.assign(live, empty());
      });
      cancelTimer();
      consent = null;
      if (current?.id) current.detached = true;
      status();
      list();
    }, 'project-delete'));
  }

  async function history(item) {
    heading.textContent = item.title;
    dialog.scrollTop = 0;
    const summary = element('p', '', 'project-summary');
    summary.setAttribute('role', 'status');
    const panels = element('div', undefined, 'project-comparison');
    const views = [];
    async function review(panel) {
      const v = item.versions[Number(panel.menu.value)];
      const data = await unpack(await read(db, v.id));
      panel.data = data;
      const { graph, meta } = data;
      const notes = sources(meta);
      const info = element('details');
      info.append(element('summary', 'Sources (' + notes.length + ')'));
      for (const note of notes) info.append(element('p', note, 'project-note'));
      const latest = v === head(item);
      panel.content.replaceChildren(
        preview(data, 720, 450),
        element('h3', graph.title || 'Untitled drawing'),
        element('p', graph.w + ' × ' + graph.h + ' · ' + graph.layers.length + ' layers' +
          (meta.widthMM ? ' · ' + meta.widthMM + ' mm' : ''), 'project-note'),
        info,
        row(button(latest ? 'Open project' : 'Restore as copy', () =>
          open(data, latest ? { id: item.id, version: v.id } : null), 'project-primary'),
        button('Download', () => saveBlob(pack(data), 'figure.project.json'))));
      if (views.length === 2 && views.every((v) => v.data))
        summary.textContent = 'Layer comparison · ' + compare(views[0].data, views[1].data);
    }
    const pair = item.versions.length > 1;
    for (const n of pair ? [1, 0] : [0]) {
      const pane = element('div');
      const menu = element('select');
      menu.setAttribute('aria-label', pair ? (n ? 'First version' : 'Second version') : 'Version');
      item.versions.forEach((v, i) => menu.add(new Option('v' + v.number + (i ? '' : ' (latest)') + ' · ' +
        date(v.time) + ' · ' + size(v.size), i)));
      menu.value = String(n);
      const panel = { menu, content: element('div') };
      menu.onchange = () => run(() => review(panel));
      views.push(panel);
      pane.append(menu, panel.content);
      panels.append(pane);
    }
    body.replaceChildren(button('← All projects', list, 'project-primary'), summary, panels);
    if (pair) body.append(button('Delete older versions', async () => {
      if (!confirm('Keep only the latest saved version of “' + item.title + '” in this browser?')) return;
      await write((live, files) => {
        const project = existing(live, { id: item.id, version: head(item).id });
        project.size -= bytes(project.versions.slice(1));
        trimHistory(project, files, 1);
      });
      status();
      list();
    }, 'project-delete'));
    await Promise.all(views.map(review));
  }

  function show() {
    if (dialog.open) return;
    message.textContent = '';
    heading.textContent = 'Projects';
    body.replaceChildren();
    dialog.showModal();
    flush();
    return run(async () => {
      await refresh();
      if (dialog.open) list();
    });
  }
  input.onchange = () => {
    const file = input.files[0];
    input.value = '';
    if (file) run(async () => open(await unpack(file)));
  };
  dialog.onclose = () => body.replaceChildren();
  document.addEventListener('keydown', (event) => {
    if (event.defaultPrevented || event.altKey || event.shiftKey || event.isComposing ||
      !(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== 's') return;
    event.preventDefault();
    if (event.repeat || document.querySelector('dialog[open]')) return;
    if (event.target.matches('input, textarea')) event.target.blur();
    if (current && enabled() && !current.detached) flush();
    else show();
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) flush();
  });
  window.addEventListener('pagehide', flush);
  run(refresh);
  try {
    channel = new BroadcastChannel(name);
    channel.onmessage = () => run(refresh);
  } catch { /* The write transaction checks for conflicts even without notifications. */ }
  return { start, changed, show, saved, flush, backup, resume, remember };
}
