// Read a returned PowerPoint file in this tab. Only slides that carry Sci Vector
// tags are parsed. The rest of the deck is never opened or uploaded.
import { tagName } from './pptx.js';

const MiB = 1024 * 1024;
const limits = { file: 1024 * MiB, entries: 60000, xml: 48 * MiB, tags: 60000, depth: 64 };
const kids = (node, name) => node ? [...node.children].filter((c) => !name || c.localName === name) : [];
const kid = (node, ...path) => path.reduce((at, name) => kids(at, name)[0], node);
const value = (node, name, fallback) => {
  const n = Number(node?.getAttribute(name) ?? NaN);
  return Number.isFinite(n) ? n : fallback;
};

// Read the central directory first, then fetch only the parts that are needed.
async function archive(file) {
  if (file.size > limits.file) throw Error('Use a PowerPoint file up to 1 GiB.');
  // One read is much faster than thousands of slices. Leave decks full of video on disk.
  const whole = file.size <= 128 * MiB ? await file.arrayBuffer() : null;
  const bytes = async (a, b) => whole ? new Uint8Array(whole, a, Math.max(0, Math.min(b, whole.byteLength) - a))
    : new Uint8Array(await file.slice(a, b).arrayBuffer());
  const slice = async (a, b) => {
    if (a > file.size) return new DataView(new ArrayBuffer(0));
    const part = await bytes(a, b);
    return new DataView(part.buffer, part.byteOffset, part.byteLength);
  };
  const head = file.size >= 8 ? await slice(0, 8) : new DataView(new ArrayBuffer(8));
  if (head.getUint32(0) === 0xd0cf11e0)
    throw Error('This file is password-protected or an old .ppt. Save an unprotected .pptx copy first.');
  if (head.getUint32(0) !== 0x504b0304) throw Error('Choose a PowerPoint .pptx file.');
  const broken = () => Error('This .pptx is incomplete. Ask for the file again.');
  const from = Math.max(0, file.size - 65557);
  const tail = await slice(from, file.size);
  let end = tail.byteLength - 22;
  while (end >= 0 && tail.getUint32(end, true) !== 0x06054b50) end--;
  if (end < 0) throw broken();
  const count = tail.getUint16(end + 10, true), size = tail.getUint32(end + 12, true),
    start = tail.getUint32(end + 16, true);
  if (count === 0xffff || start === 0xffffffff || start + size > file.size) throw broken();
  const directory = await slice(start, start + size);
  const entries = new Map();
  for (let i = 0, at = 0; i < count; i++) {
    if (at + 46 > size || directory.getUint32(at, true) !== 0x02014b50) throw broken();
    const [name, extra, comment] = [28, 30, 32].map((n) => directory.getUint16(at + n, true));
    if (at + 46 + name > size) throw broken();
    const path = new TextDecoder().decode(new Uint8Array(directory.buffer, directory.byteOffset + at + 46, name));
    entries.set(path.toLowerCase(), { flags: directory.getUint16(at + 8, true),
      method: directory.getUint16(at + 10, true), packed: directory.getUint32(at + 20, true),
      size: directory.getUint32(at + 24, true), at: directory.getUint32(at + 42, true) });
    at += 46 + name + extra + comment;
  }
  return async (path) => {
    const entry = entries.get(path.toLowerCase());
    if (!entry) return null;
    if (entry.flags & 1) throw Error('This .pptx is encrypted. Save an unprotected copy first.');
    if (entry.size > limits.xml) throw Error('This slide is too large to compare safely.');
    const local = await slice(entry.at, entry.at + 30);
    if (local.byteLength < 30 || local.getUint32(0, true) !== 0x04034b50) throw broken();
    const data = entry.at + 30 + local.getUint16(26, true) + local.getUint16(28, true);
    if (data + entry.packed > file.size || ![0, 8].includes(entry.method)) throw broken();
    const packed = new Blob([await bytes(data, data + entry.packed)]);
    if (!entry.method) return packed.text();
    const stream = packed.stream().pipeThrough(new DecompressionStream('deflate-raw'));
    const reader = stream.getReader(), chunks = [];
    let total = 0;
    try {
      for (let step; !(step = await reader.read()).done;) {
        total += step.value.length;
        // The directory can lie about the unpacked size.
        if (total > entry.size) throw 0;
        chunks.push(step.value);
      }
    } catch {
      reader.cancel().catch(() => {});
      throw broken();
    }
    return new Blob(chunks).text();
  };
}

