// OpenChemLib checks distances, valence, then neutrality. Individual ions are valid inputs.
export function checkMolecule(mol) {
  if (mol.isFragment() || !mol.getAllAtoms()) throw Error('A complete molecule is required.');
  try {
    mol.validate();
  } catch (error) {
    if (!error.message?.endsWith('unbalanced atom charge')) throw error;
  }
}

// OpenChemLib IDCode and 2D coordinates from PubChem CID 123591 and 441071.
// Generated with Molecule.fromMolfile(record2d).getIDCodeAndCoordinates().
// The key includes stereochemistry. A name or CID alone must never select a layout.
const projections = new Map([
  [
    "gcrt@@@@LdbbbbbTRRbRRTRRRRRRRRRTrVrRVR]BQptBKAaHx|QEfPiTvMIgPDL^GOeqeBQDjQIurEBcTktjuJkPZLFSYbqX]V[Ues[mvgSmr{\\uS@qPE@`@`P@PBDBPHCPT@TT@AUAQR@@@",
    "!BpJZC[dtjHcjfHl?RHchotdQRUHRC[ePDSRhqOONlZVaiZJ[BLSqJvFeh_Xc}BDkX\\vqDTeRDShBN@ONlRm`qOLkX_XaN@Dz@_X`qOOMlShC}BDz@ZVaTaCD|QEIJvOvHZV`qOIPDZVaTaDkX|vpotl?RibIMJ`",
  ],
  [
    "fi\u007fP`@DYAiIfVYUe^UvJyJrPesUoVcZjBhJhjjhifTSIIJShF@@",
    "!BOSk~_Nwyxokm~nwz?gsb~_y|{_gm~^Kzxokm~oHj{_jM_nKyS`Km~Ydbw^gypg?m",
  ],
]);

// Only generated depictions may be rearranged. User sketches must pass as drawn.
export function checkedLayout(Molecule, mol) {
  try {
    checkMolecule(mol);
    return mol;
  } catch (error) {
    const overlap = error.message?.endsWith('The distance between two atoms is too close.');
    const parallel = error.message?.endsWith(
      'Ambiguous configuration at stereo center because of 2 parallel bonds',
    );
    if (!overlap && !parallel) throw Error('Check atom valences and stereochemistry in the structure.');
  }

  const identity = mol.getIDCode();
  const coordinates = projections.get(identity);
  const candidate = coordinates
    ? Molecule.fromIDCode(identity, coordinates)
    : mol.getCompactCopy();
  if (!coordinates) candidate.inventCoordinates({ seed: 1, keepHydrogens: true });
  candidate.invalidateHelperArrays(Molecule.cHelperAll);
  try {
    checkMolecule(candidate);
    if (candidate.getIDCode() === identity && candidate.getAllAtoms() === mol.getAllAtoms())
      return candidate;
  } catch {
    // A different layout is useful only if it passes the original checks.
  }
  throw Error('Could not lay out the bonds unambiguously. Check the structure in the source record.');
}
