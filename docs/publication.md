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

`--compare` measures one figure against every preset and prints the smallest type, the thinnest line and the findings at each width. It writes no files.

```bash
python sci-vector/scripts/sci_vector.py publish examples/publication/graph.json --compare
```

| Profile | Width (mm) | Raster DPI | Text | Lines | Height limit |
| --- | ---: | ---: | ---: | ---: | ---: |
| `single` / `double` | 85 / 180 | 300 | ≥ 7 pt | — | — |
| `nature-single` / `-double` | 89 / 183 | 450 | 5–7 pt | — | 170 mm |
| `cell-single` / `-middle` / `-double` | 85 / 114 / 174 | 300 | 6–8 pt | ≥ 0.5 pt | 200 mm |
| `science-advances-single` / `-double` | 90 / 184 | 300 | ≥ 6 pt | — | — |
| `pnas-single` / `-middle` / `-double` | 87 / 114 / 178 | 300 | 6–12 pt | — | 225 mm |
| `acs-single` / `-double` | 84.6 / 177.8 | 600 | ≥ 4.5 pt | ≥ 0.5 pt | 232.8 mm |
| `elsevier-single` / `-middle` / `-double` | 90 / 140 / 190 | 500 | ≥ 7 pt | — | — |
| `elife-column` / `-page` | 100 / 200 | 300 | ≥ 7 pt (ours) | — | — |
| `frontiers-single` / `-double` | 85 / 180 | 300 | ≥ 8 pt | ≥ 2 pt | — |
| `jcb-page` | 175 | 600 | ≥ 5 pt | ≥ 0.5 pt | 228 mm |
| `plos-column` / `-page` | 132 / 190.5 | 600 | 8–12 pt | — | 222.3 mm |

A dash means the publisher's page gives no value. The general checks below still apply. Every report repeats the source link and the rules a program cannot check, such as line art resolution or panel lettering. Rules change, so read the current instructions for your journal, article type and figure category before you submit.

The generic values are starting points. Nature and PLOS ONE were checked on 23 December 2026. ACS (guide dated 18 December 2026), Elsevier, Frontiers, eLife and JCB were read on 24 December 2026. The sites of Cell Press, PNAS and Science Advances block automated reading, so those numbers come from search extracts of the linked official pages. Compare them with the page itself. *Science* is missing because two of its published guides give different column widths.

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
