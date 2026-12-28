import { extent, frame } from './arrange.js';
import { guideTargets, magnets, transformSelection } from './geometry.js';
import { center } from './drawing.js';
import { translated } from './import-graph.js';
import { preview } from './projects.js';

const $ = (id) => document.getElementById(id);
const paper = (l) =>
  !l || l.role === 'background' || l.role === 'ground' || ['paper', 'ground'].includes(l.id);

// Keep the SVG as the authority. When moving one dense illustration, cache
// its three paint planes at screen resolution until the gesture ends.
function dragPreview({ drawing, states, nodes, selection, page, outline }, scale, copy) {
  const ids = [...selection],
    first = Math.min(...ids),
    last = Math.max(...ids);
  if (last - first + 1 !== ids.length || states.reduce((n, s) => n + s.layer.marks.length, 0) < 250)
    return null;
  const w = page.w * scale,
    h = page.h * scale;
  if (w * h > 3000000 || Math.max(w, h) > 4096) return null;
  const { x, y, width: bw, height: bh } = outline.getBBox();
  if (x < 0 || y < 0 || x + bw > page.w || y + bh > page.h || bw <= 0 || bh <= 0) return null;
  const ratio = Math.min(devicePixelRatio || 1, Math.sqrt(3000000 / (w * h)), 2);
  const host = document.createElement('div');
  host.className = 'drag-preview';
  host.setAttribute('aria-hidden', 'true');
  const { left, top, width, height } = drawing.style;
  Object.assign(host.style, { left, top, width, height });
  const visible = states.map((s, i) => (nodes[i].getAttribute('display') === 'none' ? null : translated(s)));
  function plane(items) {
    const layers = items.filter(Boolean);
    if (!layers.length) return;
    const surface = preview(
      { graph: { ...page, layers }, meta: {} },
      Math.ceil(w * ratio),
      Math.ceil(h * ratio)
    );
    host.append(surface);
    return surface;
  }
  plane(copy ? visible : visible.slice(0, first));
  const source = plane(visible.slice(first, last + 1));
  if (!source) return null;
  const bounds = {
    left: x * scale + 'px',
    top: y * scale + 'px',
    width: bw * scale + 'px',
    height: bh * scale + 'px',
  };
  const moving = document.createElement('canvas');
  moving.width = Math.ceil(bw * scale * ratio);
  moving.height = Math.ceil(bh * scale * ratio);
  const sx = source.width / page.w,
    sy = source.height / page.h;
  moving
    .getContext('2d')
    .drawImage(source, x * sx, y * sy, bw * sx, bh * sy, 0, 0, moving.width, moving.height);
  Object.assign(moving.style, bounds);
  source.replaceWith(moving);
  if (!copy) plane(visible.slice(last + 1));
  const box = document.createElement('div');
  Object.assign(box.style, bounds);
  host.append(box);
  drawing.after(host);
  drawing.classList.add('cached');
  return {
    move(x, y) {
      moving.style.transform = box.style.transform = 'translate(' + x * scale + 'px,' + y * scale + 'px)';
    },
    close() {
      host.remove();
      drawing.classList.remove('cached');
    },
  };
}

