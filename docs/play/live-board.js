// The shared canvas while agents draw. Every cursor movement comes from a recorded
// tool call. The same clock drives a live session and a replay of its log.
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const ease = (v) => v * v * (3 - 2 * v);

export function element(tag, cls = '', text = '') {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== '') el.textContent = text;
  return el;
}

// Golden-angle hues keep neighbours in the roster apart at any team size.
export const agentColor = (i) => 'oklch(0.76 0.15 ' + Math.round((28 + i * 137.508) % 360) + ')';

const families = {
  sans: 'Arial, "Liberation Sans", sans-serif',
  serif: 'Georgia, "Liberation Serif", serif',
  cjk: '"Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", sans-serif',
};

function paint(ctx, m) {
  ctx.globalAlpha = m.opacity;
  if (m.text) {
    ctx.fillStyle = '#' + m.fill;
    ctx.textAlign = 'center';
    ctx.font = (m.bold ? '700 ' : '400 ') + m.size + 'px ' + families[m.family];
    ctx.fillText(m.text, m.x, m.y);
    return;
  }
  m.path ??= new Path2D(m.d);
  if (m.fill) {
    ctx.fillStyle = '#' + m.fill;
    ctx.fill(m.path);
  }
  if (m.stroke) {
    ctx.strokeStyle = '#' + m.stroke;
    ctx.lineWidth = m.width;
    ctx.lineCap = ctx.lineJoin = 'round';
    ctx.stroke(m.path);
  }
}

// Bounds from the control points, which always enclose the curve.
function extent(m) {
  if (m.box) return m.box;
  if (m.text) {
    const half = m.text.length * m.size * 0.62;
    return (m.box = [m.x - half, m.y - m.size * 1.2, m.x + half, m.y + m.size * 0.5]);
  }
  const n = m.d.match(/-?[\d.]+/g);
  const box = [Infinity, Infinity, -Infinity, -Infinity];
  for (let i = 0; i + 1 < n.length; i += 2) {
    const x = +n[i], y = +n[i + 1];
    if (x < box[0]) box[0] = x;
    if (x > box[2]) box[2] = x;
    if (y < box[1]) box[1] = y;
    if (y > box[3]) box[3] = y;
  }
  const pad = (m.stroke ? m.width / 2 : 0) + 1;
  return (m.box = [box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad]);
}

// One bitmap for each named layer, only as large as its artwork. The board
// combines them, so the page itself holds a single canvas for any team size.
class Sheet {
  constructor(board, z, order) {
    this.board = board;
    this.marks = new Map();
    this.canvas = null;
    this.box = null;
    this.order = order;
    this.stack(z);
    board.stackOrder.push(this);
  }
  stack(z) {
    this.level = z * 1000 + this.order;
    this.board.sorted = false;
    if (this.box) this.board.soil(this.box);
  }
  cover(boxes) {
    const { w, h, scale } = this.board;
    let [a, b, c, d] = this.box || [Infinity, Infinity, -Infinity, -Infinity];
    for (const m of boxes) {
      a = Math.min(a, m[0]); b = Math.min(b, m[1]); c = Math.max(c, m[2]); d = Math.max(d, m[3]);
    }
    const grid = 80;
    a = clamp(Math.floor(a / grid) * grid, 0, w); b = clamp(Math.floor(b / grid) * grid, 0, h);
    c = clamp(Math.ceil(c / grid) * grid, 0, w); d = clamp(Math.ceil(d / grid) * grid, 0, h);
    const old = this.box;
    if (old && old.every((v, i) => v === [a, b, c, d][i])) return;
    const keep = this.canvas;
    const next = element('canvas');
    next.width = Math.max(1, Math.ceil((c - a) * scale));
    next.height = Math.max(1, Math.ceil((d - b) * scale));
    this.ctx = next.getContext('2d');
    if (keep) this.ctx.drawImage(keep, Math.round((old[0] - a) * scale), Math.round((old[1] - b) * scale));
    this.ctx.setTransform(scale, 0, 0, scale, -a * scale, -b * scale);
    this.canvas = next;
    this.box = [a, b, c, d];
  }
  add(marks) {
    this.cover(marks.map(extent));
    for (const m of marks) {
      this.marks.set(m.id, m);
      paint(this.ctx, m);
      this.board.soil(m.box);
    }
  }
  redraw() {
    if (!this.box) return;
    const { scale } = this.board;
    this.cover([...this.marks.values()].map(extent));
    this.ctx.setTransform(1, 0, 0, 1, 0, 0);
    this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    this.ctx.setTransform(scale, 0, 0, scale, -this.box[0] * scale, -this.box[1] * scale);
    for (const m of this.marks.values()) paint(this.ctx, m);
    this.board.soil(this.box);
  }
}

