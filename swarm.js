// Replay visible layers locally without changing the editable SVG or the export.
const clamp = (v) => Math.min(1, Math.max(0, v));
const ease = (v) => v * v * (3 - 2 * v);
export const artists = [
  ['Mira', '#2456d6'],
  ['Kai', '#c74619'],
  ['Sol', '#007c73'],
  ['Iris', '#8140bd'],
];

function element(tag, cls, text = '') {
  const el = document.createElement(tag);
  el.className = cls;
  el.textContent = text;
  return el;
}

export function drawingCopy(source) {
  const art = source.cloneNode(false);
  art.removeAttribute('style');
  art.removeAttribute('id');
  art.setAttribute('aria-hidden', 'true');
  for (const layer of source.children) {
    if (layer.localName !== 'g' || layer.hasAttribute('data-selection') || layer.hasAttribute('data-ink') ||
        !layer.querySelector('path, text') ||
        layer.getAttribute('display') === 'none' || layer.style.display === 'none') continue;
    const group = layer.cloneNode(true);
    group.removeAttribute('id');
    for (const item of group.querySelectorAll('[id]')) item.removeAttribute('id');
    const key = layer.dataset.key || layer.id;
    if (['ground', 'paper'].includes(key) || layer.getAttribute('ph-role') === 'ground')
      group.dataset.paper = '';
    art.append(group);
  }
  return art;
}

// Divide the large drawings first, then give the shortest queue the next layer.
// Painting order never changes, even if another cursor finishes a foreground layer first.
function assign(art) {
  const team = artists.map(([name, color]) => ({ name, color, tasks: [], total: 0 }));
  const view = art.viewBox.baseVal;
  const tasks = [...art.children].filter((g) => !g.hasAttribute('data-paper')).map((g) => {
    const box = g.getBBox();
    const matrix = g.transform.baseVal.consolidate()?.matrix;
    const center = new DOMPoint(box.x + box.width / 2, box.y + box.height / 2);
    const x = matrix ? center.matrixTransform(matrix).x : center.x;
    const column = Math.min(2, Math.floor(3 * clamp((x - view.x) / view.width)));
    const text = g.querySelector('text');
    const label = g.getAttribute('aria-label') || g.querySelector('title')?.textContent.split(' · ')[0];
    const weight = Math.sqrt(Math.max(box.width, box.height, 1));
    return { g, box, matrix, column, text, label: label || (text ? 'Text' : 'Paths'), weight };
  });
  const shapes = team.slice(0, 3);
  // Keep labels in authored order, including the title before its callouts.
  const labels = tasks.filter((t) => t.text);
  const geometry = tasks.filter((t) => !t.text).sort((a, b) => b.weight - a.weight);
  // Keep separate views on a wide plate under separate pens when possible.
  const byColumn = new Set(geometry.map((task) => task.column)).size === shapes.length;
  for (const task of [...labels, ...geometry]) {
    const owner = team.find((a) => a.name === task.g.dataset.artist);
    const artist = owner || (task.text ? team[3] : byColumn ? shapes[task.column] :
      shapes.reduce((a, b) => (a.total <= b.total ? a : b)));
    artist.tasks.push(task);
    artist.total += task.weight;
  }
  return team.filter((a) => a.total);
}

// Trace an actual path, keeping any authored fill, stroke and alpha at the end.
function trace(path, color) {
  const length = path.getTotalLength();
  const outline = !path.getAttribute('stroke') || path.getAttribute('stroke') === 'none';
  const width = path.ownerSVGElement.viewBox.baseVal.width / 740;
  let last;
  return (t) => {
    if (last?.t === t) return last.tip;
    const tip = length ? path.getPointAtLength(length * t) : path.getBBox();
    last = { t, tip };
    path.style.visibility = t ? '' : 'hidden';
    path.style.strokeDasharray = t === 1 ? '' : t * length + ' ' + (length + 1);
    path.style.fillOpacity = t === 1 ? '' : clamp((t - 0.65) / 0.35);
    if (outline) {
      path.style.stroke = t === 1 ? '' : color;
      path.style.strokeWidth = t === 1 ? '' : width;
    }
    return tip;
  };
}

