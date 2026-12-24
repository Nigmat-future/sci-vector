# Draw solved molecular structures

[![Twelve molecules drawn as cutouts, engravings and darkfields.](media/structures.jpg)](media/structures.jpg)

Clone the repository, install the dependencies with Python 3.11 and run the commands from the repository root. The 1.0.0 downloads do not include this command.

```bash
python -m pip install -r sci-vector/requirements.txt
```

```bash
python sci-vector/scripts/sci_vector.py structures --list
python sci-vector/scripts/sci_vector.py structures nucleosome --look engraving -o out/nucleosome
python sci-vector/scripts/sci_vector.py structures 4HHB --look all --turn 0 30 0 -o out/4hhb
python sci-vector/scripts/sci_vector.py structures --scene chromatin -o out/chromatin
```

Give a name from `--list`, a four-character PDB ID or a local mmCIF file. The coordinates of the biological assembly are downloaded once and kept in `~/.cache/sci-vector/structures`. Set `SCIVECTOR_STRUCTURES` to use another folder, and `--offline` to use local and cached files only.

| Look | Drawing |
| --- | --- |
| `cutout` | Flat colour in three tones, separated by paper-coloured gaps |
| `engraving` | Swelling lines that follow the surface, in ink and one accent colour |
| `darkfield` | Translucent sections and contour lines on a dark ground |

Three scenes, `chromatin`, `membrane` and `translation`, place cutout molecules at several depths.

Each folder holds `figure.svg`, `figure.pptx`, `figure.pdf`, a transparent `figure.png`, a `preview.png` on the page colour and `source.json`. In cutout and engraving, each visible chain is one named group. Darkfield is layered by depth, so a group is one section through the molecule.

## Curated views

Twelve structures have a chosen view, named parts and a note of what is left out. For any other entry, each polymer entity takes one colour and the longest axis stands upright. Use `--turn X Y Z` to rotate about the page axes. X points right, Y up and Z toward the viewer.

## What a drawing shows

The outline is a Gaussian envelope of the deposited heavy atoms, smoothed to suit the size on the page. It keeps the arrangement, proportions and handedness of the parts. It does not show side chains or a measured molecular surface. Parts that are fully hidden have no group. `source.json` lists the objects that are visible.

In the scenes, the molecules come from deposited coordinates. Their number, position and spacing are invented, and so is the lipid bilayer. The [credits](../CREDITS.md#molecular-structures) list the entries and articles.
