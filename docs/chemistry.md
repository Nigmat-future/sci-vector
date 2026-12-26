# Drawing small molecules

Open [Chemistry](https://sci-vector.pages.dev/chemistry). Try the included examples, search by name, use a PubChem CID such as `2244`, or choose **SMILES** and paste a structure such as `CCO` or `C[C@@H](C(=O)O)N`. Use **Edit structure** to change bonds and atoms. **Clear sketch** starts an empty drawing. **Apply structure** generates a new layout and removes the previous database attribution.

## Choosing a view

- **2D structure** shows connectivity, bond order and wedge bonds. **Stereo labels** adds assignments where available. A question mark indicates unspecified stereochemistry. Review charges, isotopes and assignments against the source. The formula gives element totals. Isotopes are drawn on their atoms.
- **Ball-and-stick** and **Space-filling** share one computed conformer. Drag or use the arrow keys to turn it. Select an element to highlight it. Toggle hydrogen display without recalculating coordinates. The display uses approximate [van der Waals radii](https://pmc.ncbi.nlm.nih.gov/articles/PMC3658832/) for the space-filling view. It is an illustration and should not be used for measurements.
- **Export** delivers editable PowerPoint shapes, SVG, PNG or a Studio graph. The drawing retains the selected view, style and background setting. Copy the SMILES separately to keep a reusable structure.

## Sources and limits

The name and CID fields request the matching structure from [PubChem PUG REST](https://pubchem.ncbi.nlm.nih.gov/docs/pug-rest). Names can be ambiguous. Check the linked CID, including the stereoisomer, charge and salt form. Examples are drawn from [aspirin](https://pubchem.ncbi.nlm.nih.gov/compound/2244), [caffeine](https://pubchem.ncbi.nlm.nih.gov/compound/2519), [L-alanine](https://pubchem.ncbi.nlm.nih.gov/compound/5950), [D-glucose](https://pubchem.ncbi.nlm.nih.gov/compound/5793) and [cholesterol](https://pubchem.ncbi.nlm.nih.gov/compound/5997).

Choose **SMILES** for local entry. The editor processes SMILES and sketches on this device. It loads [OpenChemLib JS](https://github.com/cheminfo/openchemlib-js) from this site. The first 3D calculation also loads the library's parameter tables. The generator supplies one plausible conformer and attempts MMFF94s minimisation. Only converged results carry the MMFF94s label. Unspecified stereochemistry may be assigned during generation. Use [Crystals](https://sci-vector.pages.dev/crystals) for experimental CIF coordinates and crystal packing, or [Molecules](https://sci-vector.pages.dev/molecules) for PDB entries.

The browser accepts one molecular SMILES of up to 1,600 characters and 250 explicit atoms. 3D requires a single connected structure of at most 100 explicit atoms from H, B, C, N, O, F, Si, P, S, Cl, Br and I. Parameter availability, complex stereochemistry and sampling limits may prevent 3D generation. Keep the 2D drawing in these cases.

## Maintenance

The browser modules live in `docs/play/chemistry`. The unmodified JavaScript and resource tables in `ocl/` come from `openchemlib@9.26.0` on npm. Keep the package's BSD-3-Clause licence alongside both. Check the distribution integrity on updates. The browser needs no npm runtime. Tests use Chrome with `SCI_VECTOR_BROWSER=chrome` and `python -m pytest tests/test_play_chemistry.py`. The [combined Pages build](crystals.md#maintaining-the-two-editions) includes all three editors.
