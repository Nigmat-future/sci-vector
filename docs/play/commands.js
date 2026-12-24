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
    .split(/[,;] *(?:(?:and )?then |and )?| (?:and then|and|then) /);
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
    const part = clause.replace(/^please /, '').trim();
    let m;
    if (
      (m = part.match(
        /^(?:make|paint|recolou?r|colou?r|change|turn) (.+?)(?: to| in)? (#[0-9a-f]{6}|[a-z]+)$/,
      ))
    ) {
      const color = m[2][0] === '#' ? m[2].slice(1).toUpperCase() : swatches[m[2]];
      if (typeof color !== 'string')
        throw Error('Try a colour such as blue, teal, amber or a six-digit hex code.');
      set(m[1], (s) => {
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
