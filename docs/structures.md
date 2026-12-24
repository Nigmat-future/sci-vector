# Draw solved molecular structures

[![Ribbon drawings of ubiquitin, green fluorescent protein, insulin and lysozyme.](media/structures-ribbon.png)](media/structures-ribbon.png)

[![Twelve molecules drawn as cutouts, engravings and darkfields.](media/structures.jpg)](media/structures.jpg)

Clone the repository, install the dependencies with Python 3.11 and run the commands from the repository root. The 1.0.0 downloads do not include this command.

```bash
python -m pip install -r sci-vector/requirements.txt
```

```bash
python sci-vector/scripts/sci_vector.py structures --list
python sci-vector/scripts/sci_vector.py structures 1UBQ -o out/ubiquitin
python sci-vector/scripts/sci_vector.py structures gfp --look ribbon -o out/gfp
python sci-vector/scripts/sci_vector.py structures nucleosome --look engraving -o out/nucleosome
python sci-vector/scripts/sci_vector.py structures 4HHB --look all --turn 0 30 0 -o out/4hhb
python sci-vector/scripts/sci_vector.py structures --scene chromatin -o out/chromatin
```

Give a name from `--list`, a four-character PDB ID or a local mmCIF file. The coordinates of the biological assembly are downloaded once and kept in `~/.cache/sci-vector/structures`. Set `SCIVECTOR_STRUCTURES` to use another folder, and `--offline` to use local and cached files only.

Omit `--look` or use `--look auto` to let the command choose. Ubiquitin, GFP, insulin and lysozyme open as ribbons. The other curated views open as cutouts. For entries without a recipe, small folds get ribbons and large assemblies get cutouts. Use `--look all` to draw all four views in separate folders for an ordinary entry.

| Look | Drawing |
| --- | --- |
| `ribbon` | Helical coils, strand arrows, tapered loops and nucleic acid backbones with base rungs |
| `cutout` | Flat colour in three tones, separated by paper-coloured gaps |
| `engraving` | Swelling lines that follow the surface, in ink and one accent colour |
| `darkfield` | Translucent sections and contour lines on a dark ground |

Three scenes, `chromatin`, `membrane` and `translation`, place cutout molecules at several depths.

Open the output folder or its `graph.json` in Studio to edit the drawing. Each folder also holds `figure.svg`, `figure.pptx`, `figure.pdf`, `figure.png`, a `preview.png` on the page colour and `source.json`. The first three looks use a transparent background and named groups for visible chains or domains. Darkfield includes its own ground and groups the sections by depth.

## Curated views

Sixteen structures have a chosen view and named parts. The four new recipes (`ubiquitin`, `gfp`, `insulin` and `lysozyme`) apply to ribbons. Their surface views retain the original orientation. For other entries the longest axis starts upright. Small protein folds are turned to reduce overlap between backbone sites. Use `--turn X Y Z` to rotate about the page axes. X points right, Y up and Z toward the viewer.

## Place a structure in another figure

With `sci-vector/scripts` on the Python import path, pass an existing scene or a single layer and a box in drawing units. The drawing fits the shorter side. A scene keeps the separate groups. A layer takes all the paths as one object.

```python
from harness.scene import Box, Scene
from structures import place

scene = Scene(800, 500, "Protein folds")
place(scene, "1EMA", Box(40, 50, 300, 300))
place(scene, "1UBQ", Box(430, 50, 300, 300), color="34507A")
```

Use `offline=True` for local or cached coordinates. The small ribbon drawing has two tones and wider gaps so it stays legible in a panel.

## What a drawing shows

Ribbon follows the deposited backbone. Arrows run from the N terminus toward the C terminus. Helices and strands come from the mmCIF ranges. For chains without ranges, distances between alpha carbons give a rough assignment. Short turns appear as loops. Gaps in the coordinates remain open. Small ligands may appear as sticks with bonds inferred from distances. Rungs show bases without assigning hydrogen bonds.

The other looks use a Gaussian envelope of the deposited heavy atoms. Very large coordinate tables can use weighted backbone sites instead. A drawing preserves the arrangement and handedness of the parts but does not measure a molecular surface. Fully hidden parts have no group. `source.json` records the actual look and visible objects.

Use `cutout` for very large entries such as 3J3Q. Above 120 parts it draws each subunit in a local window. Engraving is limited to 120 parts, and ribbon to 12,000 alpha carbon or phosphorus sites and 250,000 stored atoms. Oversized assembly expansions are refused before the copies are made.

In the scenes, the molecules come from deposited coordinates. Their number, position and spacing are invented, and so is the lipid bilayer. The [credits](../CREDITS.md#molecular-structures) list the entries and articles.
