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

Omit `--spec` to draft a small plan for review. The leaf brief gives four named illustrations with no invented arrows. The local parser recognizes short English and Chinese lists, explicit arrow chains and a limited set of verbs. For papers it looks for defined abbreviations, interventions, coordinated subjects and directed claims in English or Chinese. It tries to skip uncertain, negative and associative statements. It can return only excerpts or passage pointers, even for a paper that states a mechanism. Check the original for omitted methods, conditions and results. See the [independent extraction pilot](validation/readers.md).

In Studio, inspect the sentence behind each arrow. Arrows that need a look open with the reason. Change the wording, choose **Reverse direction**, mark a claim as uncertain or uncheck the arrow, then choose **Redraw four compositions**. The arrows are checked again. To supply a missing connection, use **Cite a sentence**. Find a passage, enter the two subjects and the relation, and mark qualified claims. You can also choose a layout first and [correct an arrow there](editing.md#select-by-meaning-and-position). A first arrow replaces an unconnected excerpt view. Further arrows extend the diagram. Use **Restore previous draft** to reverse a change before choosing a view.

The supported [Harness inputs](../sci-vector/references/harness.md) include searchable PDF, DOCX, TXT, Markdown and a LaTeX root file. With both `--paper` and `--idea`, the draft draws on manuscript passages and keeps the brief separate. A brief alone records the author's description. A plan without an index is flagged for missing source evidence.

Directed connections preserve their supplied endpoints. Recognized inhibitory labels use a T-bar. Associations, comparisons and negated labels use round terminals at both ends. Optional and qualified connections have dashed shafts. Check the original wording whenever these conventions could be ambiguous.

## From a paper to a mechanism

Try this [excerpt from Xu et al.](../examples/evidence/articles/PMC10660914.txt) offline.

```sh
python sci-vector/scripts/sci_vector.py narratives --paper examples/evidence/articles/PMC10660914.txt -o local-paper
```

In `local-paper/review.html`, select the line between CLTA and CAPG expression. The arrow record includes the exact source sentence and the surrounding passage. The T-bar at CLTA reflects the paper's description of Pitstop 2 as an inhibitor. Verify the scope of each step, especially when two arrows cite the same sentence. The protein and vesicle drawings are generic schematics. See the [article credits and evidence checks](../examples/evidence/README.md).

### Use a planned reply

This example uses a [hand-written reply](../examples/narratives/PMC10660914.reply.json) and runs without a network connection.

```sh
python sci-vector/scripts/sci_vector.py narratives --paper examples/evidence/articles/PMC10660914.txt --ask question
python -c "from shutil import copyfile; copyfile('examples/narratives/PMC10660914.reply.json', 'question/reply.json')"
python sci-vector/scripts/sci_vector.py narratives --paper examples/evidence/articles/PMC10660914.txt --reply question --style wash --workflow -o planned-paper
```

[![Focus composition with CAPG expression at the center and three methods on a separate line.](media/narratives-paper.png)](media/narratives-paper.png)

For a new article, have your coding agent read `question/task.json` and write `question/reply.json`. Repeat the command with `--reply question` and a fresh output folder. Use the same input and installed library for both commands. The task digest catches changes to the question. Further worked replies cover [spermidine](../examples/narratives/PMC10307812.reply.json), [phloretin](../examples/narratives/PMC10746122.reply.json) and [D2HGDH](../examples/narratives/PMC11967838.reply.json). Each uses the matching PMCID in the [excerpts directory](../examples/evidence/articles/).

Only an explicit `--model api`, `--model local`, `--model codex` or `--model claude` sends a question to a configured provider. Review the selected text before sharing unpublished work. The full question contains at most 96 passages and 16,000 characters of indexed source text, plus section information, the glyph list, rules and schema. Selection reserves room for different sections and removes repeated passages. A separate design brief is excluded when there is a paper. The local model receives numbered sentences and a smaller reply schema.

The question asks for up to eight subjects, four groups, ten relations and four methods. Each subject has a library glyph ID and a name from its passage. Each relation has one passage ID and a complete verbatim sentence.

**The figure is drawn even when some of the reply is doubtful.** One weak arrow does not cost you the rest. Each arrow is compared with its sentence, and those that differ in name, direction, sign, certainty or wording are marked. The command lists them under `arrows_to_check` with the reason. `changes` lists anything left out or replaced, such as an arrow to a subject that is not in the reply. A shortened quotation is extended to its full sentence, and a wrong passage ID is corrected when the paper contains the quotation.

A mark is a question, and many marked arrows turn out to be right. An unmarked arrow can still be wrong. Check direction, intervention, certainty and experimental conditions before you use the figure. To correct a saved plan, edit `figure_spec.json` and run the command again with `--source` and `--spec`. That check returns exit code 3 while a high-risk finding or a blocked composition remains.

### Mix composition and drawing style

Choose a composition with `--layout`. Choose `atlas`, `flat`, `ink`, `wash` or `relief` with `--style` for motifs that support drawing styles. A palette change still uses `--theme`. The optional `--workflow` strip lists cited methods without asserting their order. If the paper or plan supplies no recognized methods the command explains why it cannot add the strip.

```sh
python sci-vector/scripts/sci_vector.py narratives --source planned-paper/sources.json --spec planned-paper/figure_spec.json --mix "Keep Focus, use the wash drawing style and add the workflow from Flow" -o mixed
```

```python
# With sci-vector/scripts on PYTHONPATH
from pathlib import Path
from harness.sources import extract
from narratives import apply_plan, compose, parse_mix, plan_task

source = extract(Path("examples/evidence/articles/PMC10660914.txt"))
task = plan_task(source)
plan = task.read(Path("examples/narratives/PMC10660914.reply.json").read_bytes())
spec, changes = apply_plan(source, plan)
view = compose(spec, **parse_mix("保留聚焦，用水彩风格，添加流程图的工作流"))
```

In a saved spec, methods use `kind: "operation"` and IDs beginning with `node-method-`. They stay separate from groups and arrows. In Python, use `outline(source, workflow=True)` to collect methods offline and `compose(spec, "focus", style="wash", workflow=True)` to show them.

## Review the evidence without rendering

```sh
python sci-vector/scripts/sci_vector.py narratives --source rose/sources.json --spec rose/figure_spec.json --audit-only -o rose-check
```

`audit.json` groups review questions by object under `objects` and lists them together under `issues`. Each question includes a stable code, severity, object ID and English and Chinese messages. Checks cover missing citations, exact quotations, direction, sign, negation, uncertainty, group membership, identifiers and value–unit pairs.

An offline draft keeps simple time and temperature phrases such as *after 24 hours* or *at 20 °C* with the verb. It also recognises a short Chinese condition between subject and verb, as in *甲在低光条件下激活乙*. Removing an adjacent condition can raise `condition_omitted`. Check the original wording and its scope, especially when two clauses have different conditions.

For a Chinese quotation, the audit also checks short phrases around the quoted words. For example, quoting only *甲激活乙* from *我们推测，甲激活乙* can trigger both `quote_clipped` and `uncertainty_lost`. Both endpoints still have to appear in the quotation. These checks cover a limited set of constructions. Review qualifiers that span multiple sentences yourself.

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
| `0` | A new draft is ready and at least one composition passed its file and geometry checks. `geometry` names any that did not, and `arrows_to_check` lists the marked arrows. With `--spec` or `--audit-only`, nothing high-risk or blocked remains. Human review is still required. |
| `2` | Invalid input or runtime error. Existing output folders are protected. |
| `3` | No composition of a new draft passed, or a check with `--spec` or `--audit-only` found a high-risk question or a blocked composition. When a plotted observation is disputed, the command writes the review and plan and withholds all rendered views. |

The proof sheet marks a view **REVIEW** if its files or geometry failed inspection, a high-risk question is open or there is no source index. The report always sets `review_required` to `true`. Rule-based checks cannot establish scientific validity. Recheck source wording, units, controls and the direction of each claim after editing. File inspection alone cannot verify font substitution in a desktop application.

Keep `sources.json`, `audit.json` and `review.html` private when working with unpublished material. They contain source text. Check visible copy and selection names before sharing the exports.
