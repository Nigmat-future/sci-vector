"""Object-local geometry. Keep a label upright even when its illustration rotates."""

from __future__ import annotations

import itertools
from math import cos, dist, radians, sin
from typing import assert_never

from harness.graph import ObjectLayer, Paint
from harness.routing import arrow, route
from harness.scene import Box, Layer, _box_for, measure, union

from .pigment import dye, primary
from .state import EditError, Step


def _geometry(layer: Layer, step: Step) -> None:
    ox, oy = layer.bounds.center
    a = radians(step.degrees)
    ca, sa = cos(a) * step.factor, sin(a) * step.factor

    def move(u: float, v: float) -> tuple[float, float]:
        return (
            ox + (u - ox) * ca - (v - oy) * sa + step.dx,
            oy + (u - ox) * sa + (v - oy) * ca + step.dy,
        )

    for mark in layer.marks:
        mark.width *= step.factor
        if mark.text:
            x, y = move(*mark.box.center)
            w, h = mark.box.w * step.factor, mark.box.h * step.factor
            mark.box = Box(x - w / 2, y - h / 2, w, h)
            mark.size *= step.factor
        else:
            mark.ops = [(op[0], *(move(*point) for point in op[1:])) for op in mark.ops]
            mark.box = _box_for(mark.ops)
    layer.frame = layer.bounds


def _wrapped(layer: Layer, step: Step) -> bool:
    """Replace a caption that was set on several lines, keeping its place and width."""
    lines = [m for m in layer.marks if m.text]
    if step.mark is not None or len(lines) < 2:
        return False
    if " ".join(m.text for m in lines) != layer.label:
        return False
    first, block = lines[0], union(m.box for m in lines)
    rows: list[str] = []
    for word in step.text.split():
        longer = f"{rows[-1]} {word}" if rows else word
        if rows and measure(longer, first.size, first.family, first.bold) <= block.w:
            rows[-1] = longer
        else:
            rows.append(word)
    left = all(abs(m.box.x - block.x) < 0.5 for m in lines)
    at = layer.marks.index(first)
    layer.marks = [m for m in layer.marks if not m.text]
    rest = layer.marks[at:]
    del layer.marks[at:]
    layer.paragraph(
        rows,
        block.x if left else block.cx,
        block.cy - first.size * 0.58 * len(rows),
        first.size,
        first.fill,
        first.bold,
        first.family,
        "left" if left else "center",
        first.name,
    )
    for m in layer.marks[at:]:
        m.opacity, m.owner = first.opacity, first.owner
    layer.marks += rest
    layer.label = step.text
    layer.frame = layer.bounds
    return True


def _text(layer: Layer, step: Step) -> None:
    if _wrapped(layer, step):
        return
    choices = [
        (i, m)
        for i, m in enumerate(layer.marks)
        if m.text and (step.mark is None or step.mark == i)
    ]
    if len(choices) != 1:
        raise EditError(
            f"{layer.id}: specify one text mark. Available: {[i for i, m in enumerate(layer.marks) if m.text]}"
        )
    i, m = choices[0]
    layer.text(
        step.text, m.box.cx, m.box.cy, m.size, m.fill, m.bold, m.family, name=m.name
    )
    layer.marks[i] = layer.marks.pop()
    layer.marks[i].opacity = m.opacity
    layer.marks[i].owner = m.owner
    if layer.label == m.text:
        layer.label = step.text
    layer.frame = layer.bounds


def _pigment(obj: ObjectLayer, color: str) -> ObjectLayer:
    base = primary(obj)
    has_art = any(not m.text for m in obj.marks)

    def paint(m: Paint) -> Paint:
        if m.text and has_art:
            return m
        fill = dye(m.fill, base, color) if m.fill else None
        stroke = dye(m.stroke, base, color) if m.stroke else None
        if fill == m.fill and stroke == m.stroke:
            return m
        return m.model_copy(update={"fill": fill, "stroke": stroke})

    return obj.model_copy(update={"marks": tuple(map(paint, obj.marks))})


