# Spatial sections

These are plain working diagrams whose solids stay movable in Studio. For a finished illustration use [sculpt](sculpt.md).

Start in **File → 2.5D scene** in the local Studio built from this source. Choose **New scene** for a single solid or try a cell, epithelial tissue, kidney or vesicle. All four are original schematic illustrations. The positions, anatomy, colours, dimensions and numbers of parts are illustrative.

1. Drag a visible part in the preview, or choose a part by name in **Object**. Position and rotation are relative to the selected parent. **Coordinates relative to** reinterprets the numeric fields in a different frame. Detach children before deleting a parent. A hidden parent hides its children.
2. Set the orthographic view in **Camera**. Increase the vertical span to fit a large subject. **Section** cuts every enabled solid with the same planes. Remove all planes to close the cut. A closed shell may completely hide parts inside it.
3. In **Light**, move the directional source or show the cast shadow on a horizontal plane. Place that plane under the model. It is hidden for views at or below the horizon. In **Object**, adjust wall thickness, a tube path, an extrusion profile, colour, opacity or an individual finish.
4. Use **Save recipe** to retain the editable solids. **Create new figure** builds a higher resolution projection as an independent Studio project. To revise it, open **File → 2.5D scene → Original scene** or import the saved JSON from **File**. Every new projection starts from the spatial recipe. Subsequent flat edits in Studio or PowerPoint belong to that projection alone. Save your recipe before resetting or closing the section editor.

Additional schematic starters include `chloroplast`, `mitochondrion`, `planet`, `cable`, `spiral` and `weave`. Use `scene --list` to see all available names. All dimensions, counts and placements are illustrative.

## Review visibility

**Camera → Suggest view** adjusts the camera only. The preview and the `visibility` report in `source.json` name enabled objects with no visible surface or fewer than 24 visible pixels at draft size (540 pixels on the long edge). The final render scales its area counts to that size. The `quick` command also includes the findings in `project.json`. An object hidden by its own visibility switch or a parent's switch is excluded.

In **Hidden or too small**, click a name to see the projected centre and edit the object. **Move to cut surface** proposes a nearby position on a facing section. The preview shows the current and proposed views, including any remaining visibility issues. Moving a parent carries its children. The moved part is exempt from cutting so its face remains visible. Check whether these changes preserve the intended interpretation. Use **Create moved copy** to save the result separately or **Cancel move** to leave the original and draft untouched. If there is no clear space, try changing the view or plane. A very small object may need a closer view.

## Command line

Run from the skill folder with Python 3.11 and the existing requirements. Every output directory must be new.

```sh
python scripts/sci_vector.py scene --list
python scripts/sci_vector.py scene cell -o cell-01
python scripts/sci_vector.py scene tissue --draft -o tissue-proof
python scripts/sci_vector.py scene kidney --finish porcelain -o kidney-01
python scripts/sci_vector.py scene vesicle --azimuth 36 --elevation 24 -o vesicle-01
python scripts/sci_vector.py scene vesicle-01/scene.json --finish nacre -o vesicle-02
python scripts/sci_vector.py studio open vesicle-02/scene.json -o vesicle-project
```

The output contains the spatial recipe in `scene.json`, the projected paths in `graph.json`, the layer mapping and schematic status in `source.json`, plus `figure.pptx`, `figure.svg`, `figure.pdf` and `figure.png`. A flat layout can import the graph to add typography and callouts. See [Scene recipes](scene.md). Check the actual exports at final size.

## Make a small section

```json
{
  "format": "sci-vector.spatial/1",
  "title": "Shell and core",
  "camera": {"azimuth": 16, "elevation": 22, "span": 9},
  "light": {"azimuth": -30, "elevation": 64, "ground": -3.2},
  "cuts": [{"azimuth": -15, "elevation": 38, "offset": 1}],
  "items": [
    {"kind": "ellipsoid", "id": "shell", "label": "Shell",
     "radii": [3, 3, 3], "wall": 0.4, "heads": 36, "color": "468E99"},
    {"kind": "ellipsoid", "id": "core", "label": "Core", "parent": "shell",
     "radii": [1, 1, 1.4], "cut": false, "color": "DA7045"}
  ]
}
```

Use an arbitrary shared unit for lengths. Z points up. At zero angles the camera looks from negative Y towards the target. Positive azimuth turns the viewer towards positive X, and positive elevation raises the viewer. The world-space normal of a cut or the direction towards the light uses the same convention. Angles are in degrees. A point is removed if its dot product with **each** plane normal is greater than the corresponding offset. One plane slices a solid. Two intersecting planes remove a wedge. Three can remove a corner. Changing the camera leaves the cuts in place.

| Field | Meaning |
| --- | --- |
| `w`, `h`, `paper` | Page width and height in pixels, 240–4096 each. Six hexadecimal digits or null for a transparent page. |
| `camera` | `azimuth`, `elevation`, vertical `span` and `target` [x, y, z]. |
| `light` | `azimuth`, `elevation` (5–90), `ambient` (0–1), `shadows` and optional `ground` height. |
| `finish` | gouache, porcelain, nacre, paper, etching, cyanotype, stipple, gilt, halo, lacquer, woodcut or contour. A per-object finish takes precedence. |
| `items` | One to 128 solids. Use a unique `id` and a readable `label`. Reserve paper and shadow. |
| Shared controls | `center`, `rotation` (X then Y then Z), uniform `scale`, optional earlier `parent`, `visible`, `cut`, `color`, `section` colour and `opacity` (above 0 through 1). |
| `ellipsoid` | Three positive `radii`. An optional `wall` subtracts a concentric ellipsoid with each radius reduced by that amount. Zero makes a solid. Optional `heads` places 0–64 illustrative lipid heads per cut rim. |
| `extrusion` | A simple, possibly concave XY `profile` with 3–128 points. Omit the repeated closing point. Positive `thickness` is centred along local Z. |
| `tube` | A circular sweep of given `radius` along 2–64 XYZ `points`. Sample smooth paths with additional points. Avoid reversals, self-intersections and tightly folded spines. |
| `mesh` | Supply XYZ `vertices` and consistently outward-wound triangular `faces` using zero-based indices. Every edge needs two opposite uses. Set `smooth` false for facets. Import custom meshes through JSON. |

## Limits

The renderer samples the nearest surface of each solid, calculates cast shadows in the light's frame, then traces tonal regions as native paths. Transparency applies to the nearest skin of each object. It approximates layers of tinted material without refraction, internal scattering or multiple layers of transmitted shadows. Some overlapping transparent solids require multiple editable groups. Decorative strokes are omitted on transparent objects. Thin details can disappear in the quick preview or at the final sampling resolution. Smooth curves approximate the sampled silhouettes.

A projected group can keep a clipped edge, fixed shadow or hidden region when moved in PowerPoint. Return to the recipe for spatial changes. A mesh must be watertight and free of self-intersections. Edge checks cannot guarantee valid anatomy or topology. Limit JSON to 1 MiB. Large overlapping surfaces and highly tessellated scenes have additional rendering budgets. The local server accepts self-contained recipes only. No model key, coordinates download or external renderer is required.
