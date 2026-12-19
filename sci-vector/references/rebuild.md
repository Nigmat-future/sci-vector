# Reconstruct an illustration

Start with a local image. Run the following from the skill directory.

```bash
python scripts/sci_vector.py rebuild input.png -o pass-1
python scripts/sci_vector.py rebuild input.png --layout pass-1/reviewed.json --detail -o pass-2
```

The optional command `python scripts/fetch_models.py` downloads two [SlimSAM ONNX files](https://huggingface.co/Xenova/slimsam-77-uniform/tree/5850ab45f587c112167512ffef949107115e26a0/onnx) and checks their hashes. Without weights, automatic mode uses connected components. SCIVECTOR_MODEL may point to an existing model folder. Use `--no-ocr` to leave text as shapes, `--no-backfill` for visible regions only, and `--credit` to record attribution and changes.

Copy layout.json to reviewed.json in the same folder as index.png. Use coordinates from the working canvas in report.json. Preserve the source hash and IDs. Rename objects, correct label boxes or join existing regions with `"merge":[{"name":"Upper membrane","ids":[3,9]}]`. Put ID 0 first to merge a region into the background. Check parts.png for incorrect boundaries.

A new manual layout can include the following shapes. For a clean rebuild, start without the previous index, objects or merge keys. A seed point ending in 1 is positive and one ending in 0 is negative.

```json
{
  "labels": [{"text":"Cargo","box":[402,204,480,238],"bold":false}],
  "parts": [
    {"name":"Body","points":[[280,220,1],[90,100,0]],"box":[120,80,460,380]},
    {"name":"Membrane","polygon":[[20,330],[430,330],[430,360],[20,360]]},
    {"name":"Particle","ellipse":[211,178,241,208]},
    {"name":"Leader","stroke":[[204,180],[140,142],[90,142]],"width":4},
    {"name":"Blue","color":"#08739B","tolerance":33,"instances":true,"min_area":35}
  ]
}
```

On Windows, add `--verify` for a real PowerPoint export and comparison. The desktop tool is `pythonw scripts/rebuild_picker.pyw`. To append a slide to the current deck, select one picture and run `python scripts/sci_vector.py rebuild --selection -o selection-1`. Review the target presentation first. Save the document yourself after reviewing the new slide.
