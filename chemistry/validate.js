// OpenChemLib checks distances, valence, then neutrality. Individual ions are valid inputs.
export function checkMolecule(mol) {
  if (mol.isFragment() || !mol.getAllAtoms()) throw Error('A complete molecule is required.');
  try {
    mol.validate();
  } catch (error) {
    if (!error.message?.endsWith('unbalanced atom charge')) throw error;
  }
}
