# Scene recipes

Start from the user's brief and distinguish authored schematics from measured data. Use UTF-8 JSON. Make each object a separate layer with its own ID. The four points of a bilayer are the endpoints and the two intermediate cubic controls, in order. Position a callout by fractions of its target's drawn bounding box and check where it lands.

```json
{
  "format": "sci-vector.scene/1",
  "w": 1080, "h": 680, "title": "Schematic vesicle",
  "items": [
    {"id":"vesicle", "kind":"motif", "key":"exosome", "box":[320,50,360,360]},
    {"id":"lipids", "kind":"bilayer", "points":[[60,540],[350,450],[730,600],[1020,530]], "thickness":82},
    {"id":"caption", "kind":"callout", "target":"vesicle", "anchor":[0.5,0.5], "at":[758,164], "text":"Vesicle", "size":28}
  ]
}
```

Run `python scripts/sci_vector.py scene scene.json -o art-scene` from the skill directory. Check the exported figure, separate layer names, attribution in `source.json` and the original editable recipe. A callout is its own layer. Check it after moving an object. For shape-level edits, open `graph.json` in Studio. Supply an existing graph as a recipe item only with the user's local asset and an accurate credit. Do not infer molecular identities, measurements or experimental relationships from appearance.
