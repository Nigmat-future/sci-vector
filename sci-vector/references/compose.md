# Original illustrations

Run these commands in the skill directory. The desktop picker is `pythonw scripts/compose_picker.pyw` on Windows with PowerPoint. CLI generation works independently of the picker.

```bash
python scripts/sci_vector.py compose --idea "Two membranes with six gold antibodies and six purple receptors. Some antibodies bind to receptors." -o first
python scripts/sci_vector.py compose --scene first/scene.json --seed 81 -o second
python scripts/sci_vector.py compose --paper paper.pdf --brief "Tissue with three strata" -o study
```

## Files and evidence

- Artwork.pptx contains a full-page illustration. Native paths and shapes form each object, including pigment grains. Use the Selection Pane or click into a group to change a detail.
- scene.json holds the request, theme, seed, palette and any document excerpts. objects.json lists the named drawing targets. report.json describes the file structure. Add `--verify` for PowerPoint renders on Windows or `--live` to open the result.
- Paper mode reads DOCX, the first four pages of searchable PDF, UTF-8 text or Markdown. It takes the first nonempty line as a candidate title and looks for an abstract. It processes up to 5,500 characters of the candidate passage. Check column order, headers and line breaks.
- An optional brief guides the art and is kept separate from source evidence. Without a brief, motif selection uses English keywords. Paper sample sizes never set icon counts. Binding must be specified in a brief.
- Research.pptx appears when a suitable excerpt or supported pair of results is available. The fallback looks backward for a sentence of suitable length. Check it in context. A narrow parser also handles a paired, responder-oriented stratified AUROC example with an explicit failure to replicate, population size and strata. It does not extract arbitrary statistical results. PowerPoint labels and points are independent.
- Review the speaker notes, metadata and JSON before sharing. They may contain your words, the file name and quoted source text.

## Control the scene

| Mode | Parameters |
| --- | --- |
| tissues | strata from 1 to 5 |
| membranes | membranes from 1 to 2, antibodies from 0 to 9, receptors from 0 to 10 |
| vesicle | One vesicle, rna from 0 to 3, receptors from 0 to 10 |

A true `bound` value pairs up to four antibodies with receptors. Dense layouts can run out of room. Reduce the counts or try another seed. Colors use six hex digits. Density caps background packing. RNA is a schematic line without sequence information.

Add named motifs to a copy of scene.json under `extra`. Coordinates are in a 1122 by 1402 canvas, measured from the top left. Angles use radians. The receptor has a fixed size. Check overlaps because extra objects draw on top.

```json
{"extra":[{"kind":"protein","name":"Marker","x":540,"y":630,"r":49,"color":"EF8D45","angle":0.3}]}
```

For a custom drawing, initialize `watercolour.Painter(seed)`. Use `with artist.item(label, center, radius)` and draw local shapes with `artist.sheet.shape`, `stroke`, `oval` or `artist.paint`. Save with `artist.sheet.write(path, title=title, notes=notes)`. The bundled functions cover cells, antibodies, receptors and proteins.
