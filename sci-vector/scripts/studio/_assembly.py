"""Edits that add or join layers. Each one stays a single undoable step."""

from __future__ import annotations

from harness.graph import ObjectLayer
from harness.routing import arrow, route
from harness.scene import Box, Layer, line_ops, union

from ._space import Space, outline
from .pigment import primary
from .state import EditError, Link, Sheet, Step
from .transform import carry_text

_INK = "2C3E46"


def _pen(sheet: Sheet) -> tuple[str, float]:
    """Match the connectors already in the figure."""
    size = min(sheet.graph.w, sheet.graph.h) / 900
    for obj in sheet.graph.layers:
        stem = next((m for m in obj.marks if m.name == "Route" and m.stroke), None)
        if stem and stem.stroke:
            return stem.stroke, stem.width
    for obj in sheet.graph.layers:
        if obj.role in {"edge", "arrow"} and any(not m.text for m in obj.marks):
            return primary(obj), 3.2 * size
    return _INK, 3.2 * size


def link_kind(edge: ObjectLayer) -> Link | None:
    """What a connector drawn by Sci Vector says. None for custom or neutral artwork."""
    names = {m.name for m in edge.marks}
    if not edge.source or not edge.target or "Source terminal" in names:
        return None
    if "Route" in names:
        return "inhibition" if "Terminal stem" in names else "arrow"
    return "line" if "Line" in names else None


def _path(edge: ObjectLayer) -> list[tuple[float, float]] | None:
    """The points of a solid connector, up to its tip."""
    shaft = next((m for m in edge.marks if m.name in {"Route", "Line"}), None)
    if not shaft or [c[0] for c in shaft.ops].count("M") > 1:
        return None
    points = [c[-1] for c in shaft.ops]
    if tip := next((m for m in edge.marks if m.name == "Arrowhead"), None):
        points[-1] = tip.ops[0][1]
    return points


def connector(sheet: Sheet, objects: dict[str, ObjectLayer], step: Step) -> ObjectLayer:
    """Draw one arrow, inhibition bar or line that follows its two ends.

    A pair that is already connected keeps its connector, with its wording. Only the
    direction or the kind of the line changes.
    """
    if sheet.native:
        raise EditError("Add connectors in PowerPoint, then sync the deck.")
    source, target = step.ids
    a, b = objects[source], objects[target]
    for obj in (a, b):
        if obj.source or obj.target or obj.role == "ground" or not obj.marks:
            raise EditError(f"{obj.id} cannot carry a connector.")
    joined = [o for o in objects.values() if {o.source, o.target} == {source, target}]
    old = joined[0] if joined else None
    if old and (
        len(joined) > 1
        or not (kind := link_kind(old))
        or (old.source, kind) == (source, step.link)
    ):
        raise EditError(f"{source} and {target} are already connected.")
    p, q = outline(a), outline(b)
    if not old and p.overlap(q) > 0.25 * min(p.w * p.h, q.w * q.h):
        raise EditError(f"{source} and {target} overlap. Move them apart first.")
    ink, width = _pen(sheet)
    n = 1
    while (key := f"link-{n}") in objects:
        n += 1
    sign = {"arrow": "→", "inhibition": "⊣", "line": "–"}[step.link]
    label = step.text or f"{a.label or source} {sign} {b.label or target}"
    layer = Layer(key, "edge", label[:200], p, source=source, target=target)
    points = None
    if old:
        shaft = next(m for m in old.marks if m.name in {"Route", "Line"})
        ink, width = shaft.stroke or ink, shaft.width
        points = _path(old)
        if points and old.source != source:
            points.reverse()
        layer.id = old.id
        if any(m.text for m in old.marks):
            layer.label = old.label
    if step.link == "line":
        # No "Route" name: a later move must stretch this line, not add a tip.
        ends = points or [p.grow(6).on_border(q.center), q.grow(6).on_border(p.center)]
        layer.path("Line", line_ops(ends), stroke=ink, width=width)
    else:
        # Shapes that enclose or overlap an end are its surroundings, not obstacles.
        walls = [
            box
            for o in objects.values()
            if o.role == "node"
            and o.marks
            and o.id not in step.ids
            and not (box := outline(o)).overlap(p)
            and not box.overlap(q)
        ]
        page = Box(0, 0, sheet.graph.w, sheet.graph.h)
        ends = points or route(p, q, walls, [], page, 1, [], False)
        arrow(layer, ends, ink, width, 1, old is not None and points is None)
        if step.link == "inhibition":
            from narratives.layouts import set_terminal

            set_terminal(layer, False, width / 3.35)
    if old and points:
        layer.marks += [m.mark() for m in old.marks if m.text]
    elif old:
        carry_text(layer, old, ends)
    layer.frame = layer.bounds
    return ObjectLayer.model_validate(layer)


def _covers(space: Space, over: str, under: str) -> bool:
    p, q = outline(space.objects[over]), outline(space.objects[under])
    return p.overlap(q) > 0 and bool((space.ink(over) & space.ink(under)).any())


def gather(
    sheet: Sheet, objects: dict[str, ObjectLayer], step: Step, hidden: set[str]
) -> dict[str, ObjectLayer]:
    """Join layers under the first ID. Refuse when stacking would change the picture."""
    if sheet.native:
        raise EditError("Group these shapes in PowerPoint, then sync the deck.")
    chosen = set(step.ids)
    if any(objects[k].role == "ground" for k in chosen):
        raise EditError("The background cannot join a group.")
    inner = {
        o.id for o in objects.values() if o.source in chosen and o.target in chosen
    }
    if inner & hidden:
        raise EditError("Show every connector before grouping its endpoints.")
    chosen |= inner
    if any(
        (o.source or o.target) and not {o.source, o.target} - {""} <= chosen
        for o in (objects[k] for k in chosen)
    ):
        raise EditError("Group a connector together with both of its ends.")
    order = list(objects)
    places = [i for i, k in enumerate(order) if k in chosen]
    between = [k for k in order[places[0] : places[-1]] if k not in chosen]
    current = sheet.model_copy(
        update={
            "graph": sheet.graph.model_copy(update={"layers": tuple(objects.values())})
        }
    )
    space = Space(current)
    rank = {k: i for i, k in enumerate(order)}
    members = [k for k in order if k in chosen]
    lift = any(
        rank[o] > rank[m] and _covers(space, o, m) for o in between for m in members
    )
    drop = any(
        rank[o] < rank[m] and _covers(space, m, o) for o in between for m in members
    )
    if lift and drop:
        raise EditError(
            "Another object is drawn between these layers. Bring them together first."
        )
    at = order[places[0]] if lift else order[places[-1]]
    first = objects[step.ids[0]]
    joined = first.model_copy(
        update={
            "label": step.text,
            "source": "",
            "target": "",
            "role": first.role
            if len({objects[k].role for k in chosen}) == 1
            else "node",
            "marks": tuple(m for k in members for m in objects[k].marks),
        }
    )
    frame = union(m.box.box() for m in joined.marks)
    joined = ObjectLayer.model_validate(
        joined.model_dump()
        | {"frame": {"x": frame.x, "y": frame.y, "w": frame.w, "h": frame.h}}
    )
    result: dict[str, ObjectLayer] = {}
    for key, obj in objects.items():
        if key == at:
            result[joined.id] = joined
        if key in chosen:
            continue
        ends = {
            side: joined.id
            for side in ("source", "target")
            if getattr(obj, side) in chosen
        }
        result[key] = obj.model_copy(update=ends) if ends else obj
    return result