function caption(group, paths, color) {
  const labels = [...group.querySelectorAll('text')].map((text) => ({ text, box: text.getBBox() }));
  const leader = paths[0]?.getAttribute('d');
  const lines = paths.filter((p) => p.getAttribute('d') === leader).map((p) => trace(p, color));
  const rest = paths.filter((p) => p.getAttribute('d') !== leader);
  return (t) => {
    const cursor = clamp(t / (leader ? 0.36 : 1)) * labels.length;
    const index = Math.min(Math.floor(cursor), labels.length - 1);
    const typed = cursor - index;
    const { box } = labels[index];
    for (const [i, label] of labels.entries()) {
      if (label.progress === clamp(cursor - i)) continue;
      label.progress = clamp(cursor - i);
      label.text.style.visibility = label.progress ? '' : 'hidden';
      label.text.style.clipPath = label.progress === 1 ? '' :
        'inset(-10% ' + (100 - label.progress * 100) + '% -10% -10%) fill-box';
    }
    const u = clamp((t - 0.4) / 0.6);
    for (const p of rest) p.style.visibility = u > 0.96 ? '' : 'hidden';
    let tip;
    for (const line of lines) tip = line(u);
    const x = box.x + typed * box.width, y = box.y + box.height / 2;
    if (!tip || t <= 0.36) return { x, y };
    const blend = ease(clamp((t - 0.36) / 0.04));
    return { x: x + blend * (tip.x - x), y: y + blend * (tip.y - y) };
  };
}

// Repeated motifs such as lipid heads are stored in a single path. Add whole
// subpaths at the pen tip, without cutting through the middle of a motif.
function repeated(path, d) {
  const starts = [...d.matchAll(/M\s*([-+\d.eE]+)[\s,]+([-+\d.eE]+)/g)];
  let count;
  return (t) => {
    const n = Math.floor(starts.length * t);
    if (count !== n) {
      path.setAttribute('d', n === starts.length ? d : d.slice(0, starts[n].index));
      count = n;
    }
    const pos = t * (starts.length - 1);
    const a = starts[Math.floor(pos)], b = starts[Math.ceil(pos)];
    const f = pos % 1;
    if (a && b) return { x: +a[1] + (b[1] - a[1]) * f, y: +a[2] + (b[2] - a[2]) * f };
  };
}

function gesture({ g, box, text }, color) {
  const paths = [...g.querySelectorAll('path')];
  if (text) return caption(g, paths, color);
  const first = paths.shift();
  if (!first) return () => box;
  const outline = trace(first, color);
  if (!paths.length) return outline;
  const { x, y, width: w, height: h } = box;
  const base = first.getBBox();
  const cx = base.x + base.width / 2, cy = base.y + base.height / 2, r = base.width / 2;
  const circular = base.width > w * 0.65 && base.height > h * 0.65 &&
    Math.abs(base.width - base.height) < r * 0.1 && /^M([^MCZ]*C){4}[^MCZ]*Z$/i.test(first.getAttribute('d'));
  const ribbon = w > 2 * h && base.width > w * 0.9 && first.getAttribute('d').endsWith('Z');
  const turn = 2 * Math.PI;
  const start = circular ? first.getPointAtLength(0) : base;
  const angle = Math.atan2(start.y - cy, start.x - cx);
  const marks = paths.map((node) => {
    const b = node.getBBox(), px = b.x + b.width / 2, py = b.y + b.height / 2;
    const d = node.getAttribute('d');
    if ((circular || ribbon) && b.width > 0.5 * w && d.indexOf('M', 1) > 0) return repeated(node, d);
    let at = (px - x) / (w || 1);
    if (circular) {
      const distance = Math.hypot(px - cx, py - cy);
      if (distance > 0.53 * r) at = ((Math.atan2(py - cy, px - cx) - angle) / turn + 1) % 1;
      else at = Math.max(b.width, b.height) > r ? 0 : 0.7 + 0.25 * at;
    }
    let last;
    return (t) => {
      const alpha = clamp((t - at * 0.92) / 0.08);
      if (alpha !== last) node.style.opacity = alpha === 1 ? '' : alpha * (node.getAttribute('opacity') ?? 1);
      last = alpha;
    };
  });
  return (t) => {
    const u = clamp((t - 0.2) / 0.8);
    const tip = outline(clamp(t / 0.2));
    let guide;
    for (const mark of marks) {
      const point = mark(u);
      if (!guide) guide = point;
    }
    if (!u) return tip;
    if (circular) return { x: cx + r * Math.cos(angle + u * turn), y: cy + r * Math.sin(angle + u * turn) };
    if (guide) return guide;
    return { x: x + u * w, y: y + h / 2 };
  };
}

