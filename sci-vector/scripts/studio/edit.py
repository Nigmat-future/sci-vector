"""Apply a batch as one all-or-nothing, immutable state change."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import assert_never

from harness.graph import Graph, ObjectLayer
from harness.scene import Box

from ._assembly import connector, gather
from .state import EditError, Sheet, Step
from .transform import follow_sites, reconnect, transform


@dataclass(frozen=True, slots=True)
class Result:
    sheet: Sheet
    changed: tuple[str, ...]
    dependent: tuple[str, ...] = ()


def _check(locked: set[str], targets: set[str]) -> None:
    if protected := locked & targets:
        raise EditError(
            "Unlock these layers before editing: " + ", ".join(sorted(protected))
        )


def _copy_id(key: str, objects: dict[str, ObjectLayer]) -> str:
    counter = 1
    while (value := f"{key[:140]}-copy-{counter}") in objects:
        counter += 1
    return value


def difference(before: Sheet, after: Sheet) -> tuple[str, ...]:
    a, b = before.objects, after.objects
    annotated = (before.invisible ^ after.invisible) | (before.locked ^ after.locked)
    return tuple(
        k
        for k in dict.fromkeys([*a, *b])
        if k in annotated or (a.get(k) is not b.get(k) and a.get(k) != b.get(k))
    )


def apply(sheet: Sheet, steps: Sequence[Step]) -> Result:
    """Respect locks on every direct and dependent edit, even in mixed batches."""
    if not 1 <= len(steps) <= 64:
        raise EditError("Use one to 64 steps per edit.")
    objects = sheet.objects
    locked, hidden = set(sheet.locked), set(sheet.hidden)
    review = set(sheet.review)
    revised = set(sheet.revised)
    moved: set[str] = set()
    dependents: set[str] = set()
    reordered: set[str] = set()
    for step in steps:
        targets = set(step.ids)
        if (
            sheet.native
            and "ppt-background" in targets
            and "ppt-background" not in sheet.native.shape_ids
        ):
            raise EditError("Edit the slide background in PowerPoint.")
        if missing := targets - objects.keys():
            raise EditError("Missing object: " + ", ".join(sorted(missing)))
        if step.op != "unlock":
            _check(locked, targets)
        if step.op in {"move", "scale", "rotate", "duplicate"}:
            for key in sheet.connectors & targets:
                if objects[key].source or objects[key].target:
                    raise EditError(
                        f"{key} is attached. Move its endpoints or detach it in PowerPoint."
                    )
        linked = {
            o.id for o in objects.values() if o.source in targets or o.target in targets
        }
        if step.op in {"move", "scale", "rotate", "hide", "show", "delete"}:
            _check(locked, linked)
            dependents.update(linked)
        match step.op:
            case "lock":
                locked.update(targets)
            case "unlock":
                locked.difference_update(targets)
            case "show":
                hidden.difference_update(targets)
            case "hide":
                hidden.update(targets)
            case "delete":
                for key in targets | linked:
                    objects.pop(key)
                    hidden.discard(key)
                    review.add(key)
            case "front" | "back":
                block = {k: o for k, o in objects.items() if k in targets}
                rest = {k: o for k, o in objects.items() if k not in targets}
                background = {
                    k: o
                    for k, o in rest.items()
                    if o.role == "ground" or k in {"paper", "ground", "ppt-background"}
                }
                order = (
                    rest | block if step.op == "front" else background | block | rest
                )
                if list(order) != list(objects):
                    reordered.update(targets)
                objects = order
            case "duplicate":
                for key in step.ids:
                    new_id = _copy_id(key, objects)
                    shift = (
                        step
                        if step.dx or step.dy
                        else Step(op="move", ids=(key,), dx=22, dy=22)
                    )
                    clone = transform(objects[key], shift)
                    objects[new_id] = clone.model_copy(
                        update={"id": new_id, "label": clone.label + " (copy)"}
                    )
                    review.add(new_id)
            case "connect":
                edge = connector(sheet, objects, step)
                if edge.id in objects:
                    _check(locked, {edge.id})
                    revised.add(edge.id)
                objects[edge.id] = edge
                review.add(edge.id)
            case "group":
                if targets & hidden:
                    raise EditError("Show every member before grouping.")
                before = set(objects)
                joined = gather(sheet, objects, step, hidden)
                _check(locked, before - joined.keys() | linked)
                dependents.update(linked & joined.keys())
                hidden &= joined.keys()
                review = review & joined.keys() | {step.ids[0]}
                revised = revised & joined.keys() | {step.ids[0]}
                objects = joined
            case (
                "move" | "scale" | "rotate" | "text" | "rename" | "opacity" | "recolor"
            ):
                if step.op in {"move", "scale", "rotate"}:
                    for edge in linked & sheet.connectors:
                        objects[edge] = follow_sites(objects[edge], objects, step)
                    moved.update(targets)
                elif step.op == "text":
                    # Captions do not change a graphical connector anchor.
                    resize = {
                        k for k in targets if all(m.text for m in objects[k].marks)
                    }
                    text_edges = {
                        o.id
                        for o in objects.values()
                        if o.source in resize or o.target in resize
                    } - sheet.connectors
                    _check(locked, text_edges)
                    dependents.update(text_edges)
                    moved.update(resize)
                if step.op in {"text", "rename"}:
                    review.update(targets)
                    revised.update(targets)
                for key in step.ids:
                    objects[key] = transform(objects[key], step)
            case unexpected:
                assert_never(unexpected)
    page = Box(0, 0, sheet.graph.w, sheet.graph.h)
    for key, o in objects.items():
        if (
            key not in sheet.connectors
            and o.source
            and o.target
            and (o.source in moved or o.target in moved)
        ):
            objects[key] = reconnect(o, objects, page)
    g = sheet.graph
    result = sheet.model_copy(
        update={
            "graph": Graph(
                w=g.w,
                h=g.h,
                title=g.title,
                poster=g.poster,
                layers=tuple(objects.values()),
            ),
            "locked": frozenset(locked),
            "hidden": frozenset(hidden),
            "review": frozenset(review),
            "revised": frozenset(revised),
        }
    )
    diff = difference(sheet, result)
    changed = tuple(dict.fromkeys([*diff, *sorted(reordered)]))
    if not changed:
        raise EditError("No object changed.")
    return Result(result, changed, tuple(k for k in changed if k in dependents))
