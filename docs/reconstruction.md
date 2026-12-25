# Reconstruct an editable schematic

Use one local PNG or JPEG panel with visible contours, labels and a reasonably uniform background. The result contains native paths, curves and editable text. No Office application, network request or supplemental segmentation weights are needed. The optional OCR stage uses the locally installed RapidOCR package.

Keep the source for review. A colour match identifies paint only. It cannot establish a molecule's identity, direction of causation or experimental significance. Use original measurements for plots and retain original micrographs, blots and instrument images. The loader checks for dense texture and some forms of ticked axes. These checks cannot identify every experimental image.

## Try the command

Run from the repository root with the project's Python environment active. Each command needs a **new** output folder.

```sh
python sci-vector/scripts/sci_vector.py reconstruct examples/reconstruction/sample/mechanism/source.png -o out/mechanism
python sci-vector/scripts/sci_vector.py reconstruct examples/reconstruction/sample/joined/source.png -o out/before
python sci-vector/scripts/sci_vector.py reconstruct examples/reconstruction/sample/joined/source.png -o out/after --corrections examples/reconstruction/split.json
```

The last two runs illustrate why a visually close rendering can have the wrong object count. The bottom strip has no visible internal seam. The [three reviewed centres](../examples/reconstruction/split.json) divide that strip into three objects. Compare `parts.png` and `report.json` between runs.

Use `--no-ocr` to keep lettering as visible paths. Use `--detail` to raise the working resolution and allow more paint tones. Preserve these settings when replaying saved edits.

## Read whole objects

In the [earlier evaluation on 12 biological diagrams](validation/readers.md), the offline reader selected and correctly named 4 of 101 objects. Independently supplied outlines and names raised this to 36 of 101. Half of the images were refused. Inspect each group and nearby arrows before reusing the drawing.

The default command runs locally. It follows printed callouts and can group patches of paint at an unambiguous tip. A name from a leader is a suggestion. Check it against the original. A drawing with little text may still have many unnamed contours.

To supply names and rough outlines, export a question to a new directory. The first command stops after writing the question. It leaves the output directory free for the second command.

```sh
python sci-vector/scripts/sci_vector.py reconstruct panel.png -o out/plate --ask out/question
python sci-vector/scripts/sci_vector.py reconstruct panel.png -o out/plate --reply out/question
```

Between commands, inspect `out/question/task.json` and its PNGs. Write `out/question/reply.json` yourself or have a coding agent read those files. Use the coordinates on the rulers. Even on enlarged tiles, each position refers to the full, oriented input. Dense figures include overlapping crops. Report each part once. The following example assumes that the printed line with ID `label_011` reads “Plasma membrane”.

```json
{
  "parts": [
    {"name": "Mitochondrion 1", "outline": [[875,355],[884,341],[944,345],[980,363],[978,398],[899,394]]}
  ],
  "corrections": [{"id": "label_011", "text": "Plasma membrane"}]
}
```

Use the printed wording and number repeated instances. Omit uncertain parts. A reply processes the first 160 parts and the first 160 optional text corrections independently. Additional rows appear under `reading.skipped` in `report.json` with their original zero-based positions. An invalid row within these limits is also skipped. Only successful edits enter `corrections.json`. The question digest binds the reply folder to the exported task. Repeat the same input and settings, including any initial `--corrections`.

An explicit `--model api`, `--model claude` or `--model codex` sends visible figure pixels, recognized labels and geometry. The [local model](local-model.md) receives one view without rulers for up to 16 named boxes. Use only a connection approved for the figure. No provider is contacted by default. Choose one of `--ask`, `--reply` or `--model`.

In [Studio](studio.md), import the source image and use **Review → Read objects and labels** to preview a reply against the original. The outlines are selection guides. The final boundaries come from the underlying paint. Check the resulting groups and use Undo to reverse the entire batch.

For Python, use `reading_task(result)` from `reconstruction.reading` to build a question and parse the response with `reading_task(result).read(reply_bytes)`. Pass the result or a decoded reply dictionary to `reconstruction.apply(result, reply)`. Inspect `report["reading"]` and check all names and text before reusing the drawing.

## Output files