export class Board {
  constructor(stage, { w, h, names, base, onevent }) {
    Object.assign(this, { stage, w, h, base, onevent });
    this.names = names;
    this.pens = new Map(names.map((name, i) => {
      const el = element('div', 'live-pen');
      el.style.setProperty('--pen', agentColor(i));
      el.append(element('span', '', name));
      el.hidden = true;
      return [name, { el, tag: el.firstChild, tip: null, state: 'waiting', until: 0 }];
    }));
    this.reset();
  }
  reset() {
    this.stage.replaceChildren();
    if (this.base) {
      this.base.classList.add('live-base');
      this.stage.append(this.base);
    }
    this.sheets = new Map();
    this.stackOrder = [];
    this.sorted = true;
    this.dirty = [];
    this.active = new Map();
    this.next = 0;
    this.count = 0;
    this.started = false;
    for (const [name, pen] of this.pens) {
      pen.tip = null;
      pen.state = 'waiting';
      pen.until = 0;
      pen.el.hidden = true;
      pen.tag.textContent = name;
      this.stage.append(pen.el);
    }
    this.measure();
  }
  measure() {
    // A steady resolution avoids redrawing every layer while the window changes size.
    const px = Math.max(this.stage.clientWidth || 0, 960) * Math.min(2, devicePixelRatio || 1);
    this.scale = Math.min(1.5, Math.max(0.5, Math.ceil(px / this.w * 20) / 20));
    const view = element('canvas', 'live-art');
    view.width = Math.ceil(this.w * this.scale);
    view.height = Math.ceil(this.h * this.scale);
    this.view = view.getContext('2d');
    this.stage.insertBefore(view, this.pens.values().next().value.el);
  }
  soil(box) {
    this.dirty.push(box);
  }
  // Recombine only the parts of the picture that changed in this frame.
  combine() {
    if (!this.dirty.length) return;
    if (!this.sorted) this.stackOrder.sort((a, b) => a.level - b.level);
    this.sorted = true;
    const { scale: k, view } = this, { width, height } = view.canvas;
    const areas = [];
    for (const [a, b, c, d] of this.dirty) {
      let r = [Math.max(0, Math.floor(a * k)), Math.max(0, Math.floor(b * k)),
        Math.min(width, Math.ceil(c * k)), Math.min(height, Math.ceil(d * k))];
      if (r[0] >= r[2] || r[1] >= r[3]) continue;
      // Join areas that overlap, which also covers marks from the same stroke.
      for (let i = areas.length - 1; i >= 0; i--) {
        const o = areas[i];
        if (o[0] <= r[2] && o[2] >= r[0] && o[1] <= r[3] && o[3] >= r[1]) {
          r = [Math.min(o[0], r[0]), Math.min(o[1], r[1]), Math.max(o[2], r[2]), Math.max(o[3], r[3])];
          areas.splice(i, 1);
        }
      }
      areas.push(r);
    }
    this.dirty = [];
    for (const [x0, y0, x1, y1] of areas) {
      view.clearRect(x0, y0, x1 - x0, y1 - y0);
      for (const { canvas, box } of this.stackOrder) {
        if (!canvas) continue;
        const ox = Math.round(box[0] * k), oy = Math.round(box[1] * k);
        const a = Math.max(x0, ox), b = Math.max(y0, oy);
        const c = Math.min(x1, ox + canvas.width), d = Math.min(y1, oy + canvas.height);
        if (a < c && b < d) view.drawImage(canvas, a - ox, b - oy, c - a, d - b, a, b, c - a, d - b);
      }
    }
  }
  sheet(e) {
    let found = this.sheets.get(e.layer);
    if (!found) this.sheets.set(e.layer, (found = new Sheet(this, e.z, e.order)));
    return found;
  }

