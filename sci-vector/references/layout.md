# Correct a trace

Run `python scripts/sci_vector.py trace input.png --pptx -o trace-1`. Start from the generated layout.json and supply a corrected copy through `--layout` on a new run. Regions name objects. A labels array replaces all OCR results.

```json
{
  "regions": [{"name":"Vesicle","box":[110,166,294,350]}],
  "labels": [{"text":"Vesicle uptake","box":[53,41,304,80],"bold":true}]
}
```

Boxes use left, top, right and bottom coordinates. Give each horizontal text line 2 to 4 pixels of margin and exclude arrows, axes and nearby graphics. Optional fields include size in pixels, bold and fill as a hex RGB color. Check the preview and difference image, then verify superscripts, labels, gradients and small outlines in PowerPoint. Pixel differences describe rendering error, not scientific accuracy.