// Mirror a name tag around its tip if the preferred corner is occupied.
export function positionPen(pen, u, v, { width, height, taken }) {
  pen.style.left = u * 100 + '%';
  pen.style.top = v * 100 + '%';
  const x = u * width, y = v * height;
  let best = Infinity;
  let chosen;
  for (const [dx, dy] of [[1, 1], [-1, 1], [1, -1], [-1, -1]]) {
    const cx = x + dx * 36, cy = y + dy * 30;
    const clipped = cx < 26 || cx > width - 26 || cy < 14 || cy > height - 14;
    const hits = taken.filter((p) => Math.abs(p.cx - cx) < 50 && Math.abs(p.cy - cy) < 28);
    const score = (clipped ? 4 : 0) + hits.length;
    if (score < best) {
      chosen = { cx, cy, dx, dy };
      best = score;
    }
    if (!score) break;
  }
  taken.push(chosen);
  pen.classList.toggle('west', chosen.dx < 0);
  pen.classList.toggle('north', chosen.dy < 0);
}

function track(artist, index, art, stage, legend) {
  const pen = element('div', 'swarm-pen');
  pen.setAttribute('aria-hidden', 'true');
  const tag = element('span', '', artist.name);
  pen.append(tag);
  const info = element('div', 'swarm-job');
  const desc = element('span', '');
  info.append(element('b', '', artist.name), desc);
  legend.append(info);
  stage.append(pen);
  for (const item of [pen, info]) item.style.setProperty('--pen', artist.color);
  const { tasks, total } = artist;
  let end = 0;
  for (const job of tasks) {
    job.start = end;
    end += job.weight / total;
    job.end = end;
    const draw = gesture(job, artist.color);
    job.draw = (t) => {
      const tip = draw(t);
      return job.matrix ? DOMPoint.fromPoint(tip).matrixTransform(job.matrix) : tip;
    };
    job.g.style.visibility = 'hidden';
  }
  const view = art.viewBox.baseVal;
  let previous = -1;
  return (time, layout) => {
    const t = clamp((time - 0.024 * index) / 0.91);
    let i = tasks.findIndex((task) => task.end > t);
    if (i < 0 || t === 1) i = tasks.length;
    if (i !== previous) {
      if (tasks[previous]) tasks[previous].finish = tasks[previous].draw(1);
      for (let j = Math.max(0, Math.min(i, previous)); j <= Math.max(i, previous) && j < tasks.length; j++)
        tasks[j].g.style.visibility = j > i ? 'hidden' : '';
      desc.textContent = tasks[i]?.label || 'Done';
      desc.title = desc.textContent;
      previous = i;
    }
    pen.hidden = !t || t === 1;
    if (t === 1) return;
    const job = tasks[i];
    const p = clamp((t - job.start) / (job.end - job.start));
    // Leave a small part of each turn for travel between separate objects.
    const travel = i ? 0.16 : 0;
    let { x, y } = job.draw(clamp((p - travel) / (1 - travel)));
    if (p < travel) {
      const prior = tasks[i - 1];
      const from = prior.finish ??= prior.draw(1);
      const amount = 1 - ease(p / travel);
      x += (from.x - x) * amount;
      y += (from.y - y) * amount;
    }
    const u = clamp((x - view.x) / view.width), v = clamp((y - view.y) / view.height);
    if (t) positionPen(pen, u, v, layout);
    pen.style.opacity = ease(clamp(Math.min(t, 1 - t) * 35));
  };
}

