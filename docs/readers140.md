# Reviewing an image or a manuscript in V1.4.0

All controls in this guide use the local Windows workspace. Source review does not call a model. The existing optional reader is a separate, explicit exchange.

## Compare a trace with the source

1. Open **Tools → Image comparison**. Inspect a local PNG or JPEG before tracing. A nine-region map identifies busy areas and reports edge fragments in each tile. These count groups of edges at the working resolution. They do not estimate the number or identity of objects.
2. Start a coarse draft. A refusal on a suspected plot or photograph leaves it as a reference. Keep measurements with the supplied data. A refused dense drawing can be cropped to one labelled cluster for a separate import. Some regular grids are now grouped into editable regions without dropping visible pixels.
3. Open **Review → Compare and verify regions**. Choose a name or ID to compare the same source rectangle with the current vector version. **Show difference** uses the largest absolute difference among the three RGB channels after compositing on white. Antialiasing, font rendering and movement affect the result. **Whole figure** restores context.
4. Filter for unnamed objects, dense or simplified shapes, text or arrows. A name inferred across a gap keeps the caption on its own layer. Unquoted edits ask before using that uncertain name. Quoting the text addresses the independent lettering. Check proximity, repeated colour and shape, and the endpoint of a leader separately.
5. Retrace a simplified layer, correct the transcription, or choose **Split, rename or attach**. A connector can be redrawn from two source coordinates in pixels with an arrowhead, bar or neutral line. This replaces one path with a straight stroke. Large endpoint changes detach links. Curved connectors and diagonal bars can require manual review. Axis-aligned T shapes are suggestions. No biological meaning is inferred from the shape.
6. Check Greek letters, superscripts, subscripts, occurrence of units and mixed scripts against the original. A missing OCR line can be transcribed at its region. Detection does not establish the value of a measurement. If an item is unresolved, **Flag issue** requires a note. A checked batch creates a single revision. A changed or unresolved item prevents an all-confirmed status. The review belongs to this version and can be undone.

## Review relationships

Start from **File → Start with a manuscript**. Choose a composition. **Review → Review decisions and captions** opens the quote, passage location, endpoint IDs, detected conditions, sample cues, negation, wording strength and units for each arrow. Conditions can be retained verbatim in the evidence record. No source or no quote leaves an arrow unresolved.

Only an explicit comparison and **Confirm selected** records confirmation. Reversing an arrow requests another check. A conflict with its source blocks confirmation. **Uncertain** draws a qualified arrow. **Defer** records a pending decision. **Remove** leaves a deletion record and omits the relation from future layouts on this branch. Undo restores the previous plan. Active graph IDs can be renumbered after a removal. The original relation ID remains in the handoff.

Preview Sequence, Focal point, Parallel views or Landscape before applying a layout. A changed source reopens checks. Manual canvas edits block destructive reflow. Return to the pre-edit revision to generate another layout. A linked project imported from an earlier release may have no recorded palette or layout. Its initial settings default to Sequence and Estuary until changed.

**Review handoff** exports a JSON file with approved relationships, a glossary, abbreviation candidates, bilingual draft captions, unresolved items, stable identifiers and the current branch's revision summary. Unknown translations and expansions remain blank or marked for review. An abbreviation is expanded only when the initials match an unambiguous phrase in a confirmed quote. Terms from another linked project can be checked for inconsistent names. Exact quotes, notes and full revision titles are opt-in. Review visible names and wording for sensitive material before sharing.

## Windows checks and limits

The previous private pilots described in [the earlier evaluation](validation/readers.md) remain unavailable. The following are separate tests against V1.3.4 and V1.4.0 on Windows. They do not reproduce the private pilots. All point, name, whole-arrow and OCR denominators include refusals. Distinct underlying objects require a unique selected layer at the annotated point and intersection over union of at least 0.50. A name must match that layer exactly, ignoring case. An OCR match needs the exact string and box overlap of at least 0.30. An editable route also needs both ordered endpoints within 5 px or 10% of arrow length, whichever is greater.

