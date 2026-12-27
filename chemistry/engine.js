// All structure calculations run in this dedicated worker. Never send SMILES to a service.
import { Molecule, Resources, ConformerGenerator, ForceFieldMMFF94 } from './ocl/openchemlib.js';

import { checkedLayout } from './validate.js';

let resources;
const sequence = (n, f) => Array.from({ length: n }, (_, i) => f(i));
const threeDElements = new Set('H B C N O F Si P S Cl Br I'.split(' '));
const maxDiagramAtoms = 320;
const maxModelAtoms = 120;

function parse(smiles) {
  if (
    !smiles ||
    smiles.length > 1600 ||
    /[\s><|*?{}]/.test(smiles) ||
    /^\.|\.$|\.\.|\(\)|\(\./.test(smiles)
  ) {
    throw Error('Enter one molecular SMILES, without spaces, wildcards or reaction arrows.');
  }
  // The library tolerates an unclosed branch and a trailing fragment separator.
  let depth = 0;
  for (const c of smiles) {
    if (c === '(') depth++;
    if (c === ')' && --depth < 0) break;
  }
  if (depth) throw Error('Check the opening and closing parentheses in your SMILES.');
  let m;
  try {
    m = Molecule.fromSmiles(smiles, { smartsMode: 'smiles' });
  } catch {
    throw Error('Could not read this SMILES. Check atom symbols, valences and ring numbers.');
  }
  if (m.getAllAtoms() > maxDiagramAtoms) throw Error(`Use at most ${maxDiagramAtoms} explicit atoms for 2D.`);
  return checkedLayout(Molecule, m);
}

function modelLimit(m, smiles) {
  if (smiles.includes('.'))
    return '2D only. Separate components have no defined relative positions. Use a measured CIF.';
  if (m.getAllAtoms() > maxModelAtoms)
    return `2D only. This structure has ${m.getAllAtoms()} explicit atoms. The 3D limit is ${maxModelAtoms}.`;
  for (let i = 0; i < m.getAllAtoms(); i++) {
    if (!threeDElements.has(m.getAtomLabel(i)))
      return '2D only. For unsupported elements, use a measured CIF.';
  }
  return '';
}

function diagram(m, smiles) {
  const { formula, relativeWeight } = m.getMolecularFormula();
  const symbols = sequence(m.getAllAtoms(), (i) => m.getAtomLabel(i));
  const charge = symbols.reduce((sum, _, i) => sum + m.getAtomCharge(i), 0);
  const isotope = symbols.some((_, i) => m.getAtomMass(i) > 0);
  const reason = modelLimit(m, smiles);
  // Both depictions use the same molecular graph, including explicit wedge bonds.
  const svg = (cip) =>
    m.toSVG(1280, 800, 'formula', {
      maxAVBL: 155,
      suppressChiralText: true,
      suppressCIPParity: !cip,
      suppressESR: true,
      noColorOnESRAndCIP: false,
      noStereoProblem: false,
    });
  return {
    formula,
    weight: relativeWeight,
    symbols,
    charge,
    isotope,
    reason,
    suggestCif: smiles.includes('.') || symbols.some((symbol) => !threeDElements.has(symbol)),
    svg: svg(false),
    cip: svg(true),
  };
}

function coordinates(m) {
  // OCL internally reverses the molfile Y and Z axes. Undo both to keep handedness.
  const atoms = sequence(m.getAllAtoms(), (i) => {
    const e = m.getAtomLabel(i);
    const xyz = [m.getAtomX(i), -m.getAtomY(i), -m.getAtomZ(i)];
    if (!xyz.every(Number.isFinite)) throw Error('Invalid coordinates.');
    return [e + (i + 1), e, ...xyz];
  });
  const edges = sequence(m.getAllBonds(), (i) => {
    const a = m.getBondAtom(0, i),
      b = m.getBondAtom(1, i);
    const length = Math.hypot(...[2, 3, 4].map((k) => atoms[a][k] - atoms[b][k]));
    if (length < 0.45 || length > 3.8) throw Error('Unexpected bond length.');
    const order = m.getBondOrder(i);
    return [
      a,
      b,
      m.isAromaticBond(i) ? 'aromatic' : ['bond', 'single', 'double', 'triple'][order] || 'bond',
      length,
    ];
  });
  return { atoms, edges };
}

async function spatial(m, smiles) {
  const reason = modelLimit(m, smiles);
  if (reason) throw Error(reason);
  resources ??= Resources.registerFromUrl(new URL('./ocl/resources.json', import.meta.url).href);
  try {
    await resources;
  } catch {
    resources = null;
    throw Error('Could not load 3D data. Reconnect and try again.');
  }
  try {
    const conformer = new ConformerGenerator(713).getOneConformerAsMolecule(m);
    if (!conformer) throw Error();
    const raw = coordinates(conformer);
    // Retain the original coordinates if an MMFF parameter is missing or optimisation stalls.
    try {
      const field = new ForceFieldMMFF94(conformer, 'MMFF94s');
      if (field.minimise({ maxIts: 400 }) === 0 && Number.isFinite(field.getTotalEnergy())) {
        return { ...coordinates(conformer), optimized: true };
      }
    } catch {
      /* the unrefined conformer is still usable */
    }
    return raw;
  } catch {
    throw Error('No 3D conformer could be generated. The 2D drawing is still available.');
  }
}

self.onmessage = async ({ data: { job, smiles, mode } }) => {
  try {
    const result =
      mode === 'examples'
        ? smiles.map((s) => diagram(parse(s), s))
        : mode === '2d'
          ? diagram(parse(smiles), smiles)
          : await spatial(parse(smiles), smiles);
    self.postMessage({ job, result });
  } catch (error) {
    self.postMessage({ job, error: error.message || 'The structure could not be drawn.' });
  }
};
