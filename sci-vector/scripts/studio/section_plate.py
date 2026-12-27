"""Native vesicle plates. The loupe samples the same ordered washes as the main view."""

from __future__ import annotations

from dataclasses import dataclass, replace
from io import BytesIO
from typing import Literal
from zlib import compress, decompress

import cv2
import numpy as np
from harness.exports import render_png, svg_text
from harness.graph import Graph
from harness.scene import Box, Layer, Scene, line_ops, mix
from PIL import Image

from .detail import Placement
from .jobs import checkpoint
from .state import EditError

Finish = Literal["focused", "original", "etched"]
TARGET = "cargo-6"
# All distances up to layout are in the sculpt renderer's 1440 × 1080 page.
CX, CY, R = 680, 754, 103
X, Y, ZOOM = 1490, 526, 3
MAIN = Placement(1, -112, 0)
LOUPE = Placement(ZOOM, X - ZOOM * CX, Y - ZOOM * CY)
INK, PAPER = "193D50", "F8F6ED"


@dataclass(frozen=True)
class Projection:
    """An immutable, bounded cache entry. No live marks are shared between finishes."""

    drawing: bytes
    pixels: int
    point: tuple[float, float] | None

    @property
    def status(self):
        if self.point:
            return "Cargo 06 in view"
        return "Cargo 06 hidden" if not self.pixels else "Cargo 06 unmarked"


def visibility(scene: Scene):
    """Test occlusion in paint order. An obscured part can still have a full layer."""
    mask = Scene(scene.w, scene.h, scene.title)
    for layer in scene.layers:
        fill = "FFFFFF" if layer.id == TARGET else "000000"
        marks = [replace(m, fill=fill) for m in layer.marks]
        mask.layers.append(replace(layer, marks=marks))
    with Image.open(BytesIO(render_png(svg_text(mask), 2 * scene.w))) as image:
        shown = np.asarray(image.convert("L")) > 200
    count = int(shown.sum())
    if not count:
        return 0, None

    # A centroid can lie in a hole, on the foreground membrane or between fragments.
    # Use the widest clear interior within the actual field, leaving room for the dot.
    x0, y0 = 2 * (CX - R), 2 * (CY - R)
    area = shown[y0 : y0 + 4 * R, x0 : x0 + 4 * R]
    y, x = np.ogrid[: 4 * R, : 4 * R]
    inside = (x + 0.5 - 2 * R) ** 2 + (y + 0.5 - 2 * R) ** 2 < (2 * R - 2) ** 2
    space = cv2.distanceTransform((area & inside).astype(np.uint8), cv2.DIST_L2, 5)
    _, reach, _, (u, v) = cv2.minMaxLoc(space)
    if reach < 10:
        return count, None
    return count, ((x0 + u + 0.5) / 2, (y0 + v + 0.5) / 2)


def _rings(ops):
    """Split compound washes without treating holes as separate filled shapes."""
    start = 0
    for i, cmd in enumerate(ops):
        if cmd[0] == "Z":
            yield ops[start:i]
            start = i + 1


def _paths(rings):
    return [op for ring in rings for op in line_ops(ring, closed=True)]


def _clip(source: Layer, circle) -> Layer:
    from structures.pattern import _flatten
    from structures.shapes import both

    field = Box(CX - R, CY - R, 2 * R, 2 * R)
    detail = Layer("detail-" + source.id, "node", "3× · " + source.label, field)
    for mark in source.marks:
        if not field.overlap(mark.box):
            continue
        rings = []
        for ring in _rings(mark.ops):
            # The lipid heads and tails each share one compound path per wash.
            # Discard remote contours before sampling any Bézier segments.
            pts = [pt for op in ring for pt in op[1:]]
            if any(
                all(p[axis] < c - R for p in pts) or all(p[axis] > c + R for p in pts)
                for axis, c in enumerate((CX, CY))
            ):
                continue
            rings.append(_flatten(ring, tolerance=0.045))
        clipped = both(rings, [circle])
        if clipped:
            detail.path(mark.name, _paths(clipped), mark.fill, opacity=mark.opacity)
    return detail


def project_view(scene: Scene) -> Projection:
    """Clip vector contours before scaling. Keep all washes in the same paint order."""
    if (scene.w, scene.h) != (1440, 1080) or not any(
        o.id == TARGET for o in scene.layers
    ):
        raise EditError("The vesicle view is incomplete. Render the study again.")
    pixels, point = visibility(scene)
    angles = np.linspace(0, 2 * np.pi, 320, endpoint=False)
    circle = np.column_stack((CX + R * np.cos(angles), CY + R * np.sin(angles)))
    drawing = Scene(1920, 1080, "Vesicle in section · schematic")
    drawing.layer("paper", "ground", "Paper").rect(Box(0, 0, 1920, 1080), PAPER)
    details = []
    for layer in scene.layers:
        checkpoint()
        if layer.id == "paper":
            continue
        detail = _clip(layer, circle)
        if detail.marks:
            details.append(detail)
        main = replace(layer, marks=[replace(m) for m in layer.marks])
        MAIN.apply(main)
        drawing.layers.append(main)
    drawing.layers.extend(details)
    encoded = Graph.model_validate(drawing).model_dump_json().encode()
    return Projection(compress(encoded, 1), pixels, point)


