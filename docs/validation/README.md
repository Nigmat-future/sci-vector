# What was checked

See the [current diagram and manuscript evaluations](readers.md) and the [earlier biology pilot](biology-pilot.md) for selection, naming, OCR, arrow and extraction checks. The [manuscript evidence study](../../examples/evidence/README.md) measures review of supplied claims.

The [release inventory](decks.json) lists each illustrated file, its SHA-256 digest, top-level count, native shape count and image fills. The release presentations were opened and exported with Windows desktop PowerPoint. The English object index was matched against both antibody decks.

In the initial artwork tests, both antibody variants were checked in temporary copies with PowerPoint's RangeFromPoint at 59 positions per file. The probes included branches of the eight yellow antibodies and previously split or joined regions. Each set of 936 foreground objects was moved, saved and reopened. The maximum horizontal position discrepancy was below 0.001 point. Those checks predated English layer renaming. They test whether the intended object moves as a unit. They cannot validate its biological identity or hidden outline.

The animated detail uses 31 PowerPoint exports. Group 0940 was scaled and moved, and the fill colors of its twelve children changed. The displayed vacant region shows how the estimated backing behaves. The source painting is credited in [Artwork credits](../../CREDITS.md).

## Run the tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q -ra tests
```

Synthetic tests cover OCR, editable text, layout changes, contours, ink separation, scene replay and evidence handling. The CJK text test uses Microsoft YaHei on Windows. Optional integration tests require local images and model weights, which are excluded from Git. The antibody fixtures use Redraw-Lab/Samples/sars-cov-2-and-neutralizing-antibodies.png and its matching .tif. The optional segmentation test also needs demo/cover.png. The [walkthrough](../../sci-vector/references/molecules.md) describes the source files.

With Chrome installed, set `SCI_VECTOR_BROWSER=chrome` for the browser tests. Set `SCI_VECTOR_ONLINE=1` to include the browser download and drawing of a public PDB entry. Set `SCI_VECTOR_TEST_DEVELOPMENT=1` only when the original PNGs for `tests/test_reading_development.py` are present under `out/dev-figures/figs`. Use `tools/check_studio.py` with the packaged executable and an optional `--mmcif path/to/protein.cif` to exercise the desktop build in a disposable workspace.
