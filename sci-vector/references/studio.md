# Editing and checking scientific figures

Run the commands below from the skill directory. Use Python 3.11 with `requirements.txt` installed. Keep all input files intact and choose new project and delivery directories.

## Choose the source

For small-molecule coreCIF, use **File → Crystal structure · CIF → Open CIF** and select a coordinate block. For public COD records, enter a seven-digit COD ID and choose **Draw** to request that entry. A CCDC number or data DOI locates an open block or links to Access Structures. Download the CIF there and open it locally. Porcelain is first. Switch between the 12 styles, rotate and compare from the same angle. **Crystal packing** adds the unit cell and likely hydrogen bonds, and highlights one molecule or hydrogen-bonded group. Clear the highlight to color all molecules alike. **Thermal ellipsoids** draws 50% probability surfaces when the CIF lists anisotropic values. Choose **Create project** for editable layers. **Figure → Crystal settings → Change crystal style or view** redraws from the local CIF into another project. Check geometry, disorder, contacts and attribution. A private project archive contains the input file.

In **File → Draw a molecular structure**, **Open mmCIF** keeps local structures offline. An ID in a brief only fills the form. **Fetch structure** sends the ID to RCSB for coordinates and optional domain boundaries. Inspect **Structure notes** for omissions. Adjust chain visibility, style, camera, grouping, author ranges and ligand pockets in **Structure settings**. Use **Redraw as new project** to preserve manual edits. A private project contains coordinates.

For complexes with separable layers, choose **Explode**, review the chain names, then preview before rendering the full drawing. Spacing is illustrative. Treat foreground ligand markers as position guides and distances as geometry. Check source numbering and assembly before sharing.

For dense diagrams, review each simplified contour or flat shape under **Review → Simplified regions**. Compare with the original and retrace the selected region if needed. In a section, inspect objects flagged as hidden or tiny. Only move an object to the cut surface after confirming the position change with the user.

Prefer the most editable input. A native slide preserves grouped shapes and untouched slide parts. A figure graph preserves paths and live text. A raster panel needs reconstruction and human review. Use the original data for quantitative plots. Keep measurements and observations separate from any illustrative rendering.

```bash
python scripts/sci_vector.py studio open original.pptx --slide 2 -o project
python scripts/sci_vector.py studio inspect project
python scripts/sci_vector.py studio history project
```

`studio open` also accepts a figure graph, an exported folder containing `graph.json`, a selected Harness pack, PNG or JPEG. Use `--no-ocr` for a schematic with no labels. Use `studio serve` only when an interactive workbench is wanted. It opens a separate local library in a browser. The browser library defaults to `~/Sci Vector` and accepts files up to 72 MB.

For a new drawing, start with `studio new --blank --title "Study" --width 1600 --height 1050 -o project`. The command `studio catalog` lists supported component IDs, English labels, Chinese labels and categories. Add a drawing with `studio add project neuron --style ink --detail 3 --size 420 --x 500 --y 450`. Add live text with `studio add project text --text "Neuron" --size 42 --x 500 --y 730`. Styles are `atlas`, `flat`, `ink`, `wash` and `relief`. A seed fixes the drawing variation. Coordinates are in figure units, with the origin at the upper left.

## Make a local change

To draw a cluster, try `studio add project t-cell --angle 30 --count 3`. The angle ranges from −180° to 180° and the count from 1 to 12. Each cluster is one editable layer.

This example uses the built-in schematic. It represents no measured structure.

```bash
python scripts/sci_vector.py studio new -o study
python scripts/sci_vector.py studio edit study --say "Make the second receptor blue." --preview
python scripts/sci_vector.py studio edit study --say "Make the second receptor blue." --expected 1
python scripts/sci_vector.py studio export study --expected 2 -o full
python scripts/sci_vector.py studio export study --only receptor-2 -o detail
python scripts/sci_vector.py studio detail study --only receptor-2 --label "Membrane receptor" --folio "Plate I" --motion html pptx -o plate
python scripts/sci_vector.py studio unfold study --only receptor-2 --title "A membrane receptor" --folio "Plate II" -o parts
```

`studio unfold` separates one visible group of 2 to 1,024 vector shapes without text into a portrait plate. It preserves each path as an individual shape. The default HTML and PowerPoint sequence opens the drawing into a grid and brings it back together. Add `--formats html pptx mp4` for silent video with FFmpeg. The grid illustrates the paint layers and carries no scientific interpretation.

Check the revision and names first. Studio accepts compound instructions in English and Chinese, such as `Make the second receptor blue and move it up 12 px.` Use `--select receptor-2 --say "Move selected right by 16 px"` for a specific selection. A preview returns the resolved steps, changed IDs, affected connectors and the number of untouched layers. Apply with the same revision. The whole batch is one undo.

If the preview returns a `question`, inspect its candidates. When the intended object is clear, repeat the same preview with `--expected REVISION --choose REF=ID`, substituting the preview revision, question key and chosen ID. Keep earlier answers if there are several questions. Ask the user when the source and their instruction leave a real ambiguity. Discard answers after changing the prompt, selection or revision.

For a photo or schematic, keep the original with `studio open input.png -o drawing`. Compare recovered lines, arrow endpoints, subscripts and label ownership with the input. The `--detail` option traces more finely. A changed segmentation can invalidate saved corrections. Back up the project before changing versions.