| Diagram set | Accepted | Fixed point | Named at point | Exact OCR | Whole arrow | Ordered route |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Six published schematics, either version | 6/6 | 67/72 | 3/72 | 45/45 | 19/20 | 19/20 |
| Three published holdout examples, either version | 3/3 | 19/24 | 0/24 | 21/23 | 9/11 | 9/11 |
| Four synthetic label diagrams, previous | 4/4 | 20/20 | 3/20 | 12/12 | 8/8 | 8/8 |
| Same diagrams, current | 4/4 | 20/20 | 12/20 | 12/12 | 8/8 | 8/8 |
| Same diagrams, scripted outline replies, either version | 4/4 | 20/20 | 12/20 | 12/12 | 8/8 | 8/8 |
| Three synthetic dense grids, previous | 0/3 | — | — | — | — | — |
| Same grids, current | 3/3 | — | — | — | — | — |

The public masks use descriptive target names that may never appear in the drawing. The synthetic label set has twelve named objects and eight arrows. The dense grids test acceptance only, with OCR disabled. Earlier refusals report too many small contours. Scripted outline replies come from fixture geometry and do not measure a person or model. [Frozen inputs and scoring](../examples/readers140/frozen.json) · [Previous results](../examples/readers140/v134.json) · [Current results](../examples/readers140/v140.json).

| Text set | Proposed | Direction and predicate | Condition retained | Coverage | Unresolved | Control false positives |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Twelve synthetic documents, previous | 2 | 2 | 2 | 2/9 | 0 | 0/4 |
| Same documents, current | 9 | 9 | 9 | 9/9 | 0 | 0/4 |
| Three known article excerpts, either offline version | 9 | 4 | 4 | 4/8 | 5 | — |
| Same three, existing reply files, either version | 9 | 8 | 5 | 5/8 | 1 | — |
| Nine new published excerpts, either offline version | 0 | 0 | 0 | 0/7 | 0 | 0/3 |

The [three existing articles and credits](../examples/evidence/README.md#article-credits) are development material. Three existing reply-file proposals lost conditions. The synthetic documents exercise a revised engineering vocabulary and must not be used to estimate performance on unfamiliar prose.

The additional [external set](../examples/readers140/independent.json) was fixed after development and scored separately. It draws on short passages about [particles](https://science.nasa.gov/climate-change/faq/do-small-particles-in-the-air-aerosols-have-a-warming-or-cooling-effect-on-the-climate/), [Earth system forcings](https://science.nasa.gov/big-questions/what-are-the-primary-causes-of-the-earth-system-variability/), [the carbon cycle](https://science.nasa.gov/earth/earth-observatory/the-carbon-cycle/), [weather](https://science.nasa.gov/climate-change/extreme-weather/extreme-weather-graphic-full-text/), [clouds](https://science.nasa.gov/missions/aura/a-10-year-endeavor-nasas-aura-and-climate-change/) and a [flight test](https://ntrs.nasa.gov/api/citations/19850024803/downloads/19850024803.pdf#page=12). Three controls test [tentative wording](https://science.nasa.gov/earth/earth-observatory/aerosols/), a [data description](https://science.nasa.gov/earth/earth-observatory/effects-of-aerosols-over-the-indian-ocean-1676/) and a [question](https://science.nasa.gov/blogs/notes-from-the-field/2010/06/02/who-cares-about-aerosols/). These short excerpts are a small single-annotation check, without independent human adjudication. The two offline versions abstained on all nine, so proposal accuracy **cannot be estimated**. [Previous results](../examples/readers140/unfamiliar-v134.json) · [Current results](../examples/readers140/unfamiliar-v140.json).

Fidelity scores require an exact source fragment, exact direction, labels, predicate and recorded condition. A proposed relation outside the small annotation list remains unresolved. The checks cannot establish scientific correctness. No human panel or external model was run. The same materials can be scored separately using supplied responses.

## Reproduce without a network connection

From the repository root, use an existing Windows Python environment with the reconstruction and OCR dependencies. Change the scripts path to a separate V1.3.4 checkout for comparison. Use distinct output names.

```powershell
python examples/readers140/score.py --scripts sci-vector/scripts --output local-readers.json
python examples/readers140/unfamiliar.py --scripts sci-vector/scripts --output local-excerpts.json --questions reviewer-questions
```

Both commands verify the stored checksums first. The second can export a source-bound question ZIP for each published excerpt. Give only the question files to an independent reviewer. Keep a completed reply envelope in a correspondingly named JSON file. Use JSON `null` for explicit abstention. Pass either `--author <folder>` or `--model <folder>` in a separate run. A missing response or mismatched digest stops scoring. No files are sent by the commands.