  // Bring the picture to one moment of the session clock.
  advance(events, now) {
    while (this.next < events.length && events[this.next].t <= now) this.take(events[this.next++], now);
    for (const job of this.active.values()) this.step(job, now);
    this.combine();
    for (const [name, pen] of this.pens) {
      if (pen.until && now > pen.until) {
        pen.until = 0;
        pen.el.classList.remove('saying');
        pen.tag.textContent = name;
        if (pen.tip) this.place(pen, ...pen.tip);
      }
    }
  }
  take(e, now) {
    const pen = this.pens.get(e.agent);
    if (e.kind === 'state' && pen) {
      pen.state = e.state;
      pen.el.dataset.state = e.state;
    } else if (e.pen && pen) {
      const last = this.active.get(e.agent);
      if (last) this.finish(last);
      const job = { e, pen, from: pen.tip || e.pen[0], baked: 0 };
      this.active.set(e.agent, job);
      pen.el.hidden = false;
      if (e.kind === 'draw') this.count += e.marks?.length || 0;
      if (e.removed) this.count -= e.removed.length;
      if (now >= e.t + e.travel + e.seconds) this.finish(job);
    } else if (e.kind === 'look' && e.region && now - e.t < 1.2) {
      this.finder(e);
    } else if (e.kind === 'say' && pen && now - e.t < 6) {
      pen.tag.replaceChildren(element('b', '', e.agent), e.text);
      pen.el.classList.add('saying');
      pen.until = e.t + 6;
      if (pen.tip) this.place(pen, ...pen.tip);
    } else if (e.kind === 'end') {
      for (const p of this.pens.values()) p.el.hidden = true;
    }
    if (e.kind === 'state' && ['done', 'failed', 'stopped'].includes(e.state)) {
      const job = this.active.get(e.agent);
      if (job) this.finish(job);
      pen.el.hidden = true;
    }
    this.onevent?.(e);
  }
  finder({ region: [x, y, w, h], agent }) {
    const box = element('div', 'live-finder');
    box.style.setProperty('--pen', this.pens.get(agent).el.style.getPropertyValue('--pen'));
    Object.assign(box.style, {
      left: x / this.w * 100 + '%', top: y / this.h * 100 + '%',
      width: w / this.w * 100 + '%', height: h / this.h * 100 + '%',
    });
    box.onanimationend = () => box.remove();
    this.stage.append(box);
  }
  place(pen, x, y) {
    pen.tip = [x, y];
    const px = x / this.w, py = y / this.h;
    pen.el.style.left = px * 100 + '%';
    pen.el.style.top = py * 100 + '%';
    pen.el.classList.toggle('west', px > (pen.until ? 0.8 : 0.94));
    pen.el.classList.toggle('north', py > (pen.until ? 0.9 : 0.96));
  }
  step(job, now) {
    const { e, pen } = job;
    const u = now - e.t;
    if (u < e.travel) {
      const k = ease(clamp(u / e.travel));
      this.place(pen, job.from[0] + (e.pen[0][0] - job.from[0]) * k, job.from[1] + (e.pen[0][1] - job.from[1]) * k);
      return;
    }
    const p = clamp((u - e.travel) / e.seconds);
    const at = p * (e.pen.length - 1), i = Math.floor(at), f = at - i;
    const a = e.pen[i], b = e.pen[Math.min(i + 1, e.pen.length - 1)];
    this.place(pen, a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f);
    if (e.kind === 'draw') {
      if (e.marks.length > 1) {
        const upto = Math.floor(p * e.marks.length);
        if (upto > job.baked) this.sheet(e).add(e.marks.slice(job.baked, upto));
        job.baked = Math.max(job.baked, upto);
      } else this.reveal(job, p, i, f);
    }
    if (p === 1) this.finish(job);
  }
  // A single shape follows the pen: its contour first, then its colour.
  reveal(job, p, i, f) {
    const { e } = job, m = e.marks[0];
    if (!job.ghost) {
      job.ghost = new Sheet(this, e.z, e.order + 0.5);
      job.ghost.cover([extent(m), ...e.pen.map(([x, y]) => [x - 4, y - 4, x + 4, y + 4])]);
    }
    const { ctx } = job.ghost, { scale } = this, [ox, oy] = job.ghost.box;
    this.soil(job.ghost.box);
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalCompositeOperation = 'source-over';
    ctx.clearRect(0, 0, job.ghost.canvas.width, job.ghost.canvas.height);
    ctx.setTransform(scale, 0, 0, scale, -ox * scale, -oy * scale);
    const trail = new Path2D();
    trail.moveTo(...e.pen[0]);
    for (let k = 1; k <= i; k++) trail.lineTo(...e.pen[k]);
    trail.lineTo(...job.pen.tip);
    if (e.tool === 'stroke' || e.tool === 'text') {
      paint(ctx, m);
      ctx.globalAlpha = 1;
      ctx.globalCompositeOperation = 'destination-in';
      const [x0, y0, x1, y1] = m.box;
      ctx.lineWidth = e.tool === 'text' ? m.size * 3 : Math.min(x1 - x0, y1 - y0, 160) + 60;
      ctx.lineCap = 'butt';
      ctx.stroke(trail);
      return;
    }
    if (p > 0.55) {
      paint(ctx, { ...m, opacity: m.opacity * ease((p - 0.55) / 0.45) });
    }
    ctx.globalAlpha = 1 - ease(clamp((p - 0.7) / 0.3));
    ctx.strokeStyle = job.color ??= getComputedStyle(job.pen.el).getPropertyValue('--pen');
    ctx.lineWidth = this.w / 700;
    ctx.lineJoin = 'round';
    ctx.stroke(trail);
  }
  finish(job) {
    const { e, pen } = job;
    if (this.active.get(e.agent) === job) this.active.delete(e.agent);
    if (job.ghost) {
      this.stackOrder.splice(this.stackOrder.indexOf(job.ghost), 1);
      this.soil(job.ghost.box);
    }
    if (e.kind === 'draw') this.sheet(e).add(e.marks.slice(job.baked));
    else if (e.kind === 'change') this.change(e);
    this.place(pen, ...e.pen.at(-1));
  }
  change(e) {
    if (e.layers) {
      for (const [id, z] of Object.entries(e.layers)) this.sheets.get(id)?.stack(z);
      return;
    }
    const gone = new Set(e.removed), fresh = new Map((e.marks || []).map((m) => [m.id, m]));
    for (const s of this.sheets.values()) {
      let hit = false;
      for (const id of [...s.marks.keys()]) {
        if (gone.has(id)) hit = s.marks.delete(id);
        else if (fresh.has(id)) {
          s.marks.set(id, { ...fresh.get(id) });
          hit = true;
        }
      }
      if (hit) s.redraw();
    }
  }
}
