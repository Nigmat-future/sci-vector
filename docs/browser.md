# Inside the drawing

[Open the vesicle](https://nigmat-future.github.io/sci-vector/) · [Open six PNG studies](https://nigmat-future.github.io/sci-vector/studies.html)

The browser edition has two pages of prepared artwork. It requires a current browser with JavaScript, SVG and the Compression Streams API. The pages load static files from GitHub Pages. Manual edits, the built-in **Preview** command and exports run in the tab without an account, Office or a model. Session storage keeps changes between pages when available. Export your work before closing the tab.

**AI edit** is optional. [Use your own API key, Base URL and model, or link a signed-in Codex or Claude Code client](connections.md). Check **Inspect shared data** before sending a request. By default only the selected layer and basic drawing details accompany your instruction. Review the proposed figure before choosing **Apply changes**. Your provider or client controls usage and billing.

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

## Files and reproducibility

PowerPoint files use native freeforms, groups and text boxes. SVG is a standalone vector drawing. PNG is a raster image at twice the drawing dimensions. Open the JSON download as a graph in Studio. A graph carries paths and text. For further pixel-level corrections, open the original PNG in Studio.

The static site lives in [play](play/). To regenerate its data, use the project environment and run these commands from the repository root.

```sh
python tools/build_play.py
python tools/build_studies.py
```

The `.svz` files are gzip-compressed JSON. The vesicle stores path coordinates to 0.01 drawing unit. Its detail layout comes from the same Studio routine used to generate the animation. The six studies keep the reconstruction graphs and source links. Different OCR or font environments can produce different results.

Use `python -m pytest tests/test_play_pptx.py` with Node.js 18+ to exercise the PowerPoint writer. For browser checks, install Playwright for Python and set `SCI_VECTOR_BROWSER=chrome` with Chrome installed, then run `python -m pytest tests/test_play.py`. The tests intercept static files and API responses. The MCP test starts the connector on loopback and uses a test client. No personal credentials are required.