function parse(text) {
  if (text === null) return null;
  if (/<!DOCTYPE/i.test(text)) throw Error('Unsupported XML in this .pptx.');
  const root = new DOMParser().parseFromString(text, 'application/xml');
  if (root.getElementsByTagName('parsererror').length) throw Error('This .pptx contains damaged XML.');
  return root.documentElement;
}

function join(base, target) {
  const path = target.startsWith('/') ? [] : base.split('/').slice(0, -1);
  for (const step of target.split('/')) {
    if (step === '..') path.pop();
    else if (step && step !== '.') path.push(step);
  }
  return path.join('/');
}
async function relations(read, part) {
  const at = part.lastIndexOf('/') + 1;
  const root = parse(await read(part.slice(0, at) + '_rels/' + part.slice(at) + '.rels'));
  return kids(root, 'Relationship').filter((r) => r.getAttribute('TargetMode') !== 'External').map((r) => ({
    id: r.getAttribute('Id'), type: r.getAttribute('Type').split('/').pop(), path: join(part, r.getAttribute('Target')) }));
}

// Row vectors: [x, y] -> [a x + c y + e, b x + d y + f].
const times = ([a, b, c, d, e, f], [A, B, C, D, E, F]) =>
  [a * A + c * B, b * A + d * B, a * C + c * D, b * C + d * D, a * E + c * F + e, b * E + d * F + f];
const at = ([a, b, c, d, e, f], x, y) => [a * x + c * y + e, b * x + d * y + f];
function spin(xfrm, cx, cy) {
  const angle = value(xfrm, 'rot', 0) / 60000 * Math.PI / 180;
  const on = (name) => ['1', 'true'].includes(xfrm.getAttribute(name)) ? -1 : 1;
  const cos = Math.cos(angle), sin = Math.sin(angle), h = on('flipH'), v = on('flipV');
  return times([1, 0, 0, 1, cx, cy], times([cos * h, sin * h, -sin * v, cos * v, 0, 0], [1, 0, 0, 1, -cx, -cy]));
}
function rectangle(xfrm) {
  const off = kid(xfrm, 'off'), ext = kid(xfrm, 'ext');
  if (!off || !ext) return null;
  return { x: value(off, 'x', 0), y: value(off, 'y', 0), w: value(ext, 'cx', 0), h: value(ext, 'cy', 0) };
}
function placed(xfrm, matrix) {
  const box = xfrm && rectangle(xfrm);
  if (!box) return null;
  const cx = box.x + box.w / 2, cy = box.y + box.h / 2;
  const [a, b, c, d] = times(matrix, spin(xfrm, cx, cy));
  const [x, y] = at(matrix, cx, cy);
  const angle = Math.atan2(b, a) * 180 / Math.PI;
  return { cx: x, cy: y, w: box.w * Math.hypot(a, b), h: box.h * Math.hypot(c, d),
    angle: Math.abs(angle) < 0.01 ? 0 : angle, mirrored: a * d - b * c < 0 };
}

