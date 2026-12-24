# Scientific motifs

The collection contains 80 original drawings in 16 groups. Each subject is built from named vector paths. In PowerPoint or SVG, you can move a whole motif or edit a single part, down to a fold of the inner mitochondrial membrane.

[![Plate Ia. Cells, blood cells, pathology, botany, organelles, ultrastructure, tissues and anatomy.](media/motifs.png)](media/motifs.png)

[![Plate Ib. Physiology, molecules, biochemistry, membranes, labware, instruments, bench equipment and physics.](media/motifs-continued.png)](media/motifs-continued.png)

## Find a motif

The IDs follow Plate I from left to right. Use an ID as the `glyph` in a FigureSpec or the `key` in Python. Studio also accepts English and Chinese names in the library search.

| Subject | Motif IDs in plate order |
| --- | --- |
| Cells | `neuron`, `erythrocyte`, `neutrophil`, `macrophage`, `sperm` |
| Blood cells | `t-cell`, `b-cell`, `nk-cell`, `dendritic-cell`, `platelet` |
| Pathology | `virus`, `bacterium`, `tumor-cell`, `tumor`, `organoid` |
| Botany | `plant-cell`, `stoma`, `pollen`, `leaf-section`, `root-tip` |
| Organelles | `mitochondrion`, `chloroplast`, `golgi`, `nucleus`, `rough-er` |
| Ultrastructure | `ribosome`, `centriole`, `axoneme`, `chromosome`, `synapse` |
| Tissues | `epithelium`, `artery`, `sarcomere`, `alveoli`, `villus` |
| Anatomy | `brain`, `heart`, `kidney`, `liver`, `eye` |
| Physiology | `mouse`, `human`, `lung`, `stomach`, `lymph-node` |
| Molecules | `trna`, `alpha-helix`, `beta-sheet`, `phospholipid`, `nucleosome` |
| Biochemistry | `double-helix`, `mrna`, `plasmid`, `enzyme`, `lipid-nanoparticle` |
| Membranes | `lipid-bilayer`, `receptor`, `gpcr`, `ion-channel`, `exosome` |
| Labware | `flask`, `petri-dish`, `pipette`, `microtube`, `well-plate` |
| Instruments | `balance`, `centrifuge`, `microfluidic-chip`, `mri`, `objective` |
| At the bench | `light-microscope`, `sequencer`, `flow-cytometer`, `syringe`, `capsule` |
| Physics | `atom`, `magnet`, `prism`, `crystal`, `diffraction` |

Run `python sci-vector/scripts/sci_vector.py studio catalog` from the repository root to print the bilingual inventory. The Python function `catalog()` returns a fresh list of dictionaries with four string fields, `id`, `label` (English), `zh` (Chinese) and `category`.

## Read the drawings

T and B lymphocytes look similar under a light microscope. The T cell here has paired receptor chains and a larger nuclear fraction. The B cell has Y-shaped membrane immunoglobulins and a wider rim of cytoplasm. The receptors are enlarged for clarity. Nuclear proportions alone cannot identify these cells.

The GPCR has seven membrane-spanning helices. Helix 8 lies along the inner surface. The ion channel is a section through a tetramer with the front subunit removed to expose the pore. The exosome shows two lipid leaflets, membrane proteins and examples of RNA and protein cargo.

The virus represents an enveloped particle. The bacterium is a flagellated rod. The organoid is a section through a budding intestinal model. The platelet has extended processes. Each drawing illustrates one possible form.