# Endpoint colours and luminance range of each projected material.
TONES = {
    "membrane": ("193F54", "EFF5EA", 82, 241),
    "heads": ("376788", "FAF8EE", 108, 244),
    "tails": ("42525E", "F0E5C9", 74, 260),
    "pump": ("244057", "D2E0DC", 47, 231),
    "solutes": ("78999E", "F5F5E9", 100, 219),
    TARGET: ("B83212", "FFCA81", 60, 221),
    "cargo": ("285465", "DAE5D7", 58, 230),
    "protein": ("193F54", "CBDAD8", 44, 222),
}


def _ink(key, value):
    material = (
        key if key in TONES else "cargo" if key.startswith("cargo-") else "protein"
    )
    low, high, a, b = TONES[material]
    t = min(1, max(0, (value - a) / (b - a)))
    return mix(low, high, t**1.6 if key == "membrane" else t)


def _hatch(ops, level):
    """Clip two families of editable strokes to a tone in the enlarged view only."""
    from structures.shapes import both

    rings = [[c[1] for c in ring] for ring in _rings(ops)]
    for slope, pitch, weight in ((-1.18, 4.6, 1 - level), (0.47, 6.4, 0.61 - level)):
        if weight < 0.09:
            continue
        direction = np.array([1, slope]) / np.hypot(1, slope)
        normal = np.array([-direction[1], direction[0]])
        start = np.array([CX, CY]) + np.arange(-R, R, pitch)[:, None] * normal
        end = R * direction
        width = normal * min(1.15, weight * 1.4)
        bars = np.stack(
            (start - end, start + end, start + end + width, start - end + width), axis=1
        )
        clipped = both(bars, rings)
        if clipped:
            yield _paths(clipped)


def _paint(layer, finish):
    detail = layer.id.startswith("detail-")
    key = layer.id.removeprefix("detail-")
    etched = finish == "etched" and detail
    if finish != "original":
        marks, layer.marks = layer.marks, []
        for i, m in enumerate(marks):
            layer.marks.append(m)
            if key == "shadow":
                m.fill = "6E858C"
                continue
            r, g, b = bytes.fromhex(m.fill)
            value = 0.299 * r + 0.587 * g + 0.114 * b
            if etched and key != TARGET:
                level = min(1, max(0, (value - 55) / 187))
                m.fill = mix(PAPER, INK, (1 - level) * 0.32)
                for paths in _hatch(m.ops, level):
                    layer.path("Hatching", paths, INK, opacity=0.83)
            else:
                m.fill = _ink(key, value)
            if not i:
                m.stroke = INK if etched else mix(m.fill, INK, 0.48)
                m.width = 0.9 if etched else 0.65
    if detail:
        LOUPE.apply(layer)


def compose(projection: Projection, name: str, offset: float, finish: Finish) -> Scene:
    scene = Graph.model_validate_json(decompress(projection.drawing)).scene()
    scene.title = f"Vesicle in section · {name.capitalize()} cut · schematic"
    paper = scene.get("paper").marks[0]
    if finish == "original":
        paper.fill = "F5EFE0"
    for layer in scene.layers[1:]:
        checkpoint()
        _paint(layer, finish)
        if layer.id == "shadow":
            # Fade out the old page edge behind the inset, using editable bands.
            for i in range(24):
                left = 1080 + i * 10
                layer.rect(
                    Box(left, 590, 1330 - left, 490),
                    paper.fill,
                    1 / (24 - i),
                    "Shadow fade",
                )
            layer.frame = layer.bounds

    # This guide links two fields, never a tracked particle. Leave it unchanged at
    # every offset. The position of the target dot is determined separately.
    guide = scene.layer("field", "extra", "Fixed observation field")
    x, y = MAIN.point(CX, CY)
    for colour, width in ((paper.fill, 11), (INK, 3.5)):
        end = (X - 252, Y + 190) if width > 4 else (X - 247, Y + 186)
        guide.line([(x + 81, y + 64), (1105, y + 64), end], colour, width)
        guide.oval(x, y, R, R, None, colour, width, name="Observation field")
    guide.oval(X, Y, R * ZOOM, R * ZOOM, None, INK, 4, name="3× detail")
    guide.frame = guide.bounds
    if projection.point:
        marker = scene.layer("cargo-marker", "extra", "Cargo 06 · visible area")
        marker.oval(
            *LOUPE.point(*projection.point), 11, 11, INK, PAPER, 6, name="Cargo 06"
        )
        marker.frame = marker.bounds
    caption = scene.layer("caption", "legend", "Section and visibility")
    value = f"{offset:+.2f}".replace("-", "−") if offset else "0"
    caption.text("Vesicle in section", X, 78, 68, INK, family="serif")
    caption.text(f"{name.capitalize()} cut   ·   {value}", X, 155, 40, INK)
    caption.text(projection.status, X, 912, 46, INK, bold=True)
    caption.text("3× detail   ·   Schematic", X, 982, 35, INK)
    caption.frame = caption.bounds
    return scene