export function gestures({ read, view, select, action, place, move, offset, change, notice, blocked, edit, revise }) {
  let drag,
    space = false;
  const art = $('art'),
    menu = $('quick');
  // A cached plane is valid only for the viewport in which it was drawn.
  const releasePreview = () => {
    if (drag?.preview) {
      drag.preview.close();
      drag.preview = null;
    }
  };
  window.addEventListener('resize', releasePreview);
  $('board').addEventListener('wheel', releasePreview, { passive: true });
  const point = (e) =>
    new DOMPoint(e.clientX, e.clientY).matrixTransform(read().drawing.getScreenCTM().inverse());
  const getIndex = (e) => {
    const g = e.target.closest('g[data-index]');
    return g ? Number(g.dataset.index) : null;
  };
  function start(e) {
    if (!e.isPrimary || drag || !(e.button === 0 || e.button === 1)) return;
    const { states, selection, page, multi } = read();
    const pan = space || view.panning() || e.button === 1;
    const index = getIndex(e);
    const blank = paper(states[index]?.layer);
    const additive = e.shiftKey || multi;
    art.focus({ preventScroll: true });
    if (!pan && !blank) {
      if (additive) return select(index, true);
      if (!selection.has(index)) select(index);
      if (blocked()) return;
    }
    art.setPointerCapture(e.pointerId);
    art.classList.add('moving');
    const picked = read().selection;
    drag = {
      id: e.pointerId,
      start: point(e),
      next: [0, 0],
      pan,
      blank,
      additive,
      copy: e.altKey,
      last: [e.clientX, e.clientY],
      box: extent([...picked].map((i) => states[i])),
    };
    if (!pan && !blank && view.snapping()) {
      drag.targets = guideTargets(
        page,
        states,
        picked,
        new Set(states.filter((s) => s.hidden).map((s) => s.layer.id))
      );
    }
    notice();
  }
  function update(e) {
    if (!drag || drag.id !== e.pointerId) return;
    if (drag.pan) {
      view.pan(e.clientX - drag.last[0], e.clientY - drag.last[1]);
      drag.last = [e.clientX, e.clientY];
      return;
    }
    const { x, y } = point(e);
    const dx = x - drag.start.x,
      dy = y - drag.start.y;
    if (drag.blank) {
      drag.area = {
        x: Math.min(x, drag.start.x),
        y: Math.min(y, drag.start.y),
        width: Math.abs(dx),
        height: Math.abs(dy),
      };
      for (const [key, value] of Object.entries(drag.area)) read().outline.setAttribute(key, value);
      read().outline.removeAttribute('display');
      view.handles(drag.box, true);
      return;
    }
    let [u, v] = offset(dx, dy, drag.box),
      guides = [];
    if (drag.targets && !e.ctrlKey) {
      const snap = magnets(drag.box, u, v, drag.targets, 5 / view.scale());
      const { w, h } = read().page,
        f = drag.box;
      if (f.x + snap.offset[0] >= 0 && f.x + f.w + snap.offset[0] <= w) {
        u = snap.offset[0];
        guides[0] = snap.guides[0];
      }
      if (f.y + snap.offset[1] >= 0 && f.y + f.h + snap.offset[1] <= h) {
        v = snap.offset[1];
        guides[1] = snap.guides[1];
      }
    }
    drag.next = [u, v];
    if (drag.preview === undefined && (u || v)) {
      try {
        drag.preview = dragPreview(read(), view.scale(), drag.copy);
      } catch {
        drag.preview = null;
      } // Native drawing also works with canvas storage disabled.
    }
    drag.preview?.move(u, v);
    place(u, v, guides, drag.box);
  }
  function schedule(e) {
    if (!drag || drag.id !== e.pointerId || drag.handle) return;
    const active = drag;
    active.pending = e;
    active.frame ??= requestAnimationFrame(() => {
      active.frame = null;
      if (active !== drag) return;
      update(active.pending);
      active.pending = null;
    });
  }
  function end(e) {
    if (!drag || drag.id !== e.pointerId || drag.handle) return;
    if (drag.pending && e.type === 'pointerup') update(drag.pending);
    art.classList.remove('moving');
    drag.preview?.close();
    const { next, blank, area, additive, pan, copy } = drag;
    drag = null;
    if (pan || e.type !== 'pointerup') return place();
    if (!blank) {
      if (copy && (next[0] || next[1])) {
        place();
        action('duplicate', null, next);
      } else move(next);
      return;
    }
    if (!area) return place();
    const { states, selection, nodes } = read();
    const set = new Set(additive ? selection : []);
    states.forEach((s, i) => {
      if (
        !s.layer.marks.length ||
        paper(s.layer) ||
        s.locked ||
        s.hidden ||
        nodes[i].getAttribute('display') === 'none'
      )
        return;
      const f = frame(s);
      if (
        f.x >= area.x &&
        f.y >= area.y &&
        f.x + f.w <= area.x + area.width &&
        f.y + f.h <= area.y + area.height
      )
        set.add(i);
    });
    if (set.size) select([...set][0], false, [...set]);
    else {
      place();
      notice('Draw around the entire layer to select it.');
    }
  }
  const touches = new Map();
  let pinching = false;
  function span() {
    const [a, b] = touches.values();
    return [
      (a.clientX + b.clientX) / 2,
      (a.clientY + b.clientY) / 2,
      Math.max(1, Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY)),
    ];
  }
  art.onpointerdown = (e) => {
    if (e.pointerType === 'touch' && !drag?.handle) {
      touches.set(e.pointerId, e);
      art.setPointerCapture(e.pointerId);
      if (touches.size > 1) {
        pinching = true;
        drag?.preview?.close();
        drag = null;
        place();
        return;
      }
    }
    if (!pinching) start(e);
  };
  art.onpointermove = (e) => {
    if (!touches.has(e.pointerId)) return schedule(e);
    if (touches.size === 2) {
      const [x, y, d] = span();
      touches.set(e.pointerId, e);
      const [u, v, next] = span();
      view.pinch(next / d, x, y, u - x, v - y);
    } else {
      touches.set(e.pointerId, e);
      if (!pinching) schedule(e);
    }
  };
  art.onpointerup =
    art.onpointercancel =
    art.onlostpointercapture =
      (e) => {
        touches.delete(e.pointerId);
        if (!touches.size && pinching) {
          pinching = false;
          art.classList.remove('moving');
        }
        end(e);
      };
  function transform(k, degrees, pivot) {
    const { page, states, selection } = read();
    try {
      if (blocked()) return;
      const next = transformSelection(page, states, selection, k, degrees, pivot);
      change(next, degrees ? 'Rotated. Live text stays upright.' : 'Selection resized.');
    } catch (error) {
      place();
      notice(error.message, true);
    }
  }
  for (const id of ['rescale', 'rotate']) {
    const handle = $(id),
      rotate = id === 'rotate';
    handle.onpointerdown = (e) => {
      if (!e.isPrimary || e.button !== 0 || drag || blocked()) return;
      const { selection, states } = read(),
        f = extent([...selection].map((i) => states[i]));
      const pivot = rotate ? center(f) : [f.x, f.y];
      drag = { id: e.pointerId, handle, start: point(e), pivot, k: 1, degrees: 0 };
      handle.setPointerCapture(e.pointerId);
    };
    handle.onpointermove = (e) => {
      if (drag?.handle !== handle || drag.id !== e.pointerId) return;
      const { selection, states, nodes, outline } = read();
      const [x, y] = drag.pivot,
        p = point(e),
        a = drag.start;
      if (rotate) {
        let degrees = ((Math.atan2(p.y - y, p.x - x) - Math.atan2(a.y - y, a.x - x)) * 180) / Math.PI;
        drag.degrees = e.shiftKey ? Math.round(degrees / 15) * 15 : Math.round(degrees * 10) / 10;
      } else
        drag.k = Math.max(
          0.02,
          Math.min(50, Math.hypot(p.x - x, p.y - y) / Math.max(0.001, Math.hypot(a.x - x, a.y - y)))
        );
      const t =
        'translate(' +
        x +
        ' ' +
        y +
        ') rotate(' +
        drag.degrees +
        ') scale(' +
        drag.k +
        ') translate(' +
        -x +
        ' ' +
        -y +
        ')';
      for (const i of selection)
        nodes[i].setAttribute('transform', t + ' translate(' + states[i].x + ' ' + states[i].y + ')');
      outline.setAttribute('transform', t);
      notice(
        rotate ? drag.degrees + '° · Live text stays upright on release.' : Math.round(drag.k * 100) + '%'
      );
    };
    handle.onpointerup =
      handle.onpointercancel =
      handle.onlostpointercapture =
        (e) => {
          if (drag?.handle !== handle || drag.id !== e.pointerId) return;
          const { k, degrees, pivot } = drag;
          drag = null;
          read().outline.removeAttribute('transform');
          place();
          if (e.type === 'pointerup' && (degrees || k !== 1)) transform(k, degrees, pivot);
        };
    handle.onkeydown = (e) => {
      if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(e.key)) return;
      e.preventDefault();
      e.stopPropagation();
      const direction = ['ArrowRight', 'ArrowUp'].includes(e.key) ? 1 : -1;
      transform(rotate ? 1 : 1 + direction * 0.05, rotate ? direction * (e.shiftKey ? 15 : 1) : 0);
    };
  }
  art.ondblclick = (e) => {
    // Pointer capture retargets a double click to the drawing surface.
    const target = document.elementFromPoint(e.clientX, e.clientY);
    if (!target || !art.contains(target)) return;
    const i = getIndex({ target });
    if (i == null) return;
    const n = [...read().nodes[i].children].indexOf(target);
    if (read().states[i].layer.marks[n]?.text) edit(i, n);
    else {
      select(i);
      view.locate();
    }
  };
  art.oncontextmenu = (e) => {
    e.preventDefault();
    if (drag) return;
    const i = getIndex(e);
    if (i !== null && !read().selection.has(i)) select(i);
    const { states, selection } = read(),
      r = $('board').getBoundingClientRect();
    menu.hidden = false;
    menu.querySelector('[data-action=lock]').textContent = [...selection].every((j) => states[j].locked)
      ? 'Unlock'
      : 'Lock';
    menu.querySelector('[data-action=hide]').textContent = [...selection].every((j) => states[j].hidden)
      ? 'Show'
      : 'Hide';
    menu.style.left = Math.max(0, Math.min(e.clientX - r.left, r.width - menu.offsetWidth)) + 'px';
    menu.style.top = Math.max(0, Math.min(e.clientY - r.top, r.height - menu.offsetHeight)) + 'px';
    menu.querySelector('button').focus({ preventScroll: true });
  };
  menu.onclick = (e) => {
    if (e.target.dataset.action) {
      menu.hidden = true;
      art.focus({ preventScroll: true });
      action(e.target.dataset.action);
    }
  };
  menu.onkeydown = (e) => {
    const buttons = [...menu.querySelectorAll('button')];
    const i = buttons.indexOf(e.target),
      n = buttons.length;
    const next = { ArrowDown: (i + 1) % n, ArrowUp: (i + n - 1) % n, Home: 0, End: n - 1 }[e.key];
    if (next !== undefined) {
      e.preventDefault();
      buttons[next].focus();
    } else if (e.key === 'Escape' || e.key === 'Tab') {
      e.preventDefault();
      menu.hidden = true;
      art.focus({ preventScroll: true });
    }
  };
  document.addEventListener(
    'pointerdown',
    (e) => {
      if (!menu.contains(e.target)) menu.hidden = true;
    },
    true
  );
  document.addEventListener('keydown', (e) => {
    if (!document.body.classList.contains('editing') || !read().page ||
        e.defaultPrevented || e.isComposing || document.querySelector('dialog[open], :popover-open')) return;
    if (e.target.closest('input,textarea,select,[contenteditable=true]')) return;
    if (e.key === 'Escape') {
      menu.hidden = true;
      if (drag) {
        const owner = drag.handle || art,
          id = drag.id;
        if (owner.hasPointerCapture(id)) owner.releasePointerCapture(id);
        drag.preview?.close();
        drag = null;
        art.classList.remove('moving');
        read().outline.removeAttribute('transform');
        place();
      } else action('escape');
      return;
    }
    if (drag || pinching) return;
    const key = e.key.toLowerCase();
    if (e.ctrlKey || e.metaKey) {
      if (key === 'a') {
        e.preventDefault();
        const { states, nodes } = read();
        const ids = states.flatMap((s, i) =>
          s.layer.marks.length &&
          !s.locked &&
          !s.hidden &&
          (!paper(s.layer) || s.batch || s.study) &&
          nodes[i].getAttribute('display') !== 'none'
            ? [i]
            : []
        );
        if (ids.length) select(ids[0], false, ids);
        return;
      }
      const op = {
        z: e.shiftKey ? 'redo' : 'undo',
        y: 'redo',
        d: 'duplicate',
        g: e.shiftKey ? 'ungroup' : 'merge',
      }[key];
      if (op) {
        e.preventDefault();
        action(op);
      }
      return;
    }
    if (key === ' ' && !e.target.closest('button,a')) {
      space = true;
      art.classList.add('pan');
      e.preventDefault();
      return;
    }
    if (key === '0') view.fit();
    if (key === '/' && !document.body.classList.contains('focused')) {
      e.preventDefault();
      if (document.body.classList.contains('no-left')) $('toggle-library').click();
      view.assets(false);
      $('find-layer').focus();
      return;
    }
    if (key === 'i') action('isolate');
    if (key === 'f') $('focus').click();
    if (key === 'delete' || key === 'backspace') {
      e.preventDefault();
      action('remove');
    }
    const dir = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (!dir) return;
    e.preventDefault();
    const d = e.shiftKey ? 10 : 1;
    if (!blocked()) move(offset(d * dir[0], d * dir[1]));
  });
  const release = () => {
    space = false;
    art.classList.remove('pan');
  };
  window.addEventListener('keyup', (e) => {
    if (e.key === ' ') release();
  });
  window.addEventListener('blur', release);
  return () => !!drag || pinching;
}
