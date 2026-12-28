"""Freehand drawing tools for live agents, compiled to ordinary editable paths.

A figure holds flat colours only. Volume comes from nested shapes, tapered strokes
and many small marks, so everything an agent draws stays editable in every export.
"""

from __future__ import annotations

import itertools
import math
import random
from bisect import bisect_right
from typing import Annotated, Literal

import pyclipper
from harness.graph import Content, Paint, Record
from harness.scene import (
    CJK,
    Box,
    Mark,
    _box_for,
    d_path,
    ellipse_ops,
    line_ops,
    measure,
    mix,
    read_path,
)
from pydantic import Field, StringConstraints, model_validator

from .state import EditError

Tint = Annotated[str, StringConstraints(pattern=r"^#?[0-9a-fA-F]{6}$")]
Number = Annotated[float, Field(ge=-40000, le=40000, allow_inf_nan=False)]
Spot = Annotated[list[Number], Field(min_length=2, max_length=2)]
Spots = Annotated[list[Spot], Field(min_length=2, max_length=240)]
Title = Annotated[Content, Field(min_length=1, max_length=60)]
MarkId = Annotated[str, StringConstraints(pattern=r"^m[0-9]{1,6}$")]
UNIT = 512.0
MAX_POINTS = 6000


class Tool(Record):
    layer: Title = Field(
        description="Name of your layer, such as 'Nuclear envelope'. Reuse the name to add to it."
    )
    z: int | None = Field(
        default=None, ge=0, le=100, description="Stacking of a new layer. Higher is in front."
    )


class Shape(Tool):
    """Draw one filled or outlined shape. Give points for a smooth hand-drawn outline, or d for SVG path data."""

    points: Spots | None = Field(default=None, description="[[x,y],...] on the outline.")
    d: str | None = Field(default=None, max_length=12000, description="SVG path data, instead of points.")
    smooth: bool = True
    closed: bool = True
    fill: Tint | None = None
    stroke: Tint | None = None
    width: float = Field(default=2, gt=0, le=400, description="Outline width.")
    opacity: float = Field(default=1, gt=0, le=1)
    inside: MarkId | None = Field(default=None, description="Trim to the area of this mark.")

    @model_validator(mode="after")
    def visible(self):
        if bool(self.points) == bool(self.d):
            raise ValueError("Give either points or d.")
        if not self.fill and not self.stroke:
            raise ValueError("Give a fill or a stroke colour.")
        return self


class Stroke(Tool):
    """Draw one brush stroke with a changing width, for fibres, creases, rims and highlights."""

    points: Spots
    widths: Annotated[list[Annotated[float, Field(ge=0, le=400)]], Field(min_length=1, max_length=16)] = Field(
        default=[1, 6, 1], description="Brush widths spread evenly from start to end."
    )
    color: Tint
    opacity: float = Field(default=1, gt=0, le=1)
    inside: MarkId | None = Field(default=None, description="Trim to the area of this mark.")


class Blend(Tool):
    """Model volume or glow with nested shapes that change gradually in outline and colour."""

    points: Spots | None = Field(default=None, description="Outer outline.")
    mark: MarkId | None = Field(default=None, description="Use this mark as the outer outline.")
    to: Spots | None = Field(default=None, description="Inner outline.")
    focus: Spot | None = Field(default=None, description="Shrink toward this point instead of 'to'.")
    scale: float = Field(default=0.15, ge=0, le=0.95, description="Final size when using focus.")
    colors: Annotated[list[Tint], Field(min_length=1, max_length=6)] = Field(
        description="From the outer edge to the centre."
    )
    steps: int = Field(default=18, ge=2, le=40)
    opacity: float = Field(
        default=1, gt=0, le=1, description="Per copy. Copies build up, so use about 0.05 for a glow."
    )
    inside: MarkId | None = Field(default=None, description="Trim to the area of this mark.")

    @model_validator(mode="after")
    def outlines(self):
        if bool(self.points) == bool(self.mark):
            raise ValueError("Give points or mark for the outer outline.")
        if bool(self.to) == bool(self.focus):
            raise ValueError("Give to or focus for the inner end.")
        return self


