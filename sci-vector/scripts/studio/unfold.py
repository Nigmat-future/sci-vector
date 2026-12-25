"""A portrait plate that opens one vector group into separately editable paths."""

from __future__ import annotations

from copy import deepcopy
from io import BytesIO
from math import ceil, radians, sqrt
from pathlib import Path

import numpy as np
from harness.exports import render_png, svg_text
from harness.scene import Box, Layer, Scene
from motion import Keyframe, Timeline, animate, bind
from PIL import Image

from .detail import (
    BLUE,
    INK,
    PAPER,
    DetailSettings,
    Format,
    Placement,
    _bounds,
    _caption,
)
from .history import fresh_folder
from .state import EditError, Sheet

FIELD = Box(70, 155, 1300, 1450)
W, H = 1440, 1800
MAX_PARTS = 1024


def _plate(subject: Layer, settings: DetailSettings) -> Scene:
    title = settings.title.strip() or subject.label.strip() or subject.id
    scene = Scene(W, H, title)
    scene.layer("sheet", "ground", "Paper").rect(Box(0, 0, W, H), PAPER)
    brand = scene.layer("imprint", "extra", "Sci Vector")
    for rx in (17, 12.3, 7.5, 2.6):
        brand.oval(91, 70, rx, 22, None, BLUE, 1.9, a=radians(-34), name="Imprint")
    brand.text("Sci Vector", 127, 67, 41, INK, True, "serif", "left")
    if settings.folio.strip():
        _caption(brand, settings.folio, W - 70, 67, 600, 34, INK, align="right")
    brand.line([(70, 117), (W - 70, 117)], INK, 2.3)
    brand.line([(70, 125), (W - 70, 125)], INK, 1.1)
    brand.frame = brand.bounds

    foot = scene.layer("caption", "legend", "Plate title")
    foot.line([(70, 1645), (W - 70, 1645)], INK, 1.6)
    _caption(foot, title, 70, 1717, 823, 58, INK)
    _caption(
        foot,
        f"{len(subject.marks)} PowerPoint shapes",
        W - 70,
        1718,
        440,
        34,
        BLUE,
        family="sans",
        align="right",
    )
    foot.frame = foot.bounds

    # Keep the paint order. Each path gets a stable name on all three slides.
    for i, mark in enumerate(subject.marks, 1):
        scene.layer(f"part-{i:03}", "node", mark.name, mark.box).marks.append(mark)
    return scene


def _ink(scene: Scene, cols: int, rows: int, count: int) -> np.ndarray:
    """Measure ink for placement only. No raster enters the animation."""
    png = render_png(svg_text(scene), W)
    with Image.open(BytesIO(png)) as image:
        box = (FIELD.x, FIELD.y, FIELD.right, FIELD.bottom)
        gray = image.crop(box).convert("L")
        levels = gray.resize((cols, rows), Image.Resampling.BOX)
        values = np.array(levels, dtype=float).ravel()[:count]
        last = count % cols
        if last:
            # The short final row is centred in the field.
            x = gray.width * (cols - last) / (2 * cols)
            strip = gray.crop(
                (x, gray.height * (rows - 1) / rows, gray.width - x, gray.height)
            )
            row = strip.resize((last, 1), Image.Resampling.BOX)
            values[-last:] = np.asarray(row)[0]
        return np.maximum(251 - values, 0)


