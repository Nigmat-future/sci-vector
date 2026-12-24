# One botanical study, four compositions

Trace the flowering shoot to the flower on the left, then to its stamens. On the right, a compound leaf leads to a close view of a serrated edge. The arrows guide the reader through the drawing. Each detail has its own scale.

[![Anatomy of a wild rose. A flowering shoot sits between two studies of the flower and two studies of its foliage.](media/narratives-focus.png)](media/narratives-focus.png)

The [teaching text](../examples/narratives/wild-rose.txt) and [drawing plan](../examples/narratives/wild-rose.json) describe the same five subjects, two groups and four connections. The illustrations are original schematics. They make no claim about a particular species or measured specimen.

## Make the four views

Run this command from the repository root with the Sci Vector requirements installed. Choose a fresh output directory each time.

```sh
python sci-vector/scripts/sci_vector.py narratives --paper examples/narratives/wild-rose.txt --spec examples/narratives/wild-rose.json -o rose
```

Open **`rose/review.html`** and select the arrow from *Flower in profile* to *Stamens*. Its entry, `edge-3`, opens the wording of line 6, indexed as `s0006`. Select the passage to find every object that cites it. The review uses local links and works offline without JavaScript.

To edit the illustration, open **`rose/versions/focus/figure.pptx`**. The flowering shoot is a native PowerPoint group. Select the group to move the whole shoot or select a path inside it to change an individual fill or stroke. Titles and labels remain live text. Each view also includes an SVG, a vector PDF, a PNG, a Studio `graph.json` and the file and layout checks in `geometry.json`.

[![The exported Flow, Focus, Panels and Landscape figures arranged on one proof sheet.](media/narratives.png)](media/narratives.png)

| Full-size view | How to read it |
| --- | --- |
| [Flow](media/narratives-flow.png) | Follow the supplied connections across the sheet. Parallel branches share a stage. With no relations, the subjects stay unconnected. |
| [Focus](media/narratives-focus.png) | Start at the subject marked with `emphasis`. In its absence, the renderer uses connectivity and input order to choose a visual center. This carries no scientific ranking. |
| [Panels](media/narratives-panels.png) | Read one named group at a time. A shared origin can sit above the groups and a common outcome below them. Separate views alone do not establish a comparison. |
| [Landscape](media/narratives-landscape.png) | Follow the subjects across staggered planes. Placement, apparent depth and relative size are illustrative. |

To change the palette without changing the plan, reuse the index. The default is `estuary`. Other options are `marine`, `umber`, `herbarium`, `graphite` and `nocturne`. Explicit colors in authored paths stay fixed, including the pigments in the rose.

```sh
python sci-vector/scripts/sci_vector.py narratives --source rose/sources.json --spec rose/figure_spec.json --layout focus --theme marine -o rose-marine
```

## Two views of the same leaf

In [A leaf in two views](media/narratives-atlas.png), a camera records the blade and a microscope shows a section. Follow the two routes into the finished atlas plate. The [source](../examples/narratives/atlas.txt) and [plan](../examples/narratives/atlas.json) show how to give each input its own group.

```sh
python sci-vector/scripts/sci_vector.py narratives --paper examples/narratives/atlas.txt --spec examples/narratives/atlas.json --layout focus -o atlas
```

The second example is a [photography plan](../examples/narratives/lighting.txt) with [explicitly named conditions](../examples/narratives/lighting.json). The same leaf is to be photographed under direct and diffuse light. Review of either image is optional. The plan contains no results.

[![Direct light and diffuse light lead to separate images. Both dashed paths to manual review are labeled “if needed”.](media/narratives-lighting.png)](media/narratives-lighting.png)

```sh
python sci-vector/scripts/sci_vector.py narratives --paper examples/narratives/lighting.txt --spec examples/narratives/lighting.json --layout panels -o lighting
```

Select either dashed arrow in `lighting/review.html` to check its qualification. The two arrows cite different passages. Chinese input also works with a local CJK font. For a separate language example, use the [Chinese source](../examples/narratives/lighting-zh.txt) and [matching plan](../examples/narratives/lighting-zh.json). Set `SCIVECTOR_CJK_FONT` to the local font path if needed.

## Start with a brief or a manuscript

```sh
python sci-vector/scripts/sci_vector.py narratives --idea "Draw a leaf cross-section, a stoma, a plant cell and a chloroplast." --layout flow -o leaf
python sci-vector/scripts/sci_vector.py narratives --paper manuscript.docx -o excerpts
```

Omit `--spec` to draft a small plan for review. The leaf brief gives four named illustrations with no invented arrows. The local parser recognizes short English and Chinese lists, explicit arrow chains and a limited set of verbs. It retains qualifications, negations and questions in context. For longer documents it selects up to four short excerpts or passage pointers. Check the original for omitted methods, conditions and results.

The supported [Harness inputs](../sci-vector/references/harness.md) include searchable PDF, DOCX, TXT, Markdown and a LaTeX root file. With both `--paper` and `--idea`, the draft draws on manuscript passages and keeps the brief separate. A brief alone records the author's description. A plan without an index is flagged for missing source evidence.

Directed connections preserve their supplied endpoints. Recognized inhibitory labels use a T-bar. Associations, comparisons and negated labels use round terminals at both ends. Optional and qualified connections have dashed shafts. Check the original wording whenever these conventions could be ambiguous.

## Review the evidence without rendering

```sh
python sci-vector/scripts/sci_vector.py narratives --source rose/sources.json --spec rose/figure_spec.json --audit-only -o rose-check
```

`audit.json` groups review questions by object under `objects` and lists them together under `issues`. Each question includes a stable code, severity, object ID and English and Chinese messages. Checks cover missing citations, exact quotations, direction, sign, negation, uncertainty, group membership, identifiers and value–unit pairs.

For authored dot plots, an estimate, its interval and its row label link to the quoted observation. Use the shortest complete quotation that names the observation and gives its values. Several estimates in one sentence can leave their ownership ambiguous.

```python
# With sci-vector/scripts on PYTHONPATH
from pathlib import Path
from harness.sources import extract
from harness.spec import load_spec
from narratives import audit, compose, outline, variations

source = extract(Path("examples/narratives/wild-rose.txt"))
spec = load_spec(Path("examples/narratives/wild-rose.json"))
report = audit(spec, source)
print(report["objects"]["edge-3"]["passages"][0]["text"])

views = variations(spec)
blue = compose(spec, "focus", theme="marine")
draft = outline(extract(idea="A may inhibit B."))
assert not draft.relations
```

| Exit | Meaning |
| --- | --- |
| `0` | Processing completed without a high-risk finding or blocked file or geometry check. Human review is still required. |
| `2` | Invalid input or runtime error. Existing output folders are protected. |
| `3` | A high-risk finding or a failed check needs attention. When a plotted observation is disputed, the command writes the review and plan and withholds all rendered views. |

The proof sheet marks a view **REVIEW** if its files or geometry failed inspection, a high-risk question is open or there is no source index. The report always sets `review_required` to `true`. Rule-based checks cannot establish scientific validity. Recheck source wording, units, controls and the direction of each claim after editing. File inspection alone cannot verify font substitution in a desktop application.

Keep `sources.json`, `audit.json` and `review.html` private when working with unpublished material. They contain source text. Check visible copy and selection names before sharing the exports.
