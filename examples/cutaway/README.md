# Vesicle in oblique section

![Oblique section of a vesicle](vesicle.png)

Original Sci Vector illustration code and previews are distributed under the [project MIT license](../../LICENSE). No coordinate files, external models or network requests are needed. Install the [project requirements](../../sci-vector/requirements.txt) first. This detailed study is separate from the standard Studio sample and the spatial scene recipes.

The two planes expose a lipid bilayer and a small group of proteins inside the vesicle. The illustration is schematic. Colours, positions, copy numbers and surface shapes are illustrative. No scale, protein identity or molecular structure is implied.

From the repository root, use Python 3.11 with the Sci Vector requirements installed. Choose a fresh output directory.

```sh
python examples/cutaway/vesicle.py -o out/vesicle-study
```

Add `--verify` on Windows with desktop PowerPoint to render and reopen a temporary edited copy. The script leaves the default Studio sample unchanged.

- Open `figure.pptx` and use the Selection Pane to select a membrane protein, luminal protein or surface glycoprotein. The ivory paper is a separate shape. The lipid heads and tails each form a group across the cut edge.
- Open `graph.json` in Studio to continue editing the grouped paths. `figure.pdf`, `figure.svg` and `figure.png` show the full composition on ivory.
- Use `vesicle.svg` or `vesicle.png` on a transparent background. Use `membrane.svg` or `membrane.png` for the empty cutaway. Both transparent PNGs are 3200 pixels square.

The renderer projects the shell and the two cut faces into a depth buffer. It shades the continuous wall, exposed lipids and proteins in separate passes, then converts each wash to cubic contours. Removing proteins reveals the intact layers beneath them. A moved object keeps its original shading and any clipping at its original boundary. PowerPoint and Studio edit projected curves in two dimensions.

## Six other finishes

| Etching | Paper | Nacre |
| --- | --- | --- |
| ![Etching](05-etching.png) | ![Paper](06-paper.png) | ![Nacre](07-nacre.png) |
| Cyanotype | Stipple | Gilt |
| ![Cyanotype](08-cyanotype.png) | ![Stipple](09-stipple.png) | ![Gilt](10-gilt.png) |

Use the same section and object positions to compare the rendering treatments. Each study has its own folder with the files above. In a multi-style export, `Vesicle-studies.pptx` also collects the native drawings on separate slides.

```sh
python examples/cutaway/finishes.py --proof -o out/vesicle-proofs
python examples/cutaway/finishes.py -o out/vesicle-finishes
python examples/cutaway/finishes.py --look 05-etching 10-gilt -o out/vesicle-pair
```

| Look | Surface treatment |
| --- | --- |
| `05-etching` | Tapered lines follow the curvature of the shell. A second set crosses the shadows. |
| `06-paper` | Overlapping cut edges cast short shadows onto the paper below. |
| `07-nacre` | Broad reflected light and narrow grazing highlights follow the surface normals. |
| `08-cyanotype` | Fine section lines and pale contours stand out on Prussian blue. |
| `09-stipple` | A seeded scatter of ink dots builds density in shaded regions. |
| `10-gilt` | Pools of colour, thin gold seams and flecks follow a shared pigment field. |

These are illustrative finishes. The blue and gold versions are designed for a dark background. The dots and veins describe paint, not observed particles.
