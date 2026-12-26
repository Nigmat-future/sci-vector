# Coordinate colours across figures

In the local Studio, open **Colour**. Start with **Whole figure** or choose
**Selection** to limit a change to the objects you selected in the artwork.
Shift-click to select several objects. Changing scope clears the draft.

## Preview before applying

1. Choose **Lagoon**, **Orchard**, **Mineral** or **Nocturne** to preview a
   palette. Each preset uses six hue anchors, interpolates neighbouring hues
   and adjusts the results for light and dark source colours. Near-neutral
   colours stay unchanged in a preset.
2. For a precise replacement, use the colour picker or enter six hex digits
   with an optional leading `#`. Each row shows the first matching layer and
   the number of matches when a colour repeats. Hover or focus the source
   to highlight every matching layer on the figure. Click the source to restore
   one row. **Reset** clears every replacement.
3. Choose **Preview colours** after manual edits. Changing any replacement
   cancels the previous preview. **Cancel** or Escape returns to the saved
   artwork and keeps the draft in the open panel.
4. Toggle **Greyscale proof** to check the figure on screen. This browser
   filter leaves exports and saved colours unchanged. Check the legend,
   contrast, arrows and encoded categories in the final output as well.
5. Choose **Apply edit** to save the previewed batch in one revision.
   **Undo** and **Redo** act on that entire revision.

## Reuse a map

Choose **Save map** before applying the edit. **Open map** loads the JSON on
another drawing in the same browser. The map contains only source and
destination colours, so no layer names or project references travel with it.
Matching uses the current scope and the original primary colours. A successful
import replaces the draft. Unmatched layers remain unchanged. A map with no
matches or invalid entries leaves the draft intact.

For example, this map recolours the five matching receptors together in the
sample vesicle and gives the RNA strand a different colour.

```json
{
  "format": "sci-vector.palette/1",
  "colors": {
    "EB633D": "157E87",
    "EC8519": "993B73"
  }
}
```

Use uppercase six-digit hex strings in a saved map. Files may contain up to
1 MiB. A single edit supports up to 64 distinct destination colours, with all
matches for each destination in one step. For a larger drawing, use a smaller
selection or change only the required rows.

## What changes

Studio groups layers by their exact reported primary colour. Recolouring
adapts other shades in each matched layer using Studio’s normal colour
transfer. A multicolour drawing stored as one layer can therefore change
several internal colours. Separate those parts first if they encode different
categories. Exchanging two colours uses the initial layer groups, so each
layer changes at most once.

Locked, hidden, background, text-only and empty layers are excluded. In a
molecular spotlight, dimmed parts are excluded too. The preview does not
establish scientific equivalence or accessibility. Review category boundaries,
the source data and any imported PowerPoint effects before sharing.
