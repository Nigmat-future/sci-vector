import { svg } from './drawing.js';
import { figureRows, thumbnail } from './figure-key.js';
import { launchSource } from './bridge.js';

const $ = (id) => document.getElementById(id);
const glyphs = {
  help: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM9 9a3 3 0 1 1 4 2.8Q12 12 12 14m0 3v.1',
  pointer: 'M4 3.5 20 11l-7 2.3-3 7.5Z',
  hand: 'M8 12V6a1.6 1.6 0 0 1 3.2 0V4a1.6 1.6 0 0 1 3.2 0v2a1.6 1.6 0 0 1 3.2 0v2a1.6 1.6 0 0 1 3.2 0v7a7 7 0 0 1-12.4 4.5L3 13c-1.5-2 .5-4 2.3-2.5L8 13M11 6v4m3.4-4v4m3.2-2v3',
  history: 'M3 4v6h6M4 9a8.6 8.6 0 1 1 .5 7M12 7v5l4 2',
  folder: 'M3 18V4h7l2 2h8v4M3 19l3-9h16l-3 9z',
  open: 'M4 14v6h16v-6M12 16V3m-5 5 5-5 5 5',
  compare: 'M9 4H4v16h5m6-16h5v16h-5M12 2v20',
  layers: 'm12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5',
  source: 'M3 4h7v7H3zm11 0h7v7h-7zM3 15h7v6H3zm11 0h7v6h-7z',
  text: 'M5 8V4.5h14V8M12 5v15m-3 0h6',
  label: 'M3 7h5l8 10h5M3 5v4m18 6v4',
  settings: 'M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  multi: 'M4 9V4h5m6 0h5v5M4 15v5h5m6 0h5v-5M8 12h8m-4-4v8',
  enter: 'M20 5v10H4m5-5-5 5 5 5',
  ruler: 'M2.5 6.5h19v11h-19zM6 7v4m4-4v2m4-2v4m4-4v2',
  expand: 'M14 4h6v6m-6 0 6-6M4 14v6h6m0-6-6 6',
  isolate: 'M3 8V3h5m8 0h5v5M3 16v5h5m8 0h5v-5M8 8h8v8H8z',
  back: 'M20 12H4m6-6-6 6 6 6',
  prev: 'm15 6-6 6 6 6', next: 'm9 6 6 6-6 6',
  swarm: 'M3 3l13 5-6 2-2 6ZM14 13l7 3-3.5 1.5L16 21Z',
  moon: 'M20 14A9 9 0 1 1 10 3a8 8 0 0 0 10 11Z',
  focus: 'M9 4H4v5m11-5h5v5M4 15v5h5m6 0h5v-5',
  left: 'M3 4h18v16H3zM9 4v16',
  right: 'M3 4h18v16H3zM15 4v16',
  add: 'M12 4v16M4 12h16',
  arrow: 'M4 20 20 4M9 4h11v11',
  science: 'M9 3h6M10 3v6L4 19q-1 2 2 2h12q3 0 2-2L14 9V3M8 13h8',
  lock: 'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3',
  unlocked: 'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0',
  show: 'M2 12Q12-3 22 12Q12 27 2 12ZM15 12a3 3 0 1 1-6 0a3 3 0 0 1 6 0Z',
  hidden: 'M2 12Q12-3 22 12Q12 27 2 12ZM4 3l16 18',
};
function icon(el, name) {
  const g = svg('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' });
  g.append(svg('path', { d: glyphs[name] }));
  el.dataset.glyph = name;
  el.prepend(g);
}
function button(name, action) {
  const b = document.createElement('button');
  b.textContent = name;
  b.onclick = action;
  return b;
}
const clamp = (v, min, max) => Math.max(min, Math.min(max, v));
export function workbench({ notice, select, action, box }) {
  const art = $('art'),
    surface = $('board'),
    track = $('tracking'),
    body = document.body;
  const narrow = matchMedia('(max-width:850px)');
  const key = 'sci-vector.workspace.v1';
  let prefs = {};
  try {
    const stored = JSON.parse(localStorage.getItem(key));
    if (stored && typeof stored === 'object') prefs = stored;
  } catch {}
  function save() {
    try {
      localStorage.setItem(key, JSON.stringify(prefs));
    } catch {}
  }
  for (const b of document.querySelectorAll('[data-glyph]')) icon(b, b.dataset.glyph);
  function theme() {
    document.documentElement.toggleAttribute('data-dark', !!prefs.dark);
    $('theme').setAttribute('aria-pressed', !!prefs.dark);
    if (body.classList.contains('editing')) redraw();
  }
  theme();
  $('theme').onclick = () => {
    prefs.dark = !prefs.dark;
    theme();
    save();
  };
  $('focus').onclick = () => $('focus').setAttribute('aria-pressed', body.classList.toggle('focused'));
  $('shortcuts').onclick = () => $('keys').showModal();
  function tool(hand) {
    $('hand').setAttribute('aria-pressed', hand);
    $('pointer').setAttribute('aria-pressed', !hand);
    art.classList.toggle('hand-tool', hand);
  }
  // Move the real controls rather than duplicating their handlers and state.
  const menu = $('view-options');
  function overflow(ids, group) {
    const places = ids.map(id => {
      const element = $(id);
      const slot = document.createComment(id);
      element.before(slot);
      return { element, slot };
    });
    return small => {
      for (const { element, slot } of places) {
        if (small && element.parentNode !== group) group.append(element);
        else if (!small && element.parentNode === group) slot.after(element);
      }
    };
  }
  const moreTools = overflow(['science', 'add-arrow', 'multi', 'toggle-inspector'], $('more-tools'));
  const extraTools = overflow(['labels'], $('more-tools'));
  const moreFiles = overflow(['projects', 'open', 'theme'], $('more-files'));
  function arrangeTools() {
    const width = surface.clientWidth;
    moreTools(width > 0 && width < 610);
    extraTools(width > 0 && width < 360);
    moreFiles(width > 0 && body.clientWidth < 720);
    $('request').placeholder = width < 470 ? 'Edit selection…' :
      width < 760 ? 'Colour, move or hide…' : $('request').dataset.hint;
    $('view-menu').setAttribute('aria-label', width < 610 ? 'More tools and view options' : 'View and panels');
  }
  new ResizeObserver(arrangeTools).observe(surface);
  menu.addEventListener('beforetoggle', e => {
    if (e.newState !== 'open') return;
    const { right, bottom } = $('view-menu').getBoundingClientRect();
    menu.style.right = Math.max(8, body.clientWidth - right) + 'px';
    menu.style.top = Math.max(0, bottom + 5) + 'px';
  });
  menu.addEventListener('click', e => {
    if (e.target.closest('#more-tools button, #more-files button, #shortcuts, #toggle-library')) menu.hidePopover();
  });
  $('pointer').onclick = () => tool(false);
  $('hand').onclick = () => tool(true);
  // The upper grip controls the shared right rail until Layers opens on the left.
  const grips = {};
  const gripSide = side => side === 'left' && !body.classList.contains('browsing') ? 'right' : side;
  function syncGrips() {
    for (const [side, { grip }] of Object.entries(grips)) {
      const { min, max, width } = grips[gripSide(side)];
      grip.setAttribute('aria-valuemin', min);
      grip.setAttribute('aria-valuemax', max);
      grip.setAttribute('aria-valuenow', width);
    }
  }
  function resize(side, w) {
    const rail = grips[side];
    rail.width = clamp(Math.round(w), rail.min, rail.max);
    body.style.setProperty('--' + side, rail.width + 'px');
    syncGrips();
    prefs[side] = rail.width;
  }
  for (const [side, id, initial, min, max] of [
    ['left', 'library', 230, 174, 335],
    ['right', 'inspector', 350, 285, 430],
  ]) {
    const grip = $(id + '-grip'),
      toggle = $('toggle-' + id),
      name = 'no-' + side;
    const width = clamp(Number.isFinite(prefs[side]) ? prefs[side] : initial, min, max);
    grips[side] = { grip, min, max, width };
    body.style.setProperty('--' + side, width + 'px');
    function fold(hidden) {
      body.classList.toggle(name, hidden);
      toggle.setAttribute('aria-expanded', !hidden);
    }
    const initialState = () => fold(!narrow.matches && !!prefs[name]);
    initialState();
    narrow.addEventListener('change', initialState);
    toggle.onclick = () => {
      const closed = body.classList.contains(name);
      fold(!closed);
      if (narrow.matches && closed) $(id).scrollIntoView({ block: 'nearest' });
      if (!narrow.matches) {
        prefs[name] = !closed;
        save();
      }
    };
    grip.onpointerdown = (e) => {
      if (e.button === 0) grip.setPointerCapture(e.pointerId);
    };
    grip.onpointermove = (e) => {
      if (!grip.hasPointerCapture(e.pointerId)) return;
      const target = gripSide(side);
      resize(target, target === 'left' ? e.clientX : body.clientWidth - e.clientX);
    };
    grip.onlostpointercapture = save;
    grip.onkeydown = (e) => {
      if (!['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
      e.preventDefault();
      const step = (e.key === 'ArrowRight' ? 12 : -12) * (side === 'right' ? -1 : 1);
      resize(gripSide(side), +grip.getAttribute('aria-valuenow') + step);
      save();
    };
  }
  syncGrips();
  $('library').addEventListener('viewchange', syncGrips);
  const structureTools = {
    molecules: ['PDB ID', 'M3 15C3 2 20 3 20 9S4 17 4 11S21 6 21 16S6 21 3 15Z'],
    crystals: ['CIF file or COD ID', 'M2 7l10-5 10 5v10l-10 5-10-5ZM2 7l10 5 10-5M12 12v10M7 5l10 4.5v10M7 19.5V9.5L17 5'],
    chemistry: ['Name, CID, SMILES or sketch', 'M3 10l5-3 5 3v6l-5 3-5-3ZM6 11.5v3M13 10l5-3 4 2M17 7V2m2 5V2'],
  };
  for (const [page, name] of Object.entries({
    crystals: 'Crystals',
    molecules: 'Molecules',
    chemistry: 'Chemistry',
    sections: 'Vesicle sections',
    moire: 'Moiré',
    index: 'Vesicle',
    studies: 'PNG studies',
    gallery: 'Gallery',
  })) {
    const start = structureTools[page];
    for (const id of [start ? 'start-tools' : 'welcome-sources', 'sources']) {
      if (id === 'welcome-sources' && page === 'gallery') continue;
      const source = button(id === 'start-tools' ? name : name + ' ↗', () => {
        try { launchSource(page + '.html', id === 'sources'); }
        catch (err) { notice(err.message, true); }
      });
      if (start && id === 'start-tools') {
        const art = svg('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' });
        art.append(svg('path', { d: start[1] }));
        const details = document.createElement('small');
        details.textContent = start[0];
        source.prepend(art);
        source.append(details);
      }
      $(id).append(source);
    }
  }
  function visibilityNames() {
    for (const { el, group, i } of rows) {
      if (!group || group.indices.length === 1) continue;
      const button = el.lastElementChild;
      const compact = !body.classList.contains('browsing');
      const layer = states[i].layer;
      const name = compact ? group.title : layer.label || layer.id;
      const hidden = compact ? group.concealed : states[i].hidden;
      button.title = (hidden ? 'Show ' : 'Hide ') + name;
      button.setAttribute('aria-label', button.title);
      const symbol = hidden ? 'hidden' : 'show';
      if (button.dataset.glyph !== symbol) {
        button.replaceChildren();
        icon(button, symbol);
      }
    }
  }
  function assets(show) {
    body.classList.add('browsing');
    visibilityNames();
    $('key-mode').hidden = false;
    $('layers-view').hidden = show;
    $('assets-view').hidden = !show;
    $('show-layers').setAttribute('aria-pressed', !show);
    $('show-assets').setAttribute('aria-pressed', show);
    $('library').dispatchEvent(new Event('viewchange'));
  }
  function compact() {
    body.classList.remove('browsing');
    visibilityNames();
    $('key-mode').hidden = $('assets-view').hidden = true;
    $('layers-view').hidden = false;
    $('show-assets').setAttribute('aria-pressed', false);
    $('show-layers').setAttribute('aria-pressed', false);
    $('find-layer').value = '';
    filter();
    $('library').dispatchEvent(new Event('viewchange'));
  }
  $('key-mode').onclick = compact;
  $('show-layers').onclick = () => {
    assets(false);
    $('find-layer').focus();
  };
  $('show-assets').onclick = () => assets(true);
  $('add-gallery').onclick = () => $('add').click();
  $('new-page').onclick = () => $('blank').click();
  let rows = [],
    groups = [],
    states,
    selected;
  const list = $('layer-list');
  function filter() {
    const query = $('find-layer').value.trim().toLowerCase();
    let count = 0;
    for (const { el, text } of rows) {
      el.hidden = !text.includes(query);
      if (!el.hidden) count++;
    }
    $('find-layer').setAttribute('aria-description', count + ' matches');
    const none = list.querySelector('p');
    if (none) none.hidden = count > 0;
  }
  $('find-layer').oninput = filter;
  $('find-layer').onkeydown = e => {
    if (e.isComposing) return;
    if (e.key === 'Escape' && !e.target.value) {
      e.preventDefault();
      compact();
      art.focus({ preventScroll: true });
    } else if (e.key === 'Enter') {
      const matches = rows.filter(row => !row.el.hidden);
      if (matches.length !== 1) return;
      e.preventDefault();
      matches[0].pick.click();
      art.focus({ preventScroll: true });
    }
  };
  function layers(items, selection, nodes, index) {
    const refresh =
      states !== items &&
      (!states ||
        states.length !== items.length ||
        items.some((s, i) => {
          const p = states[i];
          return s.layer !== p.layer || s.study !== p.study || s.batch !== p.batch || s.locked !== p.locked || s.hidden !== p.hidden;
        }));
    if (refresh) {
      const old = list.scrollTop;
      groups = figureRows(items);
      const order = new Map(groups.flatMap((g) => g.indices.map((id) => [id, g])));
      rows = [];
      const result = document.createDocumentFragment();
      for (let i = items.length - 1; i >= 0; i--) {
        const s = items[i],
          l = s.layer;
        if (!l.marks.length) continue;
        const name = l.label || l.id;
        const el = document.createElement('div');
        el.className = 'layer-item' + (s.hidden ? ' muted' : '');
        const group = order.get(i);
        const pick = button('', (e) => {
          select(i, e.shiftKey);
          if (narrow.matches && !e.shiftKey) compact();
        });
        pick.className = 'pick';
        const label = document.createElement('span');
        label.textContent = name;
        const sample = document.createElement('i');
        sample.style.backgroundColor = '#' + (l.marks[0].fill || l.marks[0].stroke || '888888');
        pick.append(sample, label);
        if (group) {
          const letter = document.createElement('em');
          letter.textContent = group.data ? '' : group.letter;
          if (group.data) el.classList.add('chart-row');
          const title = document.createElement('span');
          title.textContent = group.title;
          title.className = 'key-name';
          const number = document.createElement('small');
          if (group.data) number.textContent = group.data.display;
          else if (group.indices.length > 1) number.textContent = '× ' + group.indices.length;
          pick.append(letter, title, number);
          el.style.order = group.order;
        }
        pick.title = name + ' · ' + l.id;
        el.append(pick);
        for (const [op, on, off] of [
          ['lock', 'lock', 'unlocked'],
          ['hide', 'hidden', 'show'],
        ]) {
          const flag = op === 'lock' ? s.locked : s.hidden;
          const b = button('', () => {
            const whole = op === 'hide' && group && !body.classList.contains('browsing');
            action(op, whole ? group.indices : i);
          });
          icon(b, flag ? on : off);
          b.title = (op === 'lock' ? (flag ? 'Unlock' : 'Lock') : flag ? 'Show' : 'Hide') + ' ' + name;
          b.setAttribute('aria-label', b.title);
          el.append(b);
        }
        rows.push({ el, pick, group, i, text: (name + ' ' + l.id).toLowerCase() });
        result.append(el);
      }
      const none = document.createElement('p');
      none.textContent = 'No matching layers.';
      result.append(none);
      list.replaceChildren(result);
      filter();
      list.scrollTop = old;
    }
    states = items;
    for (const group of groups) {
      group.concealed = group.indices.every(i => items[i].hidden);
      if (group.indices.includes(index)) group.active = index;
      else group.active ??= group.indices.find(i => !items[i].hidden) ?? group.indices[0];
    }
    for (const { el, pick, i, group } of rows) {
      const key = group?.active === i || (!groups.length && i === index);
      el.classList.toggle('in-key', key);
      if (key && group && (group.order < 8 || i === index) && !pick.querySelector('.thumbnail'))
        pick.insertBefore(thumbnail(items[i].layer, nodes[i]), pick.querySelector('.key-name'));
      const active = selection.has(i);
      if (!refresh && active === selected.has(i)) continue;
      el.classList.toggle('chosen', active);
      pick.setAttribute('aria-pressed', active);
    }
    if (refresh) visibilityNames();
    if (!selected?.has(index) || refresh) {
      const row = rows.find(row => row.i === index)?.el;
      if (row && row.offsetHeight) {
        const y = row.getBoundingClientRect().top - list.getBoundingClientRect().top;
        if (y < 0) list.scrollTop += y;
        else if (y + row.offsetHeight > list.clientHeight)
          list.scrollTop += y + row.offsetHeight - list.clientHeight;
      }
    }
    selected = selection;
    return groups.find(g => g.indices.includes(index))?.indices;
  }
  let page,
    drawing,
    zoom = 1,
    dx = 0,
    dy = 0,
    k = 1,
    left = 0,
    top = 0,
    lastBox,
    painted;
  function redraw(guides = []) {
    const ctx = track.getContext('2d'),
      w = surface.clientWidth,
      h = surface.clientHeight;
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    // An ordinary drag changes the handles, not the ruler or grid.
    const key = [
      w,
      h,
      ratio,
      left,
      top,
      k,
      page?.w,
      page?.h,
      prefs.grid,
      prefs.rulers,
      prefs.dark,
      ...guides,
    ].join('|');
    if (painted === key) return;
    painted = key;
    if (track.width !== Math.round(w * ratio) || track.height !== Math.round(h * ratio)) {
      track.width = Math.round(w * ratio);
      track.height = Math.round(h * ratio);
    }
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, w, h);
    if (!page || k <= 0) return;
    const x = left + page.w * k,
      y = top + page.h * k;
    const line = (u, v, r, b) => {
      ctx.beginPath();
      ctx.moveTo(u, v);
      ctx.lineTo(r, b);
      ctx.stroke();
    };
    // Crop marks live in the workspace overlay, never in the figure.
    if (!narrow.matches && !prefs.rulers) {
      ctx.strokeStyle = prefs.dark ? '#627086' : '#93a3ba';
      for (const [u, dir] of [[left, -1], [x, 1]]) for (const [v, down] of [[top, -1], [y, 1]]) {
        line(u + 6 * dir, v, u + 14 * dir, v);
        line(u, v + 6 * down, u, v + 14 * down);
      }
    }
    if (prefs.grid || prefs.rulers) {
      const minor = 10 ** Math.ceil(Math.log10(12 / k));
      const major = k * minor > 56 ? minor : minor * 5;
      ctx.strokeStyle = '#15559c26';
      for (const vertical of [true, false]) {
        const zero = vertical ? left : top,
          end = Math.min(vertical ? w : h, vertical ? x : y);
        for (let i = Math.max(0, Math.ceil(-zero / k / minor)); zero + i * minor * k < end; i++) {
          const pos = zero + i * minor * k;
          if (prefs.grid) vertical ? line(pos, top, pos, y) : line(left, pos, x, pos);
        }
        if (prefs.rulers) {
          ctx.font = '11px sans-serif';
          ctx.fillStyle = prefs.dark ? '#b7c7e5' : '#42547b';
          for (let i = Math.max(0, Math.ceil(-zero / k / major)); zero + i * major * k < end; i++) {
            const pos = zero + i * major * k;
            ctx.fillText(String(i * major), vertical ? pos + 2 : 3, vertical ? 12 : pos + 10);
          }
        }
      }
    }
    ctx.strokeStyle = '#c25318';
    if (guides[0] != null) line(left + k * guides[0], 0, left + k * guides[0], h);
    if (guides[1] != null) line(0, top + k * guides[1], w, top + k * guides[1]);
  }
  function handles(f, disabled = false, guides = []) {
    lastBox = { f, disabled };
    redraw(guides);
    const x = left + f.x * k,
      y = top + f.y * k;
    for (const [id, a, b] of [
      ['rescale', x + f.w * k, y + f.h * k],
      ['rotate', x + (f.w * k) / 2, y - 18],
    ]) {
      const el = $(id);
      el.hidden = disabled || a < 0 || a > surface.clientWidth || b < 0 || b > surface.clientHeight;
      el.style.left = a + 'px';
      el.style.top = b + 'px';
    }
  }
  function paint() {
    if (!drawing || !surface.clientWidth || !surface.clientHeight) return;
    const w = surface.clientWidth,
      h = surface.clientHeight;
    const edge = narrow.matches ? 26 : Math.min(88, w * .085);
    k = zoom * Math.max(0.0001, Math.min((w - edge) / page.w, (h - (narrow.matches ? 12 : 54)) / page.h));
    dx = clamp(dx, -(w + page.w * k) / 2 + 34, (w + page.w * k) / 2 - 34);
    dy = clamp(dy, -(h + page.h * k) / 2 + 34, (h + page.h * k) / 2 - 34);
    left = (w - page.w * k) / 2 + dx;
    top = (h - page.h * k) / 2 + dy;
    Object.assign(drawing.style, {
      width: page.w * k + 'px',
      height: page.h * k + 'px',
      left: left + 'px',
      top: top + 'px',
    });
    $('fit').textContent = Math.round(zoom * 100) + '%';
    $('page-size').title = 'Page setup · ' + page.w + ' × ' + page.h;
    const trial = $('trial-art').firstElementChild;
    if (trial) trial.style.cssText = drawing.style.cssText;
    if (lastBox) handles(lastBox.f, lastBox.disabled);
    else redraw();
  }
  function magnify(factor, x = 0, y = 0) {
    const target = clamp(zoom * factor, 0.2, 32),
      factorUsed = target / zoom;
    dx = x + (dx - x) * factorUsed;
    dy = y + (dy - y) * factorUsed;
    zoom = target;
    paint();
  }
  function fit() {
    zoom = 1;
    dx = dy = 0;
    paint();
  }
  function locate() {
    const f = box();
    fit();
    zoom = clamp(
      0.78 * Math.min(surface.clientWidth / (k * (f.w || 1)), surface.clientHeight / (k * (f.h || 1))),
      0.2,
      32
    );
    dx = (page.w / 2 - f.x - f.w / 2) * k * zoom;
    dy = (page.h / 2 - f.y - f.h / 2) * k * zoom;
    paint();
  }
  $('locate').onclick = locate;
  $('fit').onclick = fit;
  $('zoom-in').onclick = () => magnify(1.25);
  $('zoom-out').onclick = () => magnify(0.8);
  surface.addEventListener(
    'wheel',
    (e) => {
      if (e.target.closest('#quick') || (e.ctrlKey && e.deltaMode !== 0)) return;
      e.preventDefault();
      const r = surface.getBoundingClientRect();
      magnify(
        Math.exp(-clamp(e.deltaY * (e.deltaMode ? 16 : 1) * 0.002, -0.6, 0.6)),
        e.clientX - r.left - r.width / 2,
        e.clientY - r.top - r.height / 2
      );
    },
    { passive: false }
  );
  const pan = (x, y) => {
    dx += x;
    dy += y;
    paint();
  };
  for (const id of ['grid', 'rulers', 'snap']) {
    $(id).setAttribute('aria-pressed', !!prefs[id]);
    $(id).onclick = () => {
      prefs[id] = !prefs[id];
      $(id).setAttribute('aria-pressed', prefs[id]);
      redraw();
      save();
    };
  }
  $('backdrop').onchange = (e) => {
    art.dataset.backdrop = e.target.value;
  };
  new ResizeObserver(paint).observe(surface);
  return {
    layers,
    arrangeTools,
    handles,
    fit,
    pan,
    locate,
    assets,
    compact,
    panning: () => art.classList.contains('hand-tool'),
    scale: () => k,
    snapping: () => !!prefs.snap,
    pinch: (factor, x, y, u, v) => {
      const r = surface.getBoundingClientRect();
      const anchorX = x - r.left - r.width / 2,
        anchorY = y - r.top - r.height / 2;
      const target = clamp(zoom * factor, 0.2, 32);
      dx = anchorX + ((dx - anchorX) * target) / zoom + u;
      dy = anchorY + ((dy - anchorY) * target) / zoom + v;
      zoom = target;
      paint();
    },
    render: (graph, svg) => {
      page = graph;
      drawing = svg;
      arrangeTools();
      paint();
    },
    start: () => {
      body.classList.remove('focused');
      $('focus').setAttribute('aria-pressed', 'false');
      $('graph').scrollTop = 0;
      $('library').hidden = $('focus').hidden = false;
      $('find-layer').value = '';
      compact();
      tool(false);
      lastBox = null;
      fit();
    },
    inspect: () => {
      if (narrow.matches) compact();
      body.classList.remove('focused', 'no-right');
      $('focus').setAttribute('aria-pressed', 'false');
      $('toggle-inspector').setAttribute('aria-expanded', 'true');
    },
  };
}
