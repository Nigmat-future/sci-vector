// Only the three built-in viewers may receive a private source. A project
// cannot specify a destination URL, fetch URL, function or markup.
export const viewers = { chemistry: 'Chemistry', crystals: 'Crystals', molecules: 'Molecules' };
const check = (ok) => {
  if (!ok) throw Error('Invalid saved viewer settings.');
};
const string = (s, n) => typeof s === 'string' && s.length <= n;
const num = (x, a, b) => Number.isFinite(x) && x >= a && x <= b;
const integer = (x, a, b) => Number.isInteger(x) && num(x, a, b);
const vector = (v, n) => Array.isArray(v) && v.length === n && v.every((x) => num(x, -1e5, 1e5));
const rotation = (v) => vector(v, 4) && Math.abs(Math.hypot(...v) - 1) < 0.001;
const booleans = (...args) => args.every((v) => typeof v === 'boolean');
function chemistry(r) {
  check(string(r.title, 1024) && ['2d', 'ball', 'space'].includes(r.view) && rotation(r.turn));
  check(integer(r.material, 0, 12) && integer(r.pen, 0, 5) && integer(r.weight, 70, 135));
  check(string(r.focus, 3) && booleans(r.hydrogen, r.shell, r.clear, r.cip, r.plate, r.reference, r.edited));
  check([89, 183].includes(r.width));
  check(!r.cid || integer(r.cid, 1, 9999999999));
  if (r.ccd) {
    check(string(r.ccd, 5) && /^(?:[A-Z0-9]{3}|[A-Z0-9]{5})$/.test(r.ccd) && !r.cid && r.reference);
    check(
      string(r.formula, 512) && num(r.mass, 0, 1e6) && (r.charge === null || integer(r.charge, -100, 100)),
    );
    check(r.view !== '2d' && !r.smiles);
  } else check(string(r.smiles, 1600) && r.smiles.length > 0);
  check(!r.shell || r.reference);
  check(!r.reference || (r.spatial && (r.ccd || r.cid)));
  const { atoms = [], edges = [] } = r.spatial || {};
  if (r.spatial) {
    check(
      Array.isArray(atoms) && integer(atoms.length, 1, 512) && Array.isArray(edges) && edges.length <= 1024,
    );
    check(
      atoms.every(
        (a) =>
          Array.isArray(a) &&
          string(a[0], 32) &&
          string(a[1], 3) &&
          /^[A-Z][a-z]?$/.test(a[1]) &&
          vector(a.slice(2), 3),
      ),
    );
    check(
      edges.every(
        (e) =>
          Array.isArray(e) &&
          e.length === 4 &&
          integer(e[0], 0, atoms.length - 1) &&
          integer(e[1], 0, atoms.length - 1) &&
          e[0] !== e[1] &&
          typeof e[2] === 'string' &&
          /^(single|double|triple|aromatic|bond|coordination|eta5)$/.test(e[2]) &&
          num(e[3], 0.01, 5),
      ),
    );
  } else check(r.view === '2d');
  const index = (i) => integer(i, 0, atoms.length - 1);
  const { colors, radii, alpha, labels, measures, hidden, poly } = r.edits;
  for (const [map, valid] of [
    [colors, (v) => string(v, 6) && /^[A-F0-9]{6}$/.test(v)],
    [radii, (v) => num(v, 0.5, 1.5)],
    [alpha, (v) => num(v, 0.2, 1)],
    [labels, (v) => string(v, 16)],
  ]) {
    check(map && typeof map === 'object' && !Array.isArray(map));
    check(
      Object.entries(map).every(([key, v]) => String(Number(key)) === key && index(Number(key)) && valid(v)),
    );
  }
  check(r.edits.digits === undefined || [2, 3].includes(r.edits.digits));
  if (r.edits.bonds !== undefined) {
    const bonds = r.edits.bonds;
    check(bonds && typeof bonds === 'object' && !Array.isArray(bonds));
    check(
      Object.entries(bonds).every(
        ([k, v]) =>
          String(Number(k)) === k &&
          integer(Number(k), 0, edges.length - 1) &&
          string(v, 6) &&
          /^[A-F0-9]{6}$/.test(v),
      ),
    );
  }
  check(booleans(poly) && Array.isArray(hidden) && hidden.length <= atoms.length && hidden.every(index));
  check(
    Array.isArray(measures) &&
      measures.length <= 16 &&
      measures.every(
        (ids) =>
          Array.isArray(ids) &&
          integer(ids.length, 2, 4) &&
          new Set(ids).size === ids.length &&
          ids.every(index),
      ),
  );
}

export function viewerRecipe(r) {
  check(r && r.kind === 'viewer' && typeof r.app === 'string' && Object.hasOwn(viewers, r.app));
  if (r.app === 'chemistry') chemistry(r);
  if (r.app === 'molecules') {
    check(string(r.query, 256) && string(r.parts, 65536));
    const q = new URLSearchParams(r.query);
    check(/^[A-Z0-9]{4,10}$/.test(q.get('id') || '') && /^[a-z0-9_-]{1,48}$/i.test(q.get('look') || ''));
  }
  if (r.app === 'crystals') {
    const s = r.settings;
    check(string(r.cif, 16 * 1024 * 1024) && r.cif && s && rotation(s.turn) && integer(s.block, 0, 1e5));
    check(integer(s.view, 0, 1e5) && integer(s.size, 65, 130) && string(s.look, 40) && string(s.focus, 8));
    check(booleans(s.contacts, s.hydrogens, s.accent));
    if (s.linked) {
      const { cell, site, scope, width } = s.linked;
      check([0, 1].includes(cell) && ['all', 'instance'].includes(scope) && [89, 183].includes(width));
      check(string(site.label, 128) && vector(site.position, 3) && vector(site.offset, 3));
    }
  }
  return r;
}