| Output | What to inspect |
| --- | --- |
| `graph.json` | Reopen the editable Scene with `studio.document.load_scene`. The graph stores artwork. Source pixels and the correction history are separate. |
| `figure.svg`, `figure.pptx`, `figure.pdf`, `figure.png` | Vector artwork, a one-slide deck of native objects, a vector PDF and a full-canvas PNG rendering. |
| `report.json` | Object and label inventory, review reasons, source and initial partition digests, warnings, PPTX audit and pixel comparison. |
| `parts.png`, `index.png` | A numbered visual guide and a 16-bit working-resolution ownership map. The guide may be reduced for dense panels. Read exact IDs from the map. |
| `comparison.png`, `preview.png`, `difference.png` | The oriented input, rendered SVG and highlighted differences at the working resolution. These previews do not test the desktop PowerPoint renderer. |
| `corrections.json` | Replayable edits bound to the source bytes, initial partition, OCR mode and detail setting. |

The CLI publishes the folder after exports and checks succeed. It rejects an existing destination and leaves the input file untouched.

## Python and pixel coordinates

```python
import json
import sys
from pathlib import Path

sys.path.insert(0, "sci-vector/scripts")
from reconstruction import Correction, correct, reconstruct, select
from studio.document import save_scene
from harness.exports import write_set

source = Path("examples/reconstruction/sample/joined/source.png")
result = reconstruct(source, ocr=True, detail=False)
ids = select(result, point=(205, 297))
split = correct(result, [
    Correction(op="split", ids=ids, points=[(205, 297), (405, 297), (605, 297)])
])
tiles = select(split, box=(110, 250, 699, 325))
assert len(tiles) == 3
edited = correct(split, [Correction(op="rename", ids=tiles, name="Tile")])
print(json.dumps(edited.report["corrections"], indent=2))

folder = Path("out/reviewed")
folder.mkdir(parents=True, exist_ok=False)
save_scene(edited.scene, folder / "graph.json")
write_set(edited.scene, folder)
```

`result.scene` is a `harness.scene.Scene`. `result.report` is a JSON-compatible dictionary. `correct` validates the entire batch and works on a copy. Keep the previous result to undo. A failed operation leaves it unchanged. Use the new result's IDs for subsequent edits. Reopening a graph alone does not restore pixel selection. Reconstruct the same original and replay the saved edits to resume it. A newer segmentation or OCR version can change the initial partition. If replay detects a changed digest, inspect the new inventory before applying any edits to it.

All public points, boxes, arrow endpoints and Scene units refer to **EXIF-oriented input pixels**. The origin is the upper left. The x axis runs right and the y axis runs down. Boxes use `[left, top, right, bottom]`, with right and bottom excluded. Reduced images map boxes outwards to working pixels. Points must land inside the input and stay distinct at the working resolution.

`select` accepts exactly one of `point`, `box` or `color`. Point selection prioritizes the topmost editable label box and returns the owning layer. Box selection uses intersecting visible pixels and label boxes, so a box inside a ring can return no objects. Colour selection compares each graphical object's dominant RGB paint. For example, `select(result, color="#4477AA", tolerance=18)` accepts up to 18 levels of difference in **each** channel.

`result.index` is a copy of the working-resolution ownership map. Its zero value denotes unassigned pixels, background or transparency. Look up other values using `report["objects"][i]["index_value"]`. Use the label inventory for text. The background layer, when present, is named `ground` and is outside the selectable inventory.

## Review and correction

`--corrections` accepts the saved envelope or a UTF-8 JSON array of operations. Prefer editing the `corrections` array inside the saved envelope. Replaying it against different source bytes, initial masks, OCR results or settings fails. A bare array has no such binding. Use `Correction.model_json_schema()` for the Pydantic fields and `Correction.model_validate(row)` for operation-specific validation.