const hex = (rgb) => rgb.map((v) => Math.round(Math.min(1, Math.max(0, v)) * 255).toString(16).padStart(2, '0')).join('').toUpperCase();
const channels = (s) => [0, 2, 4].map((i) => parseInt(s.slice(i, i + 2), 16) / 255);
const linear = (v) => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
const gamma = (v) => v <= 0.0031308 ? v * 12.92 : 1.055 * v ** (1 / 2.4) - 0.055;
function luminance(rgb, change) {
  const hi = Math.max(...rgb), lo = Math.min(...rgb), l = (hi + lo) / 2, c = hi - lo;
  const s = c ? c / (1 - Math.abs(2 * l - 1)) : 0;
  const h = !c ? 0 : hi === rgb[0] ? ((rgb[1] - rgb[2]) / c + 6) % 6 : hi === rgb[1] ? (rgb[2] - rgb[0]) / c + 2 : (rgb[0] - rgb[1]) / c + 4;
  const next = Math.min(1, Math.max(0, change(l))), k = (1 - Math.abs(2 * next - 1)) * s;
  return [0, 4, 2].map((n) => {
    const t = (n + h) % 6;
    return next - k / 2 + k * Math.min(1, Math.max(0, Math.abs(t - 3) - 1));
  });
}
let canvas;
function preset(name) {
  canvas ||= document.createElement('canvas').getContext('2d');
  canvas.fillStyle = '#010203';
  canvas.fillStyle = name.replace(/^dk/, 'dark').replace(/^lt/, 'light').replace(/^med/, 'medium');
  return canvas.fillStyle === '#010203' ? null : canvas.fillStyle.slice(1);
}
// { hex, alpha } for a colour this module can reproduce, otherwise null.
function colour(node, theme) {
  if (!node) return null;
  const raw = node.getAttribute('val') || '';
  let base = null;
  if (node.localName === 'srgbClr') base = raw;
  else if (node.localName === 'sysClr') base = node.getAttribute('lastClr');
  else if (node.localName === 'prstClr') base = preset(raw);
  else if (node.localName === 'schemeClr') base = theme[raw];
  if (!/^[0-9a-f]{6}$/i.test(base || '')) return null;
  let rgb = channels(base), alpha = 1;
  for (const m of node.children) {
    const v = value(m, 'val', NaN) / 100000;
    if (m.localName === 'alpha') alpha = v;
    else if (m.localName === 'lumMod') rgb = luminance(rgb, (l) => l * v);
    else if (m.localName === 'lumOff') rgb = luminance(rgb, (l) => l + v);
    else if (m.localName === 'shade') rgb = rgb.map((c) => gamma(linear(c) * v));
    else if (m.localName === 'tint') rgb = rgb.map((c) => gamma(linear(c) * v + 1 - v));
    else return null;
  }
  return Number.isFinite(alpha) ? { hex: hex(rgb), alpha } : null;
}
const fills = ['noFill', 'solidFill', 'gradFill', 'blipFill', 'pattFill', 'grpFill'];
function paint(node, theme, odd) {
  const fill = kids(node).find((c) => fills.includes(c.localName));
  if (!fill || fill.localName === 'noFill') return null;
  const result = fill.localName === 'solidFill' ? colour(fill.firstElementChild, theme) : null;
  if (!result) odd.push(fill.localName === 'solidFill' ? 'unreadable colour' : 'gradient, pattern or picture fill');
  return result;
}

function outline(geometry) {
  const commands = [];
  for (const path of kids(kid(geometry, 'pathLst'), 'path')) {
    const w = value(path, 'w', 0) || 1, h = value(path, 'h', 0) || 1;
    for (const step of path.children) {
      const name = { moveTo: 'M', lnTo: 'L', cubicBezTo: 'C', close: 'Z' }[step.localName];
      if (!name) return null;
      commands.push([name, ...kids(step, 'pt').map((p) => [value(p, 'x', NaN) / w, value(p, 'y', NaN) / h])]);
    }
  }
  return commands;
}

