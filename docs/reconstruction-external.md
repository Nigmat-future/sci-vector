# Editing six public-domain schematics

Can you select one node without moving its neighbours, change the direction of an arrow or replace a label? This companion to the [synthetic benchmark](reconstruction.md#reproduce-the-visual-benchmark) tests those prerequisites on six diagrams published independently of Sci Vector. The engine receives only the flattened PNG. All results use automatic reconstruction with local OCR, default detail and no corrections.

These are **development examples**. We inspected candidate diagrams and baseline failures before finalising the annotations and shared the examples with the implementation team. The six cases do not estimate performance on unseen papers.

## What changed in 1.0

Try the [six interactive studies](https://nigmat-future.github.io/sci-vector/studies.html). In the first example, choose the root of the tree and change its value to 9. In 0.2 the nine rings and eight arrows shared a layer. In 1.0 each is individually selectable.

| Input set and version | Clicks | Straight routes | Candidates | Exact text | Live lines |
| --- | ---: | ---: | ---: | ---: | ---: |
| Six development figures · [0.2.0](../examples/reconstruction/external/v0.2.0/scores.json) | 41/72 | 4/20 | 6 | 31/45 | 35 |
| Six development figures · [1.0.0](../examples/reconstruction/external/v1.0.0/scores.json) | 72/72 | 20/20 | 20 | 45/45 | 45 |
| Three held-out figures · [0.2.0](../examples/reconstruction/heldout/v0.2.0/scores.json) | 16/24 | 8/11 | 8 | 21/23 | 21 |
| Three held-out figures · [1.0.0](../examples/reconstruction/heldout/v1.0.0/scores.json) | 19/24 | 9/11 | 9 | 21/23 | 22 |

The two sets answer different questions. Results on the six development figures cover selected targets. Other strokes may share a layer, and recovered labels can belong to the wrong shape. Pixel fidelity also varies. RGB MAE rose from 0.8032 to 2.0991 on the [heat engine](../examples/reconstruction/external/v1.0.0/carnot-comparison.png), from 3.8344 to 4.8536 on the capacitor and from 1.2922 to 1.5179 on the eclipse. In particular, the heat engine’s lowered indices became inline letters.

The [three held-out figures](../examples/reconstruction/heldout/README.md) were independently annotated and kept separate until the reconstruction code was frozen at [54a6677](https://github.com/Nigmat-future/sci-vector/commit/54a6677df83b49a8dccf8675de4132d00803bd2d). The evaluator and annotations stayed the same across both runs. The feedback drawing gained two click matches, but five targets still failed. The pressure diagram gained a second editable arrow but lost the single-letter label `A`. Exact text improved by one on PERT, leaving the overall text count unchanged. These diagrams are too few to support a general accuracy claim.

![Feedback drawing in the held-out set, with target matches in teal and misses in red](../examples/reconstruction/heldout/v1.0.0/feedback.png)

## v0.2.0 baseline

With the release at `3f4e93bdf870f14caee86fe3a339031be8b252e9`, **41 of 72 clicks** selected a distinct layer covering the target, **4 of 20 straight arrows** became editable routes with both endpoints in place and **31 of 45 labels** became exact editable text at the right location. The tests overlap. A single arrow can pass the click test and fail the route test.

| Source PNG | Clicks | Routes | Arrow candidates | Exact text | Live lines | RGB MAE | Inspect |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| [Binary search tree](../examples/reconstruction/external/binary.png) | 0/17 | 0/8 | 0 | 6/9 | 6 | 3.1077 | [Masks](../examples/reconstruction/external/binary-targets.png) · [Review](../examples/reconstruction/external/v0.2.0/binary.png) |
| [Parallel plate capacitor](../examples/reconstruction/external/capacitor.png) | 12/15 | 1/6 | 1 | 2/4 | 2 | 3.8344 | [Masks](../examples/reconstruction/external/capacitor-targets.png) · [Review](../examples/reconstruction/external/v0.2.0/capacitor.png) |
| [Carnot heat engine](../examples/reconstruction/external/carnot.png) | 3/6 | 0/3 | 1 | 1/5 | 1 | 0.8032 | [Masks](../examples/reconstruction/external/carnot-targets.png) · [Review](../examples/reconstruction/external/v0.2.0/carnot.png) |
| [Earth cutaway](../examples/reconstruction/external/earth.png) | 14/15 | 3/3 | 3 | 11/14 | 13 | 5.1335 | [Masks](../examples/reconstruction/external/earth-targets.png) · [Review](../examples/reconstruction/external/v0.2.0/earth.png) |
| [Solar eclipse](../examples/reconstruction/external/eclipse.png) | 8/10 | — | 0 | 5/5 | 5 | 1.2922 | [Masks](../examples/reconstruction/external/eclipse-targets.png) · [Review](../examples/reconstruction/external/v0.2.0/eclipse.png) |
| [PN junction](../examples/reconstruction/external/pn.png) | 4/9 | — | 1 | 6/8 | 8 | 5.1217 | [Masks](../examples/reconstruction/external/pn-targets.png) · [Review](../examples/reconstruction/external/v0.2.0/pn.png) |
| **Total** | **41/72** | **4/20** | **6** | **31/45** | **35** | | [Per-target results](../examples/reconstruction/external/v0.2.0/scores.json) |

A dash indicates a diagram with no reference arrows. The PN junction is a useful negative case. The detector called the right-hand wire an arrow and OCR read the diode as `K`. In the tree, clicking any of nine rings or eight arrows selected the same layer.

The heat engine had the lowest pixel error. Its left arrow still began **83 pixels too late** in the editable route, at x = 275 instead of 192. The ring and outgoing arrows shared ink. The rendering alone makes those errors hard to see.

![Heat engine source, rendered SVG and pixel difference](../examples/reconstruction/external/v0.2.0/carnot-comparison.png)

![Heat engine with click, arrow and label results marked on the input](../examples/reconstruction/external/v0.2.0/carnot.png)

In each review, a dot marks the test click, a line ending in a square marks a reference arrow and a rectangle marks a reference label. Teal indicates a pass. Red indicates a miss. The input arrow at left has a teal dot and a red line.

## Run offline

Run from the repository root with the project Python environment active. Each command uses a fresh output directory. On Windows, replace `python` with `.venv/Scripts/python.exe` if needed.

```sh
python examples/reconstruction/external/evaluate.py -o out/external-current
python examples/reconstruction/external/evaluate.py --case carnot -o out/external-carnot
python -m unittest discover -s tests -p "test_external_cases.py"
```

Open `scores.md` to compare all cases. Each case links to the review overlay and the source, rendered SVG and difference side by side. `scores.json` records the actual OCR mode, selected layer IDs, overlaps, collisions, expected targets, matches and recognised arrows and text. Check that OCR reads `rapidocr` for every row before comparing to the baseline.

To repeat the baseline with the **same evaluator and inputs**, extract only the release's engine from a local clone with the `v0.2.0` tag. The commands leave your checkout unchanged.

```sh
python -c "import pathlib; pathlib.Path('out/engine-v020').mkdir(parents=True)"
git archive --format=zip --output=out/engine-v020.zip v0.2.0 sci-vector
python -m zipfile -e out/engine-v020.zip out/engine-v020
python examples/reconstruction/external/evaluate.py --scripts out/engine-v020/sci-vector/scripts -o out/external-v020-results
```

The reported run used Windows, Python 3.11.14, RapidOCR ONNX Runtime 1.4.4, ONNX Runtime 1.32.0, OpenCV 5.1.0.95, NumPy 2.4.6, SciPy 1.17.1, Pillow 13.0.0 and resvg-py 0.5.0. Two runs on that machine gave the same measurements. Fonts, OCR and rendering libraries can change the results on another machine.

## How the scores work

- **Clicks.** Each named part has a visible pixel mask and one point chosen on its ink. The public `select` operation must return one graphical layer, no other test click in the diagram may select it, and its full ownership mask must have intersection over union (IoU) ≥ 0.50 with the target. The union includes spill outside the annotation. A label intercepting the click can change the selection. All diagrams fit at native resolution.
- **Routes.** Each straight arrow needs an `editable_route` with both tail and tip within the greater of 5 pixels or 10% of the reference length, measured separately in the original direction. The candidate count includes every reported arrow, including unwanted detections. Straight lines with dots and the diode symbol have no reference arrow.
- **Text.** A whole editable line must match the reference exactly, including spaces, case and punctuation. Its box must have IoU ≥ 0.30 with the hand-marked box to allow OCR padding. The two occurrences each of `2900 km` and `5100 km` are separate targets. The Carnot subscripts are transcribed inline as `TH`, `TC`, `QH` and `QC`. Typography and subscript placement are unscored.
- **Matching.** For routes and text separately, maximum one-to-one matching counts each valid prediction at most once. Candidate and live-line totals expose extra output. Counts pool targets across cases.
- **RGB MAE.** The mean absolute difference between source and rendered SVG uses all pixels on white and 0–255 channels. White margins can dominate. This measures appearance only.

We marked the raster images by hand using geometric regions and colour selections, then visually checked each overlay. The indexed PNG suffix `-targets.png` maps pixel value 1 to the first item in the adjacent JSON `targets` array, 2 to the second and so on. Zero is unscored background or omitted detail. Points use top-left pixel coordinates. Arrows use `[tail_x, tail_y, tip_x, tip_y]`. Label boxes use `[left, top, right, bottom]` with the last two edges excluded.

The masks reflect specific editing choices. Nodes are rings, capacitor faces are individual fills and the eclipse's multicolour Earth is one disk. We separated the PN junction's leads from its two fills and treated the polarity signs as graphics. The cutaway samples large faces and depth arrows, omitting fine relief, braces and dot-ended leaders. Some outlines and antialiased edge pixels are omitted. The annotations are partial, so we do not report whole-image object precision. The tests do not check hidden layers, scientific meaning, graph connectivity, text ownership, actual edits in PowerPoint or desktop rendering.

## Sources and reuse

Each linked Wikimedia Commons file description marks its SVG **public domain**. Dates identify the downloaded file revisions. The [case files](../examples/reconstruction/external/) include the original SVG URL, a fixed revision of the description and licence page, and SHA-256 digests for the downloaded SVG, bundled PNG and mask. The original URLs can change as Commons receives edits.

| Case and source record | File revision (UTC) | Credit |
| --- | --- | --- |
| [Binary search tree.svg](https://commons.wikimedia.org/w/index.php?title=File:Binary_search_tree.svg&oldid=824330457) | 2009-01-16 | Derrick Coetzee (Dcoetzee), reworked by Booyabazooka, with edits by Chris-martin and Inductiveload |
| [Parallel plate capacitor.svg](https://commons.wikimedia.org/w/index.php?title=File:Parallel_plate_capacitor.svg&oldid=1301785528) | 2008-11-19 | Inductiveload |
| [Carnot heat engine 2.svg](https://commons.wikimedia.org/w/index.php?title=File:Carnot_heat_engine_2.svg&oldid=1306679314) | 2024-07-08 | Eric Gaba (Sting), based on [Carnot-engine.png](https://commons.wikimedia.org/w/index.php?title=File:Carnot-engine.png&oldid=848863315) by Sadi Carnot. Later edits by Citypeek, Ushakaron, Triton, Jarvisa and Turbojet |
| [Earth cutaway schematic-en.svg](https://commons.wikimedia.org/w/index.php?title=File:Earth_cutaway_schematic-en.svg&oldid=1222189741) | 2022-11-20 | [USGS original](https://commons.wikimedia.org/w/index.php?title=File:Earth_cutaway_schematic-en.png&oldid=1067368001), SVG credited to Srimadhav (Anasofiapaixao). Edits by Mikhail Ryazanov, Nefronus, Tga.D, CactiStaccingCrane and A loose necktie |
| [Solar eclipse.svg](https://commons.wikimedia.org/w/index.php?title=File:Solar_eclipse.svg&oldid=1287464021) | 2026-06-03 | Wikimedia Commons, as requested by creator Fastfission. Edits by EPharaoh and Theklan |
| [PN Junction.svg](https://commons.wikimedia.org/w/index.php?title=File:PN_Junction.svg&oldid=482147020) | 2009-03-31 | Inductiveload |

We downloaded the originals and rasterised complete SVGs on white with resvg-py 0.5.0 at 96 dpi, English language selection, Arial as the default and sans-serif family, and local system fonts. We used widths of 840, 800, 1000, 1152, 700 and 1080 pixels in table order and saved RGB PNGs with Pillow. The masks, test clicks and review marks are additions for this benchmark. The fixed PNGs allow repeat runs without downloading files or reproducing the original font environment.
