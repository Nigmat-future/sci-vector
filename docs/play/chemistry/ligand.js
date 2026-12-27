// Only wwPDB components with ideal MetalCoord coordinates and explicit metal
// coordination flags. No distance-based inference, protein or crystal contacts.
import { readTables, requireThat, number } from '../crystal/cif.js';
import { checkedComplex } from './complexes.js';

const columns =
  /^_chem_comp_(?:atom\.(?:comp_id|atom_id|type_symbol|pdbx_model_cartn_[xyz]_ideal)|bond\.(?:comp_id|atom_id_[12]|value_order|pdbx_aromatic_flag|pdbx_metal_coordination_flag|pdbx_metal_pi_flag))$/;
const fields =
  /^_chem_comp\.(?:id|name|formula|formula_weight|pdbx_formal_charge|pdbx_release_status|pdbx_ideal_coordinates_details)$/;
const orders = { SING: 'single', DOUB: 'double', TRIP: 'triple' };

function geometry(atoms, bonds) {
  // Some ideal CCD hydrogen sites are inconsistent with their parent atom
  // (e.g. HEC O2A–H2A). Never move them or infer a different bond.
  const omitH = bonds.some(([a, b]) => {
    if (!atoms[a] || !atoms[b] || (atoms[a][1] !== 'H' && atoms[b][1] !== 'H')) return false;
    const length = Math.hypot(...[2, 3, 4].map((k) => atoms[a][k] - atoms[b][k]));
    return length < 0.6 || length > 1.85;
  });
  if (!omitH) return checkedComplex(atoms, bonds);
  const indices = new Map();
  const heavy = atoms.filter(([, e], i) => {
    if (e === 'H') return false;
    indices.set(i, indices.size);
    return true;
  });
  const links = bonds.filter(([a, b, kind]) => {
    requireThat(atoms[a] && atoms[b], 'Unknown CCD atom.');
    if (indices.has(a) && indices.has(b)) return true;
    requireThat(kind === 'single', 'Unsupported CCD hydrogen bond order.');
    return false;
  });
  return checkedComplex(
    heavy,
    links.map(([a, b, kind]) => [indices.get(a), indices.get(b), kind]),
  );
}

export function readLigand(text, id) {
  const { blocks } = readTables(text, columns, fields);
  const { tags, cols, name } = blocks[0] || {};
  const field = (key) => tags['_chem_comp.' + key];
  requireThat(
    blocks.length === 1 && name === id && field('id') === id && field('pdbx_release_status') === 'REL',
    'No matching released wwPDB component.',
  );
  requireThat(
    field('pdbx_ideal_coordinates_details') === 'MetalCoord',
    'This component has no ideal MetalCoord model. Try another ligand or open Crystals.',
  );
  const atom = (key) => cols['_chem_comp_atom.' + key] || [];
  const bond = (key) => cols['_chem_comp_bond.' + key] || [];
  const atoms = atom('atom_id').map((label, i) => {
    const e = atom('type_symbol')[i];
    requireThat(atom('comp_id')[i] === id && /^[A-Z]{1,2}$/.test(e || ''), 'Invalid CCD atom.');
    const xyz = [...'xyz'].map((k) => number(atom('pdbx_model_cartn_' + k + '_ideal')[i], 'ideal position'));
    return [label, e[0] + e.slice(1).toLowerCase(), ...xyz];
  });
  const indexes = new Map(atoms.map(([label], i) => [label, i]));
  requireThat(
    indexes.size === atoms.length && atoms.length <= 320 && bond('atom_id_1').length <= 640,
    'Duplicate CCD sites or component too large.',
  );
  const bonds = bond('atom_id_1').map((label, i) => {
    requireThat(
      bond('comp_id')[i] === id && bond('pdbx_metal_pi_flag')[i] !== 'Y',
      'Unsupported CCD component or metal π bonding.',
    );
    const kind =
      bond('pdbx_metal_coordination_flag')[i] === 'Y'
        ? 'coordination'
        : bond('pdbx_aromatic_flag')[i] === 'Y'
          ? 'aromatic'
          : orders[bond('value_order')[i]];
    return [indexes.get(label), indexes.get(bond('atom_id_2')[i]), kind];
  });
  const spatial = geometry(atoms, bonds);
  const metal = atoms[spatial.center][1];
  const reference = {
    source: 'wwPDB CCD ' + id,
    href: 'https://www.rcsb.org/ligand/' + id,
    method: 'Ideal coordinates',
    detail:
      metal +
      ' · ' +
      (spatial.sphere.size - 1) +
      ' contacts within ligand' +
      (spatial.hasH ? '' : ' · heavy atoms only'),
  };
  const title = field('name') || id;
  const charge = field('pdbx_formal_charge');
  return {
    ccd: id,
    title: title.length <= 64 ? title : 'Ligand ' + id,
    reference,
    spatial,
    formula: (field('formula') || '').replace(/\s/g, ''),
    charge: /^[-+]?\d{1,2}$/.test(charge) ? Number(charge) : 0,
    weight: Number(field('formula_weight')),
  };
}

export async function loadLigand(id, signal) {
  requireThat(/^(?:[A-Z0-9]{3}|[A-Z0-9]{5})$/.test(id), 'Invalid ligand ID.');
  const response = await fetch('https://files.rcsb.org/ligands/download/' + id + '.cif', {
    signal,
    credentials: 'omit',
    referrerPolicy: 'no-referrer',
    redirect: 'error',
  });
  requireThat(response.ok, 'Could not retrieve this ligand from the wwPDB dictionary.');
  const reader = response.body.getReader(),
    decoder = new TextDecoder();
  let size = 0,
    text = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    size += value.length;
    if (size > 1024 * 1024) {
      await reader.cancel();
      throw Error('This CCD file exceeds the 1 MiB limit.');
    }
    text += decoder.decode(value, { stream: true });
  }
  return readLigand(text + decoder.decode(), id);
}
