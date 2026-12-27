"""Create a blank sheet, insert native artwork and describe editable targets."""

from __future__ import annotations

import re
from functools import lru_cache

from harness.exports import svg_text
from harness.graph import Color, Content, Graph, ObjectLayer, Record
from harness.motifs import Style, catalog, draw
from harness.scene import Box, Layer, Scene, union
from pydantic import Field, JsonValue

from ._assembly import link_kind
from .edit import Result
from .pigment import primary
from .state import EditError, Sheet


class Insert(Record):
    """Positions and lengths are in scene units, never device pixels."""

    key: str = Field(pattern=r"^[A-Za-z][a-zA-Z0-9-]{0,64}$")
    style: Style = "atlas"
    color: Color | None = None
    detail: int = Field(default=2, ge=1, le=3)
    seed: int = Field(default=0, ge=0, le=2147483647)
    angle: float = Field(default=0, ge=-180, le=180)
    count: int = Field(default=1, strict=True, ge=1, le=12)
    x: float | None = Field(default=None, ge=0, le=32768)
    y: float | None = Field(default=None, ge=0, le=32768)
    size: float | None = Field(default=None, gt=0, le=32768)
    text: Content = Field(default="", max_length=512)


def blank(title: str = "Untitled", width: int = 1600, height: int = 1050) -> Sheet:
    scene = Scene(width, height, title)
    scene.layer("paper", "ground", "Paper").rect(Box(0, 0, width, height), "FCFCF8")
    return Sheet(graph=Graph.model_validate(scene), locked=frozenset({"paper"}))


def insert(sheet: Sheet, request: Insert) -> Result:
    """Insert one named and independently editable subject."""
    g = sheet.graph
    kind = request.key
    x = g.w / 2 if request.x is None else request.x
    y = g.h / 2 if request.y is None else request.y
    if x > g.w or y > g.h:
        raise EditError("Choose a position inside the canvas.")
    size = request.size or min(g.w, g.h) * (0.036 if kind == "text" else 0.26)
    box = Box(x - size / 2, y - size / 2, size, size)
    objects = sheet.objects
    n = 1
    while (name := f"{kind}-{n}") in objects:
        n += 1
    if kind == "text":
        if not request.text.strip():
            raise EditError("Enter the text to add.")
        obj = Layer(name, "text", request.text, box)
        obj.text(request.text, x, y, size, request.color or "151D28")
    else:
        motif = next((o for o in catalog() if o["id"] == kind), None)
        if not motif:
            raise EditError(f"Unknown component: {kind}.")
        obj = Layer(name, "node", motif["label"], box)
        draw(
            obj,
            kind,
            box,
            style=request.style,
            color=request.color,
            detail=request.detail,
            seed=request.seed,
            angle=request.angle,
            count=request.count,
        )
    obj.frame = obj.bounds
    graph = Graph(
        w=g.w,
        h=g.h,
        poster=g.poster,
        title=g.title,
        layers=(*g.layers, ObjectLayer.model_validate(obj)),
    )
    update = {"graph": graph, "review": sheet.review.union((name,))}
    if d := sheet.drawing:
        update["drawing"] = d.model_copy(update={"own": d.own | {name}})
    sheet = sheet.model_copy(update=update)
    return Result(sheet, (name,))


@lru_cache(maxsize=125)
def icon(
    key: str, style: Style = "atlas", detail: int = 2, angle: float = 0, count: int = 1
) -> str:
    tile = Scene(224, 224, key)
    draw(
        tile.layer("icon", "node", key),
        key,
        Box(12, 12, 200, 200),
        style=style,
        detail=detail,
        angle=angle,
        count=count,
    )
    return svg_text(tile)


def series(obj: ObjectLayer) -> str:
    """Build a virtual optical index without destroying any original groups."""
    label = re.sub(r"^\s*\d+\s+|\s*\d+\s*$", "", obj.label).strip()
    return label or obj.role or obj.id


def describe(sheet: Sheet) -> list[dict[str, JsonValue]]:
    hidden = sheet.invisible
    locked = sheet.locked
    result = []
    for obj in sheet.graph.layers:
        bounds = union(m.box.box() for m in obj.marks) if obj.marks else obj.frame.box()
        result.append(
            {
                "id": obj.id,
                "label": obj.label,
                "aliases": list(sheet.aliases.get(obj.id, ())),
                "role": obj.role,
                "group": series(obj),
                "color": primary(sheet.shown(obj)),
                "bounds": bounds.coords(),
                "hidden": obj.id in hidden,
                "locked": obj.id in locked,
                "visible_count": len(obj.marks),
                "needs_review": obj.id in sheet.review,
                "revised": obj.id in sheet.revised,
                "source": obj.source,
                "target": obj.target,
                "link": link_kind(obj) or "",
                "text": [
                    {"mark": i, "value": m.text}
                    for i, m in enumerate(obj.marks)
                    if m.text
                ],
            }
        )
    return result