class Scatter(Tool):
    """Draw many small varied marks along a line or across an area, for texture."""

    kind: Literal["finger", "hair", "dot", "fleck", "fold"] = Field(
        description="finger: rounded protrusion. hair: fine tapered line. dot: ellipse. fleck: lens. fold: crescent crease that follows the form."
    )
    along: Spots | None = Field(default=None, description="Place the marks along this line.")
    inside: MarkId | None = Field(
        default=None, description="Fill the area of this mark. With along, trim to it."
    )
    count: int = Field(ge=2, le=220)
    length: float = Field(gt=0, le=600)
    width: float = Field(gt=0, le=300)
    colors: Annotated[list[Tint], Field(min_length=1, max_length=8)] = Field(
        description="From shadow to light."
    )
    light: Spot | None = Field(
        default=None, description="Direction toward the light, such as [-1,-1]. Picks the colours."
    )
    side: Literal["left", "right", "both"] = Field(
        default="left", description="Which side of the line the marks point to, facing along it."
    )
    focus: Spot | None = Field(
        default=None,
        description="Centre of a rounded form. Marks point away from it and look shorter near it.",
    )
    angle: float = Field(default=0, ge=-360, le=360, description="Direction or extra lean in degrees.")
    vary: float = Field(default=0.35, ge=0, le=1)
    opacity: float = Field(default=1, gt=0, le=1)
    seed: int = Field(default=1, ge=0, le=99999)

    @model_validator(mode="after")
    def placed(self):
        if not self.along and not self.inside:
            raise ValueError("Give along or inside.")
        return self


class Text(Tool):
    """Write one short label."""

    text: Annotated[Content, Field(min_length=1, max_length=80)]
    x: Number
    y: Number
    size: float = Field(ge=8, le=300)
    color: Tint
    bold: bool = False
    family: Literal["sans", "serif"] = "sans"
    align: Literal["left", "center", "right"] = "center"


def tint(value: str) -> str:
    return value.lstrip("#").upper()


def smooth_ops(points, closed: bool):
    tidy = [tuple(points[0])]
    for p in points[1:]:
        if math.dist(p, tidy[-1]) > 0.01:
            tidy.append(tuple(p))
    if closed and len(tidy) > 2 and math.dist(tidy[0], tidy[-1]) <= 0.01:
        tidy.pop()
    if len(tidy) < 2:
        raise EditError("The points are all in one place.")
    return line_ops(tidy, closed and len(tidy) > 2, smooth=1)


def flatten(ops, step: float = 7):
    """Polylines for trimming, spacing and the pen. Each entry is (points, closed)."""
    lines, now = [], []
    closed = False
    for op in ops:
        if op[0] == "M":
            if len(now) > 1:
                lines.append((now, closed))
            now, closed = [tuple(op[1])], False
        elif op[0] == "L":
            now.append(tuple(op[1]))
        elif op[0] == "C":
            a, (b, c, d) = now[-1], op[1:]
            span = math.dist(a, b) + math.dist(b, c) + math.dist(c, d)
            n = max(2, min(40, math.ceil(span / step)))
            for i in range(1, n + 1):
                t = i / n
                u = 1 - t
                k = (u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t)
                now.append(tuple(k[0] * a[j] + k[1] * b[j] + k[2] * c[j] + k[3] * d[j] for j in (0, 1)))
        else:
            closed = True
    if len(now) > 1:
        lines.append((now, closed))
    return lines


def resample(points, n: int, closed: bool = False):
    pts = [*points, points[0]] if closed else list(points)
    total = [0.0]
    for a, b in itertools.pairwise(pts):
        total.append(total[-1] + math.dist(a, b))
    if not total[-1]:
        return [pts[0]] * n
    out = []
    for i in range(n):
        at = total[-1] * i / (n if closed else max(1, n - 1))
        j = min(len(pts) - 2, max(0, bisect_right(total, at) - 1))
        span = total[j + 1] - total[j] or 1
        t = (at - total[j]) / span
        out.append(tuple(pts[j][k] + (pts[j + 1][k] - pts[j][k]) * t for k in (0, 1)))
    return out


