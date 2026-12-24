# Three held-out schematics

These three independently published diagrams were selected and annotated from source images before running either implementation. Selection considered public-domain provenance, subject matter, visible diagram parts and legible labels. No reconstruction code, predictions or scores for these inputs were used. Both revisions were frozen before the development team inspected the three cases. Treat these as development examples in future iterations.

## Offline comparison

Use one Python environment, one unmodified [external evaluator](../external/evaluate.py) and two separately extracted engine revisions. The 1.0 engine was frozen at `54a6677df83b49a8dccf8675de4132d00803bd2d` with reconstruction tree `31cb2d2ac76dba222903b15b93a883d38b69cfa4`. From the repository root, use fresh output paths.

| Figure | Clicks, 0.2 → 1.0 | Routes | Exact text | Overlays |
| --- | --- | --- | --- | --- |
| Feedback | 3/10 → 5/10 | 1/3 → 1/3 | 4/4 → 4/4 | [0.2](v0.2.0/feedback.png) · [1.0](v1.0.0/feedback.png) |
| PERT | 11/11 → 11/11 | 6/6 → 6/6 | 15/17 → 16/17 | [0.2](v0.2.0/pert.png) · [1.0](v1.0.0/pert.png) |
| Pressure | 2/3 → 3/3 | 1/2 → 2/2 | 2/2 → 1/2 | [0.2](v0.2.0/pressure.png) · [1.0](v1.0.0/pressure.png) |

See [0.2 results](v0.2.0/scores.json) and [1.0 results](v1.0.0/scores.json) for candidate counts and every prediction. The feedback drawing still has joined blocks and wires. In the pressure diagram, `A` no longer appears as editable text. In PERT, 1.0 recovered `C` and `D` but missed one `t=3 mo` line.

```sh
git archive --format=zip --output=baseline.zip v0.2.0 sci-vector
git archive --format=zip --output=final.zip 54a6677df83b49a8dccf8675de4132d00803bd2d sci-vector
python -m zipfile -e baseline.zip out/baseline
python -m zipfile -e final.zip out/final
python -B examples/reconstruction/heldout/run.py --check-only
python -B examples/reconstruction/heldout/run.py --scripts out/baseline/sci-vector/scripts -o out/held-baseline
python -B examples/reconstruction/heldout/run.py --scripts out/final/sci-vector/scripts -o out/held-final
```

The adapter redirects the evaluator's input directory and passes three case names explicitly. It calls the original load_case and run functions. Supply --evaluator PATH if the script is elsewhere. The evaluator used for input validation had SHA-256 `22fcabd03391ea3539a46b606d99d54100fdafb7f5ca67847dee8fc269785f8c`. The check-only command loads no reconstruction module. SHA256SUMS covers the nine frozen files, using raw PNG bytes and LF line endings for JSON. The manifest's own SHA-256 using LF is `98b1247486a8877923dc71979f4a7e81bcb565cb1b1d2db0dd930d0192430cd7`.

Only the RGB PNG goes to reconstruction. Use uncorrected results, full resolution and identical dependencies, fonts and OCR settings. Confirm rapidocr for every case in both runs. Keep candidate and live-line counts with the matches. Report these cases separately from the six development cases. They form a small purposeful sample and cannot estimate accuracy on arbitrary scientific figures.

## Annotation conventions

The [external protocol](../../../docs/reconstruction-external.md) applies unchanged. Clicks require a unique unshared selection and full-mask IoU of at least 0.50. Straight arrows require an editable route with each ordered endpoint within the larger of 5 pixels and 10% of the reference length. Labels require exact whole-line text and box IoU of at least 0.30. Arrow and text matching are one-to-one separately. RGB MAE covers the full white-backed image on the 0–255 scale.

The indexed masks use zero for unscored pixels, then the one-based order of targets in the JSON. Points use top-left pixel coordinates. Arrow coordinates run from tail to tip. Label boxes exclude the right and bottom edges. Regions and color selections were marked from the rendered RGB images, then checked on overlays. No vector layer structure was used to assign ownership. Some antialiased edge pixels are omitted.

| Case | Raster | Clicks | Straight arrows | Lines |
| --- | --- | ---: | ---: | ---: |
| [Feedback](feedback.png) | 960 × 353 | 10 | 3 | 4 |
| [PERT](pert.png) | 984 × 601 | 11 | 6 | 17 |
| [Pressure](pressure.png) | 700 × 700 | 3 | 2 | 2 |
| Total | | 24 | 11 | 23 |

- Feedback separates the ring, plus sign, two block outlines and output tap. The disk owns the tap pixels where the output shaft passes through. The bent feedback paths each have one click target. Only the three straight arrows have reference endpoints.
- PERT treats each shaded disk and its border as one event, excluding the black numerals. Each colored activity arrow has a direction. All six durations are separate lines, including four instances of `t=3 mo`. The last letter of the upper-right duration reaches the original image boundary.
- Pressure separates the visible surface outline, the force arrow and the small rightward vector mark above F. Both arrows are straight and independently drawn. The letters F and A have their own boxes.

## Sources and credits

The case JSON files preserve original URLs, pinned license records, file revisions in UTC and SHA-256 digests of the downloaded SVG, fixed input and target mask. Wikimedia Commons original-file URLs can change. The linked description revisions document the provenance and public-domain basis of the files used here.

- [Ideal feedback model.svg](https://commons.wikimedia.org/w/index.php?title=File:Ideal_feedback_model.svg&oldid=1058089818), 19 April 2024. Marti Raudsepp (Intgr), edited by Cbliu and Д.Ильин. The author released the work into the public domain worldwide.
- [Pert chart colored.svg](https://commons.wikimedia.org/w/index.php?title=File:Pert_chart_colored.svg&oldid=1302086310), 14 January 2012. Jeremy Kemp (Jeremykemp), with the vector version credited to Rehua and modifications credited to Hazmat2. Commons records the author's public-domain release for both this version and the [original GIF](https://commons.wikimedia.org/w/index.php?title=File:Pert_chart_colored.gif&oldid=718715508).
- [Pressure force area.svg](https://commons.wikimedia.org/w/index.php?title=File:Pressure_force_area.svg&oldid=1302118995), 19 April 2013. Klaus-Dieter Keller (Kdkeller). Commons lists the simple geometry as public domain on the grounds that it lacks copyrightable authorship.

The full SVGs were rendered once on Windows with resvg-py 0.5.0 at 96 dpi, white background, English language selection, system fonts and Arial as the default and sans-serif family. The widths appear in the table. Pillow 13.0.0 saved the RGB PNGs without cropping or redrawing. Use the supplied bytes for comparison so font or rasterizer changes do not alter the inputs. The benchmark annotations are separate additions.
