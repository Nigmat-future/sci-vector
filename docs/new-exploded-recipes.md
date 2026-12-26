# Mechanical and optical exploded views

Two offline teaching diagrams use the same native shape exporter, object matching and slider as the molecular exploded views. Use the `axial` command for illustrative geometry. The main `explode` command and its PDB recipe schema are unchanged.

Run these commands from the repository root with the Sci Vector environment activated. Choose new destination directories.

```sh
python sci-vector/scripts/sci_vector.py axial bearing -o out/bearing
python sci-vector/scripts/sci_vector.py axial optics -o out/optics
python sci-vector/scripts/sci_vector.py axial out/bearing/recipe.json -o out/bearing-replay
```

| Recipe | Layers from top to bottom | What to inspect |
| --- | --- | --- |
| [bearing](../sci-vector/scripts/exploded/recipes/assemblies/bearing.json) | Shaft washer, rolling elements, ball cage, housing washer | Twelve balls sit on the same pitch circle as the twelve cage pockets. |
| [optics](../sci-vector/scripts/exploded/recipes/assemblies/optics.json) | Retaining ring, front element, iris diaphragm, rear element, image sensor | The eight iris blades surround a clear aperture. The sensor grid is symbolic. |

## Open the result

- Edit the text and grouped vector artwork in `figure.pptx`. The exported `figure.svg`, `figure.pdf` and `figure.png` show the open state.
- Play `open-close.pptx` in PowerPoint and advance from slide one to slide two. Morph uses matching group names starting with `!!`. Keep the names on both slides when editing. Older players can use the fade fallback.
- Open `open-close.html` locally and drag the slider. This offline preview uses embedded WebP images. Use `parts/` and `closed.svg` for the transparent vector artwork.
- Inspect `verification.json` for export checks. On Windows with desktop PowerPoint installed, add `--verify` to export a proof and test moving a group in a disposable copy.
- `graph.json` preserves the projected artwork. `recipe.json` preserves the source parameters. Manual changes in PowerPoint are independent of both files.

## Edit the recipe

Copy the generated `recipe.json`. Change the title, series, six-digit accent colour, layer names or short descriptions. Keep each layer's `kind` and its position in the list. Give each layer a unique name so that Morph can pair objects reliably. The `open` field sets the vertical location on the 1280 by 1630 page. The `closed` field gives the offset from its vertical centre in page units. Check the open and closed previews after editing. The labels alternate sides and long translations may require shorter text.

The drawings are projected illustrations. Their dimensions, surface treatments, spacing and contact geometry are schematic. They provide no machining tolerances, measured dimensions, optical prescription or ray-tracing predictions. No PDB entry, network access or model key is involved.
