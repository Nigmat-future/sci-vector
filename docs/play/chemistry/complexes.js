// Only an explicit public identity selects a reference. Fragment SMILES can be
// identical for compounds with different coordination and stereochemistry.
const ideal = (id) => ({
  id,
  source: 'wwPDB CCD ' + id,
  method: 'Ideal coordinates',
  href: 'https://www.rcsb.org/ligand/' + id,
});
export const complexes = [
  {
    cid: 7611,
    title: 'Ferrocene',
    aliases: ['二茂铁'],
    metal: 'Fe',
    contacts: 10,
    id: '7033930',
    source: 'COD 7033930',
    method: 'Crystal · 69.1% orientation',
    href: 'https://www.crystallography.net/cod/7033930.html',
    detail: 'Two η⁵ rings · 10 Fe–C contacts',
  },
  {
    cid: 5702198,
    title: 'Cisplatin',
    aliases: ['顺铂'],
    metal: 'Pt',
    contacts: 4,
    ...ideal('CPT'),
    detail: 'Square planar · cis chlorides',
  },
  {
    cid: 4973,
    title: 'Heme b',
    aliases: ['heme', 'haem', 'haem b', '血红素', '血红素b'],
    metal: 'Fe',
    contacts: 4,
    ...ideal('HEM'),
    detail: 'Fe–N₄ · no axial ligands',
  },
  {
    cid: 12085802,
    title: 'Chlorophyll a',
    aliases: ['叶绿素a'],
    metal: 'Mg',
    contacts: 4,
    ...ideal('CLA'),
    detail: 'Mg–N₄ · no axial ligands',
  },
  {
    cid: 165339223,
    title: 'Vitamin B12',
    aliases: ['b12', '维生素b12', 'cyanocobalamin', '氰钴胺'],
    metal: 'Co',
    contacts: 6,
    id: '1N4A',
    source: 'PDB 1N4A',
    method: 'X-ray · CNC A501',
    href: 'https://www.rcsb.org/structure/1N4A',
    detail: 'Base-on Co · 6 contacts (MetalCoord) · heavy atoms only',
  },
];

const key = (s) => s.normalize('NFKC').toLowerCase().replace(/\s/g, '');
const names = new Map(complexes.flatMap((item) => [item.title, ...item.aliases].map((s) => [key(s), item])));
export function referenceFor({ mode, value }) {
  if (mode === 'name') return names.get(key(value));
  if (mode === 'cid') return complexes.find((r) => String(r.cid) === value);
}

// The space-filling view needs an explicit radius for every supported element.
export const metals = {
  Mg: [1.73, '15A184'],
  Fe: [2.04, 'DA7422'],
  Pt: [2.13, '8857BD'],
  Co: [2.0, 'B44194'],
  Mn: [2.05, '9960AA'],
  Ni: [1.97, '018873'],
  Cu: [1.96, 'CD702E'],
  Zn: [2.01, '658291'],
  Cr: [2.06, '9070BA'],
  Pd: [2.1, '775397'],
  Ru: [2.07, 'C74884'],
  Au: [2.14, 'CD8F0A'],
  V: [2.07, '1D9484'],
  Mo: [2.17, '307B83'],
  Rh: [2.02, 'B9527D'],
  W: [2.18, '687494'],
  Re: [2.16, 'BB5651'],
  Os: [2.16, '1D908E'],
  Ir: [2.02, '967349'],
};
const elements = new Set('H B C N O F Si P S Cl Br I'.split(' '));
const orders = new Set(['single', 'double', 'triple', 'aromatic']);
export function checkedComplex(atoms, bonds, reference) {
  const check = (ok) => {
    if (!ok) throw Error('Incomplete or unsupported metal coordination data.');
  };
  check(atoms.length >= 3 && atoms.length <= 320 && bonds.length <= 640);
  const labels = new Set(),
    sphere = new Set(),
    pairs = new Set(),
    sites = new Set();
  let center = -1;
  atoms.forEach(([name, e, ...xyz], i) => {
    check(typeof name === 'string' && /^[A-Za-z0-9_'+-]{1,16}$/.test(name) && !labels.has(name));
    labels.add(name);
    check(xyz.length === 3 && xyz.every((v) => Number.isFinite(v) && Math.abs(v) <= 10000));
    check(!sites.has(xyz.join()));
    sites.add(xyz.join());
    if (Object.hasOwn(metals, e)) {
      check(center === -1 && (!reference || e === reference.metal));
      center = i;
    } else check(elements.has(e));
  });
  check(center >= 0);
  const adjacent = atoms.map(() => []);
  const edges = bonds.map(([a, b, kind]) => {
    check(Number.isInteger(a) && Number.isInteger(b) && atoms[a] && atoms[b] && a !== b);
    const pair = Math.min(a, b) + '-' + Math.max(a, b);
    check(!pairs.has(pair));
    pairs.add(pair);
    const length = Math.hypot(...[2, 3, 4].map((k) => atoms[a][k] - atoms[b][k]));
    check(length >= 0.6 && length <= 3.8);
    if (a === center || b === center) {
      check(kind === (reference?.cid === 7611 ? 'eta5' : 'coordination'));
      sphere.add(a);
      sphere.add(b);
    } else check(orders.has(kind) && length <= 2.7);
    adjacent[a].push(b);
    adjacent[b].push(a);
    return [a, b, kind, length];
  });
  const joined = new Set([center]);
  for (const i of joined) for (const j of adjacent[i]) joined.add(j);
  check(joined.size === atoms.length && sphere.size >= 3 && sphere.size <= 13);
  if (reference) check(sphere.size === reference.contacts + 1);
  return { atoms, edges, center, sphere, hasH: atoms.some((a) => a[1] === 'H') };
}

let records;
export async function loadReference(reference, signal) {
  if (!records) {
    try {
      const response = await fetch(new URL('complexes.json', import.meta.url), { signal });
      if (!response.ok) throw Error();
      const data = await response.json();
      if (!Array.isArray(data)) throw Error();
      records = data;
    } catch {
      if (signal.aborted && signal.reason.name === 'TimeoutError')
        throw Error('The reference library timed out.');
      signal.throwIfAborted();
      throw Error('Could not load the metal reference library. Reload to try again.');
    }
  }
  const item = records.find((e) => e.cid === reference.cid && e.source === reference.id);
  if (!item?.smiles) throw Error('Missing reference for this compound.');
  const spatial = checkedComplex(item.atoms, item.bonds, reference);
  return { title: reference.title, cid: reference.cid, smiles: item.smiles, spatial, reference };
}
