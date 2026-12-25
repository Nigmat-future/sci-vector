# Draw solved molecular structures

[![Ribbon drawings of ubiquitin, green fluorescent protein, insulin and lysozyme.](media/structures-ribbon.png)](media/structures-ribbon.png)

[![Ten drawings of molecules: poster, layered paper, porcelain, facets, pattern, embroidery, atoms, mesh, bricks and a spotlight on DNA.](media/structures-looks.jpg)](media/structures-looks.jpg)

[![Twelve molecules drawn as cutouts, engravings and darkfields.](media/structures.jpg)](media/structures.jpg)

Clone the repository, install the dependencies with Python 3.11 and run the commands from the repository root.

```bash
python -m pip install -r sci-vector/requirements.txt
```

```bash
python sci-vector/scripts/sci_vector.py structures --list
python sci-vector/scripts/sci_vector.py structures 1UBQ -o out/ubiquitin
python sci-vector/scripts/sci_vector.py structures gfp --look ribbon -o out/gfp
python sci-vector/scripts/sci_vector.py structures nucleosome --look engraving -o out/nucleosome
python sci-vector/scripts/sci_vector.py structures hemoglobin --look poster --page red -o out/poster
python sci-vector/scripts/sci_vector.py structures hemoglobin --look porcelain --focus heme -o out/heme
python sci-vector/scripts/sci_vector.py structures 4HHB --look all --turn 0 30 0 -o out/4hhb
python sci-vector/scripts/sci_vector.py structures --scene chromatin -o out/chromatin
```

