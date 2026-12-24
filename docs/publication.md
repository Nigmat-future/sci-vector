# Publish at final size

Run from the repository root. The [example](../examples/publication/graph.json) is an illustrative sorting diagram. A scene graph or a Studio project directory can be used as input. The command reads the source locally and requires a **new** output directory. Office is unnecessary.

```bash
python sci-vector/scripts/sci_vector.py publish --list-profiles
python sci-vector/scripts/sci_vector.py publish examples/publication/graph.json --profile nature-single --preflight-only
python sci-vector/scripts/sci_vector.py publish examples/publication/graph.json --profile nature-single -o out/column
python sci-vector/scripts/sci_vector.py publish examples/publication/graph.json --width-mm 120 --dpi 600 --min-font-pt 8 --min-line-pt 0.35 -o out/custom
```

The example at 89 mm has 6.31 pt labels. At 190.5 mm they grow to 13.5 pt, above the PLOS ONE range. Changing DPI only changes the raster sampling. To revise typography or spacing, edit the source and export into a fresh directory.

## Presets

| Profile | Width | Raster DPI | Text | Height limit |
| --- | ---: | ---: | ---: | ---: |
| `single` / `double` | 85 / 180 mm | 300 | ≥ 7 pt | — |
| `nature-single` / `nature-double` | 89 / 183 mm | 450 | 5–7 pt | 170 mm |
| `plos-column` / `plos-page` | 132 / 190.5 mm | 600 | 8–12 pt | 222.3 mm |

The generic values are starting points. Verify the current instructions for the target journal, article type and figure category. Sources checked on 23 December 2026 follow.

- Nature's [panel guide](https://research-figure-guide.nature.com/figures/building-and-exporting-figure-panels/) and [artwork specifications](https://research-figure-guide.nature.com/figures/preparing-figures-our-specifications/) cover main figures, editable vector artwork, RGB, dimensions and fonts. Check panel lettering separately. The screen allows 8 pt bold single lowercase letters. The 450 DPI setting applies to raster copies.
- [PLOS ONE figure instructions](https://journals.plos.org/plosone/s/figures) specify RGB or grayscale, 300–600 DPI, 66.8–190.5 mm width, 8–12 pt Arial, Times or Symbol and a flattened, single-page LZW TIFF without alpha. Check whitespace, the 10 MB size limit, manuscript caption and filename such as `Fig1.tif` before submission. The text-column width is a recommendation. This tool measures the whole canvas.

## Review and handoff

Read **report.md** first. **report.json** includes the applied profile, measurements, issue codes, layer IDs, one-based mark numbers where applicable, rendering library versions, font hashes and SHA-256 hashes of the five artwork files and **caption.txt**. The caption draft uses existing titles and labels. Review it against the paper.

- `pass` means the configured checks raised no findings. `review` still exports the artwork. `blocked` identifies representation problems such as missing glyphs. Preflight prints JSON without writing and returns 3 for a blocked scene. Invalid settings, unsafe sizes and failed exports return 2 through the main CLI.
- **figure.svg**, **figure.pdf** and **figure.pptx** share a physical canvas and preserve paths and text. The PDF uses RGB and normally embeds TrueType subsets. Review any CID fallback warning. Install the listed fonts on machines editing SVG or PPTX. Set `SCIVECTOR_CJK_FONT` to a compatible local font before starting Python if needed.
- **figure.png** retains RGBA transparency. **figure.tiff** composites onto white and uses lossless LZW compression. Both store resolution metadata and embed sRGB for RGB output. Each pixel dimension is the rounded product of millimetres and DPI divided by 25.4. PNG stores integer pixels per metre, so readers can report a slightly different DPI.
- For press output, add `--color-mode CMYK --icc path/to/press.icc`. LittleCMS converts the TIFF from sRGB with relative colorimetric intent and embeds the supplied profile. Without the ICC file CMYK is an unmanaged approximation with no guaranteed ink limit or black generation. Obtain a printer's proof. Other artwork stays RGB.
- Both slide edges must fit 25.4–1422.4 mm. Raster requests are limited to 72–2400 DPI, 40 million pixels and 32,767 pixels per edge. Use the same fonts, profiles and library versions to reproduce file hashes.

The local defaults are 0.25 pt minimum stroke, 4.5 minimum text contrast and ΔE76 of 15 for colour review. Override with `--min-line-pt`, `--min-contrast` and `--min-cvd-delta-e`. Optional upper limits are `--max-height-mm` and `--max-font-pt`. The tool compares measured text advances with stored boxes and frames. It samples 15 positions per label on the non-text artwork over white, accounting for label opacity. Check busy backgrounds and occlusion visually.

The colour check uses [Machado et al. (2009), Table 1](https://www.inf.ufrgs.br/~oliveira/pubs_files/CVD_Simulation/CVD_Simulation.html) at severity 1 for protanopia, deuteranopia and tritanopia in linear sRGB. It compares the 32 most frequent source colours, before compositing, and flags the closest pair per simulation that falls below the threshold after starting at or above it. The threshold is a screening heuristic. Verify the actual legend and redundant cues manually.

## Python

With `sci-vector/scripts` on the Python import path, both calls return JSON-compatible dictionaries.

```python
from pathlib import Path
from publication import Profile, preflight, publish
from studio.document import load_scene

scene = load_scene(Path("examples/publication/graph.json"))
profile = Profile(id="nature-single")
review = preflight(scene, profile)
if not review["errors"]:
    result = publish(scene, Path("out/figure-1"), profile)
```