def transform(obj: ObjectLayer, step: Step) -> ObjectLayer:
    """Share immutable paths for appearance edits. Step has validated the new fields."""
    match step.op:
        case "move" | "scale" | "rotate" | "duplicate":
            layer = obj.layer()
            if not layer.marks:
                raise EditError(f"{layer.id} has no visible marks.")
            _geometry(layer, step)
        case "recolor":
            return _pigment(obj, step.color) if step.color else obj
        case "rename":
            return obj.model_copy(update={"label": step.text})
        case "text":
            layer = obj.layer()
            _text(layer, step)
        case "opacity":
            marks = tuple(
                m.model_copy(update={"opacity": step.alpha}) for m in obj.marks
            )
            return obj.model_copy(update={"marks": marks})
        case "hide" | "show" | "lock" | "unlock" | "delete" | "front" | "back":
            raise EditError(f"{step.op} changes the sheet, not one object.")
        case unexpected:
            assert_never(unexpected)
    return ObjectLayer.model_validate(layer)


def _outline(obj: ObjectLayer) -> Box:
    marks = [m.box.box() for m in obj.marks if not m.text]
    return union(marks) if marks else obj.layer().bounds


def connector_points(
    edge: ObjectLayer,
) -> tuple[tuple[float, float], tuple[float, float]]:
    """The first contour is the connector shaft. Additional contours are its tips."""
    if not edge.marks or not edge.marks[0].ops:
        raise EditError(f"{edge.id}: no editable connector path.")
    ops = edge.marks[0].ops
    end = ops[-1]
    if ops[0][0] != "M" or end[0] == "Z" or end[0] == "M":
        raise EditError(f"{edge.id}: the connector has an unsupported path.")
    return ops[0][1], (end[3] if end[0] == "C" else end[1])


def follow_sites(
    edge: ObjectLayer, objects: dict[str, ObjectLayer], step: Step
) -> ObjectLayer:
    """Move only attached sites, including on a one-ended PowerPoint connector."""
    a, b = connector_points(edge)
    angle = radians(step.degrees)
    ca, sa = cos(angle) * step.factor, sin(angle) * step.factor

    def site(key: str, p: tuple[float, float]) -> tuple[float, float]:
        if key not in step.ids:
            return p
        x, y = objects[key].frame.box().center
        u, v = p[0] - x, p[1] - y
        return x + u * ca - v * sa + step.dx, y + v * ca + u * sa + step.dy

    start, end = site(edge.source, a), site(edge.target, b)
    if (start, end) == (a, b):
        return edge
    # Preview the existing path with its new endpoints. The saved journal uses
    # the exact preset and arrowheads projected from the updated native file.
    layer = edge.layer()
    for i, mark in enumerate(layer.marks):
        if not mark.ops:
            continue

        def fit(p: tuple[float, float], tip: bool = bool(i)) -> tuple[float, float]:
            if p == a:
                return start
            if p == b:
                return end
            weights = []
            for axis in (0, 1):
                delta = b[axis] - a[axis]
                if tip:
                    weights.append(
                        float(
                            (p[0] - b[0]) ** 2 + (p[1] - b[1]) ** 2
                            < (p[0] - a[0]) ** 2 + (p[1] - a[1]) ** 2
                        )
                    )
                else:
                    weights.append((p[axis] - a[axis]) / delta if delta else 0.5)

            def at(j: int) -> float:
                return (
                    p[j]
                    + (1 - weights[j]) * (start[j] - a[j])
                    + weights[j] * (end[j] - b[j])
                )

            return at(0), at(1)

        mark.ops = [(op[0], *(fit(pt) for pt in op[1:])) for op in mark.ops]
        mark.box = _box_for(mark.ops)
    layer.frame = layer.bounds
    return ObjectLayer.model_validate(layer)


