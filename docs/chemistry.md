# Drawing small molecules

Open [Chemistry](https://sci-vector.pages.dev/chemistry). Try the included examples, search by name, use a PubChem CID such as `2244`, or choose **SMILES** and paste a structure such as `CCO` or `C[C@@H](C(=O)O)N`. Use **Edit structure** to change bonds and atoms. **Clear sketch** starts an empty drawing. **Apply structure** generates a new layout and removes the previous database attribution.

For a public compound, choose **Copy link** to share its PubChem CID or CCD ID. Links open in 2D by default. Reference models also share the selected 3D view. Links omit camera, style, display filters and local edits. Try [C60](https://sci-vector.pages.dev/chemistry?cid=123591), [strychnine](https://sci-vector.pages.dev/chemistry?cid=441071), [vancomycin](https://sci-vector.pages.dev/chemistry?cid=14969) or [semaglutide](https://sci-vector.pages.dev/chemistry?cid=56843331). Select **SMILES** for private input. No link is generated for a local structure or sketch.

## Choosing a view

- **2D structure** shows connectivity, bond order and wedge bonds. **Stereo labels** adds assignments where available. A question mark indicates unspecified stereochemistry. Review charges, isotopes and assignments against the source. The formula gives element totals. Isotopes are drawn on their atoms.
- **Ball-and-stick** and **Space-filling** share one set of coordinates. Drag or use the arrow keys to turn the model. Select an element to highlight it. Toggle hydrogen display where available. Space-filling uses approximate van der Waals radii for illustration. Use the original coordinates for measurements.
- **Export** delivers editable PowerPoint shapes, SVG, PNG or a Studio graph. The drawing retains the selected view, style and background setting. Copy the SMILES separately to keep a reusable structure.

## Metal complexes

Choose a name under **Metal complexes · 3D**, or enter its English or Chinese name or CID. The five examples carry local PubChem SMILES and separate reference coordinates. The formula and mass refer to the full compound. **Coordination sphere only** isolates the metal and directly recorded neighbours, keeping the camera angle. Export a full model or the isolated sphere as drawn.

| Open in 3D | PubChem CID | Geometry and scope |
| --- | --- | --- |
| [Ferrocene](https://sci-vector.pages.dev/chemistry?cid=7611&view=ball) | 7611 | [COD 7033930](https://www.crystallography.net/cod/7033930.html), 298 K. Disorder group 2 (occupancy 0.691) and its inversion through Fe1. Ten dashed Fe–C contacts represent two η⁵ rings. |
| [Cisplatin](https://sci-vector.pages.dev/chemistry?cid=5702198&view=ball) | 5702198 | [CCD CPT](https://www.rcsb.org/ligand/CPT), ideal square-planar cis geometry. The disconnected 2D representation alone does not specify cis or trans. |
| [Heme b](https://sci-vector.pages.dev/chemistry?cid=4973&view=ball) | 4973 | [CCD HEM](https://www.rcsb.org/ligand/HEM), ideal Fe–N₄ core without axial ligands. The name “heme” selects this example. |
| [Chlorophyll a](https://sci-vector.pages.dev/chemistry?cid=12085802&view=ball) | 12085802 | [CCD CLA](https://www.rcsb.org/ligand/CLA), ideal Mg–N₄ core without axial ligands. |
| [Vitamin B12](https://sci-vector.pages.dev/chemistry?cid=165339223&view=ball) | 165339223 | Cyanocobalamin in [PDB 1N4A](https://www.rcsb.org/structure/1N4A), CNC A501, label chain C, 2.00 Å X-ray model. Heavy atoms only. The MetalCoord annotation includes the lower axial N3B (Co–N3B ≈ 2.19 Å) in the six-coordinate base-on form. FindGeo lists five contacts. |

For more complexes, choose **Name**. Try [carboplatin](https://sci-vector.pages.dev/chemistry?ccd=QPT&view=ball) (`卡铂`), [ferricyanide](https://sci-vector.pages.dev/chemistry?ccd=FC6&view=ball) (`铁氰根`), [chlorophyll b](https://sci-vector.pages.dev/chemistry?ccd=CHL&view=ball), [Cr(acac)₃](https://sci-vector.pages.dev/chemistry?ccd=AC9&view=ball) or [六氨合钴(III)](https://sci-vector.pages.dev/chemistry?ccd=NCO&view=ball). Type part of a name to see suggestions. Click a row or use the arrow keys and Enter. An exact name opens directly when unique. For `Ru(bpy)2dppz`, select the Δ or Λ form. Confirm the formula and linked source before exporting.

The local index covers 447 entries from the wwPDB Chemical Component Dictionary (CCD), with selected English and Chinese aliases. The five examples above take priority by name. The browser loads the indexed coordinates from this site on first use. Use **CCD** for a specific ligand ID such as [HEC](https://sci-vector.pages.dev/chemistry?ccd=HEC). Only IDs outside the index are requested from RCSB PDB.

The CCD view is 3D only. It uses ideal MetalCoord coordinates and explicit coordination flags within one connected component. Protein, solvent and symmetry contacts are excluded. A CCD component can differ from its bound state in a PDB entry. For example, CCD CNC has five internal Co contacts. Use the B12 example above to show the base-on form. The formula uses CCD element totals. Some ions have a curated charge when the formal charge field is missing. An unmarked formula can have an unspecified charge. A model may represent a fragment of a drug, so a synonym alone is insufficient to establish identity.

CCD downloads are limited to 1 MiB. Models may have up to 320 atoms, 640 connections and one supported metal (Mg, V, Cr, Mn, Fe, Co, Ni, Cu, Zn, Mo, Ru, Rh, Pd, W, Re, Os, Ir, Pt or Au). Metal π bonds and missing ideal coordinates are unsupported in this mode. If an H bond length falls outside the display check (0.6–1.85 Å), the viewer omits all hydrogen sites and validates the heavy-atom model. For example, HEC lists an O2A–H2A separation of about 12.25 Å. The viewer never repositions a hydrogen to repair the source.

## Sources and limits

Other name and CID searches request the matching structure from [PubChem PUG REST](https://pubchem.ncbi.nlm.nih.gov/docs/pug-rest). Names can be ambiguous. Check the linked CID, including the stereoisomer, charge and salt form. Examples are drawn from [aspirin](https://pubchem.ncbi.nlm.nih.gov/compound/2244), [caffeine](https://pubchem.ncbi.nlm.nih.gov/compound/2519), [L-alanine](https://pubchem.ncbi.nlm.nih.gov/compound/5950), [D-glucose](https://pubchem.ncbi.nlm.nih.gov/compound/5793) and [cholesterol](https://pubchem.ncbi.nlm.nih.gov/compound/5997).

Choose **SMILES** for local entry. The editor processes SMILES and sketches on this device. It loads [OpenChemLib JS](https://github.com/cheminfo/openchemlib-js) from this site. The first 3D calculation also loads the library's parameter tables. The generator supplies one plausible conformer and attempts MMFF94s minimisation. Only converged results carry the MMFF94s label. Unspecified stereochemistry may be assigned during generation. Use [Crystals](https://sci-vector.pages.dev/crystals) for experimental CIF coordinates and crystal packing, or [Molecules](https://sci-vector.pages.dev/molecules) for PDB entries.

The browser accepts one molecular SMILES of up to 1,600 characters and 320 explicit atoms. Generating a 3D conformer requires a single connected structure with at most 120 explicit atoms from H, B, C, N, O, F, Si, P, S, Cl, Br and I. Large molecules may take up to 90 seconds. Choose **Cancel** to stop the worker and keep the 2D drawing. Parameter availability, complex stereochemistry and sampling limits may prevent 3D generation. A disconnected record does not establish metal coordination or the relative positions of its components. Local SMILES and applied sketches never inherit a reference model.

The Name field recognises C60, LSD and DMT as CIDs 123591, 5761 and 6089. Confirm the linked record before using an abbreviation. For crowded automatically generated diagrams, the editor can retry the layout and recheck the canonical OpenChemLib IDCode, including stereochemistry. Two reference projections come from PubChem 2D records for [CID 123591](https://pubchem.ncbi.nlm.nih.gov/compound/123591) and [CID 441071](https://pubchem.ncbi.nlm.nih.gov/compound/441071). These supply drawing coordinates only. The same validation applies to the new layout.

## Maintenance

Rebuild the name index and models with Node 22.18+ using `node tools/build_ligand_library.mjs components.cif.gz` and the [wwPDB archive](https://files.wwpdb.org/pub/pdb/data/monomers/components.cif.gz). The source snapshot used here has SHA-256 `25d21514bfe1785ca4f75db07a73dde29a93f4b6f0e648c2dd506b85485cdac7`. The builder checks formulas, geometry and connectivity, and omits records with possible unflagged N, O or S contacts within 2.25 Å. Review changes against the curated aliases in `ligand-names.js` before updating the entry count and tests.

To rebuild the metal examples with Biopython, run `python tools/build_chemistry_complexes.py CIF_DIRECTORY PUBCHEM_DIRECTORY`. Supply `7033930.cif` from COD, `CPT.cif`, `HEM.cif` and `CLA.cif` from the RCSB ligand downloads, and the PDB entry `1N4A.cif`. Save the corresponding PUG REST property responses including SMILES as `ferrocene.json`, `cisplatin.json`, `heme.json`, `chlorophyll a.json` and `vitamin B12.json`. The script selects the listed CIDs. Review changes in source annotations before publishing and run `python -m pytest tests/test_chemistry_complexes.py` with Chrome enabled.

The browser modules live in `docs/play/chemistry`. The unmodified JavaScript and resource tables in `ocl/` come from `openchemlib@9.26.0` on npm. Keep the package's BSD-3-Clause licence alongside both. Check the distribution integrity on updates. The browser needs no npm runtime. Tests use Chrome with `SCI_VECTOR_BROWSER=chrome` and `python -m pytest tests/test_play_chemistry.py`. The [combined Pages build](crystals.md#maintaining-the-two-editions) includes all three editors.

## Atoms and measurements

In a 3D view click atoms in order, or open **Atoms & measurements** and choose them by number. Select two for distance (Å), three for an angle at the middle atom or four for signed torsion about the middle bond. **Add measurement** pins the reading and guide as editable layers. Rotation only changes the projection. A projected arc may appear foreshortened. Up to 16 readings are retained. Hiding an endpoint hides its reading until the endpoint returns.

Shift-drag across atom centres to select a region. Click a bond or choose two bonded atoms, then use **Colour bond** to change the link independently. Use **Metal** for the centre or select a donor and choose **Ligand** to extend to its connected component without crossing the metal. Apply colour, radius and opacity together, or add a short label to a single site. **Show all** clears individual hiding. Hydrogen and sphere filters still apply. These changes only affect the drawing. Check the source above the drawing before interpreting values. Generated conformers, ideal CCD geometry and experimental coordinates have different meanings.

The coordination overlay uses the recorded neighbours. For four contacts, six angles within 16° of 109.47° indicate approximate tetrahedral geometry. For four or six contacts, each neighbour must have one opposite partner (≥160°) and all other angles within 18° of 90° for a square or octahedron. Other environments have no overlay. This is a visual aid, not a crystallographic assignment.

## Plot pinned distances

In a 3D view set **Distance precision** to two or three decimal places. Pin pairs with **Add measurement**, then send the structure to Studio. Select the structure and open **Plot pinned distances**. Check the coordinate source and rows, then choose **Insert distance plot**. Angles, torsions and reversed duplicates are excluded. Hidden sites stay out unless you choose **Include hidden endpoints**.

Click a visible row to highlight the original atom pair in the editor. Highlight rings stay out of the export. The plot uses distances calculated from 3D coordinates, even when the text is rounded. **Download saved rows · CSV** exports the last applied values in Å. **Fix current axis limits** keeps the comparison scale during revisions.

Reopen the structure in Chemistry and choose **Update in Studio** after editing it. Choose **Review changed distances**. Check additions, removals, values and the axis before applying. Switching objects leaves the chart unchanged. When the source disappears or identities change, the last applied plot remains available. Verify the new source before creating a replacement. **Detach as independent chart** keeps the saved data and ends the link. A private project retains the source and chart settings.

## Linked figure

In a 3D view enable **Linked figure**. Set the width to 89 mm (stacked) or 183 mm (two columns). A plate contains the available 2D structure, ball-and-stick and space-filling views, plus a coordination sphere for metal references. CCD-only models have no 2D diagram. The species, coordinates, camera and 3D style are shared. Drag to rotate the 3D panels together. Set measurements or individual atom styles in a single view first. Captions and shapes stay editable in PowerPoint and SVG. When inserting into an existing figure, the destination page keeps its width.
