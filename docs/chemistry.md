# Drawing small molecules

Open [Chemistry](https://sci-vector.pages.dev/chemistry). Try the included examples, search by name, use a PubChem CID such as `2244`, or choose **SMILES** and paste a structure such as `CCO` or `C[C@@H](C(=O)O)N`. Use **Edit structure** to change bonds and atoms. **Clear sketch** starts an empty drawing. **Apply structure** generates a new layout and removes the previous database attribution.

For a public compound, choose **Copy link** to share its PubChem CID. The link opens the 2D structure and omits style, camera and local edits. Try [C60](https://sci-vector.pages.dev/chemistry?cid=123591), [strychnine](https://sci-vector.pages.dev/chemistry?cid=441071), [vancomycin](https://sci-vector.pages.dev/chemistry?cid=14969) or [semaglutide](https://sci-vector.pages.dev/chemistry?cid=56843331). Select **SMILES** for private input. No link is generated for a local structure or sketch.

## Choosing a view

- **2D structure** shows connectivity, bond order and wedge bonds. **Stereo labels** adds assignments where available. A question mark indicates unspecified stereochemistry. Review charges, isotopes and assignments against the source. The formula gives element totals. Isotopes are drawn on their atoms.
- **Ball-and-stick** and **Space-filling** share one computed conformer. Drag or use the arrow keys to turn it. Select an element to highlight it. Toggle hydrogen display without recalculating coordinates. The display uses approximate [van der Waals radii](https://pmc.ncbi.nlm.nih.gov/articles/PMC3658832/) for the space-filling view. It is an illustration and should not be used for measurements.
- **Export** delivers editable PowerPoint shapes, SVG, PNG or a Studio graph. The drawing retains the selected view, style and background setting. Copy the SMILES separately to keep a reusable structure.

## Sources and limits

The name and CID fields request the matching structure from [PubChem PUG REST](https://pubchem.ncbi.nlm.nih.gov/docs/pug-rest). Names can be ambiguous. Check the linked CID, including the stereoisomer, charge and salt form. Examples are drawn from [aspirin](https://pubchem.ncbi.nlm.nih.gov/compound/2244), [caffeine](https://pubchem.ncbi.nlm.nih.gov/compound/2519), [L-alanine](https://pubchem.ncbi.nlm.nih.gov/compound/5950), [D-glucose](https://pubchem.ncbi.nlm.nih.gov/compound/5793) and [cholesterol](https://pubchem.ncbi.nlm.nih.gov/compound/5997).

Choose **SMILES** for local entry. The editor processes SMILES and sketches on this device. It loads [OpenChemLib JS](https://github.com/cheminfo/openchemlib-js) from this site. The first 3D calculation also loads the library's parameter tables. The generator supplies one plausible conformer and attempts MMFF94s minimisation. Only converged results carry the MMFF94s label. Unspecified stereochemistry may be assigned during generation. Use [Crystals](https://sci-vector.pages.dev/crystals) for experimental CIF coordinates and crystal packing, or [Molecules](https://sci-vector.pages.dev/molecules) for PDB entries.

The browser accepts one molecular SMILES of up to 1,600 characters and 320 explicit atoms. 3D requires a single connected structure with at most 120 explicit atoms from H, B, C, N, O, F, Si, P, S, Cl, Br and I. Large molecules may take up to 90 seconds. Choose **Cancel** to stop the worker and keep the 2D drawing. Parameter availability, complex stereochemistry and sampling limits may prevent 3D generation. A disconnected record does not establish metal coordination or the relative positions of its components. Use a measured CIF when the geometry matters.

The Name field recognises C60, LSD and DMT as CIDs 123591, 5761 and 6089. Confirm the linked record before using an abbreviation. For crowded automatically generated diagrams, the editor can retry the layout and recheck the canonical OpenChemLib IDCode, including stereochemistry. Two reference projections come from PubChem 2D records for [CID 123591](https://pubchem.ncbi.nlm.nih.gov/compound/123591) and [CID 441071](https://pubchem.ncbi.nlm.nih.gov/compound/441071). These supply drawing coordinates only. The same validation applies to the new layout.

## Maintenance

The browser modules live in `docs/play/chemistry`. The unmodified JavaScript and resource tables in `ocl/` come from `openchemlib@9.26.0` on npm. Keep the package's BSD-3-Clause licence alongside both. Check the distribution integrity on updates. The browser needs no npm runtime. Tests use Chrome with `SCI_VECTOR_BROWSER=chrome` and `python -m pytest tests/test_play_chemistry.py`. The [combined Pages build](crystals.md#maintaining-the-two-editions) includes all three editors.