export function swarmPlayer(host, source, autoplay = false) {
  const art = drawingCopy(source);
  const stage = element('div', 'swarm-stage');
  const legend = element('div', 'swarm-team');
  const controls = element('div', 'swarm-controls');
  const play = element('button', 'swarm-play');
  const slider = element('input', 'swarm-seek');
  const counter = element('span', 'swarm-counter');
  const speed = element('select', 'swarm-speed');
  slider.type = 'range';
  slider.min = 0;
  slider.max = 1000;
  slider.setAttribute('aria-label', 'Drawing progress');
  speed.setAttribute('aria-label', 'Playback speed');
  for (const rate of [0.5, 1, 2]) speed.add(new Option(rate + '×', rate));
  speed.value = '1';
  controls.append(play, slider, counter, speed);
  stage.append(art);
  host.append(stage, legend, controls);
  const view = art.viewBox.baseVal;
  stage.style.setProperty('--aspect', view.width / view.height);
  const team = assign(art);
  if (!team.length) {
    controls.remove();
    legend.textContent = 'Show a layer to replay the drawing.';
    return () => {};
  }
  // Captions tend to be close to an edge, so choose their tag positions first.
  const tracks = team.map((a, i) => track(a, i, art, stage, legend)).reverse();
  const duration = Math.min(18, 4 + 0.7 * team.reduce((n, a) => n + a.tasks.length, 0));
  let frame = 0, last = 0, elapsed = 0;
  function paint(seconds) {
    elapsed = Math.min(seconds, duration);
    const t = elapsed / duration;
    const scale = Number(getComputedStyle(stage).getPropertyValue('--pen-scale')) || 1;
    const layout = { width: stage.clientWidth / scale, height: stage.clientHeight / scale, taken: [] };
    for (const draw of tracks) draw(t, layout);
    slider.value = Math.round(t * 1000);
    counter.textContent = elapsed.toFixed(1) + ' / ' + duration.toFixed(1) + ' s';
    slider.setAttribute('aria-valuetext', counter.textContent);
    const action = frame ? 'Pause' : t === 1 ? 'Replay' : 'Play';
    if (action !== play.textContent) play.textContent = action;
  }
  function pause(seconds = elapsed) {
    cancelAnimationFrame(frame);
    frame = 0;
    paint(seconds);
  }
  function tick(now) {
    paint(elapsed + Math.min(100, Math.max(0, now - last)) * Number(speed.value) / 1000);
    last = now;
    if (elapsed === duration) pause();
    else frame = requestAnimationFrame(tick);
  }
  function toggle() {
    if (frame) return pause();
    last = performance.now();
    frame = requestAnimationFrame(tick);
    paint(elapsed === duration ? 0 : elapsed);
  }
  play.onclick = toggle;
  slider.oninput = () => pause(duration * (slider.valueAsNumber / 1000));
  if (autoplay) toggle();
  else paint(duration * 0.79);
  const observer = new ResizeObserver(() => { if (!frame) paint(elapsed); });
  observer.observe(stage);
  return () => {
    observer.disconnect();
    cancelAnimationFrame(frame);
  };
}

// Live cursors trace only the groups produced by their own tool calls.
export function liveStroke(groups, color) {
  const strokes = groups.map((g) => gesture({
    g, box: g.getBBox(), text: g.querySelector('text'),
  }, color));
  return (progress) => {
    const pos = clamp(progress) * strokes.length;
    const at = Math.min(Math.floor(pos), strokes.length - 1);
    let point;
    strokes.forEach((stroke, i) => {
      groups[i].style.visibility = i <= at ? '' : 'hidden';
      const tip = stroke(clamp(pos - i));
      if (i === at) point = tip;
    });
    return point;
  };
}

export function showSwarm(source, live) {
  const dialog = element('dialog', 'swarm');
  dialog.setAttribute('aria-label', 'Cursor swarm');
  const top = element('div', 'swarm-top');
  const close = element('button', 'swarm-close', 'Close');
  top.append(element('strong', '', 'Cursor swarm'), element('span', '', 'Local replay'));
  if (live) {
    const open = element('button', 'swarm-live', live.label);
    open.onclick = () => {
      dialog.close();
      live.open();
    };
    top.append(open);
  }
  top.append(close);
  dialog.append(top);
  document.body.append(dialog);
  dialog.showModal();
  close.onclick = () => dialog.close();
  const motion = matchMedia('(prefers-reduced-motion: no-preference)');
  const stop = swarmPlayer(dialog, source, motion.matches);
  dialog.onclose = () => {
    stop();
    dialog.remove();
  };
}
