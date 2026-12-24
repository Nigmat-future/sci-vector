# Read an editable PowerPoint slide

Run from the repository root with the Sci Vector Python dependencies installed. This API reads one local file and does not launch Office, extract a directory or write back to the presentation.

```python
import sys
from pathlib import Path

sys.path.insert(0, "sci-vector/scripts")
from harness.exports import render_png, svg_text
from office_reader import read_slide

result = read_slide(Path("docs/harness/retrieval.pptx"), slide=1, width=1600)
print(result.part, result.count, result.page_emu)
print(result.scene.get("node-vision").label, result.shape_ids["node-vision"])
for warning in result.warnings:
    print(warning)

svg = svg_text(result.scene)
png = render_png(svg, result.scene.w)
```

## Reading the result

`read_slide(path, slide=1, *, width=None)` accepts a **one-based** slide number in presentation order. It resolves the slide relationship, including when the part name or ZIP order differs from the displayed page number. Without `width`, the long edge is 1,600 scene units. A supplied width sets the horizontal extent. The other dimension is rounded to the nearest integer while keeping the page aspect ratio.

| Field | Meaning |
| --- | --- |
| `scene` | A `harness.scene.Scene` with layers ordered from back to front. Slide dimensions stay in `page_emu`. Pages longer than 20 inches use the Scene poster hint. |
| `part` | Internal slide path, such as `ppt/slides/slide3.xml`. |
| `shape_ids` | Dictionary mapping each addressable top-level layer ID to the numeric PowerPoint `cNvPr` ID on this slide. |
| `warnings` | List of rendering limitations, with repeated messages counted. |
| `page_emu` | Original width and height in English Metric Units, with 914,400 EMU per inch. |
| `count` | Number of slides in the presentation's slide list. |

Each visible top-level shape or group becomes one layer. Nested group transforms, including child offsets, scaling, rotation and flips, are applied to the marks. An individual mark can represent a path, part of a gradient, a stroke or an editable text run. Mark counts therefore differ from PowerPoint shape counts.

Names such as `node-vision  ·  Image encoder` recover the ID `node-vision` and label `Image encoder`. The reader also recognizes bare harness names such as `ground`, `heading`, `caption` and `edge-1`. Other layers use `ppt-<number>` and retain the native name or visible text. Collisions receive deterministic suffixes. If a malformed file repeats a numeric ID, the warning indicates that a lookup by number is ambiguous.

When visible, a page or template background appears in the synthetic layer `ppt-background`. It has no slide shape ID. A full-page opaque rectangle can make this layer unnecessary. Use `layer.id in result.shape_ids` to identify addressable shapes. Retain the original package for any edit that must preserve embedded objects, layout metadata or unsupported formatting.

## Preview limits

- The reader converts freeform geometry, common presets and connectors to lines and cubic Béziers. Connector routes and arrowheads are static. Dashed lines can become continuous.
- Theme colours, alpha, fill and stroke are interpreted separately. Large gradients can use solid bands. Small gradients and gradient strokes may use one sampled colour. Soft edges, patterns, shadows and other effects are simplified or omitted.
- Text keeps its content, approximate layout, colour, size and bold weight. The available Scene fonts are sans, serif and CJK. Font substitution, wrapping, bullets, tracking and line metrics can differ from PowerPoint. Rotated and vertical text stays horizontal around the transformed position.
- A freeform with an embedded PNG fill retains its outline. The reader samples representative interior and boundary colours when possible. The original texture and image mask are absent from the Scene. Other image fills receive a neutral placeholder. Pictures, charts, tables, embedded objects and unsupported shapes use crossed placeholders with warnings.
- The slide is a static preview. Animation, macros, hyperlinks and external resources are never executed. Inspect the warnings and compare important labels, colours and silhouettes with the original before relying on the preview.

## Resource bounds

Only internal ZIP members are opened. XML document type declarations and entity definitions are rejected. The reader streams the selected slide and releases completed leaf shapes. Dense pages still require memory for every returned path and coordinate.

The current limits include a 512 MiB package, 10,000 members, a 4 MiB ZIP directory, 96 MiB of uncompressed slide XML, 2 MiB per metadata part and 12 MiB of metadata in total. XML depth is bounded at 96. The renderer budgets 65,000 marks, two million path operations and 250,000 text characters. Canvases must fit within 32,768 units per side and 60 megapixels. PNG sampling is limited to 4 MiB and four megapixels per image, with aggregate budgets of 48 MiB and 48 megapixels. Oversized or unsupported fills use placeholders.

Invalid selections, unsafe XML, missing required internal parts and excessive scene complexity raise `ValueError`. Filesystem errors propagate to the caller.

## Regression checks

```bash
python -m unittest discover -s tests -p "test_office_reader*.py"
```

The tests include the four [harness examples](harness/), a presentation created with python-pptx and small in-memory XML fixtures. They cover slide order, ID recovery, group transforms, paths, live text, theme inheritance, fallback rendering, XML safety and SVG-to-PNG rendering.