The mouse follows the proportions of [Mus musculus](https://animaldiversity.org/accounts/Mus_musculus/). The [lungs](https://training.seer.cancer.gov/lung/anatomy/) and [stomach](https://training.seer.cancer.gov/ugi/anatomy/stomach.html) face the viewer. The [lymph node](https://training.seer.cancer.gov/anatomy/lymphatic/components/nodes.html) shows the vessels at the hilum.

## Choose a drawing style

[![Plate II. A mitochondrion, a neutrophil, a heart and a flask drawn in atlas, flat, ink, wash and relief styles.](media/motifs-styles.png)](media/motifs-styles.png)

Use **atlas** for a labelled study, **flat** for a compact diagram and **ink** for a single-colour drawing on white paper. Ink uses white fills to hide lines behind a surface. **Wash** layers translucent patches of colour. **Relief** builds volume with bands of light and shade. Both add editable paths.

| Python | FigureSpec | Control |
| --- | --- | --- |
| `key` | `glyph` | An ID from the index above. |
| `style` | `glyph_style` | `atlas` (default), `flat`, `ink`, `wash` or `relief`. |
| `color` | `glyph_color` | Optional six-digit RGB value without a leading `#`. Sets the ink colour or the main pigment. Secondary colours retain their roles. |
| `detail` | `glyph_detail` | Use `1` at small sizes, `2` for the default drawing or `3` for the extra features shown in the plates. |
| `seed` | `glyph_seed` | Integer, default `0`. Reuse a seed to repeat local textures such as stippling. Drawings without random texture can look identical across seeds. |
| `angle` | `glyph_angle` | Rotation in degrees from −180 to 180. Positive angles turn clockwise. The default is 0. |
| `count` | `glyph_count` | Draw 1 to 12 copies in one layer. The default is 1. The seed also controls spacing, size variation and the orientation of free-floating copies. |

## Use a motif in FigureSpec

This example draws three mitochondria in the wash style. The component’s `detail` field remains available for caption text. Existing glyphs such as `cell`, `dna`, `custom` and `auto` keep their usual appearance at the default settings.

```json
{
  "title": "Mitochondrial structure",
  "reading_direction": "left-to-right",
  "aspect_ratio": 1.4,
  "components": [
    {
      "id": "node-mito",
      "label": "Mitochondria",
      "ref": "idea",
      "glyph": "mitochondrion",
      "glyph_style": "wash",
      "glyph_color": "CE6740",
      "glyph_detail": 3,
      "glyph_seed": 17,
      "glyph_angle": -25,
      "glyph_count": 3
    }
  ]
}
```

## Draw a motif in Python

Run the examples from the repository root in the project’s Python environment. Set `PYTHONPATH` to `sci-vector/scripts` for this shell.

```sh
export PYTHONPATH=sci-vector/scripts
```

In PowerShell, use `$env:PYTHONPATH = "sci-vector/scripts"`.

```python
from pathlib import Path

from harness.exports import write_set
from harness.motifs import catalog, draw
from harness.scene import Box, Scene

neuron = next(item for item in catalog() if item["label"] == "Neuron")
scene = Scene(640, 480, neuron["label"])
box = Box(40, 20, 560, 440)
layer = scene.layer("node-neuron", "node", neuron["label"], box)
draw(layer, neuron["id"], box, style="relief", color="248A87", detail=3, seed=17)
write_set(scene, Path("out/neuron"))
```

`draw()` appends paths to the supplied layer and returns `None`. It centres the drawing in a square that fits the shorter side of the box. Give each motif its own layer to keep it independently selectable. `write_set()` writes SVG, PPTX, PDF and PNG files.

## Rebuild the plates

[![Plate III. An anterior view of the human heart with labels for the superior vena cava, aortic arch, pulmonary artery, right atrium and both ventricles.](media/motifs-detail.png)](media/motifs-detail.png)

The English plates use detail level 3 and seed 17. The command below renders two catalogue pages, the style comparison and the 4:5 heart study into a new or existing directory.

```sh
python -m harness.motifs.preview -o out/plates
```

To edit the lettering or curves, export the same scene directly. Use `preview.atlas(1)` or `preview.atlas(2)` for the catalogue pages, `preview.atlas()` for one poster or `preview.styles()` for Plate II. In PowerPoint and PDF, the long edge measures 36 inches for Plate I and 13⅓ inches for Plates II and III.

```python
from pathlib import Path

from harness.exports import write_set
from harness.motifs import preview

write_set(preview.detail(), Path("out/heart-study"))
```

All drawings are schematic and use independent scales. The molecular forms are conceptual, with no measured coordinates. The prism exaggerates dispersion for clarity. Instrument displays and graduation marks are illustrative and carry no experimental readings.