| Operation | Required fields and behaviour |
| --- | --- |
| `split` | Provide one of `points` or `box`. An optional `ids` list specifies one graphical layer. A single point extracts a connected patch of similar paint. Two to 32 centres divide that layer's existing pixels by nearest centre. The first centre retains the layer ID. A box extracts only pixels inside the rectangle and must leave some outside. Specify an ID if the box hits multiple objects. |
| `merge` | Give at least two current layer `ids`. Retain the first graphical ID and preserve the existing native paint paths. A text-only group uses the first ID. An optional `name` labels the group. |
| `retrace` | Supply exactly one simplified graphical layer, for example `{"op":"retrace","ids":["obj_002"]}`. Trace the original working pixels in smaller native pieces when needed. The operation leaves neighbouring layers alone. If the full trace would exceed the drawing budget, the edit fails and the previous drawing stays intact. |
| `gather` | Give a `name` and an `outline` of 3 to 96 source-pixel vertices. At least 60% of a paint fragment must lie inside the outline to collect it whole. A nearby colour edge may divide a straddling fragment. A rough guide alone cannot draw a seam through uniform paint. Smaller nested groups remain separately selectable above larger groups. |
| `rename` | Supply `ids` and `name`. Several IDs receive numbered names. This changes the layer names and leaves label text intact. |
| `color` | Give a `#RRGGBB` value in `color`. Extract matching connected patches as separate objects, optionally restricted by `ids` and a `box`. An optional `name` names the selected objects. A narrow outline can remain with a matching fill. |
| `text` | Supply `text` with one label ID in `ids`, or a tight `box` around missed lettering on a plain backing. A graphical layer ID works if it owns exactly one label. Existing contours stay unchanged when correcting text by ID. |
| `attach` | Give `ids` in the order `[label_id, graphical_layer_id]`. Group the label with the chosen shape while retaining its position. |
| `detach` | Give one label ID in `ids`. That label becomes a separate layer. |

For `color` and single-point `split`, `tolerance` defaults to 24 and accepts integers from 0 to 100. A point in flat, uniform paint may select everything. Use several centres or a smaller box when the source gives no internal boundary.

```python
source = Path("examples/reconstruction/sample/occlusion/source.jpg")
result = reconstruct(source, ocr=False)
hint = result.report["occlusions"][0]
grouped = correct(result, [
    Correction(op="merge", ids=hint["fragments"], name="Interrupted bar")
])
assert hint["inferred_pixels"] == 0
```

Only combine those pieces after confirming the interpretation. The original visible parts stay disjoint. The middle blocker keeps its own pixels.

## Interpreting the report

- `objects` lists IDs, roles, visible geometry, names, colours, methods and bounds. `ink_box` covers the graphical mask. `box` also includes grouped labels. With one associated line, a shape uses that line as its editable name, up to 100 characters. An explicit correction takes precedence. `name_basis` records `geometry`, `label`, `manual` or `repeat`. For a repeated object, `name_source` points to a similar labelled instance. Check the association. Names may repeat. Use IDs to edit a specific instance.
- `families` suggests similar shapes, sizes and paints. `patterns` lists regularly spaced candidates within a family. Each entry has `kind` (`row`, `column`, `diagonal` or `circular`), `geometry`, `color`, spatially ordered `ids` and `needs_review`. A grid can yield both rows and columns. These suggestions leave the objects independent.
- `labels` records each line's own ID, owning `layer_id`, raw OCR text, current text and association. `inside` includes lettering in a closed hollow frame. `aligned` includes a nearby side label or legend key. It is a guess from position, so Studio asks before an edit relies on the name. For `leader`, the text belongs to the indicated shape and `leader_id` identifies the separately editable line or pointer. A line that ends in a round dot names the shape under the dot. It names nothing when the dot is on blank paper or across several shapes. Competing leaders can leave a label standalone. Use `attach` or `detach` to override an association.
- When the centre of a traced tip hits a small inset, the surrounding paint cannot claim its name by area alone. If too little of the inset is visible, the label stays separate. Studio asks before using names borrowed from repeated designs, pointers without a traced endpoint and automatic labels with OCR confidence below 0.90. A manual attachment or an explicit selection resolves the target.
- OCR checks the ink around each box and can retry a limited number of isolated glyphs locally. Check symbols, capitalisation, word spacing and indices. A pair of characters with a lowered index may become a single plain-text string. A missing font, weak OCR or an ambiguous repeated symbol can leave text as paths. `rejected` and `warnings` give the reasons.
- `arrows` lists straight-arrow candidates with measured tail and tip positions. `source` and `target` are possible nearby layers and may be empty. `editable_route` indicates a separate shaft and arrowhead. Curved, dashed or complex arrows can remain ordinary contours. Verify all directional interpretations.
- `review` lists layers that need attention. Check their `reasons`. Confidence combines geometric heuristics and local OCR scores. No score is a calibrated probability of scientific correctness. An unflagged object can still contain an undetectable seam.
- `leaders` records traced starts, tips and associated label boxes. A lifted leader or pointer has its own layer. `healed_working_pixels` counts the underlying paint pixels estimated from neighbouring colours. `healed_pixels` estimates their area in original pixels. These counts exclude paper and OCR erasure. Hidden artwork cannot be recovered from the flattened image.
- `occlusions` proposes aligned fragments for inspection. Page colour and the backing of extracted text are estimates. Partial transparency, small features, thin strokes, gradients and image edges may change. Inspect `dropped_working_pixels` and the difference image.

