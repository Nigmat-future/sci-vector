"""Compile layout instructions into ordinary moves using the current ink bounds."""

from __future__ import annotations

import re
from collections.abc import Sequence
from itertools import pairwise

from harness.graph import ObjectLayer
from harness.scene import Box, union

from .state import EditError, Step
from .targets import References, bounds
from .transform import transform

_ALIGN = {
    "左对齐": "left",
    "右对齐": "right",
    "顶端对齐": "top",
    "顶部对齐": "top",
    "底部对齐": "bottom",
    "底端对齐": "bottom",
    "水平对齐": "horizontally",
    "垂直对齐": "vertically",
}
_AXIS = {
    "horizontal": "horizontally",
    "vertical": "vertically",
    "水平": "horizontally",
    "横向": "horizontally",
    "垂直": "vertically",
    "纵向": "vertically",
}
_GAP = r"(\d+(?:\.\d+)?) *(?:pixels?|px|像素)?"


def _distribute(boxes: dict[str, Box], axis: str, gap: float | None) -> list[Step]:
    horizontal = axis == "horizontally"
    if len(boxes) < (3 if gap is None else 2):
        raise EditError(
            "Select at least three objects for even spacing or two for a fixed gap."
        )
    edges = sorted(
        (b.cx, b.x, b.w, key) if horizontal else (b.cy, b.y, b.h, key)
        for key, b in boxes.items()
    )
    if any(abs(a[0] - b[0]) < 1e-6 for a, b in pairwise(edges)):
        raise EditError(
            "The centres coincide along this axis. Separate the objects first."
        )
    cursor = edges[0][1]
    if gap is None:
        span = edges[-1][1] + edges[-1][2] - cursor
        gap = (span - sum(edge[2] for edge in edges)) / (len(edges) - 1)
        if gap < -1e-6:
            raise EditError("There is no room for even gaps. Specify a gap in pixels.")
    moves = []
    for _, start, length, key in edges:
        delta = cursor - start
        if abs(delta) > 1e-6:
            moves.append(
                Step(
                    op="move",
                    ids=(key,),
                    dx=delta if horizontal else 0,
                    dy=0 if horizontal else delta,
                )
            )
        cursor += length + gap
    return moves


def _align(boxes: dict[str, Box], axis: str) -> list[Step]:
    if len(boxes) < 2:
        raise EditError("Name two or more objects to align.")
    outer = union(boxes.values())
    attr = {
        "left": "x",
        "right": "right",
        "top": "y",
        "bottom": "bottom",
        "horizontally": "cy",
        "vertically": "cx",
    }[axis]
    moves = []
    for key, box in boxes.items():
        delta = getattr(outer, attr) - getattr(box, attr)
        if abs(delta) > 1e-6:
            horizontal = attr in {"x", "right", "cx"}
            moves.append(
                Step(
                    op="move",
                    ids=(key,),
                    dx=delta if horizontal else 0,
                    dy=0 if horizontal else delta,
                )
            )
    return moves


def placed(refs: References, key: str, prior: Sequence[Step]) -> ObjectLayer:
    """The object as earlier steps of this command leave it."""
    obj = refs.known[key]
    for step in prior:
        if key in step.ids and step.op in {"move", "rotate", "scale", "text"}:
            obj = transform(obj, step)
    return obj


def _spread(boxes: Sequence[Box]) -> str:
    """Follow the direction the objects already take. A ring has none."""
    across = max(b.cx for b in boxes) - min(b.cx for b in boxes)
    down = max(b.cy for b in boxes) - min(b.cy for b in boxes)
    if max(across, down) < 1.8 * min(across, down):
        raise EditError("Say whether to spread them horizontally or vertically.")
    return "horizontally" if across > down else "vertically"


