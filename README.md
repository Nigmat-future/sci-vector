# Sci Vector

**That yellow antibody is a PowerPoint object. You can drag it out of the painting.**

[![A group of twelve yellow shapes leaves the molecular painting, grows, turns turquoise and returns as a single antibody.](docs/media/antibody.gif)](https://github.com/Nigmat-future/sci-vector/releases/download/v0.1.0/Antibody-vector.pptx)

**[Open the editable painting ↓](https://github.com/Nigmat-future/sci-vector/releases/download/v0.1.0/Antibody-vector.pptx)**　·　[All 11 PowerPoint files](https://github.com/Nigmat-future/sci-vector/releases/tag/v0.1.0)　·　[Make your own](#make-your-own)　·　[Codex skill](#use-it-in-codex)

In PowerPoint, open the **Selection Pane**, find **0940  Neutralizing antibody**, and drag it. Expand the group to edit its twelve color layers. The loop above uses frames exported from PowerPoint. The download gives you the full painting.

*Detail adapted from [David S. Goodsell, RCSB Protein Data Bank and Springer Nature](https://doi.org/10.2210/rcsb_pdb/goodsell-gallery-025), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Cropped, reconstructed, moved and recolored.*

## Build a new cover inside Codex

<div align="center">
  <a href="docs/harness/recognition.pptx?raw=true"><img src="docs/harness/recognition.gif" width="470" alt="An original gold antibody moves away from the antigen, turns violet and returns. Every frame was exported from PowerPoint."></a>
</div>

**[Pick up the antibody ↓](docs/harness/recognition.pptx?raw=true)**　·　[Original brief](examples/harness/recognition.txt)　·　[Check the move](docs/harness/edit-test.json)　·　[Get the standalone Codex skill](https://github.com/Nigmat-future/PaperHarness/tree/codex-native)

The gold Y is one group called `node-igg`. It contains 23 editable tone layers. The surface comes from a procedural 3D study converted into native curves. This is a conceptual illustration. It does not represent a measured structure. Every frame above was exported from PowerPoint.

> $sci-vector Read the attached paper, show me four visual approaches and export the strongest one as editable PowerPoint. Keep the uncertainty in the paper.

![The same five steps in four different compositions](docs/harness/cell-states.png)

[Single-cell workflow ↓](docs/harness/cell-states.pptx?raw=true)　/　[Image retrieval ↓](docs/harness/retrieval.pptx?raw=true)　/　[36-inch vesicle poster ↓](docs/harness/poster.pptx?raw=true)

Codex writes a source-linked plan. The drawing engine produces native PPTX, SVG, PDF and PNG locally. Change one named subject, inspect the difference and keep the earlier version. The [authoring guide](sci-vector/references/harness.md) covers sources, custom curves, plots, poster layouts and review. See the [PaperHarness attribution](sci-vector/references/upstream/README.md) for the upstream workflow and the two adapted modules.

## A painting in 11,330 shapes

![The source painting on the left, a PowerPoint vector reconstruction in the middle and individual watercolor fills on the right](docs/media/three-ways.jpg)

**Left**　[Original watercolor](https://pdb101.rcsb.org/sci-art/goodsell-gallery/sars-cov-2-and-neutralizing-antibodies) commissioned for a *Nature* cover.  
**Center**　[Vector deck ↓](https://github.com/Nigmat-future/sci-vector/releases/download/v0.1.0/Antibody-vector.pptx) with 11,330 native shapes and zero embedded pictures. Edit curves, colors and groups.  
**Right**　[Watercolor deck ↓](https://github.com/Nigmat-future/sci-vector/releases/download/v0.1.0/Antibody-watercolor.pptx) with 936 individually masked image fills. Move the objects while keeping the original paper grain.

Both versions have **936 selectable foreground objects**. A second pass split 64 regions and joined 72 fragments. Some objects are partial contours. The number counts editing targets, and the software cannot identify every molecule or recover paint behind an overlap.

[Inspect the object map](docs/validation/objects.csv) · [How the files were checked](docs/validation/README.md) · [Artwork credits](CREDITS.md)

## Start with a sentence

> A vesicle containing one RNA strand, with 5 purple receptors and dense proteins outside.

![Three original editable drawings, from left to right, antibodies between membranes, a shaded vesicle entering a membrane and the RNA vesicle described above](docs/media/originals.jpg)

[01　Antibodies ↓](https://github.com/Nigmat-future/sci-vector/releases/download/v0.1.0/Antibodies.pptx)　 /　 [02　Vesicle uptake ↓](https://github.com/Nigmat-future/sci-vector/releases/download/v0.1.0/Vesicle-uptake.pptx)　 /　 [03　RNA vesicle ↓](https://github.com/Nigmat-future/sci-vector/releases/download/v0.1.0/RNA-vesicle.pptx)

The sentence produces the piece on the right. Click the gold strand to move the whole chain. Each purple receptor has its own group. Even the phospholipids are individually selectable. The center piece uses 4,020 PowerPoint gradients to draw the light passing through the membrane.

All three start with geometry. The drawings are schematic, with no embedded pictures.

## Four more paintings you can take apart

![Four PowerPoint redraws of an immune synapse, insulin release, myelin and neural synapses](docs/media/gallery.jpg)

[01　Immune synapse ↓](https://github.com/Nigmat-future/sci-vector/releases/download/v0.1.0/Immune-synapse.pptx)　/　[02　Insulin release ↓](https://github.com/Nigmat-future/sci-vector/releases/download/v0.1.0/Insulin-release.pptx)　/　[03　Myelin ↓](https://github.com/Nigmat-future/sci-vector/releases/download/v0.1.0/Myelin.pptx)　/　[04　Neural synapses ↓](https://github.com/Nigmat-future/sci-vector/releases/download/v0.1.0/Neural-synapses.pptx)

These four use automatic region grouping. Expect larger editable patches than in the antibody study. Adapted from David S. Goodsell’s paintings under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Sources, institutional credits and changes](CREDITS.md#paintings).

<details>
<summary><b>Try a different surface · the CDC illustration in 1,786 shapes</b></summary>

![CDC source on the left and the reconstructed PowerPoint slide on the right](docs/media/cdc.jpg)

[Download the editable slide](https://github.com/Nigmat-future/sci-vector/releases/download/v0.1.0/CDC-23312.pptx) · [Original, CDC PHIL 23312](https://phil.cdc.gov/Details.aspx?pid=23312)

The red projections were separated with a guided layout. The PowerPoint version on the right approximates the soft edges using flat colors. Credit to CDC, Alissa Eckert and Dan Higgins. Public domain.

</details>

## Make your own

Sci Vector runs locally as a Python CLI or a Codex skill. You can generate PPTX files without Office. Windows desktop PowerPoint enables live insertion and native proof renders. The steps below require no Adobe software or API key.

Use Python 3.11 in a fresh environment. From the repository root, run the following commands.

```bash
python -m pip install -r sci-vector/requirements.txt
python sci-vector/scripts/sci_vector.py doctor
python sci-vector/scripts/sci_vector.py compose --idea "A vesicle containing one RNA strand, with 5 purple receptors and dense proteins outside." -o my-vesicle
```

Open **`my-vesicle/Artwork.pptx`**. Edit `scene.json` to change the colors or counts, or give the same scene a new seed. Each run needs a fresh output directory.

```bash
python sci-vector/scripts/sci_vector.py compose --scene examples/Idea.json --seed 12 -o antibodies
python sci-vector/scripts/sci_vector.py cover --parts -o cover
python sci-vector/scripts/sci_vector.py rebuild figure.png -o redraw
```

On Windows, run `pythonw sci-vector/scripts/compose_picker.pyw` for the desktop picker. To recreate the two antibody studies, follow the [painting walkthrough](sci-vector/references/molecules.md). The special palette and regrouping rules apply to that painting alone.

## Bring a paper

![A fictional design note rendered alongside an original illustration of three blue membrane receptors](docs/media/note.jpg)

[Read the fictional input](examples/illustration.txt)　·　[Open the result ↓](https://github.com/Nigmat-future/sci-vector/releases/download/v0.1.0/Illustration-note.pptx)

```bash
python sci-vector/scripts/sci_vector.py compose --paper examples/illustration.txt --brief "One membrane with three blue receptors" -o study
```

The local parser recognizes tissue, membrane, antibody and vesicle scenes. It can pair an illustration with an excerpt from a DOCX, searchable PDF, Markdown or text file. It uses a small vocabulary and explicit rules. Review the excerpt and the proposed scene before presenting a scientific claim. Check the speaker notes and scene files for private text before sharing.

## Use it in Codex

For the integrated edition, copy the **`sci-vector`** folder from this branch into `~/.codex/skills/`. Install its requirements in the Python environment Codex uses. For the drawing workflow alone, use [Paper Harness for Codex](https://github.com/Nigmat-future/PaperHarness/tree/codex-native). The [v0.1.0 download](https://github.com/Nigmat-future/sci-vector/releases/download/v0.1.0/sci-vector.zip) predates the new workflow.

To run a local example after installing dependencies, start at this repository's root.

```bash
python sci-vector/scripts/sci_vector.py harness build --spec examples/harness/cell-states.json --brief examples/harness/brief.txt --pick C -o out/cells
python sci-vector/scripts/sci_vector.py harness edit out/cells --patch examples/harness/recolor.json
python sci-vector/scripts/sci_vector.py harness check out/cells --all
```

Start a new Codex session and try this prompt for the watercolor workflow.

> Use $sci-vector to paint two facing membranes with six gold antibodies and six purple receptors. Keep each antibody in its own group. Export a PowerPoint file and verify the layer names.

[Composition guide](sci-vector/references/compose.md) · [Redraw guide](sci-vector/references/rebuild.md) · [Label editing](sci-vector/references/layout.md) · [Validation](docs/validation/README.md)

---

Original code uses the [MIT license](LICENSE). The [adapted PaperHarness modules](sci-vector/references/upstream/README.md) retain Apache 2.0. The paintings, source imagery and their adaptations have [separate terms and credits](CREDITS.md).