function lettering(body, theme, odd) {
  if (!body) return { text: '' };
  const lines = [], runs = [];
  for (const p of kids(body, 'p')) {
    let line = '';
    for (const r of p.children) {
      if (r.localName === 'br') line += '\n';
      else if (r.localName === 'r' || r.localName === 'fld') {
        const text = kid(r, 't')?.textContent ?? '';
        line += text;
        if (text.trim()) runs.push(kid(r, 'rPr'));
      } else if (!['pPr', 'endParaRPr'].includes(r.localName)) odd.push('equation');
    }
    lines.push(line);
  }
  const one = (name, values) => {
    const set = [...new Set(values.map((v) => JSON.stringify(v)))];
    if (set.length > 1) odd.push('mixed ' + name + ' in one label');
    return set.length === 1 ? values[0] : undefined;
  };
  const settings = kid(body, 'bodyPr');
  const shrink = value(kid(settings, 'normAutofit'), 'fontScale', 100000) / 100000;
  if (!['horz', null, undefined].includes(settings?.getAttribute('vert'))) odd.push('vertical text');
  const flag = (r, name, off) => ![null, undefined, ...off].includes(r?.getAttribute(name));
  if (runs.some((r) => flag(r, 'i', ['0', 'false']))) odd.push('italic');
  if (runs.some((r) => flag(r, 'u', ['none']))) odd.push('underline');
  if (runs.some((r) => flag(r, 'strike', ['noStrike']))) odd.push('strikethrough');
  if (runs.some((r) => flag(r, 'baseline', ['0']))) odd.push('superscript or subscript');
  const face = one('fonts', runs.map((r) => kid(r, 'latin')?.getAttribute('typeface') ?? ''));
  return {
    text: lines.join('\n'),
    size: one('text sizes', runs.map((r) => value(r, 'sz', null) && value(r, 'sz', null) * shrink)),
    bold: one('weights', runs.map((r) => ['1', 'true'].includes(r?.getAttribute('b')))),
    face: theme.fonts[face] ?? face,
    ink: one('colours', runs.map((r) => paint(r, theme, odd))),
  };
}

function shapeOf(node, matrix, theme) {
  const props = kid(node, 'spPr'), odd = [];
  const line = kid(props, 'ln');
  const custom = kid(props, 'custGeom');
  const fill = paint(props, theme, odd);
  if (!kids(props).some((c) => fills.includes(c.localName)) && value(kid(node, 'style', 'fillRef'), 'idx', 0))
    odd.push('theme shape style');
  const stroke = paint(line, theme, odd);
  if (line && !['solid', null, undefined].includes(kid(line, 'prstDash')?.getAttribute('val')) || kid(line, 'custDash'))
    odd.push('dashed line');
  if (['headEnd', 'tailEnd'].some((n) => !['none', null, undefined].includes(kid(line, n)?.getAttribute('type'))))
    odd.push('arrowhead');
  if (['effectLst', 'effectDag', 'scene3d', 'sp3d'].some((n) => kid(props, n)?.children.length)) odd.push('effect');
  const text = lettering(kid(node, 'txBody'), theme, odd);
  return { place: placed(kid(props, 'xfrm'), matrix), fill, stroke, width: line ? value(line, 'w', 9525) : 0,
    path: custom ? outline(custom) : null, preset: kid(props, 'prstGeom')?.getAttribute('prst') || '', ...text, odd: [...new Set(odd)] };
}

const drawn = ['sp', 'cxnSp', 'pic', 'graphicFrame', 'contentPart'];
function collect(tree, theme, tagged) {
  const shapes = [], extras = [];
  const walk = (parent, matrix, depth) => {
    if (depth > limits.depth) throw Error('Groups on this slide are nested too deeply.');
    for (let node of parent.children) {
      // Fallback repeats the same shape for older versions.
      if (node.localName === 'AlternateContent') {
        const choice = kid(node, 'Choice');
        if (choice) walk(choice, matrix, depth + 1);
        continue;
      }
      if (node.localName === 'grpSp') {
        const xfrm = kid(node, 'grpSpPr', 'xfrm'), box = xfrm && rectangle(xfrm);
        let inner = matrix;
        if (box) {
          const off = kid(xfrm, 'chOff'), ext = kid(xfrm, 'chExt');
          const sx = box.w / (value(ext, 'cx', 0) || box.w || 1), sy = box.h / (value(ext, 'cy', 0) || box.h || 1);
          inner = times(matrix, times(spin(xfrm, box.x + box.w / 2, box.y + box.h / 2),
            [sx || 1, 0, 0, sy || 1, box.x - value(off, 'x', 0) * (sx || 1), box.y - value(off, 'y', 0) * (sy || 1)]));
        }
        walk(node, inner, depth + 1);
      } else if (drawn.includes(node.localName)) {
        const nv = kids(node).find((c) => c.localName.startsWith('nv'));
        const tag = tagged(kid(nv, 'nvPr', 'custDataLst', 'tags'));
        const shape = node.localName === 'sp' || node.localName === 'cxnSp' ? shapeOf(node, matrix, theme)
          : { place: placed(kid(node, 'spPr', 'xfrm') || kid(node, 'xfrm'), matrix), text: '', odd: [] };
        if (tag) shapes.push({ ...tag, ...shape });
        else extras.push({ kind: shape.text.trim() ? 'text' : { pic: 'picture', graphicFrame: 'table or chart' }[node.localName] || 'shape', ...shape });
      }
    }
  };
  walk(tree, [1, 0, 0, 1, 0, 0], 0);
  return { shapes, extras };
}

