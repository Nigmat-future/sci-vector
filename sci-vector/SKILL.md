---
name: sci-vector
description: Create or revise scientific artwork in English or Chinese with Sci Vector. Use for editable PowerPoint, existing slides and schematic images, 2.5D cutaways, spatial recipes, exploded layers, PDB structures, manuscript evidence, Paper Harness, journal preflight, animation and Studio.
---

# Sci Vector

Use one local workflow. Keep original evidence, files and manually edited slides intact. Respond in the user's language. Choose a new output folder for each delivery.

## Start from the user's material

Treat “the last figure” as the active project and its latest user-approved revision. Reuse its settings. Follow explicit subject, grouping, dimensions and style. Default to a readable presentation, a descriptive filename and editable PPTX plus preview. Ask one focused question only if a wrong target, source, scale, identity or relationship would change the result. Never ask the user to pick an internal command.

Resolve paths from this Skill. In the examples below, `<run>` means the installed `run.cmd` on Windows or `python scripts/bootstrap.py run` for the light package. Use absolute paths for inputs and outputs. The launcher verifies a native slide and reopens the recipe on installation, environment changes or failure. For a fresh ZIP, a missing runtime, or an update, follow [setup](references/setup.md). No separate drawing Skill or API key is needed.

| User intent | First action |
| --- | --- |
| Edit a slide or selected object | Follow [Studio](references/studio.md). Use the original PPTX or graph. Preview the named object, position, group, locks and connector changes. Resolve ambiguity before applying. Skip composition search for small edits. |
| Make an image editable | Prefer its editable source. For a schematic use Studio import or [reconstruction](references/rebuild.md). Check labels, grouping and arrows. For quantitative charts request data when needed. |
| Interpret a paper | Use [Paper Harness](references/harness.md). Trace claims, conditions, direction and uncertainties before ranking layouts. Never infer experimental measurements from artwork. |
| Show a molecular structure or pull a complex apart | Use [Studio](references/studio.md), `structures` or `explode --layers`. Keep local mmCIF files offline. Fetch a public ID only on request. Check chain visibility, author numbering, assembly and source credit. Mark display spacing as schematic and report pocket distances as geometry only. |
| Draw or revise a section | Follow the spatial workflow below. |
| Compose, publish, animate or use specialized styles | Open only the relevant entry in [workflow details](references/workflows.md). Substitute the installed launcher for the Python command in older guides. |

## Draw and continue a section

Use `<run> quick "画一个囊泡剖面，用于组会" --purpose talk -o <new-folder>` for a schematic vesicle, cell, kidney or epithelial block. This is a starter generator with keyword hints. Parse requested details yourself and implement them in the recipe. For other shapes or precise constraints, use [spatial recipes](references/spatial.md). Do not substitute example anatomy for a specific specimen. For an explicit camera, use `scene` directly. For other commands use [workflow details](references/workflows.md).

Use `--purpose paper` for print-size checks, `talk` for a larger subject or `cover` for extra space and a nacre finish. Prioritize required objects with repeated `--focus ID`. The tool compares three low-resolution views and refines one. Use `--compare` when alternatives are wanted. Inspect the rendered figure, hidden or tiny parts and print findings. Resolve incorrect content and required occlusions before delivery. If nothing works, identify the unresolved constraint.

For “开口大一点，颗粒变蓝，其他别动”, inspect the current section normal, offset and exact IDs. Use `<run> quick --from <previous-folder> --cut-offset 0.6 --color cargo-0=2459B6 -o <new-folder>` for a single particle of the built-in vesicle. Repeat the color argument for each intended particle. Inspect the comparison, confirm unchanged IDs and show the new copy. Never replay a spatial change on a flat projection as if it were the original recipe. Warn about separate hand edits and preserve both versions.

## Hand off

Lead with the recommended preview, editable PPTX and how to continue. Keep the recipe, graph, editable source and verification log in the private project. Use Studio's flattened share export only after reviewing visible content and credits. A private project archive can include full history and original material.

## Deliver and verify

Inspect the preview and object list. Check edges, occlusions, text, text direction, colors and scientific relationships. For PowerPoint on Windows, use `--verify` where available. Test moving an object in a disposable copy and reopen the copy. State which checks actually ran.

Keep original study claims separate from art direction. Label conceptual art, approximate grouping and any local image fills. Do not describe the number of selectable objects as a count of identified molecules. Share the editable file and the relevant proof or index. Exclude private paper content, notes and metadata from public samples.
