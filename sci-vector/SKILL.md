---
name: sci-vector
description: Create and revise scientific figures, grouped PowerPoint drawings and vector animations from a paper, brief or schematic. Use for Sci Vector Studio, native slide edits, manuscript layouts, evidence review, journal preflight, vector components, PaperHarness, scientific posters, molecular covers and watercolor reconstruction. Preserve evidence and attribution.
---

# Sci Vector

Work locally and keep originals intact. Resolve paths from this skill directory. Use a new output folder for each run. Install the Python 3.11 dependencies from `requirements.txt` and run `python scripts/sci_vector.py doctor`.

## Choose an entry point

- For 2.5D, cutaways, curved shells, extrusions, cross sections or schematic organs, read [Spatial sections](references/spatial.md). Run `python scripts/sci_vector.py scene cell -o art-cell` or supply a spatial recipe. Check the view, overlap and provenance. Deliver the spatial `scene.json` with the editable figures. Do not present diagram geometry as measured anatomy.

- For a multi-view molecular plate, use `python scripts/sci_vector.py structures 1AOI --plate --look layered --detail chain:I -o art-plate`. Choose a chain, an author residue range such as `range:A:23-34`, or a ligand such as `ligand:A:HEM` only when supported by the supplied structure. Check the assembly, source, selection and cropped parts in `source.json`. The side view shares the reference scale. The isolated subject has an independent scale.
- For a layered schematic with labelled parts, use `python scripts/sci_vector.py scene scene.json -o art-scene`. See the [scene recipe guide](references/scene.md). Author the recipe for the user, keep its local assets together and inspect the callout endpoints at final size. A saved figure graph records edits to the drawing separately from the recipe.

- For an existing slide, editable diagram, English or Chinese edit request or local workbench, read [Studio](references/studio.md). Preview the complete change and check each target, lock and dependent connector. Resolve ambiguous names before saving. Export the full figure or a separate detail. A full native deck can contain other slides and notes.
- For a schematic PNG or JPEG, use `studio open` for a project that keeps the source, or `reconstruct` for a one-off export. Check the proposed groups, arrow directions and labels. For four readings of one manuscript use `narratives` and review its source links. For a precise output width or a timeline use `publish` or `animate`. The [Studio guide](references/studio.md) connects these commands and describes their limits.

- For a new research figure, poster, quantitative comparison or original vector cover, use the [Paper Harness workflow](references/harness.md). Act as the scientific reader and visual designer. Write the cited spec, render several local candidates, inspect them, fix issues and deliver the strongest checked version. Use the same pack to revise selected objects. Run the examples with `python scripts/sci_vector.py harness` in place of `python scripts/paper_harness.py`. No separate application or model credentials are needed.

- For a protein, nucleic acid or complex, use `python scripts/sci_vector.py structures 1UBQ -o art-1`. A library name or local mmCIF file also works. Choose `--look ribbon` to see a fold, `cutout` for a plain surface drawing, or another look that `--list` names. Add `--focus` to colour only the featured or named parts. Use `--offline` to require local coordinates. Cite the PDB ID and article in `source.json`. Check the assembly and any estimated secondary structure before reuse.
- For a machine, shell or organelle part that should come apart in layers, use `python scripts/sci_vector.py explode motor -o apart-1`. `--list` names the recipes. A PDB ID finds its own layers, and `--layers` prints them first. If the command finds none or splits the biology in the wrong place, write a short JSON recipe on the model of `scripts/exploded/recipes/motor.json`. The set includes a two-slide deck that opens and closes with Morph. Name any drawn membrane as schematic.
- For a biological watercolor from an idea or a paper, read [Composition](references/compose.md). Establish the question, the direction of each relationship and which parts are schematic. Use `compose` for the supported motifs. For new subjects, write a project script using the drawing primitives. Keep one top-level group per editing target.
- For a dense molecular painting with dark outlines, read [Molecules](references/molecules.md). Use `molecules` with a neutral legend unless the source matches the documented artwork. Keep source, artist, license and changes in the slide notes.
- For an illustration with multiple touching parts or labels, read [Reconstruction](references/rebuild.md). Prefer an editable source file if one exists. Use the source data for quantitative plots. Do not infer measurements from screenshots or trace micrographs as experimental evidence.
- For a simple diagram or a transparent logo, use `python scripts/sci_vector.py trace figure.png --pptx -o pass-1`. Check the SVG, text, paths and [layout](references/layout.md).
- For the original vesicle uptake cover, use `python scripts/sci_vector.py cover --parts -o cover-1`. Use `--title "" --section ""` for a text-free version. The illustration uses 2D curves and gradients.
- If the user explicitly needs Illustrator, use `python scripts/sci_vector.py illustrator pass-1 --launch` on a Windows installation that includes Illustrator. Other workflows do not require it.

## Deliver and verify

Inspect the preview and object list. Check edges, occlusions, text, text direction, colors and scientific relationships. For PowerPoint on Windows, use `--verify` where available. Test moving an object in a disposable copy and reopen the copy. State which checks actually ran.

Keep original study claims separate from art direction. Label conceptual art, approximate grouping and any local image fills. Do not describe the number of selectable objects as a count of identified molecules. Share the editable file and the relevant proof or index. Exclude private paper content, notes and metadata from public samples.
