# Spatial editions and figure review

Use the installed launcher from SKILL.md in place of `python scripts/sci_vector.py`. In the portable Windows folder use `"Sci Vector.exe" --cli`. Run the Python examples from the Skill folder with its dependencies installed. Use fresh destinations. Supply absolute paths for user files.

## Scenes and editions

List the scenes with `scene --list`. The spatial scene editor in Studio is under **File → 2.5D scene**. Its additional starters are `chloroplast`, `mitochondrion`, `planet`, `cable`, `spiral` and `weave`. These are schematics with arbitrary dimensions.

```sh
python scripts/sci_vector.py editions chloroplast --finishes gouache lacquer contour --palettes original marine --keep envelope --workers 2 -o study
python scripts/sci_vector.py editions study/original.json --finishes woodcut halo --palettes dusk fern -o proof --draft
python scripts/sci_vector.py orbit study/marine-contour/scene.json --turn 75 --frames 16 -o turn
```

The source can be a built-in scene, a spatial JSON file or a folder containing scene.json. The command holds geometry, camera, lighting and cuts fixed. Open index.html offline, select a reference and drag the split. Use the arrows to change the right image. The complete native slide deck and bookmarked PDF follow the same order as the contact sheet.

Each folder contains a projection, a replayable recipe, a native slide and a visibility report. Review hidden parts in source.json. The draft flag reduces geometric detail in all formats. Native slides retain the projected lighting and clipping. Return to the spatial file for camera changes.

Choose up to 24 combinations and one to four workers. Original keeps supplied base colours. Marine, ember, fern, dusk and mono assign new base and section colours in first-appearance order. Colours repeat after eight distinct inputs. Transparent pages stay transparent. A finish can tint or replace the assigned colour. Mono is a base palette and can still receive coloured highlights. Protect individual IDs with repeated --keep to preserve their base colours and effective finish. Check scientific colour encodings manually.

Halo adds a view-dependent rim. Lacquer gives sharp highlights. Woodcut uses four broad levels and a strong outline. Contour traces boundaries of illumination bands. These treatments encode no measured quantity.

## Motion and structures

```sh
python scripts/sci_vector.py orbit vesicle --cut-from 3.96 --cut-to 0.45 --turn -47 --frames 32 --keys 4 -o sweep
python scripts/sci_vector.py atlas model.cif --looks ribbon cutout poster --angles 0 95 -o comparison
python scripts/sci_vector.py axial optics -o lens
python scripts/sci_vector.py axial bearing -o bearing
```

Open the sweep's `index.html` to scrub the section. The GIF is a loop and `keyframes.pptx` contains editable projections. Add `--mp4` only with ffmpeg and libx264 on PATH. Motion is illustrative. For the atlas, supply a local mmCIF or cached ID. Open `compare.html` and check assembly, selection and source in `source.json`. No coordinates are downloaded. Axial models are schematics. Drag the slider in `open-close.html`, or advance between the slides in `open-close.pptx` to see the assembly.

## Recolour, explore and proof

In Studio, choose **Colour**, a scope and a preset. Review matching layers, toggle **Greyscale proof**, then apply one revision. Save a map before applying to reuse exact primary colour matches. Check categorical meaning and legends after recolouring.

```sh
python scripts/sci_vector.py layer-explorer lens --lang en -o lens.html
python scripts/sci_vector.py colour-proof lens --views -o colours
python scripts/sci_vector.py journal-sheet lens bearing --widths-mm 85 180 --proof-pdf -o print
```

The explorer reads `graph.json` and exports a self-contained page with searchable layers, isolation and a quiz. Use `--lang zh` for Chinese. Check names and content before sharing. Colour proofing reads the rendered `figure.png` or a supplied PNG. In the A4 proof, red marks identify local colour boundaries for inspection under simulated colour vision. The publication sheet reads graphs, checks each width and produces HTML, CSV and JSON. Exit 3 indicates a blocked check or a review finding with `--strict`. The optional PDF contains only unblocked sizes. Confirm labels, line weight, colour meaning and journal rules at final size.
