# Editing by name in Studio

Open the vesicle drawing in [Studio](studio.md) and preview this command.

> Make the second receptor blue, move it 12 px to the right and enlarge it by 15%. Keep everything else unchanged.

The preview should show three steps on `receptor-2`. The other four receptors keep their original appearance. Applying the preview saves one revision. The command parser runs locally and accepts both English and Chinese.

## Try these on a fresh vesicle

| Command | Expected result |
| --- | --- |
| `Make the receptor in the upper-right corner teal.` | Recolour the receptor closest to that corner. |
| `Nudge the second receptor from the left 8 px up.` | Move `receptor-1`. Plain “second receptor” uses layer order and picks `receptor-2`. |
| `Move receptor-1 and receptor-3 14 px left and 7 px down. Then paint them orange.` | Move the pair by the same distance and recolour both. |
| `Set the colour of all red receptors except the second to #2459B6.` | Keep the second red receptor and recolour the other four. |
| `Rotate the last receptor 20 degrees counterclockwise and set its opacity to 65%.` | Turn `receptor-5` and change its opacity. |
| `Shrink "Receptor 2" to 80% and bring it to the front.` | Resize the named layer and draw it above the others. |
| `Rename receptor-2 to "R2, surface and lumen".` | Change the name in the layer list. The drawing has no new printed caption. |
| `Hide the first and third receptors.` | Hide both layers. Use `Show receptor-1 and receptor-3` to restore them. |

### Choosing objects

- **Use an ID** for a precise edit. Double quotes protect a full layer name containing spaces, punctuation, action words or “and”. A quoted name must match a complete name or ID. Use `the selection` or `the selected receptors` to address the current selection. A type mismatch stops the command.
- **Specify a group** with `all`, `each`, a matching count, a range such as `the last two receptors`, or an explicit list joined by `and`. A colour name filters by the main paint colour family. A six-digit hex filter matches the actual main colour exactly. Highlights and lettering inside a drawing need not share that colour.
- **Specify the order** with `first`, `second`, `3rd`, `last` or `penultimate`. Studio filters before counting, using the starting layer order from back to front. Add `from the left`, `from the right`, `from the top` or `from the bottom` to count by position. Corner and middle searches use object centres relative to the canvas.
- **Refer back** with `it`, `them` or an omitted subject such as `then enlarge by 15%`. These refer to the preceding group. At the start of a command they require a selection. After duplicating or deleting, give the next target explicitly. A copy receives its own ID when the edit runs.
- **Exclude a member** of one explicit group with `except` or `excluding`. In `all red receptors except the second`, “second” counts only red receptors. Every excluded object must belong to the group, and at least one object must remain. Deletion requires a named target and refuses exclusions.

## Resize, position and space objects

Distances use drawing units. One `px` equals one unit of the figure’s SVG viewBox at any zoom. Positive rotation is clockwise. `Enlarge it by 15%` gives 115% of the current size. `Scale it to 80%` gives 80%. `Set its transparency to 25%` gives 75% opacity.

Try these on a selection of shapes or labels. Layout uses their visible bounds, including any earlier moves, rotations, text changes or scaling in the same command.

| Command | Geometry |
| --- | --- |
| `Align the selected objects to the left.` | Match the leftmost edge of the group. Right, top and bottom also work. |
| `Align the selected objects horizontally.` | Place centres on the horizontal midline of the group. Use `vertically` for a common vertical line. |
| `Center the selection on the canvas.` | Move the group together, preserving relative positions. |
| `Distribute the selected objects evenly horizontally.` | Keep the two outer objects fixed and equalise the gaps between edges. Requires at least three objects and enough room. |
| `Space the selected objects 24 px apart vertically.` | Keep the top object fixed and give each neighbouring pair a 24-unit gap. Requires at least two objects. |

Spacing keeps the existing order along the requested axis. If two centres coincide on that axis, move one first. Layout cannot reposition an attached connector directly. Alignment and spacing do not check for overlap with objects outside the group.

## Edit live text

For a drawing with a text layer named `title`, use `Replace the text in title with "A, B and C".` To replace one existing text mark by its exact, case-sensitive wording, use `Replace "R1" with "R1, surface".` Quotes protect punctuation and instructions inside the replacement. If the same wording occurs several times within one layer, choose a specific text mark in Properties. A name change with `Rename` leaves the visible text alone.

## Ambiguity and limits

`Make the receptor blue` matches five objects in the vesicle. Choose an ID from the candidates or rewrite the command with an explicit ID. A current selection never breaks a tie for a named target. Studio also asks about tied positions and repeated names. If any clause cannot be resolved, the whole command stops.

In the CLI, run `studio edit` with `--say` and `--preview`. If the result contains a `question`, repeat the same command with `--choose REF=ID`. Replace `REF` with `question.key` and `ID` with the candidate you chose. Keep one `--choose` per question and set `--expected` to the preview revision. Check the resolved steps and affected IDs before removing `--preview` to save.

The Python entry point is `studio.language.parse(sheet, prompt, selection=(), *, clarifications=None)`. It returns a tuple of `Step` records. Catch `studio.language.Clarification` before `EditError`. Show the user its `target` and `candidates` (stable object IDs). On an explicit choice, add `answers[question.key] = chosen_id` and retry with `clarifications=answers` using the same prompt, selection and revision. Retain earlier answers for additional questions. Discard answers when any input changes.

- One command accepts up to 1,600 characters, 16 edit clauses and 64 steps after layout expansion. Separate actions with a comma, semicolon, sentence break, newline, “then” or “and” followed by an action.
- Names, order and colour filters use the starting revision. To address a newly renamed object by its new name or to search by an updated colour, apply the first command before the next search.
- Use direct positive instructions. Negation, blanket deletion, missing targets, invalid counts and unsupported operations stop the command. For a deletion, use a specific ID such as `Delete receptor-3` and check the preview.
- “Keep everything else unchanged” limits direct edits to the named objects. Connected arrows can still follow a moved endpoint, hide with it or be removed when it is deleted. Check these dependent changes before applying. A lock on an affected object or connector blocks the batch.