def reconnect(
    edge: ObjectLayer, objects: dict[str, ObjectLayer], page: Box
) -> ObjectLayer:
    """Re-route conventional arrows. Fail explicitly for unrecognized relation art."""
    if edge.source not in objects or edge.target not in objects:
        raise EditError(f"{edge.id}: missing endpoint.")
    stem = next((m for m in edge.marks if m.name == "Route" and m.stroke), None)
    if not stem or not stem.stroke:
        return _warp_relation(edge, objects)
    a, b = (_outline(objects[i]) for i in (edge.source, edge.target))
    blockers = [
        _outline(o)
        for o in objects.values()
        if o.role == "node" and o.marks and o.id not in {edge.source, edge.target}
    ]
    pts = route(a, b, blockers, [], page, 1, [], False)
    new = Layer(
        edge.id,
        edge.role,
        edge.label,
        edge.frame.box(),
        edge.owner,
        edge.source,
        edge.target,
    )
    arrow(
        new, pts, stem.stroke, stem.width, 1, sum(cmd[0] == "M" for cmd in stem.ops) > 1
    )
    if any(m.name == "Terminal stem" for m in edge.marks):
        from narratives import restore_terminal

        restore_terminal(new, edge)
    carry_text(new, edge, pts)
    new.frame = new.bounds
    return ObjectLayer.model_validate(new)


def carry_text(new: Layer, edge: ObjectLayer, pts: list[tuple[float, float]]) -> None:
    """Set a caption beside the longest stretch of its new route, clear of the line."""
    lines = [m.mark() for m in edge.marks if m.text]
    if not lines:
        return
    p, q = max(itertools.pairwise(pts), key=lambda pair: dist(*pair))
    block = union(m.box for m in lines)
    size = lines[-1].size
    run = dist(p, q) or 1
    nx, ny = (q[1] - p[1]) / run, (p[0] - q[0]) / run
    if ny > 0 or (ny == 0 and nx < 0):
        nx, ny = -nx, -ny
    gap = abs(nx) * block.w / 2 + abs(ny) * block.h / 2 + 0.46 * size
    dx = (p[0] + q[0]) / 2 + nx * gap - block.cx
    dy = (p[1] + q[1]) / 2 + ny * gap - block.cy
    for m in lines:
        m.box = Box(m.box.x + dx, m.box.y + dy, m.box.w, m.box.h)
        new.marks.append(m)


def _warp_relation(edge: ObjectLayer, objects: dict[str, ObjectLayer]) -> ObjectLayer:
    """Fit a custom straight edge between the two new bounds, preserving its symbol."""
    from math import atan2, degrees

    a, b = (_outline(objects[i]) for i in (edge.source, edge.target))
    paths = [m for m in edge.marks if m.ops]
    if not paths:
        raise EditError(f"{edge.id}: cannot route an empty edge.")
    shaft = max(paths, key=lambda m: m.box.w**2 + m.box.h**2)
    pts = [p for c in shaft.ops for p in c[1:]]
    start, end = pts[0], pts[-1]
    if dist(start, end) < 1:
        raise EditError(f"{edge.id}: this connector needs manual routing.")
    src, dst = a.grow(6).on_border(b.center), b.grow(6).on_border(a.center)

    def angle(p: tuple[float, float], q: tuple[float, float]) -> float:
        return atan2(q[1] - p[1], q[0] - p[0])

    theta = angle(src, dst) - angle(start, end)
    ratio = dist(src, dst) / dist(start, end)
    if not 0.02 <= ratio <= 25:
        raise EditError(f"{edge.id}: unable to route an overlapping edge.")
    ox, oy = edge.layer().bounds.center
    dx, dy = (start[0] - ox) * ratio, (start[1] - oy) * ratio
    move = Step(
        op="move",
        ids=(edge.id,),
        dx=src[0] - ox - dx * cos(theta) + dy * sin(theta),
        dy=src[1] - oy - dx * sin(theta) - dy * cos(theta),
    )
    # Internal similarity transform. External commands must specify scale,
    # rotation and translation as distinct operations.
    return transform(
        edge, move.model_copy(update={"factor": ratio, "degrees": degrees(theta)})
    )
