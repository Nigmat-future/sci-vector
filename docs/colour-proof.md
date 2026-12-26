# Colour proofs for rendered PNGs

Run `colour-proof` from the repository root with the existing Sci Vector Python environment. No model, browser or network access is required.

```sh
python sci-vector/scripts/sci_vector.py colour-proof out/cell/figure.png --views -o out/cell-check
python sci-vector/scripts/sci_vector.py colour-proof out/cell out/tissue --paper FFFFFF -o out/two-checks
python sci-vector/scripts/sci_vector.py colour-proof out/archive --threshold 15 -o out/print-checks
```

Use a new destination each time. Supply up to 64 static PNG files, figure folders containing `figure.png`, or an archive with one figure folder per child directory. The script skips hidden staging folders. Each PNG can contain up to 18 megapixels and 32,767 pixels per side. Use rendered 8-bit display PNGs. The script rejects high-bit-depth grayscale data and animations.

## Read the sheet

Print `proof.pdf` on landscape A4. Each page compares the original, grayscale and three simulated colour-vision conditions at the same scale. The sixth panel marks the endpoints of colour boundaries that lose separation in at least one colour-vision simulation. Check red marks against the original. If they affect meaningful regions, try direct labels, different luminance levels, line styles or patterns and render again.

The companion `proof.png` is a 3508 × 2480 px sheet at 300 dpi. Batch sheets live under `01/`, `02/` and subsequent numbered folders. The PDF contains raster pages. Use `--views` to save the six analysis images separately. Their detail is limited by the input and analysis scale. Use the original artwork for publication.

## Understand the numbers

- `report.json` records each file name, SHA-256 digest, page, analysis size, simulation results and the strongest local loss for each affected view. Pixel coordinates refer to the analysis images, with the origin at the upper left.
- Embedded ICC profiles are converted to sRGB. Untagged PNGs are assumed to use sRGB. Transparent pixels are composited in encoded sRGB on `--paper` (six-digit hex, default white). This does not recolour an existing opaque background.
- The image is reduced to at most 1,080 px on the long side. The tool reuses Sci Vector's [Machado et al. (2009) matrices](https://www.inf.ufrgs.br/~oliveira/pubs_files/CVD_Simulation/CVD_Simulation.html) at severity 1.0 in linear sRGB, then clips and rounds to 8-bit sRGB. Grayscale uses linear relative luminance. P05, P50 and P95 describe luminance across all pixels, including the background.
- Reference pairs span three pixels horizontally or vertically with original CIE76 distance at least `--threshold` (default 15, range 1–100). A loss means simulated distance falls below the threshold **and** drops to at most half its original value. Every view uses the same denominator. A null percentage means no reference pairs. The map combines unique endpoints for the three colour-vision simulations and excludes grayscale.

The threshold is a screening heuristic. Shading and antialiasing can trigger marks. Small details or low original contrast may go unmarked. The percentages do not measure the fraction of people affected, readable text or the percentage of image area. No simulation predicts one viewer's experience. Check labels, legend mappings and actual print size independently. The sheet does not simulate a printing press, ink, dot gain or paper stock. For source-layer and live-text checks use [publication preflight](publication.md).