def layout(refs: References, clause: str, prior: Sequence[Step]) -> list[Step] | None:
    """Keep the full group in focus even if only the middle object moves."""
    text = clause.casefold()
    gap = None
    if m := re.fullmatch(
        r"align (?:(.+?) )??(?:(?:to|at) (?:the )?)?(left|right|top|bottom|horizontally|vertically)(?: edges?)?",
        text,
    ):
        kind, target, axis = "align", m[1], m[2]
    elif (m := re.fullmatch(r"(left|right|top|bottom)[- ]align (.+)", text)) or (
        m := re.fullmatch(
            r"align (?:the )?(left|right|top|bottom) edges? of (.+)", text
        )
    ):
        kind, target, axis = "align", m[2], m[1]
    elif m := re.fullmatch(r"(.*?)(" + "|".join(_ALIGN) + r")", text):
        kind, target, axis = "align", m[1], _ALIGN[m[2]]
    elif m := re.fullmatch(
        r"cent(?:er|re)(?: (.+?))??(?: (horizontally|vertically))?(?: on (?:the )?(?:page|canvas))?",
        text,
    ):
        kind, target, axis = "center", m[1], m[2]
    elif m := re.fullmatch(r"(.*?)(水平|垂直)?居中", text):
        kind, target, axis = "center", m[1], _AXIS.get(m[2], "")
    elif m := re.fullmatch(
        r"space (?:(.+?) )?(horizontally|vertically) (?:by |with (?:a )?)?"
        + _GAP
        + r"(?: apart| gaps?)?",
        text,
    ):
        kind, target, axis, gap = "space", m[1], m[2], float(m[3])
    elif m := re.fullmatch(
        r"space (.+?) " + _GAP + r" apart (horizontally|vertically)", text
    ):
        kind, target, axis, gap = "space", m[1], m[3], float(m[2])
    elif m := re.fullmatch(
        r"(?:distribute|space) (?:(.+?) )??(?:evenly )?(horizontally|vertically)(?: evenly)?",
        text,
    ):
        kind, target, axis = "space", m[1], m[2]
    elif m := re.fullmatch(
        r"(?:set )?(?:the )?(horizontal|vertical) (?:gap|spacing) (?:of|between) (.+?) to "
        + _GAP,
        text,
    ):
        kind, target, axis, gap = "space", m[2], _AXIS[m[1]], float(m[3])
    elif m := re.fullmatch(
        r"(.*?)(水平|垂直|横向|纵向)(?:均匀|等间距|等距)?(?:分布|排列|排布)", text
    ):
        kind, target, axis = "space", m[1], _AXIS[m[2]]
    elif m := re.fullmatch(
        r"(.*?)的?(水平|垂直|横向|纵向)间距(?:设为|改为|调为|设置为|为)? *" + _GAP, text
    ):
        kind, target, axis, gap = "space", m[1], _AXIS[m[2]], float(m[3])
    elif m := (
        re.fullmatch(
            r"(?:spread|distribute|space) (.+?)(?: out)? evenly(?: out)?", text
        )
        or re.fullmatch(
            r"(?:evenly|equally) (?:spread|distribute|space)(?: out)? (.+)", text
        )
        or re.fullmatch(
            r"(.+?)(?:均匀|等间距|等距)地?(?:分布|排列|排布|分散|排开|摆放|散开)(?:开来|开)?",
            text,
        )
    ):
        kind, target, axis = "space", m[1], ""
    else:
        return None

    ids = refs.targets(target or "")
    boxes: dict[str, Box] = {}
    for key in ids:
        obj = refs.known[key]
        if not obj.marks or obj.source or obj.target:
            raise EditError(
                "Use objects with visible marks and no attached endpoints for layout."
            )
        boxes[key] = bounds(placed(refs, key, prior))
    refs.focus = ids
    if kind == "align":
        return _align(boxes, axis)
    if kind == "space":
        axis = axis or _spread(list(boxes.values()))
        return _distribute(boxes, axis, gap)
    group = union(boxes.values())
    dx = refs.sheet.graph.w / 2 - group.cx if axis != "vertically" else 0
    dy = refs.sheet.graph.h / 2 - group.cy if axis != "horizontally" else 0
    return [Step(op="move", ids=ids, dx=dx, dy=dy)] if dx or dy else []