def distance(points) -> float:
    return sum(math.dist(a, b) for a, b in itertools.pairwise(points))


def _scaled(points):
    return [(round(x * UNIT), round(y * UNIT)) for x, y in points]


def area(mark: Mark):
    """The filled region of a mark as polygons."""
    if mark.text:
        b = mark.box
        return [[(b.x, b.y), (b.right, b.y), (b.right, b.bottom), (b.x, b.bottom)]]
    return [pts for pts, _ in flatten(mark.ops, 5) if len(pts) > 2]


def trim(ops, mask, filled: bool):
    clipper = pyclipper.Pyclipper()
    subject = [
        _scaled([*p, p[0]] if closed and not filled else p)
        for p, closed in flatten(ops, 5)
        if len(p) > (2 if filled else 1)
    ]
    if not subject:
        return []
    try:
        clipper.AddPaths([_scaled(p) for p in mask], pyclipper.PT_CLIP, True)
        clipper.AddPaths(subject, pyclipper.PT_SUBJECT, filled)
        tree = clipper.Execute2(
            pyclipper.CT_INTERSECTION, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO
        )
    except pyclipper.ClipperException:
        return []
    paths = (
        pyclipper.ClosedPathsFromPolyTree(tree)
        if filled
        else pyclipper.OpenPathsFromPolyTree(tree)
    )
    result = []
    for path in paths:
        points = [(x / UNIT, y / UNIT) for x, y in path]
        if len(points) > (2 if filled else 1):
            result += line_ops(points, filled)
    return result


def cut(name, ops, mask, fill, stroke, width, opacity) -> list[Mark]:
    """A mark trimmed to an area. Its outline stays where it was drawn and never follows the cut."""
    marks = []
    for filled, color in ((True, fill), (False, stroke)):
        if color and (part := trim(ops, mask, filled)):
            colors = (color, None) if filled else (None, color)
            marks.append(_mark(name, part, *colors, width, opacity))
    return marks


