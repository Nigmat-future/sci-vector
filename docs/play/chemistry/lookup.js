import { referenceFor } from './complexes.js';
import { namedLigands } from './ligand-names.js';

// Public examples from PubChem. Selection works without a PubChem request.
export const examples = [
  { cid: 2244, title: 'Aspirin', smiles: 'CC(=O)OC1=CC=CC=C1C(=O)O' },
  { cid: 2519, title: 'Caffeine', smiles: 'CN1C=NC2=C1C(=O)N(C(=O)N2C)C' },
  { cid: 5950, title: 'L-Alanine', smiles: 'C[C@@H](C(=O)O)N' },
  { cid: 5793, title: 'D-Glucose', smiles: 'C([C@@H]1[C@H]([C@@H]([C@H](C(O1)O)O)O)O)O' },
  {
    cid: 5997,
    title: 'Cholesterol',
    smiles: 'C[C@H](CCCC(C)C)[C@H]1CC[C@@H]2[C@@]1(CC[C@H]3[C@H]2CC=C4[C@@]3(CC[C@@H](C4)O)C)C',
  },
];

// Resolve ambiguous short names to a particular PubChem record, before SMILES detection.
const aliases = new Map([
  ['c60', 123591], ['c₆₀', 123591], ['富勒烯c60', 123591], ['碳60', 123591],
  ['lsd', 5761], ['dmt', 6089],
  ['士的宁', 441071], ['万古霉素', 14969], ['环孢素', 5284373],
  ['雷帕霉素', 5284616], ['司美格鲁肽', 56843331],
]);

export function classify(input, mode) {
  let value = input.trim();
  if (!value) throw Error('Enter a name, a PubChem CID or a SMILES string.');
  if (/^smiles\s*[:=]/i.test(value))
    return { mode: 'smiles', value: value.replace(/^smiles\s*[:=]\s*/i, '') };
  if (mode === 'smiles') return { mode, value };
  if (mode === 'ccd' || (mode === 'name' && /^ccd:/i.test(value))) {
    value = value.replace(/^ccd:\s*/i, '').toUpperCase();
    if (!/^(?:[A-Z0-9]{3}|[A-Z0-9]{5})$/.test(value))
      throw Error('Enter a 3- or 5-character wwPDB ligand ID, for example HEC.');
    return { mode: 'ccd', value };
  }
  if (mode === 'name' && (aliases.has(value.toLowerCase()) || referenceFor({ mode, value })))
    return { mode, value };
  if (mode === 'name') {
    const matches = namedLigands(value);
    if (matches) return { mode, value, matches };
  }
  if (/^(?:(?:pubchem\s+)?cid[\s:#]*)?\d+$/i.test(value)) {
    mode = 'cid';
    value = value.match(/\d+$/)[0];
  }
  if (mode === 'cid' && !/^[1-9]\d{0,9}$/.test(value))
    throw Error('A PubChem CID is a positive integer, for example 2244.');
  // In the default field, also accept an unambiguous structure paste locally.
  if (
    mode === 'name' &&
    (/^(?:Cl|Br|[BCNOPSFIbcnops]|\[[^\]]+\]|[\d%@()=#.\/\\+-])+$/.test(value) ||
      (/[=#@\[\]\\]/.test(value) && !/\s/.test(value)))
  )
    return { mode: 'smiles', value };
  if (mode === 'name' && (value.length > 240 || /[\/\\\u0000-\u001f]/.test(value) || /^\.+$/.test(value))) {
    throw Error('Use a short compound name without slashes, or choose SMILES.');
  }
  return { mode, value };
}

export async function lookup(query, signal) {
  if (query.mode === 'smiles') return { title: 'Custom structure', smiles: query.value };
  const alias = query.mode === 'name' && aliases.get(query.value.toLowerCase());
  const { mode, value } = alias ? { mode: 'cid', value: String(alias) } : query;
  const url =
    'https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/' +
    mode +
    '/' +
    encodeURIComponent(value) +
    '/property/Title,SMILES,MolecularFormula,MolecularWeight/JSON';
  const response = await fetch(url, {
    signal,
    credentials: 'omit',
    referrerPolicy: 'no-referrer',
    redirect: 'error',
  });
  if (response.status === 404 || response.status === 400)
    throw Error('No matching PubChem compound. Try another name, CID or SMILES.');
  if (response.status === 429 || response.status === 503)
    throw Error('PubChem is busy. Try again shortly or enter SMILES.');
  if (!response.ok) throw Error('PubChem could not return this record. Try a CID or SMILES.');
  const list = (await response.json()).PropertyTable?.Properties;
  if (list?.length > 1) throw Error('Several compounds share this name. Use the specific PubChem CID.');
  const record = list?.[0],
    cid = record?.CID;
  if (!Number.isSafeInteger(cid) || cid < 1 || (mode === 'cid' && String(cid) !== value)) {
    throw Error('PubChem did not return the requested compound.');
  }
  if (typeof record.SMILES !== 'string' || !record.SMILES)
    throw Error('No SMILES is available for this compound.');
  return { title: record.Title || 'PubChem compound ' + cid, smiles: record.SMILES, cid };
}

// Stop the whole worker on cancellation or timeout, even during a synchronous calculation.
let worker,
  serial = 0;
export function compute(smiles, mode, signal) {
  signal.throwIfAborted();
  worker ??= new Worker(new URL('engine.js', import.meta.url), { type: 'module' });
  const job = ++serial;
  return new Promise((resolve, reject) => {
    const cleanup = () => {
      clearTimeout(timer);
      signal.removeEventListener('abort', cancel);
      worker.onmessage = worker.onerror = null;
    };
    const fail = (error) => {
      cleanup();
      worker.terminate();
      worker = null;
      reject(error);
    };
    const cancel = () => fail(signal.reason);
    const timer = setTimeout(
      () => fail(Error(mode === '3d'
        ? '3D calculation reached 90 seconds. The 2D drawing is still available.'
        : 'Calculation timed out. Try a smaller structure.')),
      mode === '3d' ? 90000 : 20000,
    );
    signal.addEventListener('abort', cancel, { once: true });
    worker.onmessage = ({ data }) => {
      if (data.job !== job) return;
      cleanup();
      if (data.error) reject(Error(data.error));
      else resolve(data.result);
    };
    worker.onerror = () => fail(Error('Could not load the chemistry engine. Reload this page.'));
    worker.postMessage({ job, smiles, mode });
  });
}
