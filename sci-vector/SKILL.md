---
name: sci-vector
description: Create editable scientific illustrations in PowerPoint from a short brief or a local paper, or redraw an existing diagram in editable groups. Use for molecular watercolors, individually selectable proteins and antibodies, diagrams, slide covers and editable SVG. Preserve source data and attribution.
---

# Sci Vector

Work locally and keep originals intact. Resolve paths from this skill directory. Use a new output folder for each run. Install the Python 3.11 dependencies from `requirements.txt` and run `python scripts/sci_vector.py doctor`.

## Choose an entry point

- For an idea or a paper, read [Composition](references/compose.md). Establish the question, the direction of each relationship and which parts are schematic. Use `compose` for the supported motifs. For new subjects, write a project script using the drawing primitives. Keep one top-level group per editing target.
- For a dense molecular painting with dark outlines, read [Molecules](references/molecules.md). Use `molecules` with a neutral legend unless the source matches the documented artwork. Keep source, artist, license and changes in the slide notes.
- For an illustration with multiple touching parts or labels, read [Reconstruction](references/rebuild.md). Prefer an editable source file if one exists. Use the source data for quantitative plots. Do not infer measurements from screenshots or trace micrographs as experimental evidence.
- For a simple diagram or a transparent logo, use `python scripts/sci_vector.py trace figure.png --pptx -o pass-1`. Check the SVG, text, paths and [layout](references/layout.md).
- For the original vesicle uptake cover, use `python scripts/sci_vector.py cover --parts -o cover-1`. Use `--title "" --section ""` for a text-free version. The illustration uses 2D curves and gradients.
- If the user explicitly needs Illustrator, use `python scripts/sci_vector.py illustrator pass-1 --launch` on a Windows installation that includes Illustrator. Other workflows do not require it.

## Deliver and verify

Inspect the preview and object list. Check edges, occlusions, text, text direction, colors and scientific relationships. For PowerPoint on Windows, use `--verify` where available. Test moving an object in a disposable copy and reopen the copy. State which checks actually ran.

Keep original study claims separate from art direction. Label conceptual art, approximate grouping and any local image fills. Do not describe the number of selectable objects as a count of identified molecules. Share the editable file and the relevant proof or index. Exclude private paper content, notes and metadata from public samples.
