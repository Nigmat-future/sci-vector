# Inside the antibody painting

The neutral mode separates visible regions by color and ink. It does not name molecules. Use it for a different painting.

```bash
python scripts/sci_vector.py molecules painting.png --credit "Your credit and changes" -o neutral
```

## Reproduce the gallery example

Visit [SARS-CoV-2 and Neutralizing Antibodies](https://pdb101.rcsb.org/sci-art/goodsell-gallery/sars-cov-2-and-neutralizing-antibodies). Save the source PNG preview at 800 × 1036 and matching high-quality TIFF at 3536 × 4580, with the same framing. The optional guide supplies fine ink boundaries and texture. Results change with resampling and cropping.

```bash
python scripts/sci_vector.py molecules source.png --guide source.tif --legend goodsell-025 --resolve --watercolor -o study
```

The named palette is specific to that artwork. The artist identifies the bright yellow neutralizing antibodies. Other labels, including spikes, are candidates inferred from visual features. The second pass uses ink boundaries and competing seeds to subdivide regions. It checks contact, color, nested shapes and aligned ends across occlusions to reconnect probable fragments.

- Redraw.pptx uses groups of native color layers. Watercolor/Redraw.pptx uses one local texture per foreground freeform. Its texture pixels cannot be edited as vector brushstrokes.
- objects.csv maps IDs to Selection Pane names. Open the pane with Alt+F10 in PowerPoint for Windows. IDs can have gaps. ownership.json logs the splits and joins. The background behind moved objects is an estimate.
- For an optional navigator, run `pythonw scripts/molecule_picker.pyw study` on Windows. Keep the generated index.png, Source.png, report.json and Redraw.pptx together. The index follows the initial layout. Standalone release slides can be edited directly without the navigator.
- Add `--verify` for a desktop PowerPoint comparison on Windows. Inspect the image, boundaries and group movement separately. Pixel error cannot establish biological identity.

Adapted from David S. Goodsell, RCSB Protein Data Bank and Springer Nature, [DOI 10.2210/rcsb_pdb/goodsell-gallery-025](https://doi.org/10.2210/rcsb_pdb/goodsell-gallery-025), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Preserve attribution and describe changes.