async function themeOf(read, slide, links) {
  const next = async (from, type) => {
    const path = from.find((r) => r.type === type)?.path;
    return path ? [parse(await read(path)), await relations(read, path)] : [null, []];
  };
  const [layout, layoutLinks] = await next(links, 'slideLayout');
  const [master, masterLinks] = await next(layoutLinks, 'slideMaster');
  const [theme] = await next(masterLinks, 'theme');
  const result = { fonts: {} };
  for (const c of kids(kid(theme, 'themeElements', 'clrScheme')))
    result[c.localName] = colour(c.firstElementChild, {})?.hex;
  const map = [slide, layout].map((n) => kid(n, 'clrMapOvr', 'overrideClrMapping')).find(Boolean) || kid(master, 'clrMap');
  for (const { name, value: to } of map?.attributes || []) if (!name.includes(':')) result[name] = result[to];
  for (const [key, name] of [['+mn-', 'minorFont'], ['+mj-', 'majorFont']])
    result.fonts[key + 'lt'] = kid(theme, 'themeElements', 'fontScheme', name, 'latin')?.getAttribute('typeface');
  return result;
}

export async function readDeck(file) {
  if (typeof DecompressionStream !== 'function') throw Error('Update this browser to read PowerPoint files.');
  const read = await archive(file);
  const main = (await relations(read, '')).find((r) => r.type === 'officeDocument')?.path;
  const deck = main && parse(await read(main));
  if (deck?.localName !== 'presentation') throw Error('This file is not a PowerPoint presentation.');
  const paths = new Map((await relations(read, main)).map((r) => [r.id, r.path]));
  const order = kids(kid(deck, 'sldIdLst'), 'sldId').map((s) =>
    paths.get([...s.attributes].find((a) => a.localName === 'id' && a.name.includes(':'))?.value));
  const page = kid(deck, 'sldSz'), size = [value(page, 'cx', 0), value(page, 'cy', 0)];
  const slides = [];
  let budget = limits.tags;
  for (const [i, path] of order.entries()) {
    if (!path) continue;
    const links = await relations(read, path);
    const targets = links.filter((r) => r.type === 'tags');
    if (!targets.length) continue;
    if ((budget -= targets.length) < 0) throw Error('This deck holds too many tagged shapes to compare.');
    const tags = new Map();
    const open = async ({ id, path: part }) => {
      const root = parse(await read(part));
      const own = kids(root, 'tag').find((t) => t.getAttribute('name')?.toUpperCase() === tagName)?.getAttribute('val');
      const match = /^([0-9a-f]{16})-(\d{1,6})$/.exec(own || '');
      if (match) tags.set(id, { token: match[1], n: Number(match[2]) });
    };
    for (let at = 0; at < targets.length; at += 200) await Promise.all(targets.slice(at, at + 200).map(open));
    if (!tags.size) continue;
    const root = parse(await read(path));
    const theme = await themeOf(read, root, links);
    const found = collect(kid(root, 'cSld', 'spTree'), theme, (node) =>
      node && tags.get([...node.attributes].find((a) => a.localName === 'id')?.value));
    let comments = 0;
    for (const { type, path: part } of links)
      if (type === 'comments') comments += parse(await read(part))?.getElementsByTagNameNS('*', 'cm').length || 0;
    if (found.shapes.length) slides.push({ number: i + 1, size, comments, ...found });
  }
  return { slides, count: order.length };
}
