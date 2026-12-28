# Sci Vector Studio

[Open the browser workspace](https://sci-vector.pages.dev/import) or [read the browser guide](browser.md#compose-a-figure). On Windows x64, [download the latest Studio](https://github.com/Nigmat-future/sci-vector/releases/latest/download/Sci-Vector-Windows.zip). On another system, [run the source](#run-locally). Extract the entire Windows folder before opening `Sci Vector.exe`. Keep its terminal open while you work. This portable build is unsigned.

Start with one edit. In the vesicle drawing, enter **Make the second receptor blue.** Press Enter to preview, then choose **Apply edit**. The blue receptor stays selected. Press **I** to inspect the drawing at full size.

[![The upper right receptor turns blue in an otherwise unchanged vesicle drawing.](media/studio.png)](media/studio.png)

[Open the receptor in PowerPoint](media/receptor.pptx?raw=true) · [Open both views on one slide](media/vesicle-detail.pptx?raw=true)

## Workspace in 1.4.4

Drag a divider to resize a panel. Press **/** to search layers or **Shift+F** to focus on the canvas. Check the preview before exporting a multi-panel figure. For a round trip through PowerPoint, keep the full editable deck and its checkout record. Submission copies and selections cannot merge back into the project.

## Visual studies in 1.4.3

- **File → Crystal structure · CIF → [Linked views](crystals.md#follow-an-atom-across-views)** follows a selected atom through a molecule, its ellipsoids when available and crystal packing.
- **Tools → Cutaway studies → [Compare three vesicle cuts](section-series.md)** shows a fixed field at three depths and enlarges it 3×. The first render can take tens of seconds.
- **Tools → Draw & compare → [Moiré patterns](moire.md)** lets you turn one of two dot lattices, inspect the resulting pattern and download an editable teaching slide.

## Coordinate colours

Choose **Colour** to preview a palette on the whole drawing or selected layers. **Save map** keeps the replacements for another figure. Check the greyscale proof and legend, then apply the preview as one revision. [Colour guide](studio-palette.md)

## Review a dense schematic

Open a PNG or JPEG from **File**, then choose **Review**. **Simplified regions** lists the contours and flat shapes that needed less detail to fit the drawing. Select a name to locate the shape, use **Compare** to check the original and choose **Retrace this region** for a closer trace. Other layers and the previous version remain available. Unlock and show the layer first. If the source is too dense for a closer trace, crop the region and import it separately.

A flat replacement is an approximation. Check holes, adjacent labels and thin lines against the original. A traced arrow can be a painted silhouette with inferred endpoints. Check its position after moving nearby parts.

## Open a 2.5D illustration

Choose **File → 2.5D illustration** and pick one of eleven subjects. Studio draws it on your computer. This takes a minute or two and can be cancelled. The result opens as a new project.

[![The Studio gallery of finished illustrations, with a synapse, a vesicle, a neuron, an artery wall, alveoli and a kidney in view.](media/illustration-gallery.jpg)](media/illustration-gallery.jpg)

Each part is one named group, such as **Proton pump** or **Golgi apparatus**. Drag it, recolour it or hide it, then export the figure. The paper and its shadow start locked. A moved part keeps the light and the outline it was drawn with, so small moves look best. To change the cut, the light or the anatomy, [edit the subject file](../sci-vector/references/sculpt.md) and draw it again, or ask Codex to do it.

The illustrations are schematic. Shapes, colours, sizes and counts are not data.

## Edit a 2.5D scene

Open **File → 2.5D scene** when the cutting plane, the camera or the light has to stay adjustable. These scenes are plainer. Choose a cell, tissue block, kidney or vesicle, or start with **New scene**. The section editor runs locally in Studio. The hosted browser edition does not include it.

[![Studio showing a cell section with camera, cutting plane, light and object controls.](media/spatial-studio.png)](../sci-vector/references/spatial.md)

Drag a part to move it across the view. Use **Object** for its depth, dimensions, parent and finish. To make a wedge, add a second plane under **Section**. **Save recipe** keeps the spatial model. **Create new figure** opens a separate project with the projected paths. Flat edits stay with that project. See [Spatial sections](../sci-vector/references/spatial.md) for the geometry, lighting and export limits.

**Camera → Suggest view** compares three angles for a presentation, paper or cover. Only the camera changes. Use **Compare** to see a change against the starting view. **Restore draft** recovers a saved section. A new projection keeps a link to the source project. Edits made directly on a projected figure or in PowerPoint stay separate from a new rendering.

**Hidden or too small** lists parts with fewer than 24 visible pixels at draft size. Click a name to locate its centre and inspect its coordinates. **Move to cut surface** previews a possible new position beside the current view. Check whether moving the part and its attached children preserves the scientific meaning. **Create moved copy** saves a new project. **Cancel move** leaves the scene and its saved draft unchanged.

## Choose what to send

- **Editable figure** keeps the curves editable. When working with an imported presentation, check for other slides and speaker notes.
- **Share a flattened copy** creates a PNG, PDF and single-image PPTX. Review anything visible in the artwork and confirm the credits. Send the ZIP to include `CREDITS.txt`.
- **Private project with history** preserves revisions and source material. Extract it into a new empty folder and follow `REOPEN.txt`. Keep this archive private.

## Run locally

Use Python 3.11 in a fresh environment. Run commands from the repository root. The first launch opens a local browser tab. Keep the terminal open and press Ctrl+C there to stop the server.

```bash
python -m pip install -r sci-vector/requirements.txt
python sci-vector/scripts/sci_vector.py studio serve
```

The server binds to `127.0.0.1` on a free port. It serves its own scripts, typefaces and images. No account or model credentials are required. To use a different library and open the printed address manually, run the following command.

```bash
python sci-vector/scripts/sci_vector.py studio serve --workspace out/library --port 7427 --no-browser
```

Your default library is `~/Sci Vector`. **File** shows its projects. Studio remembers the last one in the browser when available. A new library starts with a fresh vesicle. Use **File → The vesicle** to make another copy.

Keep the library private. It can contain manuscript excerpts, input images, full presentations, project history and previous exports. Back up the whole library with the app closed. Share the reviewed output files. A full native presentation can still contain other slides, hidden objects, notes, embedded material and document properties.

## Draw with agents

Many cursors can draw one figure together. Each cursor is a separate agent in your own Codex or Claude Code. From source, run `python sci-vector/scripts/sci_vector.py swarm` or double-click [Start-Cursor-Swarm.cmd](../Start-Cursor-Swarm.cmd) in the Windows bundle or checkout. In an open project, choose **Swarm** or **Motion → Draw with agents**.

1. Describe the picture, choose the number of cursors and pick **Codex** or **Claude Code**, each with up to 32. Press **Start**.
2. An art director session plans the picture for about a minute. Then all agents draw at the same time. The list on the right shows what each one is doing.
3. **Stop** ends every session and keeps the strokes made so far. **Hide** closes the window while the drawing continues.
4. **Apply layers** adds the drawing to the figure. One **Undo** removes it.

Each cursor uses your account's allowance. The brief and pictures of the canvas, including artwork already on the page, go to the client you choose. **Motion → Cursor swarm** replays the recorded session afterwards.

To use your own API or a local model, follow the link at the bottom of the Swarm window. It opens the three-part mode, where four agents arrange catalogue artwork and write captions. See the [Cursor Swarm guide](../sci-vector/references/swarm.md) for details.

## Draw and revise a molecular structure

1. Choose **File → Draw a molecular structure**. Enter a public ID such as `6X18` or `pdb_00006X18`. **Start with a description** can fill the ID for you. Only **Fetch structure** contacts RCSB. It sends the ID for coordinates and optional ECOD or CATH boundaries, reusing cached responses. Cancel the task to keep the current project. For unpublished or offline work, use **Open mmCIF** with an uncompressed local file.
2. Read **Structure notes** for missing chains or components. In **Structure settings**, adjust the style, XYZ angles, grouping and chains. **Redraw as new project** retains the original mmCIF and links back to the source project. Private archives include coordinates and settings. Earlier projects without coordinates remain editable. To redraw one, open the original file again.
3. For a single polymer, review **Residue regions**. Public boundaries are provisional. Verify the neutral region labels against the structure and paper. Use author chain IDs and inclusive author numbers. For example, `A:1-60,90-105; A:106-170` makes two regions, the first with two spans. Uncovered residues stay separate. If boundaries are unavailable, use manual ranges or keep the chain colours.
4. In **Ligands and other components**, review the selected compounds. Projected markers may be shown in front of the surface to keep them visible. They do not establish solvent exposure. Choose a **Ligand pocket** for a close-up with [measured distances](structures.md#ligand-pockets).
5. For a layered assembly, open **Explode**. Check the full assembly, edit the proposed labels, then choose **Preview exploded view** and **Render full view**. Each step creates a new project. Both tasks can be cancelled. Water and ligands are omitted from the separated drawing. The added space has no physical scale.

## Work on the drawing

In the workspace build, use **Layers**, **Assets** and **Recent** to search the current drawing, illustrations and projects. Press **/** for search, **Shift+F** for focus mode and **Esc** to return. Drag either divider to resize a panel or double-click it to reset. Theme, grid, rulers and layout preferences belong to the current browser origin. The page itself retains its output colours.

| Task | Control |
| --- | --- |
| Select a subject | Click the figure, a letter or its name in the key. The count beside a name opens individual layers. Shift-click to extend the selection. |
| Move an object | Drag or use the arrow keys. Shift multiplies the nudge by ten. Alt-drag duplicates. Hold Ctrl during a drag to bypass guides. |
| Navigate | Zoom at the pointer with the wheel. Space-drag to pan, pinch with two fingers or press 0 to fit. |
| Transform | Drag a box to select several objects. Drag a scale or rotation handle. Shared transforms support up to 63 objects. Move attached PowerPoint connectors by their endpoints. |
| Examine a detail | Press I or choose **Isolate**. Press Escape to return. While isolated, **Export → Editable figure** defaults to **Selection only**. |
| Change a label | Double-click live text or press F2. **Properties** also lets you change the layer name independently. |
| Protect a layer | Use its lock. An edit that would change a locked object or attached connector is refused as a whole. |
| Undo or branch | Ctrl+Z undoes. Ctrl+Y redoes. The figure number opens the history. Select any saved version and edit it to branch. Earlier versions remain available. |
| Review your work | **Compare** shows the source image for a reconstruction or the first version of a drawing. **Review** shows linked excerpts, import notes or correction tools. |

The command field accepts [compound edits in English and Chinese](editing.md). Try **Make the receptor blue and move it up 12 px**. Choose the intended receptor on the figure or in the list. Check each target and any connected changes. Applying the whole edit saves one revision. Undo restores both position and colour. Ordinals follow layer order unless you specify a direction.

If you have a trusted local inference server, you can enable [experimental model suggestions](local-model.md) for a separate preview or for tentative names in **Review**. This feature is off by default. The normal command field never sends a failed request to a model.

- `Move receptor-2 left by 18 px`
- `Enlarge the selected receptor by 15%`
- `Set opacity of receptor-2 to 65%`
- `Recolor all receptors #2459B6`
- `Lock receptor-1`

A full edit preserves the canvas. **Selection only** crops to the selected visible objects with a small margin. Neither output includes the editor’s selection outlines or its interactive letter key.

## Put two views on one plate

Choose **Make a detail plate** on the sample, or **Export → Illustrated detail plate** in any project. When several layers are selected, use **Enlarge** to choose one or keep them together. Set the title, label and optional plate number. Choose **Preview plate**, then **Prepare files**.

[![The full vesicle and an independent enlargement of one receptor.](media/vesicle-detail.png)](media/vesicle-detail.png)

The detail has its own group, `detail-receptor-2`. Changing it in PowerPoint leaves the small receptor alone. The printed **4.66× view** compares drawing scales on this page. The vesicle is a conceptual illustration. It provides no physical scale or experimental measurement.

Each plate includes editable PPTX, SVG, PDF and PNG, plus the figure graph and a 7.25-second timeline. Optional HTML, GIF, MP4 and PPTX animations move the detail from its source to the enlarged view and back. The HTML player works offline. PowerPoint uses successive key slides and Morph where available. See [animation compatibility](motion.md#playback-and-compatibility).

## Unfold a group

Select the blue receptor. Choose **Export → Unfold a group** and click **Preview animation**. Drag the timeline beneath the plate to 4 seconds. The drawing opens into 19 columns and 25 rows. Every cell holds one of the original shapes. The arrangement follows their tone and position so the silhouette remains visible at a distance. The shapes are drawing elements, not molecular subunits.

[Open the three-slide PowerPoint](media/receptor-parts.pptx?raw=true) · [How the animation works](motion.md#one-group-in-475-pieces)

Choose **Prepare files** for two still views in PNG and SVG, the editable graph, the timeline and the selected animation formats. HTML and PPTX are selected by default. In PowerPoint, open slide two and choose any shape in the Selection Pane. The names run from `!!part-001` to `!!part-475`. Each slide has its own copy. Keep the names in place for Morph.

To use your own drawing, select a visible layer containing 2 to 1,024 vector shapes and no text. If you selected several eligible layers, choose one in **Group**. The grid adapts to the number of shapes. The project and the original group stay intact. Imported presentations use the geometry the slide reader recovered. Check the preview before exporting.

## Bring PowerPoint edits back

1. Export **Editable figure** with **Selection only** cleared. Keep the complete `figure.pptx` and `checkout.json`.
2. In PowerPoint, work on a copy. For the example, move the first receptor. Leave the slide dimensions, object names and groups intact. Save the file.
3. In the same Studio project, modify the second receptor. Open **File → Merge PowerPoint edits → Open the revised deck**.
4. Compare the imported result and export to a new folder. The first receptor should have its new position and the second its new colour.

The full editable deck contains a checkout record for its project, revision, figure digest and page dimensions. A version number alone cannot identify an export. If a third-party editor removed the record, the CLI can read the original adjacent checkout file. Without either record, open the deck as a new project. Publication and cropped copies have no checkout. The export preview indicates which files support merging.

Studio locates the original slide by its presentation ID after reordering. It replays disjoint local edits and refuses overlapping edits, changes to locked objects, mismatched projects and incompatible branches. An unchanged deck leaves the revision and aliases intact. Panel replacement after an Office merge requires returning to a revision before that merge. Keep both copies when comparing a substantially reorganized deck.

An imported slide has two representations. The full PPTX keeps the source package and patches supported native shapes. Previews, cropped groups, print and motion exports use the paths and live text the [slide reader](office-reader.md) can recover. Images, charts, effects, gradients and complex typography can differ or be absent there. Check the import notes and reopen the full file in its target viewer. An extracted group or a detail slide is a separate deliverable and cannot be merged as the full project.

## Start from your own material

- **File → Open PPTX, PNG, JPEG or JSON** accepts one local file. The upload limit is 72 MB. PNG and JPEG inputs must also fit within 32 MiB, 18 megapixels and 8,192 pixels per side. Set the slide number, OCR or finer tracing under **Slide and recognition settings** before opening. Choose JSON for a saved graph or a self-contained [scene recipe](composition.md).
- To start with a scene, open [membrane.json](../examples/composition/membrane.json) or [leaf.json](../examples/composition/leaf.json). Studio turns the recipe into editable layers. **File → Download original recipe** retrieves the unchanged input. Export the edited graph to keep later revisions. The file picker accepts a single `sci-vector.scene/1` recipe up to 1 MiB with motifs, bilayers, text and callouts. For recipes that reference other files, run `python sci-vector/scripts/sci_vector.py scene scene.json -o out/new-scene` with the recipe path and a new output folder. Then open the resulting `graph.json` in Studio.
- For [schematic reconstruction](reconstruction.md), inspect boundaries and OCR in **Review**. Correct groups before moving or recolouring them. Compare against the source. An occlusion suggestion cannot reconstruct unseen artwork. Preserve original photos, instrument images, blots and plotted measurements.
- **Review → Outline an object** collects paint regions from a reconstructed image. Click around one subject, enter a name, then choose **Gather shapes**. Use **Undo point** to adjust the outline or **Undo** to reverse a saved correction. Paint beneath lifted label lines is an estimate.
- **File → Draw a molecular structure** accepts a [public PDB ID or local mmCIF](#draw-and-revise-a-molecular-structure). Check the source assembly and citation.
- **Spotlight** in the figure panel keeps one part of a molecule in a strong colour and turns the rest grey. You can also select parts on the canvas and choose **Spotlight** below it, or type “spotlight this” or “聚焦它”. Choose another part to move it and **Off** to bring every colour back. Moves and other edits still apply while it is on, and exports show what you see. A part you recolour in the spotlight keeps its new colour. The switch needs a drawing made with **Draw a molecular structure** in this version. Older projects, merged PowerPoint decks and an opened `graph.json` keep the colours they have. For drawings from the command line, use [`--focus`](structures.md).
- **File → Blank figure** creates a new canvas. **Library** searches the [illustrations](motifs.md) by ID, English or Chinese name. Choose the style, detail, angle and number of copies. The preview shows the cluster that will be added as one layer. Use **Add label** for live text.
- **File → Start with a manuscript** accepts a brief, searchable PDF, DOCX, Markdown, text or FigureSpec JSON. **Draw four compositions** offers Sequence, Focal point, Parallel views and Landscape. The local parser extracts a small number of statements. Use a curated FigureSpec for precise authoring. See [four compositions](narratives.md).
- **Review** links objects and arrows to the original excerpts. It flags possible quotation, direction, uncertainty, negation, numeric or unit mismatches. Editing a label leaves the original passage intact and marks that layer for review. A user brief provides art direction. It cannot substantiate a scientific claim.
- **Export → For publication** applies a width and raster resolution. **Run preflight** reports dimensions, small type, thin strokes, contrast and other findings. Read [print profiles](publication.md) and verify current instructions for the journal. Use the CLI for a printer-supplied CMYK profile.
- **Motion → Cursor swarm** in local Studio replays the recorded session of a figure that agents drew. For other figures it traces the visible layers with up to four illustrative cursors. **Esc** returns to the editor. The replay leaves the saved motion sequence and exported artwork unchanged.
- **Motion** accepts a short description in English or Chinese. Try “Highlight the first receptor” on the vesicle and choose **Preview sequence**. Use the slider to check the result. **Save sequence** keeps it with this version. **Discard preview** restores the previous animation. You can also set timing and transforms manually. For custom keyframes and captions, see [motion](motion.md).

## Check a reading before editing

For a PNG or JPEG, choose **Review → Read objects and labels**. For a manuscript, open **Read the source again** under the four compositions. Use **Download question** to inspect the source material. Unzip it, have a trusted reader fill the `reply` field of `reply-template.json`, and keep the digest. Choose **Open reply** and select the completed JSON. You can also explicitly request a [local model preview](local-model.md).

For pictures, hover over a proposed item or focus its checkbox to locate the outline on the original. Deselect unwanted items. **Apply selected** saves one undoable revision. Edited, locked and hidden objects are protected. Reopen the original as a new project if the source or its initial boundaries have changed.

For papers, compare the arrows with the quoted sentences. Those that need a look open with the reason. Correct their wording, direction or certainty, or remove them, and redraw. In a chosen figure, select an arrow and open **Properties** to reverse it or use an inhibition bar. **Cite a sentence** adds a relationship and compares it with its source, including when the reader proposed none. Check the experimental conditions and use a dashed arrow for qualified claims. You can change palette, drawing style and the cited methods strip before choosing a layout. **Restore previous draft** steps back through up to ten changes while this panel is open.

## Reproduce the demonstration

Use new output directories. The demo builder creates the original, a one-object edit, the extracted group, the plate and a scope report. It verifies that all nine other layers compare equal and that the demonstration decks contain no embedded pictures.

```bash
python tools/build_studio_demo.py out/vesicle
```

Add `--video` for silent H.264 video. Install FFmpeg with libx264 on PATH for MP4 output. Large scenes can take several minutes to encode. You can also control the same operations individually.

```bash
python sci-vector/scripts/sci_vector.py studio new -o out/project
python sci-vector/scripts/sci_vector.py studio inspect out/project
python sci-vector/scripts/sci_vector.py studio edit out/project --say "Make the second receptor blue." --preview
python sci-vector/scripts/sci_vector.py studio edit out/project --say "Make the second receptor blue." --expected 1
python sci-vector/scripts/sci_vector.py studio export out/project -o out/full
python sci-vector/scripts/sci_vector.py studio export out/project --only receptor-2 -o out/receptor
python sci-vector/scripts/sci_vector.py studio detail out/project --only receptor-2 --label "Membrane receptor" --folio "Plate I" --motion html pptx -o out/plate
python sci-vector/scripts/sci_vector.py studio unfold out/project --only receptor-2 --title "A membrane receptor" --folio "Plate II" -o out/parts
```

The [skill reference](../sci-vector/references/studio.md) covers further CLI operations, structured edits and version recovery. The browser library uses its own project identifiers. To move a CLI drawing into the browser, open the exported `graph.json` or full PPTX as a new project. A graph alone carries the artwork without its source index or history.

## Development and Windows builds

The normal application runs from source. To test or build the optional Windows folder, install the development requirements in an isolated environment. For the browser checks use an installed Chrome or Edge channel. In PowerShell run the following commands.

```powershell
python -m pip install -r requirements-dev.txt
$env:SCI_VECTOR_BROWSER = "chrome"
python -m pytest -q tests
python tools/package_studio.py out/windows
python tools/check_studio.py "out/windows/Sci Vector/Sci Vector.exe"
```

Append `--mmcif path/to/protein.cif` to the last command to check local molecular drawings and the spotlight in the packaged application. Without the browser variable the desktop interaction tests are skipped. Some older painting tests use optional local images and SlimSAM weights. These are separate from the built-in drawings and the local OCR workflow.

Keep the executable beside its `_internal` directory. The self-test uses a temporary workspace and closes only its own test process. The Windows build is unsigned. Python packages, native libraries, fonts and OCR assets have their own distribution terms. Review [credits and licenses](../CREDITS.md) before sharing binaries.
