# Inside the drawing

[PowerPoint round trip](v1.4.8.md) · In the standalone Browser Studio editor, choose **Export → PowerPoint round trip** to send an editable PPTX and merge the returned file.

[Interactive figures and offline review](v1.4.7.md) · In the standalone Browser Studio editor, choose **Export → Interactive figure** for sharing controls, linked captions and responses.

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

Open [Browser Studio](https://sci-vector.pages.dev/import). Choose **New figure** for a blank page with an editable title. **Open file** accepts a Sci Vector graph, a private `.project.json` backup or a CSV/TSV table. Pasting two columns from a spreadsheet works too. To work from a CIF, COD ID, PDB ID or chemical structure, start in **Drawing tools** and choose **Open in Studio** after checking the structure. The gallery, fixed vesicle sections and processed PNG studies use supplied examples.

Under **Chart your data**, put labels first and values second. Check the row count and **First row is a header** before you create the chart. With a header, the second column name becomes the chart title. **Change data** returns to your input. For a CSV with named columns and intervals see [Data charts](#data-charts). Tables stay in the tab unless you save the project or choose to share the figure.

Click the drawing title at the top to return to My figures. **Continue editing** keeps the selection and undo history while the tab stays open. For a local checkout, run `python tools/preview_site.py --studio --port 8736`. Using the same port lets the same browser profile find its previous saves.

[Watch two 32-agent sessions](https://sci-vector.pages.dev/swarm) at 1×, 4×, 8× or 16×. The player starts at 8× with the shared plan. It loads the selected recording on demand and makes no model calls.

In Browser Studio, **Cursor swarm** replays the visible layers locally with up to four named cursors. Starting without a drawing loads a bundled example. Pause, scrub or change playback speed and press **Esc** to edit. The replay runs on a copy without any model calls or changes to exports.

Choose **Draw with agents ↗** to open a separate connected editor with a fresh canvas. It can send four requests to your own browser-compatible API. The offline tab keeps its original figure and network restrictions. For your signed-in Codex or Claude Code client, use [local Studio](studio.md#draw-with-agents).

Pick a part on the drawing or in **Figure key**. The arrows beside the selected name step through related parts, such as the five receptors. The eye beside a group controls its members together. Open **Layers** or press **/** to search all layers in stacking order and hide or lock one at a time. **Source** shows the original layer and any available record. Use the back arrow above Layers to return to the key.

Choose **Shaded** to recolour a set of paths while retaining highlights and shadows. For direct paint edits, choose **Fill** or **Stroke**. Choose **Local** below the drawing for help. The input accepts one command at a time in English or Chinese. You can use a selected layer, its name or ID, or a data row from a chart. For instance, if your table has a row called Highlands, “Make Highlands hot pink” changes its data mark. For a selected layer, try “把它改成粉色”, “Make it #238A82”, “Move it right 12 px”, “Shrink it by 10%”, “Hide this” or “Restore this”. Press Enter to preview, then Enter to apply or Esc to cancel. If several layers match, select the one you want. These commands run in the tab without a model.

**Review** compares the current drawing with the version you opened. Drag the divider or use its arrow keys. Select a change and choose **Edit this part** to return to that layer. The comparison covers artwork, visibility, locks and page settings. Check scientific claims against the source.

Drag the dividers to resize panels. **Locate** zooms to the selection. **I** isolates it for inspection. **F** hides the panels and **Esc** returns. The sliders icon opens view settings and shortcuts. On smaller screens it also holds file and drawing tools. Dark mode, grid, rulers, background and the example’s **Labels** toggle affect the workspace only.

- Zoom with the wheel at the pointer, hold Space and drag to pan, or pinch with two fingers. **0** fits the page. **Snap** displays alignment guides during a drag. Hold Ctrl to bypass them.
- Drag on open space to enclose layers. Shift-click to toggle an object, or use **Select more** on a touch screen. Alt-drag makes a copy. Right-click for layer actions. Drag the round handle to rotate or the square handle to scale. Live text moves with the selection and stays upright.
- **Arrange** aligns one layer to the page or several to their joint bounds. Equal spacing needs three layers. **Ctrl/⌘+G** groups ordinary layers. Add Shift to ungroup them. Linked and adjustable objects have safeguards against losing their structure.
- Double-click a text label to edit it. Select digits or signs and choose **x²** or **x₂** for Unicode superscripts and subscripts. Check glyphs in the target font. **Arrow** creates a connector with editable endpoints, curve, tip and line width. Its endpoints stay in page coordinates when nearby objects move.

## Combine scientific drawings

**Open in Studio** on a source page opens a copy of the visible artwork. To add to an existing figure, choose **Sources** beside Figure key, open a source and choose **Insert into Figure** in the new tab. Keep both tabs open. Crystals, Molecules, Chemistry, Sections, Moiré, Vesicle, PNG studies and Gallery share this workflow. A large structure may require explicit approval for a simplified copy. Check which information the prompt says will be omitted.

**Insert** adds a local graph or gallery plate. It allocates new layer IDs and preserves internal links. **Arrange → Arrange as panels** places 2–12 complete selections in a grid, keeping the parts of each inserted figure or scientific object together. Select all relevant layers first. A title or other independent layer counts as its own panel.

For adjustable objects use **Scientific object**. Change settings in the preview, insert the result, then select any of its layers to revisit the settings. Applying a new recipe replaces the object's geometry and can overwrite hand edits. Check the warning and use Undo if needed. For Chemistry, Crystals and Molecules, double-click a transferred object or choose **Edit in …** in the inspector. A new tab opens with the original settings. Change the view and choose **Update in Studio**. Keep the Studio tab open. If you have edited the drawing since opening that tab, reopen the object from the current revision. Studio fits the new artwork inside the old bounds and keeps other layers. It asks before replacing hand edits. Use Undo to recover the previous drawing. Check any surrounding annotations after changing a view. Locked, hidden, interleaved or externally referenced objects must be resolved before replacement.

Private projects can now contain complete CIF files (including unselected blocks), SMILES, coordinates, measurement choices and scientific settings. Only transfer files you want included in the project. Molecules stores public identifiers and view choices. Rebuilding a non-bundled or rotated model can require network access. Other source pages and plain graph exports provide editable layers without the original viewer settings.

- The Moiré calculation uses two ideal triangular lattices. Choose twist angle or theoretical period as the input. Vesicle and mitochondrial sections are schematics.
- Protein controls use bundled backbone traces. Position 1 means the first observed Cα in a chain. Author residue numbers can differ. Side chains and ligands are omitted. Crystal controls use bundled CIFs and show the space group, cell data and view-specific details. Inspect bond lengths in layer names.

## Save, recover and export

**Projects → Enable local saving** opts into IndexedDB storage for this and future drawings on this origin. Ctrl/⌘+S opens Projects or saves now. Check for **Saved locally** before closing. With local saving on, returning to Studio without a direct link reopens the most recent local drawing and its last selected visible layer. Explicit links to examples and new figures take precedence. Use **Projects** to open other drawings or **History** to compare versions and restore an older one as a copy. Turning off local saving keeps existing projects and stops automatic reopening. A crash can lose edits made after the last completed save. Limits are 50 projects, 12 versions each and 128 MiB overall. Local saving is unavailable in the connected editor.

**Download private project** saves one unencrypted version, including hidden layers, groups, sources, locks, output width and object settings. Reopen it with **Import private project**. Keep original evidence and data files separately. Clearing browser storage, changing the site or port, and switching browser profiles can make previous saves unavailable.

**Export → Studio** saves the visible drawing as a portable graph without private project settings or undo history. The export dialog reports vector dimensions, minimum type size and PNG resolution. The 89 mm and 183 mm previews use the same relative scale. Select underlined text below 6 pt or a finding in **Figure checks** to locate the layer. These underlines stay out of the file. **Page setup** rescales the artwork proportionally. Column and Wide set the initial vector output width to 89 or 183 mm. **Export** can override that width for SVG and editable PPTX. **Print / PDF** uses the browser print settings. For a dimensioned PDF use [publication preflight](publication.md).

## Edit a saved graph

1. Choose **Open graph** on the vesicle page. Select or drop a `graph.json` exported by Studio or the browser. The editor reads `sci-vector.graph/1` files. Open source images, presentations and project folders in [Studio](studio.md).
2. Select a layer on the drawing or by name. Drag it or use the arrow keys. Shift moves it ten drawing units. Check any connecting lines after a move. They stay in their own layers.
3. **Layer name** changes the name in the menu. **Live text** changes the drawing. Press Enter to finish an edit or Escape to cancel. Text drawn as paths has no text field. Check longer labels for fit.
4. Choose a mark in the enlarged view or the menu. Pick **Fill** or **Stroke** and a colour. **All paths** leaves live text alone. **Restore layer** returns to the file you opened. Undo and redo work across layers.
5. Choose **Export → Studio** to save a new graph with the edits. You can also export the whole drawing as PowerPoint, SVG or PNG.

Once the local graph editor loads, you can go offline to edit or import another local graph. It never uploads your file. Gallery plates, generators and structure samples load from the static site on demand. By default, edits live in this tab until you save them.

The browser accepts up to 32 MiB, 4,000 layers, 30,000 marks and 500,000 path commands. Double-resolution PNG export requires a source page of at most 8 megapixels and 8,192 units per side. For larger graphs or PowerPoint slides with over 50,000 lines of text, use Studio.

## Optional AI editing

In [Browser Studio](https://sci-vector.pages.dev/import), select a layer and choose **AI edit** beside the command input. The connection panel loads on demand. It works on the current figure and uses its undo history. Studio has no built-in model. The panel can propose colours and changes to existing labels. **Copy & paste** lets you use a separate chat without entering a key. The [separate connected editor](https://sci-vector.pages.dev/connected) remains available without project storage. The vesicle and PNG study pages also support AI edits.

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

## Data charts

Choose **Scientific object → Data chart · CSV**. Replace the example by pasting text or loading a local UTF-8 CSV file (up to 64 KiB and 32 data rows). Set a title and choose **Dot plot**, **Horizontal bars**, **Lollipop** or **Ordered profile**. The profile connects at least two rows in CSV order at equal spacing. It does not infer time or a numeric axis from the labels. The example below uses illustrative values only.

```csv
id,label,value,low,high,unit
a,Control,4.2,3.6,4.9,mg/L
b,"Group 1, day 3",5.8,5.0,6.4,mg/L
c,Group 2,7.1,6.3,8.2,mg/L
```

- Supply **label** and **value**. Use a stable **id** for each row. If omitted, the label becomes the ID, so a rename appears as removal and addition. Duplicate IDs are rejected.
- Include both **low** and **high** for absolute interval endpoints. Each interval must contain its value. Select **95% CI**, **SD**, **SE** or **Range** only if the supplied endpoints have that meaning. Otherwise explain them in the figure caption. The editor does not compute statistical uncertainty.
- Optional **unit** values must agree across the table. No automatic conversion occurs. Use a decimal point and quote fields containing commas. Use one line per row.
- Leave the axis fields empty for automatic limits, or enter bounds including every endpoint. Bars and lollipops require a zero baseline. Choose **Fix current axis limits** to compare revisions on the same scale. If new values fall outside those bounds, edit the limits or use automatic limits.
- **Row colours by ID** follows a row when it moves. Choose **As entered**, **Compact**, two or three decimals under **Values**. Positions use numeric values before display rounding. Very small nonzero numbers keep a nonzero label. Input numbers longer than 24 characters use compact labels.
- Choose **Insert object**. Use the existing figure layout tools to arrange it with artwork. Select any chart layer to revise it. Review added, removed, reordered or changed rows and any scale or unit change, then tick **I checked these changes** before applying. **Undo** restores the previous version. Cancel by switching objects without applying.
- Keep an unencrypted private project for future revisions. The plot stays editable as drawing elements in SVG and PowerPoint. Those exports do not include a live spreadsheet link. To create a linked plot directly from a molecular structure, see [Plot pinned distances](chemistry.md#plot-pinned-distances).

## Publication layout

Choose **Arrange → Publication layout**. Use all visible panels or select complete objects. Each scientific object, inserted figure or separate layer takes one cell in drawing order. Choose 2–12 panels, unlock affected layers and reveal any hidden members. Group separate annotations first.

Preview at **89 mm** or **183 mm**. Adjust the columns, gap and margin. **Fit page height** keeps the current height when other layers need the page. Editable panel letters use 9 pt. Cancel with Escape or apply the layout as a single undoable change.

In **Export → Figure checks**, select a warning to locate the relevant layer. The list flags text below 6 pt, strokes below 0.25 pt, artwork beyond the page, intersecting panel bounds, hand-edited charts, missing interval descriptions and unresolved distance updates. Bounds can include empty space. Check overlaps, spelling, scientific meaning and journal requirements on the final export.
