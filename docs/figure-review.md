# Review a figure with its layers intact

Run these examples from the repository root with the Sci Vector dependencies installed. In the Windows portable folder, replace `python sci-vector/scripts/sci_vector.py` with `"Sci Vector.exe" --cli`. Use fresh output paths. Start with an existing Sci Vector graph or make a sample.

```sh
python sci-vector/scripts/sci_vector.py axial optics -o out/lens
```

## Explore layers

```sh
python sci-vector/scripts/sci_vector.py layer-explorer out/lens -o out/lesson.html
python sci-vector/scripts/sci_vector.py layer-explorer out/lens/graph.json --lang zh -o out/lesson-zh.html
```

Open the HTML offline. Search by name or ID, select a component on the drawing and use **Isolate** or **Zoom to layer**. Clear the selection to return to the full figure. Try the quiz to identify a highlighted part. The viewer preserves the projected drawing. A layer can have gaps where another part obscured it.

The HTML contains the artwork and layer names. Review those before sharing. The input graph remains unchanged.

## Check print sizes

```sh
python sci-vector/scripts/sci_vector.py journal-sheet out/lens --widths-mm 85 180 --proof-pdf -o out/sizes
python sci-vector/scripts/sci_vector.py journal-sheet out/lens --profiles nature-single nature-double -o out/columns
```

Supply one or more graphs, figure directories or a parent directory with one figure per child. Columns represent widths or built-in profiles. Click a result in `index.html` for the findings. Check the smallest labels and lines, page height and colours in the intended layout. Use [colour proofing](colour-proof.md) for visual checks on a rendered PNG.

- `matrix.csv` and `report.json` preserve the results and input digests.
- `--proof-pdf` adds actual-size pages for unblocked cells. Print at 100% without fitting to page. If all cells are blocked there is no PDF.
- A blocked result gives exit code 3. With `--strict`, a review finding also gives 3. Inspect the reports before revising the artwork.

Profiles are local snapshots. Confirm the latest limits with the journal. Checks cannot establish scientific accuracy or guarantee acceptance.