The `frame` method measures a closed opening and its surrounding stroke to separate a hollow node from attached connectors. Small terminals may stay with their stems. A narrow join between comparable solid lobes can yield separate objects when the outer silhouette also has a constriction. A closed dark outline can hold several patches of interior paint together. When a measured dot leader crosses matching paint, the two visible patches can share a layer. The leader keeps its own pixels. Check these choices against the original, especially for nearby symbols with similar colours.

Complete ovals, rings and rounded rectangles can become compact cubic paths, with separate outline and fill paths when both paints are clear. A straight leader may become a native stroke with an editable dot. Straight arrows need a shaft, a flare on both sides and a taper, including at a crossing or a perpendicular end bar. A dot or hollow terminal alone supplies no direction. Fitting a curve can shift the rendered boundary by a pixel. Inspect the difference image as well as the object count. More complex regions use bounded polygon and colour layers. Dense paintings, shadows, textured 3D artwork, heavy compression and touching symbols without visible seams can require manual splitting or a smaller crop.

## Bounds and validation

The input must be a single frame of at most 32 MiB, 18 megapixels and 8,192 pixels per side. Each side must be at least 8 pixels and the aspect ratio cannot exceed 13.3 to 1. The working long edge is at most 1,536 pixels, or 2,048 with `--detail`. The Scene retains the oriented original size.

Limits include 600 graphical objects, 160 text lines, 3,500 native shapes, 360,000 path commands per drawing, 48,000 commands per traced shape, 512 cumulative corrections, a 1 MiB corrections file and 96 MiB of CLI output. Repeated small marks on a larger illustrated surface can share neighbourhood layers marked `texture`. These use fewer paint tones. A pale gradient may form a `wash` layer behind the objects.

### Check simplified regions

Inspect `simplified` in `report.json` or the Studio review. Each entry gives the layer ID, name, method and reason. A `contour` entry means the boundary has been smoothed or shortened. A `flat` entry means paint was replaced with a flat, editable vector shape. This can close holes, lose small features or cover neighbouring paint. Check the comparison against the original. No bitmap is embedded.

If a single mask is too dense to trace, its boundary can be smoothed first. When the whole drawing exceeds its path budget, the longest filled paths are simplified first. Live text, routed arrows and leader strokes retain their geometry. When tracing exceeds the work allowance, remaining fills use flat regions. A memory or time interruption during painting is reported with the affected layer ID. A very dense input may still exceed the initial segmentation limits.

Use `retrace` to restore an individual region in the same drawing. For a simplified page background (`ground`) or a region larger than the remaining budget, crop the region from the original and trace it separately.

## Reproduce the visual benchmark

```sh
python examples/reconstruction/benchmark.py -o out/reconstruction-benchmark --seed 73
python -m unittest discover -s tests -p "test_reconstruction*.py"
```

The [sample scores](../examples/reconstruction/sample/scores.md) link to each independently drawn source, rendered comparison and mask comparison. The generator paints a separate visible-object reference and supplies only the flattened PNG or JPEG to the reconstruction code. The seed controls paint, sizes and positions. Local fonts and OCR versions can change rasterisation and recognition.

The benchmark uses one-to-one matches at mask IoU ≥ 0.50. Unmatched references score zero in the mean. It counts directions within 15 degrees, case-sensitive label matches and correct label ownership. RGB errors measure rendering on white. The [interrupted bar](../examples/reconstruction/sample/occlusion/ownership.png) and [invisible seams](../examples/reconstruction/sample/joined/ownership.png) deliberately expose ambiguity. Automatic scores exclude manual corrections. These synthetic cases measure visible geometry and text only.

In 1.0, the same seed produced 98 objects. They matched 96 of the 99 visible reference masks, all 22 arrow directions and all five labels with the correct owner. The three misses were in the joined case. The [sample directory](../examples/reconstruction/sample/) preserves the earlier run.

The [external schematic review](reconstruction-external.md) uses six public-domain development figures and three separate held-out figures with fixed click targets, straight routes and localised labels. Scores describe the annotated targets only. They do not measure the correctness of every layer or establish accuracy on unseen publications.
