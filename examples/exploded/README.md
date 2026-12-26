# Clathrin-coated vesicle, pulled apart

![Exploded plate from the original example](coat.png)

This repository example uses Python 3.11 and the [project requirements](../../sci-vector/requirements.txt). Original drawing code and preview are distributed under the [MIT license](../../LICENSE). Coordinate files are separate and not included. See the [coordinate credits and citation guidance](../../CREDITS.md) before reusing the drawing. The standard `explode coat` command has a different layout and input workflow.

An exploded axonometric in matte gouache. The parts sit on one vertical axis: the upper coat, the upper membrane with its adaptors, a receptor carrying transferrin, the lower membrane, and the lower coat.

The view is a parallel projection. A part keeps its size and its angle wherever it is moved on the slide, so the stack can be closed, spread or rearranged in PowerPoint without redrawing anything.

## What is measured and what is not

| Part | Source |
| --- | --- |
| Coat | PDB 1XI4, 36 triskelia. Alpha-carbon trace, drawn as an even tube. |
| Adaptor | PDB 2VGL, the AP2 core. |
| Receptor with ligand | PDB 3S9L, transferrin receptor ectodomain with transferrin. |
| Scale | One angstrom has the same length in all of the parts above and in the scale bar. |

The membrane is 158 angstroms in radius, chosen so that the adaptors fit under the coat when the stack is closed. Fewer than 0.2% of the atoms of any adaptor then come within 5 angstroms of a clathrin alpha carbon.

These are illustrative: the size of the membrane, the enlarged lipids, the number, places and orientation of the adaptors, the single receptor, its stalk and membrane span, and all colours. The shadow on the sheet comes from the lower coat alone.

Entry 2VGL is the closed form of AP2. The open form that binds cargo on the membrane is a separate entry, 2XA7.

In entry 1XI4 one chain name covers three stretches that belong to three different legs, so a chain jumps by about 150 angstroms after residues 838 and 1279. `splice` joins each stretch to the neighbour that continues it, 3 to 10 angstroms away, and checks that every stretch is used once.

## Draw it

Download the first biological assembly of 1XI4, 2VGL and 3S9L from the PDB as `1XI4-assembly1.cif` and so on, unpacked, in one folder. From the repository root:

```sh
python examples/exploded/coat.py structures --proof -o proof.png
python examples/exploded/coat.py structures -o out/exploded-coat
```

Add `--verify` on Windows with desktop PowerPoint to render, move and reopen a temporary copy.

- `figure.pptx`, `figure.svg`, `figure.pdf` and `figure.png` hold the labelled sheet.
- `art.svg` and `art.png` hold the drawing alone, on a transparent background.
- `parts/` holds each part alone: the two halves of the coat, one triskelion, the two membranes and the receptor.

Every triskelion is a complete group. The ones behind it are complete too, so taking one out leaves no hole. Neighbouring legs are layered by the depth of their hubs, which simplifies some crossings.

Each half of the coat is 18 groups. To move a half, select all `node-coat-` groups in the Selection Pane, or all `node-cradle-` groups together with `node-floor`.

All three files must be present before rendering starts. The program reads them directly, reports every missing name and does not fetch data. Choose an unused output path for each run.