Give a name from `--list`, a PDB ID such as `6X18` or `pdb_00006X18`, or a local mmCIF file. Downloaded files are kept in `~/.cache/sci-vector/structures`. Set `SCIVECTOR_STRUCTURES` to use another folder, and `--offline` to use local and cached files only. In [Studio](studio.md#draw-and-revise-a-molecular-structure), you can change the view, group chains, enter residue ranges and recover the original project.

Omit `--look` or use `--look auto` to let the command choose. Ubiquitin, GFP, insulin and lysozyme open as ribbons. The other curated views open as cutouts. For entries without a recipe, small folds get ribbons and large assemblies get cutouts. Use `--look all` to draw every look in its own folder.

| Look | Drawing |
| --- | --- |
| `ribbon` | Helical coils, strand arrows, tapered loops and nucleic acid backbones with base rungs |
| `cutout` | Flat colour in three tones, separated by paper-coloured gaps |
| `poster` | Three hard inks per part on a page of one saturated colour |
| `layered` | Stacks of cut paper sheets, dark at the base and pale on top, with soft shadows |
| `porcelain` | Glazed ceramic in soft nested tones, with crisp reflections and a contact shadow |
| `facets` | Cut gemstones of flat triangles, cool in shadow and warm in light |
| `pattern` | A printed fabric for every chain, so chains can be told apart without colour |
| `embroidery` | Rows of silk satin stitch, with a couched cord where one chain lies over another |
| `atoms` | Space-filling atoms as flat discs with fine outlines, after David Goodsell |
| `mesh` | A fine wire net over each chain with its backbone as a bold line inside |
| `bricks` | Studded building bricks in isometric projection |
| `engraving` | Swelling lines that follow the surface, in ink and one accent colour |
| `darkfield` | Translucent sections and contour lines on a dark ground |

Add `--focus` to any look to leave the featured parts in one strong colour and set the rest in grey. Name other parts after it, such as `--focus "chain B" heme`. A wrong name prints the parts to choose from. On a poster the focus takes the ink that contrasts most with the page, and the rest takes tones of the page. The [molecule page](browser.md) and [Studio](studio.md#start-from-your-own-material) have the same switch for structures drawn there. A `graph.json` opened in Studio keeps the colours it was exported with.

`--page` sets the page of a poster: `red`, `pink`, `cobalt`, `mint`, `lilac`, `butter`, `bone` or `ink`. Without it a curated view uses its own colour and other entries use red.

Three scenes, `chromatin`, `membrane` and `translation`, place cutout molecules at several depths.

Open the output folder or its `graph.json` in Studio to edit the drawing. Each folder also holds `figure.svg`, `figure.pptx`, `figure.pdf`, `figure.png`, a `preview.png` on the page colour and `source.json`. Drawings have a transparent background and one named group for each visible chain or domain, so you can move or recolour a chain on its own. Poster and darkfield include their own ground. Darkfield groups its sections by depth.

## Compare two views and isolate a detail

Add `--plate` to place two projections of one assembly on a single editable slide. The second view turns the first by 90° about the page's vertical axis. Both use the same projection scale. Use `--turn X Y Z` to change the starting angle for the entire plate.

```bash
python sci-vector/scripts/sci_vector.py structures 1AOI --plate --look layered --detail chain:I -o out/dna-plate
python sci-vector/scripts/sci_vector.py structures 1UBQ --plate --look ribbon --detail range:A:23-34 -o out/fold-plate
python sci-vector/scripts/sci_vector.py structures 1A3N --plate --look ribbon --detail ligand:A:HEM -o out/heme-plate
python sci-vector/scripts/sci_vector.py structures 1EMA --plate --turn 0 30 0 -o out/two-views
```

Open `figure.pptx` and select a part in the Selection Pane. The `reference-`, `side-` and `detail-` prefixes distinguish the three drawings. Each caption is live text. The paper, heading and credit are separate layers. The slide includes the entry ID and the primary article DOI when available.

| Optional third view | Selection in the assembled coordinates |
| --- | --- |
| `chain:I` | The retained polymer sites of author chain I. Chain names are case-sensitive. |
| `range:A:23-34` | Polymer sites with author residue numbers 23 through 34 inclusive. Use `range:A:23-23` for a single number. An interval can include gaps. Insertion codes are not distinguished. |
| `ligand:A:HEM` | One nonpolymer site with component ID HEM on author chain A. When more than one matches, give its author number, as in `ligand:A:HEM:142`. |
| `chain:A@2` | The second assembly operator copy. Append `@2` to any of the selectors above if that copy exists. Ambiguous requests stop before export. |

The isolated view uses the reference angle and its own scale. It is redrawn from retained coordinates, so it can reveal parts obscured or cropped in the overviews. It inherits a group's base colours when the whole selection belongs to that one group. Spotlight applies to the two overviews. In ribbon mode, ligands and selections shorter than three residue numbers use sticks with distance-inferred bonds. Very small selections may not produce visible marks in every look. These drawings are schematic.

You can also supply a local mmCIF file and `--offline`. The plate's `source.json` records the input SHA-256, camera rotations, visible layers and any observed residue numbers in the selection. Its `replay_args` list starts with `structures` and omits the output path. Use those arguments with the same version of Sci Vector, the same cached entry or local file and a fresh `-o` directory. For local inputs, the list keeps the file name only. Review the title, ID and credit before sharing a private structure.

## Curated views

Sixteen structures have a chosen view and named parts. The four new recipes (`ubiquitin`, `gfp`, `insulin` and `lysozyme`) apply to ribbons. Their surface views retain the original orientation. For other entries the longest axis starts upright. Small protein folds are turned to reduce overlap between backbone sites. Use `--turn X Y Z` to rotate about the page axes. X points right, Y up and Z toward the viewer.

## Ligand pockets

Choose a site in **Structure settings → Ligand pocket** or give the plate command an unambiguous selector.

```bash
python sci-vector/scripts/sci_vector.py structures 1NSF --plate --look cutout --detail ligand:A:ATP:858@1 -o out/atp
```

The detail shows up to six of the nearest polymer residues within 4 Å of the ligand. Each distance is measured between the closest retained heavy atoms in three-dimensional assembly coordinates and rounded to 0.1 Å on the slide. The two overviews and the enlargement each have a calibrated scale bar. Check the original assembly, occupancy, residue numbering and missing atoms. Distances alone cannot determine hydrogen bonding or binding strength.

In Studio, optional region boundaries use the internal sequence positions in the mmCIF file. The labels use the corresponding observed author residue numbers. Alternative insertions can share author numbers. Check the file before citing a range. A ligand drawn over a surface can be buried in the original assembly.

## Place a structure in another figure

With `sci-vector/scripts` on the Python import path, pass an existing scene or a single layer and a box in drawing units. The drawing fits the shorter side. A scene keeps the separate groups. A layer takes all the paths as one object.

```python
from harness.scene import Box, Scene
from structures import place

scene = Scene(800, 500, "Protein folds")
place(scene, "1EMA", Box(40, 50, 300, 300))
place(scene, "1UBQ", Box(430, 50, 300, 300), color="34507A")
```

Pass `focus=["heme"]` for the spotlight. Use `offline=True` for local or cached coordinates. The small ribbon drawing has two tones and wider gaps so it stays legible in a panel.

## What a drawing shows

Ribbon follows the deposited backbone. Arrows run from the N terminus toward the C terminus. Helices and strands come from the mmCIF ranges. For chains without ranges, distances between alpha carbons give a rough assignment. Short turns appear as loops. Gaps in the coordinates remain open. Small ligands may appear as sticks with bonds inferred from distances. Rungs show bases without assigning hydrogen bonds.

The other looks use a Gaussian envelope of the deposited heavy atoms. Very large coordinate tables can use weighted backbone sites instead. A drawing preserves the arrangement and handedness of the parts but does not measure a molecular surface. Fully hidden parts have no group. `source.json` records the actual look, what its marks stand for and the visible objects.

Some marks are there for the picture only. The number of paper sheets, the printed motifs, the direction of stitches, the size of facets and the reflections on porcelain carry no data. The net of `mesh` is a smoothed envelope of the atoms, not experimental density. In `atoms` a disc is one atom at its van der Waals radius. When atoms would be too small to see, a disc stands for a few atoms or a residue instead. `bricks` shows the volume of a chain at the size of a lattice cell.

Use `cutout` for very large entries such as 3J3Q. Above 120 parts it draws each subunit in a local window. Poster does the same. Ribbon is limited to 12,000 alpha carbon or phosphorus sites and 250,000 stored atoms, and the other looks except darkfield to 120 parts. Oversized assembly expansions are refused before the copies are made.

In the scenes, the molecules come from deposited coordinates. Their number, position and spacing are invented, and so is the lipid bilayer. The [credits](../CREDITS.md#molecular-structures) list the entries and articles.