def compose_parts(
    sheet: Sheet, only: tuple[str, ...], settings: DetailSettings
) -> tuple[Scene, Timeline]:
    """Explode one visible layer, retaining paths, fill, stroke and paint order."""
    from scipy.optimize import linear_sum_assignment

    if len(only) != 1 or only[0] not in sheet.objects or only[0] in sheet.invisible:
        raise EditError("Select one visible group to unfold.")
    obj = sheet.shown(sheet.objects[only[0]])
    if obj.role in {"ground", "background"} or obj.id == "ppt-background":
        raise EditError("Choose a drawing on the page, excluding its background.")
    count = len(obj.marks)
    if not 2 <= count <= MAX_PARTS or any(m.text for m in obj.marks):
        raise EditError(
            f"Choose a group of 2 to {MAX_PARTS:,} vector shapes without text."
        )
    subject = obj.layer()
    Placement.fit(_bounds([subject]), Box(113, 170, 1214, 1420)).apply(subject)
    scene = _plate(subject, settings)
    cols = max(1, round(sqrt(count * 0.78)))
    rows = ceil(count / cols)
    w, h = FIELD.w / cols, FIELD.h / rows
    cells = []
    for i in range(count):
        row, col = divmod(i, cols)
        offset = (cols * rows - count) / 2 if row == rows - 1 else 0
        cells.append(
            Box(FIELD.x + (col + offset) * w, FIELD.y + row * h, w, h).grow(
                -min(6.5, 0.13 * min(w, h))
            )
        )
    parts = [layer for layer in scene.layers if layer.role == "node"]
    trial = deepcopy(scene)
    for layer, cell in zip(
        (l for l in trial.layers if l.role == "node"), cells, strict=True
    ):
        Placement.fit(_bounds([layer]), cell).apply(layer)

    # Match dark pieces to dark regions. Penalise long trips, especially for
    # the longest strokes, so the recognisable outline survives the transition.
    tones, goal = _ink(trial, cols, rows, count), _ink(scene, cols, rows, count)
    centers = np.array([layer.frame.center for layer in parts])
    slots = np.array([box.center for box in cells])
    lengths = np.array([max(l.frame.w, l.frame.h) for l in parts])
    travel = ((centers[:, None, :] - slots[None, :, :]) ** 2).sum(axis=2)
    cost = (
        tones[:, None] / max(1, tones.max()) - goal[None, :] / max(1, goal.max())
    ) ** 2
    cost += (0.12 + 5.1 * (lengths[:, None] / 1000) ** 2) * travel / 1e6
    indices, columns = linear_sum_assignment(cost)
    tracks = {}
    for row, col in zip(indices, columns, strict=True):
        layer, cell = parts[row], cells[col]
        scale = Placement.fit(_bounds([layer]), cell).scale
        mark = layer.marks[0]
        if mark.fill and not mark.stroke:
            scale *= 0.42 + 0.77 * min(1, (float(goal[col]) / 145) ** 0.76)
        # Keep neighbouring cells disjoint even for a handful of large fills.
        bounds = _bounds([layer])
        scale = min(
            scale, 100, (w - 2) / max(bounds.w, 0.001), (h - 2) / max(bounds.h, 0.001)
        )
        tracks[layer.id] = [
            Keyframe(t=0),
            Keyframe(t=0.85),
            Keyframe(
                t=3.30,
                x=cell.cx - mark.box.cx,
                y=cell.cy - mark.box.cy,
                scale=scale,
                ease="ease-in-out",
            ),
            Keyframe(t=5.25),
            Keyframe(t=7.7, x=0, y=0, scale=1, ease="ease-in-out"),
        ]
    return scene, Timeline(duration=8.4, tracks=tracks)


def export_parts(
    sheet: Sheet,
    destination: Path,
    only: tuple[str, ...],
    settings: DetailSettings,
    formats: tuple[Format, ...] = ("html", "pptx"),
    width: int = 1080,
    fps: int = 30,
) -> None:
    """Deliver the two stills alongside the animation and replay data."""
    scene, timeline = compose_parts(sheet, only, settings)
    with fresh_folder(destination) as stage:
        motion = stage / "motion"
        animate(scene, motion, timeline, formats=formats, width=width, fps=fps)
        for file in motion.iterdir():
            file.rename(stage / file.name)
        motion.rmdir()
        source = (stage / "source.svg").read_text(encoding="utf8")
        (stage / "source.png").write_bytes(render_png(source, W))
        tracks = bind(scene, timeline)
        for layer in scene.layers:
            if layer.id in tracks:
                track = tracks[layer.id]
                pose = track.at(4)
                x, y = pose.point(0, 0, track.pivot)
                Placement(pose.scale, x, y).apply(layer)
        spread = svg_text(scene)
        (stage / "parts.svg").write_text(spread, encoding="utf8", newline="\n")
        (stage / "parts.png").write_bytes(render_png(spread, W))
