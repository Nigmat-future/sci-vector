// A small, explicit command language for the illustrated specimen. Studio has the full parser.
export const swatches = {
  blue: '2459B6',
  vermilion: 'CA432D',
  amber: 'D89412',
  green: '12825B',
  teal: '1A878B',
  purple: '8045B5',
  pink: 'D05686',
  black: '14181F',
  white: 'FFFFFF',
  red: 'CA432D',
  orange: 'E47A27',
  yellow: 'EEB735',
  indigo: '4C4694',
  copper: 'B66032',
  grey: '82878C',
  gray: '82878C',
  cobalt: '2044A9',
  brown: '875534',
};
// The toolbar and local commands share the same inks. Other opaque CSS
// colours are resolved by the browser, never by injecting text into a stylesheet.
const colourNames = {
  蓝: 'blue', 红: 'red', 绿: 'green', 紫: 'purple', 黑: 'black', 白: 'white', 黄: 'yellow',
  青: 'teal', 橙: 'orange', 金: 'gold', 灰: 'grey', 粉: 'pink', 粉红: 'pink', 青绿: 'teal',
  钴蓝: 'cobalt', 天蓝: 'skyblue', 藏蓝: 'navy', 棕: 'brown', 玫红: 'deeppink', 透明: '',
};
let palette;
export function colourHex(value) {
  let raw = value.trim().toLowerCase().replace(/^(?:an? |the )/, '').replace(/色$/, '');
  if (!raw || raw.length > 72) return;
  if (/^#[\da-f]{3}(?:[\da-f]{3})?$/.test(raw)) {
    const digits = raw.slice(1).toUpperCase();
    return digits.length === 6 ? digits : digits.replace(/./g, '$&$&');
  }
  const tone = raw.match(/^(light |pale |dark |deep |浅|淡|深)(.+)$/);
  const translated = key => Object.hasOwn(colourNames, key) ? colourNames[key] : key;
  raw = translated(raw);
  if (Object.hasOwn(swatches, raw)) return swatches[raw];
  const css = raw.replace(/[ -]/g, '');
  if (/^[a-z]+$/.test(css) && !/^(currentcolor|transparent|inherit|unset|initial|revert|revertlayer)$/.test(css)
    || /^(?:rgb|hsl)\([\d.% ,+-]+\)$/.test(raw)) {
    const input = raw.includes('(') ? raw : css;
    // Reject CSS system colours, which depend on the user's OS/theme.
    if (!/^(canvas|linktext|activetext|visitedtext|button|field|highlight|mark|graytext|accentcolor|selecteditem)/.test(input)
        && CSS.supports('color', input)) {
      palette ??= document.createElement('canvas').getContext('2d');
      palette.fillStyle = input;
      if (/^#[0-9a-f]{6}$/i.test(palette.fillStyle)) return palette.fillStyle.slice(1).toUpperCase();
    }
  }
  if (tone) {
    const base = colourHex(translated(tone[2]));
    const light = /^(light|pale|浅|淡)/.test(tone[1]);
    if (base) return base.match(/../g).map(n => Math.round(parseInt(n, 16) * .65 + (light ? 255 * .35 : 0))
      .toString(16).padStart(2, '0')).join('').toUpperCase();
  }
}

// Try the full colour first, then split at word boundaries. This preserves
// names such as “Peak 12” and multi-word colours such as “light sea green”.
export function parsePaint(text) {
  const cn = text.match(/^(?:把|将)?(.*?)(?:的颜色)?(?:改成|改为|换成|变成|设为|涂成|染成|调整为|设置为)\s*(.+)$/);
  if (cn) return { target: cn[1].trim() || 'this', hex: colourHex(cn[2]) };
  const words = text.replace(/^(?:(?:make|paint|recolou?r|colou?r|change|turn|set) )(?:(?:the )?colou?r of )?/, '');
  if (words === text) {
    const hex = colourHex(text);
    return hex ? { target: 'this', hex } : null;
  }
  for (let i = 0; i < words.length; i++) {
    if (i && words[i - 1] !== ' ') continue;
    const hex = colourHex(words.slice(i));
    if (hex) return { target: words.slice(0, i).trim().replace(/ (?:to|in|into|colou?r to)$/, '') || 'this', hex };
  }
  return { target: '' };
}

const receptor = /^receptor-[1-5]$/;
const ordinals = ['first', 'second', 'third', 'fourth', 'fifth'];
const named = new Map([
  ['membrane', 'shell'],
  ['outer membrane', 'shell'],
  ['lipid bilayer', 'rim'],
  ['bilayer', 'rim'],
  ['rim', 'rim'],
  ['lumen', 'lumen'],
  ['rna', 'rna'],
  ['rna strand', 'rna'],
  ['strand', 'rna'],
]);
function targets(phrase, states, prev, selected) {
  const s = phrase.replace(/^(?:the |a |my )/, '').trim();
  if (s === 'it' || s === 'them' || s === 'these') {
    if (prev.length) return prev;
    if (selected) return [selected];
    throw Error('Name the object before referring to it.');
  }
  if (/^(?:this|selected|selection|selected (?:object|layer|receptor))$/.test(s)) {
    if (s.endsWith('receptor') && !receptor.test(selected)) throw Error('Choose a receptor first.');
    return [selected];
  }
  if (named.has(s)) return [named.get(s)];
  if (s === 'all' || s === 'everything' || s === 'all layers')
    return Object.keys(states).filter((id) => id !== 'paper');
  const match = s.match(
    /^(?:receptor[- ]?([1-5])|([1-5])(?:st|nd|rd|th) receptor|(first|second|third|fourth|fifth) receptor)$/,
  );
  if (match) return ['receptor-' + (match[1] || match[2] || 1 + ordinals.indexOf(match[3]))];
  const plural = s.match(
    /^(?:(all|every)(?: the)? )?(?:(red|orange|blue|green|teal|purple|pink|yellow|amber|indigo|copper|cobalt|black|white) )?(?:membrane )?(receptors?)$/,
  );
  if (plural) {
    const color = plural[2];
    const ids = Object.keys(states).filter(
      (id) =>
        receptor.test(id) &&
        (!color ||
          (states[id].color
            ? states[id].color === swatches[color]
            : color === 'red' || color === 'orange')),
    );
    if (!ids.length) throw Error('No receptor matches that colour.');
    if (ids.length > 1 && !plural[1] && plural[3] === 'receptor')
      throw Error('Which receptor? Use a number from 1 to 5 or say “all receptors”.');
    return ids;
  }
  throw Error('Name a receptor from 1 to 5, the RNA strand, the membrane, the bilayer or the lumen.');
}

export function interpret(command, states, selected) {
  const next = structuredClone(states),
    affected = new Set();
  const clauses = command
    .trim()
    .toLowerCase()
    .replace(/\s+/g, ' ')
    .replace(/[.!]+$/, '')
    .split(/,(?![^(]*\)) *(?:(?:and )?then |and )?|; *| (?:and then|and|then) /);
  if (!clauses.length || clauses.length > 8) throw Error('Use one to eight instructions.');
  let prev = [];
  for (const clause of clauses) {
    let ids;
    const set = (target, change) => {
      ids = targets(target, states, prev, selected);
      for (const id of ids) {
        change(next[id]);
        affected.add(id);
      }
    };
    const part = clause.replace(/^(?:please |请)/, '').trim();
    const paint = parsePaint(part);
    let m;
    if (paint) {
      const color = paint.hex;
      if (typeof color !== 'string')
        throw Error('Try a colour such as blue, teal, amber or a six-digit hex code.');
      set(paint.target === '它' || paint.target === '这个' ? 'this' : paint.target, (s) => {
        s.color = color;
        s.inks = {};
      });
    } else if ((m = part.match(/^(hide|show|restore|reset) (.+)$/))) {
      set(m[2], (s) =>
        m[1] === 'reset' || m[1] === 'restore' ? Object.assign(s, blank()) : (s.hidden = m[1] === 'hide'),
      );
    } else if (
      (m = part.match(
        /^(?:move|shift|nudge) (.+?) (?:(up|down|left|right)(?: by)? (\d+)(?: ?(?:px|pixels?))?|(\d+)(?: ?(?:px|pixels?))? (?:to (?:the )?)?(up|down|left|right))$/,
      ))
    ) {
      const dir = m[2] || m[5],
        n = Number(m[3] || m[4]);
      if (n > 400 || !n) throw Error('Move between 1 and 400 pixels at a time.');
      set(m[1], (s) => {
        if (dir === 'up' || dir === 'down') s.y += dir === 'up' ? -n : n;
        else s.x += dir === 'left' ? -n : n;
      });
    } else if ((m = part.match(/^(enlarge|shrink|scale) (.+?)(?: (by|to))? (\d+)%$/))) {
      set(m[2], (s) => {
        const n = Number(m[4]) / 100;
        s.scale = m[3] === 'to' || m[1] === 'scale' ? n : s.scale * (1 + (m[1] === 'shrink' ? -n : n));
        if (s.scale < 0.3 || s.scale > 2.5) throw Error('Keep the size between 30% and 250%.');
      });
    } else if (prev.length && part === 'keep everything else unchanged') {
      continue;
    } else throw Error('Try “Make the second receptor teal and move it up 20 px.”');
    prev = ids;
  }
  const changes = [...affected].filter((id) => JSON.stringify(next[id]) !== JSON.stringify(states[id]));
  if (!changes.length) throw Error('Already as requested. Try another colour or another layer.');
  return { next, changes };
}

export const blank = () => ({ x: 0, y: 0, scale: 1, color: null, hidden: false, inks: {} });
