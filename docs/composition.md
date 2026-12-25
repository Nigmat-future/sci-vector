# Compose an editable scene

Use `scene` to arrange named objects on one page. The command runs locally, using the same path and live text formats as Studio. The two examples use original schematic drawings and need no downloads.

From the repository root, write each result to a new directory.

```sh
python sci-vector/scripts/sci_vector.py scene examples/composition/membrane.json -o out/membrane
python sci-vector/scripts/sci_vector.py scene examples/composition/leaf.json -o out/leaf
python sci-vector/scripts/sci_vector.py scene out/membrane/scene.json -o out/second-sheet
```

- In [A vesicle above a bilayer](../examples/composition/membrane.json), change the four points of `membrane` to bend the two lipid rows together. Each vesicle has its own layer. The two leaflets use compound curves for the heads, tails and reflections.
- In [Inside a leaf](../examples/composition/leaf.json), move the chloroplast and stoma independently of the leaf section. The three illustrations have independent scales.

Open `figure.pptx` and use PowerPoint’s Selection Pane to move the middle vesicle. The two other vesicles should stay still. Edit `graph.json` in [Studio](studio.md) or the [browser](browser.md). The same drawing also exports as `figure.svg`, `figure.pdf` and `figure.png`.

`scene.json` keeps the layout instructions and `source.json` records each object's origin, exported layer IDs and label targets. Keep any `asset-*.json` files with the recipe. Editing the exported slide or graph leaves the recipe unchanged.

## Layout

Set `w` and `h` in drawing units, a `title` for the document and an array of `items`. The visible heading, if wanted, is a text item. The origin is at the upper left and y increases down the page. Each `box` is `[left, top, width, height]`. Colour fields take six hexadecimal digits. Use `"paper": null` for transparent artwork in SVG and PNG.

Give each item a unique `id` beginning with a letter. Use letters, digits, underscores and hyphens. The ground reserves `paper`. Layers are painted from low to high `plane` (−100 to 100, default 0) and in array order within a plane.

| Kind | Placement and appearance |
| --- | --- |
| `motif` | Choose a `key` from the [80 subjects](motifs.md), then set `box`. Options include `style`, `color`, `angle`, `seed`, `detail` and a layer `label`. Repeat the item with another ID for an independent copy. |
| `bilayer` | Set four `points` with increasing x, representing the start, two cubic Bézier controls and the end. `thickness` sets the distance between the rows of heads. Use gentle curves so each leaflet has room to turn. |
| `text` | Supply `text` and `at` as [x, vertical centre]. Choose `align` from `left`, `center` and `right`. Set `size`, `color`, `bold` or `family` (`serif` or `sans`). Use one item per line. |
| `callout` | Give a text item the kind `callout` and a `target` drawn earlier. `anchor` specifies fractions of its visible bounding box, from [0, 0] at top left to [1, 1] at bottom right. The default is the centre. Add up to four page coordinates in `via` to bend the leader. |
| `graph` | Place an existing local Sci Vector graph or a selection of its layers. Supply the file, box, origin and credit. |

A callout uses the target’s bounds when the recipe is drawn. The author chooses the point and checks that it actually falls on the intended structure. The leader and caption are grouped separately from the artwork. Check their placement after moving an object in PowerPoint or Studio. The builder checks page bounds and IDs. Deliberate overlap is allowed.

## Reuse a layer from another drawing

After running the first example, save this recipe as `out/detail.json`. Its input is the membrane example’s graph. Only the large vesicle is copied.

```json
{
  "format": "sci-vector.scene/1",
  "title": "Vesicle study",
  "w": 960,
  "h": 600,
  "items": [
    {
      "id": "sample",
      "kind": "graph",
      "file": "membrane/graph.json",
      "layers": ["focus"],
      "box": [30, 40, 520, 520],
      "origin": "schematic",
      "credit": "Sci Vector, A vesicle above a bilayer"
    },
    {
      "id": "caption",
      "kind": "callout",
      "target": "sample-focus",
      "anchor": [0.49, 0.409],
      "text": "RNA",
      "at": [740, 160],
      "via": [[638, 160]]
    },
    {
      "id": "note",
      "kind": "text",
      "text": "Schematic section",
      "at": [622, 507],
      "family": "serif",
      "size": 28
    }
  ]
}
```

```sh
python sci-vector/scripts/sci_vector.py scene out/detail.json -o out/vesicle-detail
```

Use a graph at or below the recipe directory. Omit `layers` to include all layers, including any paper. The selected artwork scales as one unit and keeps each original layer in drawing order. The item ID prefixes each layer ID. A callout may point to the complete item or a single prefixed layer.

For a [molecular drawing](structures.md), first generate the graph and read its accompanying source record. Use `coordinates` for a drawing from deposited experimental coordinates, `prediction` for a predicted model, `reconstruction` for a traced image or `schematic` for conceptual artwork. Enter a credit that identifies the material, including the PDB ID, assembly and citation when applicable. Credits are supplied by the author. Check source terms, layer names, any omitted structures and the original evidence before reuse.

The page represents a composition. Spacing, copy counts and relative sizes have no physical interpretation. The scene builder does not infer relationships or verify labels. Review the selected assets, drawing titles, text and source records before sharing the folder.
