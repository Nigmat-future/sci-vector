# Inside the drawing

[Open a graph](https://nigmat-future.github.io/sci-vector/import.html) · [Vesicle](https://nigmat-future.github.io/sci-vector/) · [PNG studies](https://nigmat-future.github.io/sci-vector/studies.html) · [Molecules](https://nigmat-future.github.io/sci-vector/molecules.html)

Use a current browser with JavaScript, SVG and the Compression Streams API. The pages load static files from GitHub Pages. Manual edits and exports run in the tab without an account, Office or a model.

## Compare sections and lattices

- [Vesicle sections](https://sci-vector.pages.dev/sections) uses the [three fixed cuts](section-series.md) from Studio. Choose a cut below the plate and switch between two-tone, full colour and hatched views. **Enlarge detail** keeps the same field in view as you change cuts. SVG and PDF save the entire selected plate at 183 mm. PowerPoint includes all three cuts in the selected style.
- [Moiré patterns](https://sci-vector.pages.dev/moire) shows [two triangular lattices](moire.md) at equal spacing. Select **Both** and move the twist slider from 5° to 9°. PowerPoint captures both editable groups at the selected twist.

Copy the address after changing the controls to share that view. For a local build, the checked-in files under `docs/play` are ready to serve. Run `python tools/build_visual_studies.py` after changing the Studio artwork. Use `--only sections` or `--only moire` to rebuild one study.

## Browse the gallery

[Open the gallery](https://nigmat-future.github.io/sci-vector/gallery.html?plate=paired) or run `python tools/preview_site.py` from a checkout for a local preview. The preview serves only the static site on loopback. Stop it with Ctrl+C or restart after four hours.

The index includes eight structures in thirteen styles, a paired nucleosome view with a separate chain, and two schematic scenes. Choose a drawing to see the source and limitations. **Copy link** saves the plate and style. A loopback link works on this computer while the server is running. **PPTX** and **SVG** download the current drawing. **Remix figure** opens a local editable copy. Use **Open with optional AI edits** to open the same starting point in the connected editor.

## Compose a figure

Choose **New figure** to start with a live title. Use **Page** to set a title and page dimensions. Changing the page scales the drawing proportionally to fit and centres it. The column presets specify proportions in drawing units. Use [publication preflight](publication.md) to check physical output sizes.

- **Insert** adds another Studio graph or gallery plate. The new layers start selected together. A duplicate or insert has fresh IDs and keeps links between the copied objects.
- Draw a rectangle on open space to select enclosed layers. Shift-click to toggle an object or turn on **Select more** and tap. Drag or nudge the selection together. The inspector edits the first selected layer.
- Use **Arrange** to change the stacking order, align, duplicate, scale or delete layers. One layer aligns to the page. Multiple layers align to their joint bounds. **Group as one layer** combines the marks into a single editing target at the frontmost selected position. Undo separates them before leaving. Linked layers are protected when a merge or deletion would break a reference.
- **Text** adds a live label. Check the fit of long labels and the endpoints of any connecting lines after an edit. **Print / PDF** opens the browser print dialog with editing guides removed. For a dimensioned vector PDF use Studio.

Save the graph to keep the edited drawing, including page size, painted paths and labels. The graph does not carry undo history, evidence files or the original recipe. Keep them separately.

## Edit a saved graph

1. Choose **Open graph** on the vesicle page. Select or drop a `graph.json` exported by Studio or the browser. The editor reads `sci-vector.graph/1` files. Open source images, presentations and project folders in [Studio](studio.md).
2. Select a layer on the drawing or by name. Drag it or use the arrow keys. Shift moves it ten drawing units. Check any connecting lines after a move. They stay in their own layers.
3. **Layer name** changes the name in the menu. **Live text** changes the drawing. Press Enter to finish an edit or Escape to cancel. Text drawn as paths has no text field. Check longer labels for fit.
4. Choose a mark in the enlarged view or the menu. Pick **Fill** or **Stroke** and a colour. **All paths** leaves live text alone. **Restore layer** returns to the file you opened. Undo and redo work across layers.
5. Choose **Export → Studio** to save a new graph with the edits. You can also export the whole drawing as PowerPoint, SVG or PNG.

Once the local graph editor loads, you can go offline to edit or import another local graph. It never uploads your file. Inserting a gallery plate needs the static site. Edits live in this tab until you export them.

The browser accepts up to 32 MiB, 4,000 layers, 30,000 marks and 500,000 path commands. Double-resolution PNG export requires a source page of at most 8 megapixels and 8,192 units per side. For larger graphs or PowerPoint slides with over 50,000 lines of text, use Studio.

## Optional AI editing

The [connected editor](https://nigmat-future.github.io/sci-vector/connected.html) can propose colours and changes to existing labels. To bring work from the local editor, export a graph, then open the file in the connected editor. The two editors keep separate copies. An ordinary local tab loads no model code. The vesicle and PNG study pages also support AI edits.

Choose **AI edit** to [use your own API key, Base URL and model, or link a signed-in Codex or Claude Code client](connections.md). **Test connection** sends a fixed short request with the chosen model and credentials. It excludes the figure, title, selection and instruction. Your provider may charge for the test. Check **Inspect shared data** before sending an edit request. By default only the selected layer and basic drawing details accompany your instruction. The image option shares the full preview. Review the proposed figure before choosing **Apply changes**. Closing the dialog clears the key.

## Take apart a receptor

1. Choose **Unfold** under the enlarged view. Scrub the slider to stop between the original and the full grid.
2. Select a stroke in the enlarged view or choose it from the **Edit** menu. Pick a colour. Choose **Whole layer** to work on the whole group again.
3. Choose **Export → Detail as shown → PowerPoint**. With the grid open, the slide has 475 independent native shapes. With the grid closed, the receptor is one editable group. **Full drawing** keeps the original composition and includes the visible layers, with your edits.

Drag a layer in the main drawing or use the arrow keys. Shift moves it ten drawing units. An edit that would crop a layer at the page boundary is refused. The leader line and selection marks belong to the editor and stay out of the download.

Try **Make the second receptor teal and move it up 20 px.** Choose **Preview** and then **Apply**, or press Escape to cancel. The browser supports a small English vocabulary for this illustration. Guide contains examples. Use [Studio](studio.md) for compound instructions in English or Chinese, target clarification, version history and your own files.

The vesicle is an original schematic illustration. The grid describes how the artwork was drawn. Neither view provides measurements.

## Check a reconstruction

Each study starts with an independently published diagram. Studio processed the flattened PNG ahead of time. The browser receives that PNG and the resulting drawing. Select a node, arrow or label, compare the original and inspect the selected object. For a ring with a live number, change the number in **Live text**. **Restore object** reverses changes to that object.

Use **Isolate** to see which strokes share a layer. The export menu offers the whole drawing or the selected object. Inspect symbol spacing, label ownership and line endpoints before reuse. A longer replacement label can collide with a neighbour. Subscripts can appear inline. See the [test method and credits](reconstruction-external.md).

## Draw a molecular structure

Choose **Molecules**. Eight specimens are ready in all thirteen styles. Select a named part, change its colour and export the drawing. **Spotlight** keeps the selected part in colour and sets the rest in grey. A ribbon is a schematic of the backbone. The [structure guide](structures.md) explains the data, assembly and limitations.

Enter a PDB ID or a UniProt accession. A UniProt lookup uses a prediction from AlphaFold DB. Drag to turn the backbone, or focus the drawing and use the arrow keys. Press Enter to redraw or Esc to cancel. **Export → Copy link** includes the entry, view, style, visible colour overrides and Spotlight. Anyone with the link can read those values. **Export → Compose figure** sends a copy to the local editor in another tab on this site. Save a graph to preserve exact artwork if a structure changes later.

Drawing a new entry or turning a specimen loads Pyodide and scientific packages from jsDelivr and fetches coordinates from RCSB PDB or AlphaFold DB. Those archives receive the identifier. The worker draws inside the browser. Use the local command for oversized assemblies or unpublished mmCIF files.

## Files and reproducibility

PowerPoint files use native freeforms, groups and text boxes. SVG is a standalone vector drawing. PNG is a raster image at twice the drawing dimensions. Open the JSON download as a graph in Studio. A graph carries paths and text. For further pixel-level corrections, open the original PNG in Studio.

The static site lives in [play](play/). To regenerate its data, use the project environment and run these commands from the repository root.

```sh
python tools/build_play.py
python tools/build_studies.py
python tools/build_molecules.py
python sci-vector/scripts/sci_vector.py structures 1AOI --plate --look layered --detail chain:I -o out/paired
python sci-vector/scripts/sci_vector.py scene examples/composition/membrane.json -o out/membrane
python sci-vector/scripts/sci_vector.py scene examples/composition/leaf.json -o out/leaf
python tools/build_gallery.py out/paired out/membrane out/leaf
```

The `.svz` files are gzip-compressed JSON. The vesicle stores path coordinates to 0.01 drawing unit. Its detail layout comes from the same Studio routine used to generate the animation. The six studies keep the reconstruction graphs and source links. Different OCR or font environments can produce different results. The molecule build downloads missing coordinates into the structure cache. Use `python tools/build_molecules.py --engine-only` to refresh only the worker's Python archive.

Use `python -m pytest tests/test_play_pptx.py` with Node.js 18+ to exercise the PowerPoint writer. For browser checks, install Playwright for Python and set `SCI_VECTOR_BROWSER=chrome` with Chrome installed, then run `python -m pytest tests/test_play.py tests/test_play_import.py tests/test_play_gallery.py tests/test_play_molecules.py`. The tests intercept static files and API responses. The graph round trip also runs with the browser offline. The MCP test starts the connector on loopback and uses a test client. No personal credentials are required.
