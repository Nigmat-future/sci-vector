# Molecular comparison atlas

Use `atlas` to compare rendering styles while keeping one molecular assembly, a
single selection and one projection scale. Columns show different looks. Rows
rotate the same coordinates from a fixed reference. Open `compare.html` to drag
a divider across any two looks in a row. The viewer works offline and includes
the exported SVG paths. Use the arrow keys on the slider for finer control.

## Make a plate

Run these examples from the repository root with the project environment active.
Each output directory must be new.

```sh
python sci-vector/scripts/sci_vector.py atlas model.cif -o my-atlas
python sci-vector/scripts/sci_vector.py atlas nucleosome --looks ribbon layered darkfield --angles 0 90 -o nucleosome-atlas
python sci-vector/scripts/sci_vector.py atlas trna --looks ribbon cutout poster --page cobalt --angles 0 95 -o trna-atlas
python sci-vector/scripts/sci_vector.py atlas potassium-channel --looks cutout ribbon poster --focus --page ink --angles 0 90 --axis x -o channel-atlas
python sci-vector/scripts/sci_vector.py atlas 1UBQ --select range:A:5-30 --looks ribbon mesh --angles 0 45 -o segment-atlas
```

The command reads a local mmCIF file or an existing Sci Vector structure cache.
It never downloads coordinates. The last four examples require cached 1AOI,
1EHZ, 1BL8 and 1UBQ. A library name or matching cached ID uses the library's view,
assembly, selection and cropping notes. A file path uses the polymer chains of
assembly 1 when available, otherwise the file coordinates. This mode omits
nonpolymer sites. A cached ID outside the library follows that same selection rule.

- `--looks` accepts two to four distinct styles from `structures --list`.
  The defaults are `ribbon layered darkfield`.
- `--angles` accepts one to four distinct angles, from −360° to 360° with at
  most two decimal places. Each angle applies independently to the reference
  orientation. The defaults are 0° and 90°. Use up to 12 panels per atlas.
- `--axis x|y|z` selects the rotation axis. In page coordinates X points right,
  Y points up and Z points toward the viewer. The default is Y.
- `--focus` highlights the featured parts of a recipe. Supply names after the
  flag to choose specific parts. A buried part may disappear in a surface view.
- `--select` redraws only a polymer chain or inclusive author residue range,
  replacing the recipe's selection. Use `chain:A@2` for a specific assembly
  copy. At least three observed author positions are required. This option
  recentres the selection and fits it to the atlas independently of the full assembly.
- `--page` controls the paper colour of the poster column.

## Edit and check

The delivered `figure.pptx` contains live labels and editable shapes. Use the
PowerPoint Selection Pane to find a part by row and look, such as
`r1-ribbon-dna-1-i`. Open `graph.json` in Studio to work on the projected layers.
For a new angle, rerun the command from the original coordinate file. You also
receive `figure.svg`, `figure.pdf`, `figure.png` and a smaller `preview.png`.

`source.json` records the coordinate file digest, entry ID, publication DOI when
available, assembly, selection note and representation caveats. Each panel
records its box, projection scale, rotation quaternion and visible layer names.
The scale refers to projected coordinates. Surface smoothing, stroke widths,
decorative elements and occlusion can change the apparent size. Darkfield
layers represent depth sections. Their count does not measure molecule count.
Consult the coordinate file for distances or residue identities.

To reproduce a plate, use the recorded `replay_args` after `sci_vector.py` and
append `-o` with a new directory. For local input, run beside the same mmCIF or
replace its basename with the correct path. Compare the SHA-256 digest before
reusing the output. The figure and viewer do not include the raw coordinate file.
