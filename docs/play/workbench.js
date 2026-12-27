import { svg } from './drawing.js';
import { launchSource } from './bridge.js';

const $ = (id) => document.getElementById(id);
const glyphs = {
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
  const narrow = matchMedia('(max-width:1080px)');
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
  for (const [side, id, initial, min, max] of [
    ['left', 'library', 230, 174, 335],
    ['right', 'inspector', 308, 260, 406],
  ]) {
    const grip = $(id + '-grip'),
      toggle = $('toggle-' + id),
      name = 'no-' + side;
    const resize = (w) => {
      const target = clamp(Math.round(w), min, max);
      body.style.setProperty('--' + side, target + 'px');
      grip.setAttribute('aria-valuenow', target);
      return target;
    };
    grip.setAttribute('aria-valuemin', min);
    grip.setAttribute('aria-valuemax', max);
    resize(Number.isFinite(prefs[side]) ? prefs[side] : initial);
    function fold(hidden) {
      body.classList.toggle(name, hidden);
      toggle.setAttribute('aria-expanded', !hidden);
    }
    const initialState = () => fold(narrow.matches ? id === 'library' : !!prefs[name]);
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
      if (grip.hasPointerCapture(e.pointerId))
        prefs[side] = resize(side === 'left' ? e.clientX : body.clientWidth - e.clientX);
    };
    grip.onlostpointercapture = save;
    grip.onkeydown = (e) => {
      if (!['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
      e.preventDefault();
      const step = (e.key === 'ArrowRight' ? 12 : -12) * (side === 'right' ? -1 : 1);
      prefs[side] = resize(+grip.getAttribute('aria-valuenow') + step);
      save();
    };
  }
  for (const [page, name] of Object.entries({
    crystals: 'Crystals',
    molecules: 'Molecules',
    chemistry: 'Chemistry',
    sections: 'Sections',
    moire: 'Moiré',
    index: 'Vesicle',
    studies: 'PNG studies',
    gallery: 'Gallery',
  })) {
    for (const id of ['welcome-sources', 'sources']) {
      $(id).append(
        button(name + ' ↗', () => {
          try {
            launchSource(page + '.html', id === 'sources');
          } catch (err) {
            notice(err.message, true);
          }
        })
      );
    }
  }
  function assets(show) {
    $('layers-view').hidden = show;
    $('assets-view').hidden = !show;
    $('show-layers').setAttribute('aria-pressed', !show);
    $('show-assets').setAttribute('aria-pressed', show);
  }
  $('show-layers').onclick = () => assets(false);
  $('show-assets').onclick = () => assets(true);
  $('add-gallery').onclick = () => $('add').click();
  $('new-page').onclick = () => $('blank').click();
  let rows = [],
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
    list.querySelector('p').hidden = count > 0;
  }
  $('find-layer').oninput = filter;
  function layers(items, selection) {
    const refresh =
      states !== items &&
      (!states ||
        states.length !== items.length ||
        items.some((s, i) => {
          const p = states[i];
          return s.layer !== p.layer || s.locked !== p.locked || s.hidden !== p.hidden;
        }));
    if (refresh) {
      const old = list.scrollTop;
      rows = [];
      const result = document.createDocumentFragment();
      for (let i = items.length - 1; i >= 0; i--) {
        const s = items[i],
          l = s.layer;
        if (!l.marks.length) continue;
        const name = l.label || l.id;
        const el = document.createElement('div');
        el.className = 'layer-item' + (s.hidden ? ' muted' : '');
        const pick = button('', (e) => select(i, e.shiftKey));
        pick.className = 'pick';
        const label = document.createElement('span');
        label.textContent = name;
        const sample = document.createElement('i');
        sample.style.backgroundColor = '#' + (l.marks[0].fill || l.marks[0].stroke || '888888');
        pick.append(sample, label);
        pick.title = name + ' · ' + l.id;
        el.append(pick);
        for (const [op, on, off] of [
          ['lock', 'lock', 'unlocked'],
          ['hide', 'hidden', 'show'],
        ]) {
          const flag = op === 'lock' ? s.locked : s.hidden;
          const b = button('', () => action(op, i));
          icon(b, flag ? on : off);
          b.title = (op === 'lock' ? (flag ? 'Unlock' : 'Lock') : flag ? 'Show' : 'Hide') + ' ' + name;
          b.setAttribute('aria-label', b.title);
          el.append(b);
        }
        rows.push({ el, pick, i, text: (name + ' ' + l.id).toLowerCase() });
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
    for (const { el, pick, i } of rows) {
      const active = selection.has(i);
      if (!refresh && active === selected.has(i)) continue;
      el.classList.toggle('chosen', active);
      pick.setAttribute('aria-pressed', active);
    }
    selected = selection;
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
    k = zoom * Math.max(0.0001, Math.min((w - 48) / page.w, (h - 56) / page.h));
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
    $('page-readout').textContent = page.w + ' × ' + page.h;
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
    handles,
    fit,
    pan,
    locate,
    assets,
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
      paint();
    },
    start: () => {
      body.classList.add('editing');
      $('library').hidden = $('focus').hidden = false;
      $('find-layer').value = '';
      assets(false);
      lastBox = null;
      fit();
    },
    inspect: () => {
      body.classList.remove('focused', 'no-right');
      $('focus').setAttribute('aria-pressed', 'false');
      $('toggle-inspector').setAttribute('aria-expanded', 'true');
    },
  };
}