def brush(points, widths, samples: int = 0):
    """A closed outline around a smooth centre line."""
    center = flatten(smooth_ops(points, False), 4)[0][0]
    n = samples or max(5, min(70, round(distance(center) / 9)))
    line = resample(center, n)
    left, right = [], []
    for i, (x, y) in enumerate(line):
        a, b = line[max(0, i - 1)], line[min(n - 1, i + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        size = math.hypot(dx, dy) or 1
        at = i / (n - 1) * (len(widths) - 1)
        j = min(len(widths) - 1, int(at))
        w = widths[j] + (widths[min(j + 1, len(widths) - 1)] - widths[j]) * (at - j)
        w = max(w, 0.15) / 2
        left.append((x - dy / size * w, y + dx / size * w))
        right.append((x + dy / size * w, y - dx / size * w))
    # Round off both ends so a wide start does not look cut.
    def cap(i, j, w):
        dx, dy = line[i][0] - line[j][0], line[i][1] - line[j][1]
        size = math.hypot(dx, dy) or 1
        return (line[i][0] + dx / size * w * 0.5, line[i][1] + dy / size * w * 0.5)

    outline = [*left, cap(-1, -2, widths[-1]), *reversed(right), cap(0, 1, widths[0])]
    return smooth_ops(outline, True), line


def ramp(colors, t: float) -> str:
    colors = [tint(c) for c in colors]
    at = max(0, min(1, t)) * (len(colors) - 1)
    i = min(len(colors) - 1, int(at))
    return mix(colors[i], colors[min(i + 1, len(colors) - 1)], at - i)


def _mark(name, ops, fill=None, stroke=None, width=1.0, opacity=1.0) -> Mark:
    size = sum(len(op) - 1 for op in ops)
    if size > MAX_POINTS:
        raise EditError("Use fewer points for one mark.")
    ops = [(op[0], *((round(x, 1), round(y, 1)) for x, y in op[1:])) for op in ops]
    return Mark(name, _box_for(ops), fill, stroke, width, opacity, ops)


def _shape(tool: Shape, find):
    ops = (
        read_path(tool.d)
        if tool.d
        else smooth_ops(tool.points, tool.closed)
        if tool.smooth
        else line_ops([tuple(p) for p in tool.points], tool.closed)
    )
    pen = [p for line, _ in flatten(ops) for p in line]
    fill = tool.fill and tint(tool.fill)
    stroke = tool.stroke and tint(tool.stroke)
    if tool.inside:
        return cut(tool.layer, ops, area(find(tool.inside)), fill, stroke, tool.width, tool.opacity), pen
    return ([_mark(tool.layer, ops, fill, stroke, tool.width, tool.opacity)] if ops else []), pen


def _stroke(tool: Stroke, find):
    ops, line = brush(tool.points, tool.widths)
    if tool.inside:
        ops = trim(ops, area(find(tool.inside)), True)
    marks = [_mark(tool.layer, ops, tint(tool.color), opacity=tool.opacity)] if ops else []
    return marks, line


def _blend(tool: Blend, find):
    n = 48
    outer = (
        flatten(smooth_ops(tool.points, True), 5)[0][0]
        if tool.points
        else max(area(find(tool.mark)), key=distance, default=None)
    )
    if not outer or len(outer) < 3:
        raise EditError("The outer outline needs an area.")
    a = resample(outer, n, True)
    if tool.focus:
        fx, fy = tool.focus
        b = [(fx + (x - fx) * tool.scale, fy + (y - fy) * tool.scale) for x, y in a]
    else:
        b = resample(flatten(smooth_ops(tool.to, True), 5)[0][0], n, True)
        # Match direction and starting point, so the copies do not twist.
        spin = lambda p: sum(p[i - 1][0] * p[i][1] - p[i][0] * p[i - 1][1] for i in range(n))
        if spin(a) * spin(b) < 0:
            b.reverse()
        ca, cb = ([sum(p[k] for p in s) / n for k in (0, 1)] for s in (a, b))
        cost = lambda s: sum(
            (a[i][0] - ca[0] - b[(i + s) % n][0] + cb[0]) ** 2
            + (a[i][1] - ca[1] - b[(i + s) % n][1] + cb[1]) ** 2
            for i in range(0, n, 3)
        )
        turn = min(range(n), key=cost)
        b = b[turn:] + b[:turn]
    mask = area(find(tool.inside)) if tool.inside else None
    marks = []
    # Enough copies that a large form shades smoothly. Translucent copies build up, so keep their number.
    reach = max(math.dist(p, q) for p, q in zip(a, b))
    steps = tool.steps if tool.opacity < 1 else min(40, max(tool.steps, round(reach / 9)))
    for i in range(steps):
        t = i / (steps - 1)
        ops = line_ops(
            [(p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t) for p, q in zip(a, b)], True, smooth=1
        )
        if mask is not None:
            ops = trim(ops, mask, True)
        if ops:
            marks.append(_mark(tool.layer, ops, ramp(tool.colors, t), opacity=tool.opacity))
    mid = [((p[0] + q[0]) / 2, (p[1] + q[1]) / 2) for p, q in zip(a, b)]
    return marks, [*a, a[0], *mid, mid[0], *b]


def _within(p, polygons) -> bool:
    odd = False
    for poly in polygons:
        for a, b in zip(poly, [*poly[1:], poly[0]]):
            if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]:
                odd = not odd
    return odd


def _sites(tool: Scatter, find, rng):
    """Yield (x, y, direction) in the order the pen visits them."""
    if tool.along:
        line = flatten(smooth_ops(tool.along, False), 4)[0][0]
        spots = resample(line, tool.count)
        gap = distance(line) / tool.count
        for i, (x, y) in enumerate(spots):
            a, b = spots[max(0, i - 1)], spots[min(tool.count - 1, i + 1)]
            heading = math.atan2(b[1] - a[1], b[0] - a[0])
            side = {"left": -1, "right": 1}.get(tool.side) or rng.choice((-1, 1))
            shift = (rng.random() - 0.5) * gap * tool.vary
            yield x + math.cos(heading) * shift, y + math.sin(heading) * shift, heading + side * math.pi / 2
        return
    polygons = area(find(tool.inside))
    if not polygons:
        raise EditError("That mark has no area to fill.")
    xs = [p[0] for poly in polygons for p in poly]
    ys = [p[1] for poly in polygons for p in poly]
    spots = []
    for _ in range(tool.count):
        best, room = None, -1.0
        for _ in range(9):
            for _ in range(24):
                p = (rng.uniform(min(xs), max(xs)), rng.uniform(min(ys), max(ys)))
                if _within(p, polygons):
                    break
            else:
                continue
            near = min((math.dist(p, q) for q in spots), default=1e9)
            if near > room:
                best, room = p, near
        if best:
            spots.append(best)
    if tool.focus:
        fx, fy = tool.focus
        far = max(math.dist(tool.focus, p) for poly in polygons for p in poly) or 1
        # Ring by ring from the edge, so nearer marks overlap those behind.
        spots.sort(key=lambda p: (-round(math.dist(p, tool.focus) / far * 6), math.atan2(p[1] - fy, p[0] - fx)))
        for x, y in spots:
            yield x, y, math.atan2(y - fy, x - fx)
        return
    band = max(1.0, (max(ys) - min(ys)) / max(2, round(math.sqrt(tool.count))))
    row = lambda p: int((p[1] - min(ys)) / band)
    spots.sort(key=lambda p: (row(p), p[0] if row(p) % 2 == 0 else -p[0]))
    for x, y in spots:
        yield x, y, 0.0


def _motif(kind, x, y, heading, length, width, rng):
    """One small mark in two to four curves, so dense texture stays light to edit."""
    cs, sn = math.cos(heading), math.sin(heading)
    bend = rng.uniform(-0.25, 0.25) * length

    def at(u, v):
        return x + cs * u - sn * v, y + sn * u + cs * v

    r, n = width / 2, length
    if kind == "finger":
        tip = r * 0.7
        return [
            ("M", at(-0.1 * n, -r)),
            ("C", at(0.35 * n, -r), at(0.6 * n, bend * 0.5 - r * 0.8), at(n - tip, bend - tip)),
            ("C", at(n + tip * 0.4, bend - tip), at(n + tip * 0.4, bend + tip), at(n - tip, bend + tip)),
            ("C", at(0.6 * n, bend * 0.5 + r * 0.8), at(0.35 * n, r), at(-0.1 * n, r)),
            ("Z",),
        ]
    if kind == "hair":
        return [
            ("M", at(0, -r)),
            ("C", at(0.35 * n, bend - r), at(0.7 * n, bend - r * 0.4), at(n, bend * 0.4)),
            ("C", at(0.7 * n, bend + r * 0.4), at(0.35 * n, bend + r), at(0, r)),
            ("Z",),
        ]
    if kind == "fold":
        # A thin crescent. Its thickness never exceeds a third of its length.
        k = min(width, n / 3)
        rise = n * 0.26 + abs(bend) * 0.4
        return [
            ("M", at(-n / 2, 0)),
            ("C", at(-n * 0.24, -rise - k * 0.6), at(n * 0.24, -rise - k * 0.6), at(n / 2, bend * 0.3)),
            ("C", at(n * 0.2, k * 0.75 - rise), at(-n * 0.2, k * 0.75 - rise), at(-n / 2, 0)),
            ("Z",),
        ]
    if kind == "fleck":
        k = min(r, n / 4) * 1.33
        return [
            ("M", at(-n / 2, 0)),
            ("C", at(-n * 0.15, -k), at(n * 0.2, -k), at(n / 2, bend * 0.2)),
            ("C", at(n * 0.2, k), at(-n * 0.15, k), at(-n / 2, 0)),
            ("Z",),
        ]
    return ellipse_ops(x, y, max(0.3, n / 2), max(0.3, r), heading)


def _scatter(tool: Scatter, find):
    rng = random.Random(tool.seed)
    mask = area(find(tool.inside)) if tool.inside and tool.along else None
    light = None
    if tool.light and any(tool.light):
        size = math.hypot(*tool.light)
        light = (tool.light[0] / size, tool.light[1] / size)
    sites = list(_sites(tool, find, rng))
    far = max((math.dist(tool.focus, s[:2]) for s in sites), default=1) or 1 if tool.focus else 1
    marks, pen = [], []
    for x, y, heading in sites:
        rim = math.dist(tool.focus, (x, y)) / far if tool.focus else 1
        if tool.focus and tool.along:
            heading = math.atan2(y - tool.focus[1], x - tool.focus[0])
        lit = rng.random()
        if light:
            face = math.cos(heading) * light[0] + math.sin(heading) * light[1]
            lit = 0.5 + 0.5 * face * (rim if tool.focus else 1) + rng.uniform(-0.16, 0.16)
        if tool.kind in {"fold", "fleck"} and (tool.focus or tool.along):
            heading += math.pi / 2  # Creases follow a form. Protrusions point away from it.
        turn = heading + math.radians(tool.angle) + rng.uniform(-0.6, 0.6) * tool.vary
        scale = 1 + rng.uniform(-0.6, 0.6) * tool.vary
        length = max(0.5, tool.length * scale * (0.3 + 0.7 * rim))
        ops = _motif(tool.kind, x, y, turn, max(length, tool.width * 0.4), tool.width * (0.75 + 0.25 * scale), rng)
        if mask is not None:
            ops = trim(ops, mask, True)
        if ops:
            marks.append(_mark(tool.layer, ops, ramp(tool.colors, lit), opacity=tool.opacity))
            pen.append((x, y))
    return marks, pen


def _text(tool: Text, find):
    family = "cjk" if CJK.search(tool.text) else tool.family
    width = measure(tool.text, tool.size, family, tool.bold)
    left = {"left": tool.x, "right": tool.x - width, "center": tool.x - width / 2}[tool.align]
    box = Box(left, tool.y - tool.size * 0.54, width, tool.size * 1.08)
    mark = Mark(tool.layer, box, tint(tool.color), text=tool.text, size=tool.size, family=family, bold=tool.bold)
    return [mark], [(left, tool.y), (left + width, tool.y)]


DRAW = {
    "shape": (Shape, _shape),
    "stroke": (Stroke, _stroke),
    "blend": (Blend, _blend),
    "scatter": (Scatter, _scatter),
    "text": (Text, _text),
}


def ink(name: str, tool: Tool, find) -> tuple[list[Mark], list[tuple[float, float]]]:
    """Marks for a validated tool call, and the line the pen follows to make them."""
    marks, pen = DRAW[name][1](tool, find)
    for m in marks:
        Paint.model_validate(m)
    return marks, pen


def crop(m: Mark, w: float, h: float) -> list[Mark]:
    """The part of a mark that lies on the page, so nothing hangs over its edge in Studio or PowerPoint."""
    b = m.box
    if m.text or (b.x >= 0 and b.y >= 0 and b.x + b.w <= w and b.y + b.h <= h):
        return [m]
    try:
        page = [[(0, 0), (w, 0), (w, h), (0, h)]]
        return cut(m.name, m.ops, page, m.fill, m.stroke, m.width, m.opacity)
    except EditError:
        return [m]  # Too detailed to trim. It still prints and exports correctly.


def wire(key: str, m: Mark):
    """A mark as the browser draws it. Only checked numbers, colours and text."""
    data = {"id": key, "fill": m.fill, "opacity": round(m.opacity, 3)}
    if m.text:
        return data | {
            "text": m.text, "x": round(m.box.cx, 2), "y": round(m.box.cy + m.size * 0.348, 2),
            "size": round(m.size, 2), "bold": m.bold, "family": m.family,
        }  # fmt: skip
    return data | {"d": d_path(m.ops), "stroke": m.stroke, "width": round(m.width, 2)}