[Local model suggestions](https://github.com/Nigmat-future/sci-vector/blob/main/docs/local-model.md) are optional and off by default. Use them only on explicit request. A local server sees the layer summary or selected image crops. Inspect the exact returned steps and pass the reviewed steps to the normal editor.

## Read a figure or paper with a coding agent

In Studio, choose **Review → Read objects and labels** for a schematic or **Read the source again** below the four manuscript views. Unzip the downloaded question and fill only `reply` in the supplied JSON template. Keep its digest for **Open reply**. The CLI folder exchange below uses a bare reply object. Inspect outlines on the original and apply only the intended changes. For a paper, inspect every quoted sentence, correct or remove the marked arrows and redraw. **Cite a sentence** lets the user add a supported relationship even if none were extracted. **Restore previous draft** returns to an earlier set of views.

Use `--ask question` to write the task locally. Read `question/task.json` and inspect all referenced pictures. Write a single object matching the supplied schema to `question/reply.json`. Repeat the same command with `--reply question` in place of `--ask question`. Keep the input unchanged between runs. Do not send unpublished material to an external provider without authorization.

```bash
python scripts/sci_vector.py reconstruct panel.png --ask question -o rebuilt
python scripts/sci_vector.py reconstruct panel.png --reply question -o rebuilt
python scripts/sci_vector.py narratives --paper paper.txt --ask reading -o layouts
python scripts/sci_vector.py narratives --paper paper.txt --reply reading -o layouts
python scripts/sci_vector.py animate study --say "Highlight the first receptor" -o motion
python scripts/sci_vector.py publish study --compare
```

Treat a rough outline as a proposal to gather actual shapes. Check retained and omitted regions against the original. For a paper, quote the passage behind each relation verbatim and check its direction, negation and uncertainty. Doubtful arrows are drawn and listed under `arrows_to_check` in the command output. Read each one against its sentence, then correct `figure_spec.json` and run `narratives` again with `--source` and `--spec`, or tell the user which arrows remain open. A matching quote alone does not prove the proposed relation.

For precise control, write a UTF-8 JSON array and pass it with `studio edit study --steps changes.json --expected 2 --preview`. Remove `--preview` only after checking the scope. This example changes two groups in a single revision.

```json
[
  {"op":"move","ids":["receptor-1"],"dx":8,"dy":-3},
  {"op":"recolor","ids":["receptor-2"],"color":"2459B6"}
]
```

| Operation | Parameters |
| --- | --- |
| `move`, `duplicate` | `dx`, `dy` in figure units. A duplicate gets a fresh ID. |
| `scale`, `rotate` | Positive `factor` or clockwise `degrees`. |
| `recolor`, `opacity` | Six hex digits in `color`, or `alpha` in the range 0–1. |
| `rename`, `text` | `text` changes the layer name or visible wording respectively. Supply the inspected zero-based `mark` for an individual text run. |
| `lock`, `unlock`, `show`, `hide`, `delete`, `front`, `back` | Only the explicit list of `ids`. Review any connected edges. |
| `spotlight`, `spotlight-off` | For drawings that Studio made from a structure file. The `ids` stay in a strong colour and the other parts turn grey. Saved colours do not change. |

Use `studio undo study`, `studio redo study` and `studio restore study 1` to recover prior snapshots. Inspect the history before branching. Never modify journal files directly. Every output command requires a fresh directory.

## Continue from a PowerPoint copy

A full `studio export` includes an editable presentation with an embedded project reference and a `checkout.json` fallback. Preserve that pair and the original project. Slides extracted with `--only`, print files, animations and enlarged plates are independent outputs.

After a supported edit in PowerPoint, use `python scripts/sci_vector.py studio sync study full/figure.pptx`. Keep the full editable deck and its original adjacent `checkout.json`. The CLI requires a checkout in the presentation or sidecar. A version number alone cannot establish the source. Publication and cropped copies should open as separate projects. Local operations on disjoint objects can be replayed. If the deck, slide, branch, dimensions, locks or edits conflict, preserve both versions. Open the changed copy separately and investigate the difference.

Full native output can retain other slides, hidden elements, notes and document metadata. Inspect the actual result in PowerPoint before sharing. Cropped exports and previews depict supported shapes and text. Photographs, charts, effects, rich text and rotations may be omitted, simplified or refused. Review all import warnings. Avoid ungrouping or renaming group IDs while editing externally.

## Create and check other outputs

Substitute actual paths and inspect `--help` for the available settings.

```bash
python scripts/sci_vector.py reconstruct panel.png -o traced
python scripts/sci_vector.py narratives --paper manuscript.docx -o alternatives
python scripts/sci_vector.py narratives --source alternatives/sources.json --spec alternatives/figure_spec.json --audit-only -o review
python scripts/sci_vector.py publish study --profile nature-single --preflight-only
python scripts/sci_vector.py publish study --profile nature-single -o column
python scripts/sci_vector.py animate study --formats html pptx -o sequence
```

1. For a raster schematic, compare the reconstructed panel against its input. Check OCR, arrow tips, seams, unassigned labels and occluded fragments. Use the Studio **Review** panel or a reviewed `--corrections` JSON file to correct the grouping. Leave missing content unresolved.
2. For a manuscript, prefer a sourced [FigureSpec](harness.md) supplied with `--spec`. The local outline is a short extract for review. Compare the flow, focus, panels and landscape views. Read excerpts for every claim and edge, including direction, sign, uncertainty, negation, numbers and units. Resolve missing evidence and qualify ambiguous statements before delivery. Treat a brief as art direction.
3. Preflight at the intended physical width. Read `report.md`, inspect the PDF at final size and compare the output with current journal instructions. An automatic pass does not establish scientific correctness or publication acceptance. For CMYK TIFF request the printer's ICC profile.
4. Animate only relationships supported by the source. Use `--timeline` for authored keyframes. HTML is self-contained. PowerPoint interpolates named groups on key slides. GIF and silent MP4 are rendered frames. MP4 requires FFmpeg with libx264. Check the first, middle and last poses.
5. Return the requested deliverables and list the checks performed. Keep private manuscript excerpts, the project directory, local paths and review records out of public samples. State remaining approximations clearly.
