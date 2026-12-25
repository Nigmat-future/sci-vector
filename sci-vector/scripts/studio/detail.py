"""Compose a drawing and a true vector detail on one sheet of paper.

The same composed scene is the resting pose of the optional animation. Source
layers keep their names. Enlarged parts have separate IDs so they can be edited
in PowerPoint without changing the figure on the left.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import radians
from pathlib import Path
from typing import Literal

from harness.exports import render_png, svg_text, write_pdf, write_powerpoint
from harness.graph import Content, save_scene
from harness.scene import Box, Layer, Scene, measure, union
from motion import Keyframe, Timeline, animate
from pydantic import Field

from .history import fresh_folder
from .state import EditError, Record, Sheet

W, H = 1920, 1200
PAPER = "FCFCF8"
INK = "182132"
BLUE = "2146AC"
VIEW_READY, VIEW_RETURN = 1.8, 5.5
Format = Literal["html", "pptx", "mp4", "gif"]


class DetailSettings(Record):
    title: Content = Field(default="", max_length=120)
    label: Content = Field(default="", max_length=120)
    folio: Content = Field(default="", max_length=42)


@dataclass(frozen=True)
class Placement:
    scale: float
    x: float
    y: float

    @classmethod
    def fit(cls, box: Box, area: Box) -> Placement:
        scale = min(area.w / max(0.001, box.w), area.h / max(0.001, box.h))
        return cls(scale, area.cx - scale * box.cx, area.cy - scale * box.cy)

    def point(self, x: float, y: float) -> tuple[float, float]:
        return self.x + self.scale * x, self.y + self.scale * y

    def apply(self, layer: Layer) -> None:
        for m in layer.marks:
            box = m.box
            m.box = Box(
                *self.point(box.x, box.y), self.scale * box.w, self.scale * box.h
            )
            m.ops = [(c[0], *(self.point(*pt) for pt in c[1:])) for c in m.ops]
            m.size *= self.scale
            m.width *= self.scale
        layer.frame = layer.bounds


def _bounds(layers: list[Layer]) -> Box:
    return union(
        m.box.grow(m.width * 0.5) if m.stroke else m.box
        for layer in layers
        for m in layer.marks
    )


def _caption(
    layer: Layer,
    text: str,
    x: float,
    y: float,
    width: float,
    size: float,
    ink: str,
    *,
    align: str = "left",
    family: str = "serif",
    bold: bool = False,
) -> None:
    text = " ".join(text.split())
    final = min(size, size * width / max(measure(text, size, family, bold), 0.1))
    if final < 21:
        raise EditError(
            "Use a shorter title or detail label to keep the caption legible."
        )
    layer.text(text, x, y, final, ink, bold, family, align)


def _motion(
    start: Placement, end: Placement, *, arrival: float, departure: float
) -> list[Keyframe]:
    # A common slide-space pivot preserves separation within a multi-layer detail.
    ratio = start.scale / end.scale
    x, y = start.x - end.x * ratio, start.y - end.y * ratio
    return [
        Keyframe(t=0, x=x, y=y, scale=ratio),
        Keyframe(t=0.65),
        Keyframe(t=arrival, x=0, y=0, scale=1, ease="ease-in-out"),
        Keyframe(t=departure),
        Keyframe(t=6.65, x=x, y=y, scale=ratio, ease="ease-in-out"),
    ]


def compose(
    sheet: Sheet, only: tuple[str, ...], settings: DetailSettings
) -> tuple[Scene, Timeline]:
    targets = set(only)
    if not targets or targets - sheet.objects.keys() or targets & sheet.invisible:
        raise EditError("Select visible artwork for the detail.")
    if len(targets) != len(only):
        raise EditError("Select each layer only once.")
    if any(
        o.id == "ppt-background" or o.role in {"background", "ground"}
        for o in sheet.graph.layers
        if o.id in targets
    ):
        raise EditError("Choose part of the illustration, excluding its paper.")
    visible = sheet.visible()
    # A featureless paper rectangle is replaced by the sheet. Keep other
    # backgrounds, including imported slides with several master shapes.
    layers = [o for o in visible.layers if o.marks]
    if layers and layers[0].id in {"ground", "paper", "ppt-background"}:
        bg = layers[0].marks
        if (
            len(bg) == 1
            and bg[0].fill in {"FCFCF8", "FFFFFF", PAPER}
            and not bg[0].stroke
            and not bg[0].text
            and bg[0].box == Box(0, 0, visible.w, visible.h)
            and all(c[0] in {"M", "L", "Z"} for c in bg[0].ops)
            and {p for c in bg[0].ops for p in c[1:]}
            == {(0, 0), (visible.w, 0), (0, visible.h), (visible.w, visible.h)}
        ):
            layers = layers[1:]
    detail = [
        sheet.shown(sheet.objects[o.id]).layer() for o in layers if o.id in targets
    ]
    if len(detail) != len(targets):
        raise EditError("Choose part of the illustration, excluding its paper.")
    title = settings.title.strip() or sheet.graph.title.strip() or "Study"
    label = settings.label.strip() or (
        (detail[0].label or detail[0].id) if len(detail) == 1 else "Selected detail"
    )
    scene = Scene(W, H, title)
    used = {o.id for o in layers}

    def unique(base: str) -> str:
        key = base[:150]
        i = 0
        while key in used:
            i += 1
            key = base[:150] + f"-{i}"
        used.add(key)
        return key

    paper = scene.layer(unique("sheet"), "ground", "Paper")
    paper.rect(Box(0, 0, W, H), PAPER)
    brand = scene.layer(unique("imprint"), "extra", "Sci Vector")
    for rx in (17, 12.3, 7.5, 2.6):
        brand.oval(89, 65, rx, 22, None, BLUE, 1.9, a=radians(-34), name="Imprint")
    _caption(brand, "Sci Vector", 125, 61, 320, 39, INK, bold=True)
    if settings.folio.strip():
        _caption(brand, settings.folio, 1851, 62, 595, 33, INK, align="right")
    brand.line([(68, 112), (1852, 112)], INK, 2.2)
    brand.line([(68, 120), (1852, 120)], INK, 1.1)
    brand.frame = brand.bounds
    full, part = _bounds(layers), _bounds(detail)
    left = Placement.fit(full, Box(88, 199, 956, 785))
    right = Placement.fit(part, Box(1145, 236, 656, 706))
    # A widely spaced group may span the full drawing. Keep the detail larger
    # than its source while holding the two optical centres in place.
    if left.scale * 1.25 > right.scale:
        scale = right.scale / 1.25
        left = Placement(scale, 566 - scale * full.cx, 591.5 - scale * full.cy)
    center = Placement.fit(full, Box(295, 172, 1330, 835))
    ratio = right.scale / left.scale
    if not 0.01 <= ratio <= 90:
        raise EditError("Select a larger detail or crop the main drawing first.")
    tracks: dict[str, list[Keyframe]] = {}
    pivots: dict[str, tuple[float, float]] = {}
    for o in layers:
        left.apply(o)
        scene.layers.append(o)
        # Make room before the enlargement reaches full size. On the way
        # back, let it shrink before the source moves across the page.
        tracks[o.id] = _motion(center, left, arrival=VIEW_READY, departure=VIEW_RETURN)
        pivots[o.id] = (0, 0)
    for o in detail:
        o.id = unique("detail-" + o.id)
        o.source = o.target = o.owner = ""
        o.label = "Detail · " + (o.label or label)
        for mark in o.marks:
            if mark.text:
                mark.owner = o.id
        right.apply(o)
        scene.layers.append(o)
        keys = _motion(center, right, arrival=2.55, departure=4.9)
        # At rest only the original is visible. Do not darken translucent marks.
        keys[0].opacity = 0
        keys[1].opacity = 1
        keys.append(Keyframe(t=7.25, opacity=0))
        tracks[o.id] = keys
        pivots[o.id] = (0, 0)
    legend = scene.layer(unique("plate-title"), "legend", title)
    legend.line([(68, 1050), (1852, 1050)], INK, 1.4)
    _caption(legend, title, 68, 1118, 960, 56, INK)
    legend.frame = legend.bounds
    caption = scene.layer(unique("detail-caption"), "legend", label)
    _caption(caption, label, 1125, 1117, 475, 42, INK)
    _caption(
        caption,
        f"{ratio:.2f}× view",
        1852,
        1122,
        215,
        28,
        BLUE,
        align="right",
        family="sans",
    )
    caption.frame = caption.bounds
    tracks[caption.id] = [
        Keyframe(t=0, opacity=0),
        Keyframe(t=VIEW_READY),
        Keyframe(t=2.55, opacity=1, ease="ease-out"),
        Keyframe(t=4.75),
        Keyframe(t=VIEW_RETURN, opacity=0, ease="ease-in"),
    ]
    return scene, Timeline(duration=7.25, tracks=tracks, pivots=pivots)


def export_detail(
    sheet: Sheet,
    destination: Path,
    only: tuple[str, ...],
    settings: DetailSettings,
    formats: tuple[Format, ...] = (),
    width: int = 1920,
    fps: int = 30,
) -> None:
    """Create a native plate. The magnification is relative to the drawing."""
    scene, timeline = compose(sheet, only, settings)
    with fresh_folder(destination) as stage:
        svg = svg_text(scene)
        (stage / "plate.svg").write_bytes(svg.encode("utf8"))
        (stage / "plate.png").write_bytes(render_png(svg, 2880))
        write_powerpoint(scene, stage / "plate.pptx")
        write_pdf(scene, stage / "plate.pdf")
        save_scene(scene, stage / "graph.json")
        (stage / "timeline.json").write_text(
            timeline.model_dump_json(indent=2, exclude_none=True), encoding="utf8"
        )
        if formats:
            motion = stage / "motion"
            unique = tuple(dict.fromkeys(formats))
            animate(scene, motion, timeline, formats=unique, width=width, fps=fps)
            for fmt in unique:
                name = "animation." + fmt
                (motion / name).rename(stage / name)
            for file in ("graph.json", "source.svg", "timeline.json"):
                (motion / file).unlink()
            motion.rmdir()
