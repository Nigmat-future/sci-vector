# Print proofs, multi-panel figures and local assemblies

In Sci Vector Studio for Windows, open **Tools** or **Export**. All print proofs use the visible layers of the selected project revisions. To preserve an original PowerPoint deck, keep the full Office export and checkout record separately. A print plate contains editable drawing groups and cannot restore unrelated slides.

## Inspect the final artwork

1. Choose **Publication proof**. Set a profile, physical width, resolution and, when needed, type and stroke limits. Installed profile packs appear in the same list.
2. **Check source layers** measures the drawing before compositing. A finding can select its layer in the drawing. Preview larger text, thicker lines or a specific colour replacement before **Apply one revision**. Check the updated findings and typography. Undo returns to the original revision. Locked layers, a live structure spotlight and native PowerPoint artwork require separate handling. A height warning can suggest a narrower width. Recheck the resulting print size before using it.
3. **Run Colour Proof** rasterizes with the same settings as the delivered PNG. Transparent pixels are composited on the chosen paper colour, white by default. Inspect the reference, greyscale, three simulated colour-vision views and the red loss map. The map combines endpoints from the three simulations. Greyscale is reported separately. Coordinates refer to the analysis image, whose longest edge is at most 1080 pixels. A loss rate describes comparable pixel pairs in this sample. It cannot estimate the percentage of readers affected. No comparable samples means the rate is unavailable.
4. **Author checklist** records decisions on labels, colour, sources and current journal instructions. Document retained warnings in the notes. **Prepare verified files** creates an editable PPTX, SVG, vector PDF, sRGB PNG, TIFF, caption, colour proof, source reports and `handoff.json`. The record identifies the application and profile revision, local check time in UTC, delivered file hashes, measured size, raster mode and DPI, embedded raster ICC digests, fonts, detected issues and author decisions.
5. A CMYK press profile is optional and stays local. An unprofiled CMYK TIFF is labelled unmanaged. Vector ICC status remains unchecked. The readback checks file representation and size. Journal acceptance and scientific interpretation remain separate author decisions. Errors block the affected output. Review findings and unchecked items stay visible in the record.

For a batch, choose **Journal Sheet**. Select one to twelve saved figures, single and double column sizes or extra widths in millimetres. Each unblocked figure and size pair has a page in `proof.pdf`. Match the figure number and page in Studio, `matrix.csv`, `report.json` and the offline `index.html`. Blocked cells have no page. Extract the entire ZIP before opening the index.

## Arrange panels

**Multi-panel figure** accepts two to six project revisions in A–F order. Use the grid, physical width, margins, letter size, optional label size, shared key and category colours to set the page style. A named colour matches an exact layer label and changes its dominant non-text paint. Check gradients and the key visually. Blank label size preserves each source's relative typography.

Preview the arranged figure at the target size. **Save new plate** creates an independent editable project and keeps the style for the next page. Reopen this tool on the plate to replace one panel. IDs use letter prefixes, so changing C preserves the other panels' IDs. A changed or unavailable source needs explicit reselection. Recomposition reads saved source revisions and leaves subsequent local edits in the original plate.

## Compare local structures

**Atlas & assemblies** accepts a local mmCIF or a previously cached PDB ID. A cache miss stops without downloading. In an open structure project, use the same command from its structure controls. Check the file digest, assembly, author chain, assembly copy and optional inclusive author residue range before drawing.

- Choose two to four distinct styles and one to four distinct angles, up to twelve panels. A row has one rotation and the board uses a common projection scale.
- **Add overview, detail and exploded view** creates a companion plate for the same polymer selection and reference rotation. The selected sites carry one colour key. Residual polymer sites are grey. If the selection is the entire polymer, the separated view uses an explicitly illustrative interval split. Styles can shade or recolour the subject. The views use independent drawing scales.
- The optional distance uses unique observed Cα or P endpoints in the assembly before projection. Changing the drawing angle or illustrated separation cannot change that distance. Missing or ambiguous endpoints are left unmeasured. Examine numbering gaps, occlusion and omitted nonpolymer sites against the source.
- `source.json` preserves the SHA-256 digest, DOI when present, assembly, selected copy, observed author numbers, representation notes, rotation quaternions and replay arguments. Keep the original mmCIF separately. `compare.html` is self-contained. The companion is available as native PPTX, PDF, SVG and an editable graph.
- Changing the selection flags the atlas and linked views for refresh. Regeneration saves a new project. Saved manual edits stay on the preceding project.

For a full molecular separation choose **Explode molecular assembly**. For a conceptual engineering plate choose **Thrust ball bearing** or **Imaging optics**. Rename the parts in order and inspect the closed and open previews. Each engineering ZIP includes a slider that works offline, a two-slide editable deck, individual vector parts, the complete drawing and a replay recipe. The clearances and optical shapes are illustrative.

## Reusable examples

Run the following from a source checkout with Python 3.11 and the [project requirements](../sci-vector/requirements.txt). Use fresh output directories. The detailed Python studies are repository examples and remain separate from built-in recipes. The original code and illustrations use the [project license](../LICENSE). Keep the [coordinate credits](../CREDITS.md) when applicable.

| Study | Inputs | Command | Expected files |
| --- | --- | --- | --- |
| [Oblique vesicle](../examples/cutaway/README.md) | No external input | `python examples/cutaway/vesicle.py -o out/study` | Editable plate, transparent art and membrane-only exports |
| [Six surface finishes](../examples/cutaway/README.md#six-other-finishes) | Same local section | `python examples/cutaway/finishes.py -o out/finishes` | Six complete sets and a slide collection. Add `--proof` for PNG previews only |
| [Coated vesicle](../examples/exploded/README.md) | Three local assembly mmCIF files in `structures` | `python examples/exploded/coat.py structures -o out/coat` | Labelled plate, transparent art and individual parts |
| Standard axial assembly | Built-in bearing or optics | `python sci-vector/scripts/sci_vector.py axial bearing -o out/bearing` | Part files, slider, deck and recipe |
| Replay axial assembly | Saved recipe | `python sci-vector/scripts/sci_vector.py axial out/bearing/recipe.json -o out/repeated` | Same part names and order |
| Coordinate atlas | Local file with assembly 1 | `python sci-vector/scripts/sci_vector.py atlas structure.cif --assembly 1 --looks ribbon cutout --angles 0 45 -o out/atlas` | Common-scale board, offline comparison and provenance |
| Multi-size journal proof | Existing graph folders | `python sci-vector/scripts/sci_vector.py journal-sheet out/bearing out/atlas --profiles single double --widths-mm 89 --proof-pdf -o out/prints` | Navigable index, matrix, report and eligible PDF pages |

| Oblique section | Etching | Coated vesicle |
| --- | --- | --- |
| ![Oblique section](../examples/cutaway/vesicle.png) | ![Etching](../examples/cutaway/05-etching.png) | ![Coated vesicle](../examples/exploded/coat.png) |
