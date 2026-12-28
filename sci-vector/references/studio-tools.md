# Studio tools in V1.5.0

Choose **Swarm** in local Studio for 2 to 32 Codex or Claude Code agents on one canvas. Check the figure before applying the layers. See the [Cursor Swarm guide](swarm.md) for the command line, replay and account usage.

Browser Studio's **Export → PowerPoint round trip** records a sent copy, exports a PPTX with an ID on each shape and compares the returned file with that copy and the current project. Review data edits first. They are held back and can be turned into questions. Resolve every version choice and copied shape before merging. Check the drafted reply against the merged figure before confirming it. Rotated, stretched or redrawn shapes and new pictures are listed but not imported. Keep one figure per slide.

Browser Studio's **Export → Interactive figure** offers Paper vectors, a standalone Explore page and a Review page. Insert linked readings in the caption. Keep a new private backup after each Review export. Under **Comments & replies**, preview a comments.json file, import once and compare each original reading with the current version. Treat unresolved, hidden and changed sources as requiring manual attention. Verify the author's reply before exporting a comparison slide or text response. Use the regular vector exports only when original precision and shape names can be disclosed.

In Browser Studio, select a 3D Chemistry structure to plot its pinned distances. Click rows to check atom pairs and review changes before rebuilding. CSV charts can use fixed axes and row colours by ID. Use **Arrange → Publication layout** for 2–12 panels and **Export → Figure checks** to locate warnings at the intended print width. Retain the private project with the data.

## Windows Studio

Launch Studio on Windows, then choose **Tools**. Preserve the current project and revision before starting. Keep private project archives on a trusted computer.

Check the export preview for the intended page width and return options. Keep the complete editable deck and its checkout record if you plan to bring changes back. A revision number alone cannot identify the original export.

## Visual studies and revisions

- **File → Crystal structure · CIF → Linked views** follows one instance across the molecule, crystal packing and available thermal ellipsoids. Use **With copies** to include symmetry and translation copies. A blue dot identifies the selected instance. An open ring identifies a copy. Check the block, cell window and fractional position before exporting the complete plate at 89 or 183 mm.
- **Tools → Cutaway studies → Compare three vesicle cuts** holds the camera and light fixed. The 3× view follows one observation field. The three cuts illustrate depth. Export one cut as PDF or SVG, or all three as editable slides.
- **Tools → Draw & compare → Moiré patterns** rotates the upper triangular lattice about the common centre. Studio calculates the envelope length for nonzero twists. The PowerPoint slide keeps both groups editable and the example values fixed.
- **Choose another object** lets you correct the proposed target before applying an edit. **Properties → Project aliases** saves names for a particular layer in this project's history. Review them after regrouping, rebuilding or importing edits.
- **Multi-panel figure → Replace one panel** previews a new source in the chosen cell and saves a separate plate. Check the revisions and local edits that will carry over. If the target has edits or crosses another panel's boundary, resolve the conflict in Studio before replacing it.

## Work from a recipe

- **Cutaway studies** re-renders a vesicle or animal cell with a new camera, section offset, light direction, membrane colour or set of visible solids. Save the recipe and choose **Preview redraw**. Review the edits carried by stable object ID. Creating an editable copy leaves the source intact. An unresolved edit stays in the source. A move on the flat page retains the old shadow and cannot expose an occluded contour.
- Replay a saved study from the installed command with `sculpt --recipe C:\work\study.json -o C:\work\fresh`. Add `--draft` only for a quick inspection. Studio accepts bounded JSON for the two subjects. A custom Python subject is executable code and belongs in a separately reviewed CLI workflow.
- **Editions** compares at most 24 material and palette combinations. Use protected IDs for scientifically meaningful base colours. Review any merged categories or reused colours. Lighting can change the displayed pixel colour. Choose a copy before making local edits. A comparison deck does not carry the project history.
- **Orbit** uses a scene, not a flattened drawing. Inspect the preview, visibility and edge warnings, then save the original recipe and editable keyframes. Animation timing is explanatory. Use **Layer Explorer** for a standalone searchable page. Check hidden layers and labels before sharing.
- **Atlas & assemblies** handles local mmCIF views and the built-in axial assemblies. Use the same coordinate digest for linked views. Remeasure only from the original coordinates. **Teaching plates** provides labelled and blank candidates. Obtain independent content review before instructional use.

## Check the drawing and the evidence

- **Multi-panel figure** manages panel positions and replacement. **Publication proof** compares print widths, source marks and simulated final pixels. Check the actual exported size and review unresolved warnings. A simulation is not an estimate of human prevalence or journal acceptance.
- **Image comparison** links review decisions to source regions. Retain the original image. Resolve uncertain arrows, characters and units against it. Never infer measurements from a traced visual.
- **Evidence review** keeps original text, direction, conditions and decisions together. Do not promote an inferred link to a reviewed causal statement. Inspect unresolved items and any source changes before using a caption or glossary.

## Keep a return path

- **Export → Editable figure** with all objects keeps checkout.json and the full slide. Existing decks retain original slides, native elements and notes. The local preview and extractions can simplify unsupported effects. Use **File → Merge PowerPoint edits** on the matching exported revision. Resolve conflicts explicitly, or open a new project. Cropped selections have no return record.
- **Project transfer** restores a trusted private project ZIP into a separate local folder. The upload limit is 72 MB. For larger archives extract to a new empty workspace, then open that workspace. Keep referenced parent projects separately. A flattened sharing proof contains only visible artwork and the approved credits. It cannot restore history.
- **Revision notes** compares two versions. To exchange reviews, start from copies of the same project. Select a common base, add notes to objects and inspect the exact comments and IDs in the list. Save the review JSON and compare it in the second copy. No drawing or original passages are attached automatically. A comparison does not overwrite either document.
- **Content packs** installs local, versioned data presets for teaching topics, material and palette pairs, axial assemblies and publication settings. Download an example, edit its fields and raise its revision for updates. Disable or roll back from the same panel. Do not place credentials or private paths in a preset.
