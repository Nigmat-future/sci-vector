// Match harness/graph.py at the file boundary. The tab has a smaller memory budget than Studio.
const fields = {
  graph: ['format', 'w', 'h', 'title', 'poster', 'layers'],
  layer: ['id', 'role', 'label', 'frame', 'owner', 'source', 'target', 'marks', 'plane'],
  mark: [
    'name', 'box', 'fill', 'stroke', 'width', 'opacity', 'ops', 'text', 'size', 'family', 'bold', 'owner',
  ],
  box: ['x', 'y', 'w', 'h'],
};

function check(ok, message) {
  if (!ok) throw Error(message);
}
function record(value, kind) {
  check(
    value && typeof value === 'object' && !Array.isArray(value) &&
      Object.keys(value).every((key) => fields[kind].includes(key)),
    'Invalid or unsupported ' + kind + ' fields.',
  );
}
export function validText(value) {
  return typeof value === 'string' && value.length <= 65536 &&
    !/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ud800-\udfff\ufffe\uffff]/u.test(value);
}
function strings(item, names) {
  check(names.every((key) => validText(item[key])), 'Invalid or oversized text.');
}
const number = (n, lo, hi) => Number.isFinite(n) && n >= lo && n <= hi;
const coordinate = (n) => number(n, -1e6, 1e6);
const length = (n) => number(n, 0, 2e6);
const colour = (s) => s === null || (typeof s === 'string' && /^[0-9a-fA-F]{6}$/.test(s));

function box(b) {
  record(b, 'box');
  check(coordinate(b.x) && coordinate(b.y) && length(b.w) && length(b.h), 'Invalid box dimensions.');
}
function command(op) {
  if (!Array.isArray(op)) return false;
  const name = op[0];
  const count = name === 'M' || name === 'L' ? 2 : name === 'C' ? 4 : name === 'Z' ? 1 : 0;
  if (!count || op.length !== count) return false;
  for (let i = 1; i < count; i++) {
    if (!Array.isArray(op[i]) || op[i].length !== 2 || !op[i].every(coordinate)) return false;
  }
  return true;
}
function validateMark(mark) {
  record(mark, 'mark');
  box(mark.box);
  const {
    fill, stroke = null, width = 1, opacity = 1, ops = [], text = '', size = 0,
    family = 'sans', bold = false, owner = '',
  } = mark;
  strings({ name: mark.name, text, owner }, ['name', 'text', 'owner']);
  check(colour(fill) && colour(stroke) && length(width) && number(opacity, 0, 1), 'Invalid paint.');
  check(
    length(size) && ['cjk', 'serif', 'sans'].includes(family) && typeof bold === 'boolean',
    'Invalid font settings.',
  );
  check(Array.isArray(ops), 'Invalid path.');
  if (text) {
    check(!ops.length && fill && size > 0 && size <= 10000, 'Invalid live text.');
  } else {
    check((fill || stroke) && ops[0]?.[0] === 'M' && ops.every(command), 'Invalid path commands.');
  }
}
export function validateGraph(data) {
  record(data, 'graph');
  check(data.format === 'sci-vector.graph/1', 'Choose a Sci Vector graph.json (sci-vector.graph/1).');
  const { w, h, poster = false, layers } = data;
  strings(data, ['title']);
  check(
    typeof poster === 'boolean' &&
      [w, h].every((n) => Number.isInteger(n) && number(n, 1, 32768)) &&
      w * h <= 60_000_000,
    'Invalid page dimensions or poster setting.',
  );
  check(Array.isArray(layers) && layers.length <= 4000, 'Expected up to 4,000 layers.');
  const ids = new Set();
  let marks = 0, commands = 0;
  for (const layer of layers) {
    record(layer, 'layer');
    const { id, owner = '', source = '', target = '', plane = 0 } = layer;
    check(
      typeof id === 'string' && /^[a-zA-Z][a-zA-Z0-9_-]{0,159}$/.test(id) && !ids.has(id),
      'Each layer needs a unique, valid ID.',
    );
    ids.add(id);
    strings(layer, ['role', 'label']);
    strings({ owner, source, target }, ['owner', 'source', 'target']);
    check(Number.isSafeInteger(plane) && Array.isArray(layer.marks), 'Invalid layer.');
    box(layer.frame);
    marks += layer.marks.length;
    check(marks <= 30000, 'Use Studio for more than 30,000 marks.');
    for (const mark of layer.marks) {
      if (Array.isArray(mark?.ops)) commands += mark.ops.length;
      check(commands <= 500000, 'Use Studio for more than 500,000 path commands.');
      validateMark(mark);
    }
  }
  check(marks, 'This graph has no shapes or live text to edit.');
  return data;
}

export async function readGraph(file) {
  check(file.size <= 32 * 1024 * 1024, 'Use Studio for files larger than 32 MiB.');
  let data;
  try {
    const bytes = await file.arrayBuffer();
    data = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes));
  } catch {
    throw Error('Could not read UTF-8 JSON. Choose a saved graph.json.');
  }
  return validateGraph(data);
}

// Keep authored coordinates untouched during editing. Bake each translation once on export.
export function translated({ layer, x, y }) {
  if (!x && !y) return layer;
  const move = (b) => ({ ...b, x: b.x + x, y: b.y + y });
  const marks = layer.marks.map((m) => {
    const next = { ...m, box: move(m.box) };
    if (m.ops) next.ops = m.ops.map(([op, ...points]) => [op, ...points.map(([a, b]) => [a + x, b + y])]);
    return next;
  });
  return { ...layer, frame: move(layer.frame), marks };
}

// The shared SVG renderer expects explicit paint defaults. Keep the user's JSON intact.
export function forDisplay(data) {
  return {
    ...data,
    layers: data.layers.map((layer) => ({
      ...layer,
      marks: layer.marks.map((m) => ({ width: 1, opacity: 1, ...m })),
    })),
  };
}
