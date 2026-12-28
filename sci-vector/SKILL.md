---
name: sci-vector
description: Create or revise scientific artwork in English or Chinese with Sci Vector. Use for Cursor Swarm (鼠标蜂群), parallel drawing in Codex or Claude Code, editable PowerPoint, existing slides and schematic images, sculpted 2.5D illustrations and cutaways, spatial recipes, exploded layers, PDB structures, manuscript evidence, Paper Harness, journal preflight, animation and Studio.
---

# Sci Vector

Use one local workflow. Keep original evidence, files and manually edited slides intact. Respond in the user's language. Choose a new output folder for each delivery.

## V1.5.2

Use `update status` for local information. Only run `update check` on request. To upgrade an installed Skill, close Codex and use the new portable Studio or its Install Skill.cmd. See [setup](references/setup.md#updates) for recovery and offline options.

To collect edits made in PowerPoint or WPS, use Browser Studio's Export → PowerPoint round trip. Send the PPTX for edits and download the private project at once, because the returned file can only be matched with it. Merge titles, colours and layout after checking the preview. Never copy a moved data point or a retyped reading into a source table without evidence from the author. A regular PPTX export has no return IDs.

For offline figure review in Browser Studio, choose Export → Interactive figure. Use explicit CSV IDs or a linked Chemistry chart. Verify every public label, source and numeric precision in the preview. Keep the updated private project with the author. Send review.html and import returned comments.json into that same project. Confirm a response only after checking the original and revised figure.

For a distance plot, pin pairs in Chemistry's 3D view, then use Plot pinned distances in Browser Studio. Verify coordinate provenance and review changes before updating the plot. Keep independent CSV charts separate. Use Arrange → Publication layout and Export → Figure checks to review a multi-panel figure at its intended print width.

Browser Studio can reopen Chemistry, Crystals and Molecules objects from a private project. For a local CSV in Browser Studio, choose Scientific object → Data chart · CSV. Review changed rows, units and axis limits before replacing a chart. Keep the project for source edits. SVG and PPTX preserve the drawing.

## Windows Studio

Use the [Studio workspace](references/studio.md) to arrange and lock layers. Keep the full editable PowerPoint export and its checkout record together for revisions. Submission copies and selections cannot be merged into the original project.

When asked to compare variants, animate a spatial recipe, check a submission, re-light an illustration, restore a project, review an image or trace a manuscript claim, see [Studio tools](references/studio-tools.md). Match the operation to the source project. A full private ZIP, a cropped selection and a flattened proof have different return paths.

For linked CIF views, three vesicle sections, a moiré demonstration or a single panel replacement, use the [visual studies and revision controls](references/studio-tools.md#visual-studies-and-revisions). Keep the source block, selected instance and published panel revisions explicit.

## Start from the user's material

Treat “the last figure” as the active project and its latest user-approved revision. Reuse its settings. Follow explicit subject, grouping, dimensions and style. Default to a readable presentation, a descriptive filename and editable PPTX plus preview. Ask one focused question only if a wrong target, source, scale, identity or relationship would change the result. Never ask the user to pick an internal command.

When the request leaves a visible design choice open, such as the view, the opening, the accent colour or whether to label, decide and keep working. Note the choice and the options you weighed as you make it, in `DIRECTION.md` or a notes file in the private project. Report it at hand-off.

Resolve paths from this Skill. In the examples below, `<run>` means the installed `run.cmd` on Windows or `python scripts/bootstrap.py run` for the light package. Use absolute paths for inputs and outputs. The launcher verifies a native slide and reopens the recipe on installation, environment changes or failure. For a fresh ZIP, a missing runtime, or an update, follow [setup](references/setup.md). No separate drawing Skill or API key is needed.

| User intent | First action |
| --- | --- |
| Let many AI cursors draw one picture together (鼠标蜂群) | Follow [Cursor Swarm](references/swarm.md). Each cursor is a separate Codex or Claude Code agent on a shared live canvas. Run `swarm` to let the user watch in Studio, or `swarm "BRIEF" --agents N -o DIR`. Use `--panels`, an API or a local model only for a simple three-part comparison. |
| Edit a slide or selected object | Follow [Studio](references/studio.md). Use the original PPTX or graph. Preview the named object, position, group, locks and connector changes. Resolve ambiguity before applying. Skip composition search for small edits. |
| Make an image editable | Prefer its editable source. For a schematic use Studio import or [reconstruction](references/rebuild.md). Check labels, grouping and arrows. For quantitative charts request data when needed. |
| Interpret a paper | Use [Paper Harness](references/harness.md). Trace claims, conditions, direction and uncertainties before ranking layouts. Never infer experimental measurements from artwork. |
| Show a molecular structure or pull a complex apart | Use [Studio](references/studio.md), `structures` or `explode --layers`. Keep local mmCIF files offline. Fetch a public ID only on request. Check chain visibility, author numbering, assembly and source credit. Mark display spacing as schematic and report pocket distances as geometry only. |
| Draw a 2.5D illustration: a cell, tissue, organ, vesicle, organism or device, opened or whole | Use `sculpt` and follow [sculpted illustrations](references/sculpt.md). This is the default for any 2.5D figure that will be shown to people. |
| Draw a set of figures, direct another agent, or answer “太丑了”, “跟项目没关系”, “this is ugly” | Follow [art direction](references/art-direction.md). Write the brief, get one figure right, then use it as the standard for the rest. |
| Revise a spatial recipe, or keep moving simple solids in Studio | Follow the spatial workflow below. |
| Compose, publish, animate or use specialized styles | Open only the relevant entry in [workflow details](references/workflows.md). Substitute the installed launcher for the Python command in older guides. |

## Compare, animate and check figures

Use [the command guide](references/editions.md) for examples. Keep the editable sources and use a fresh output location for each command.

- For a chloroplast, mitochondrion, rocky planet, cable, logarithmic spiral or plain weave, use `scene` with the matching schematic starter. Use `editions` to compare finishes and palettes with the camera fixed. Use `orbit` to sweep a camera, light or cut plane and keep editable keyframes.
- Use `atlas` with local mmCIF or cached coordinates for a fixed-scale comparison. For a teaching model of a bearing or optical stack, use `axial`. Use `explode` for molecular assemblies.
- In Studio, **Colour** previews a whole figure or selection and can save the colour map. Use `layer-explorer` to export an offline viewer from a graph.
- For rendered PNGs, use `colour-proof` to flag boundaries to inspect. Use `journal-sheet` with graphs to compare publication widths. Report unresolved warnings and confirm the intended journal's requirements separately.

## Sculpt a 2.5D illustration

For “画一个囊泡剖面，用于组会”, run `<run> sculpt vesicle -o <new-folder>`. `cell`, `plant`, `bacterium`, `neuron`, `synapse`, `tissue`, `villus`, `artery`, `alveolus` and `kidney` are ready too. When the user wants one of these changed, copy its file, edit the copy and draw that. For anything else, write a subject file. Read [art direction](references/art-direction.md) before the first draft and review by it before you call a figure finished. Open `references/sculpt-board.jpg` too and match that level: forms with structure, sunk and cut interiors, a quiet palette with one accent. Never deliver bare ellipsoids and pipes. Draft, look at the picture and the close-ups, fix the three worst things, and repeat at least three times. The printed review finds measurable faults and cannot tell you that a figure is good.

## Draw and continue a plain section

Only for a user who asks for simple solids that stay movable in Studio, or who continues such a figure. It looks much plainer than `sculpt`, so never choose it for a talk, paper or cover by yourself. Use `<run> quick "一个能在 Studio 里继续改切面的囊泡" --purpose talk -o <new-folder>` for a schematic vesicle, cell, kidney or epithelial block. This is a starter generator with keyword hints. Parse requested details yourself and implement them in the recipe. For other shapes or precise constraints, use [spatial recipes](references/spatial.md). Do not substitute example anatomy for a specific specimen. For an explicit camera, use `scene` directly. For other commands use [workflow details](references/workflows.md).

Use `--purpose paper` for print-size checks, `talk` for a larger subject or `cover` for extra space and a nacre finish. Prioritize required objects with repeated `--focus ID`. The tool compares three low-resolution views and refines one. Use `--compare` when alternatives are wanted. Inspect the rendered figure, hidden or tiny parts and print findings. Resolve incorrect content and required occlusions before delivery. If nothing works, identify the unresolved constraint.

For “开口大一点，颗粒变蓝，其他别动”, inspect the current section normal, offset and exact IDs. Use `<run> quick --from <previous-folder> --cut-offset 0.6 --color cargo-0=2459B6 -o <new-folder>` for a single particle of the built-in vesicle. Repeat the color argument for each intended particle. Inspect the comparison, confirm unchanged IDs and show the new copy. Never replay a spatial change on a flat projection as if it were the original recipe. Warn about separate hand edits and preserve both versions.

## Hand off

Lead with the recommended preview, editable PPTX and how to continue. Then list the design choices the user did not ask for, up to seven, the most visible first. For each, say what you chose and why, the other options, and what to say to switch. Separate options you drafted from those you only considered, and never make up options afterwards. Describe the picture in the user's language without command or parameter names. Omitted parts, counts, scale, identity and relationships are not matters of taste: report them as limits or ask. Skip the list when a narrow edit left nothing open. See [the format and an example](references/art-direction.md#8-report-the-choices-the-brief-left-open).

Keep the recipe, graph, editable source and verification log in the private project. Use Studio's flattened share export only after reviewing visible content and credits. A private project archive can include full history and original material.

## Deliver and verify

Inspect the preview and object list. Check edges, occlusions, text, text direction, colors and scientific relationships. For PowerPoint on Windows, use `--verify` where available. Test moving an object in a disposable copy and reopen the copy. State which checks actually ran.

Keep original study claims separate from art direction. Label conceptual art, approximate grouping and any local image fills. Do not describe the number of selectable objects as a count of identified molecules. Share the editable file and the relevant proof or index. Exclude private paper content, notes and metadata from public samples.
