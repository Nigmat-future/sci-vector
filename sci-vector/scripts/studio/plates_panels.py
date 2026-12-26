"""Editable A–F plates with stable per-slot IDs and reusable print settings."""

from __future__ import annotations

from collections import Counter
from hashlib import sha256
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory

from harness.exports import svg_text
from harness.graph import Graph
from harness.scene import Box, Layer, Scene, measure, union
from publication import Profile, preflight

from .detail import Placement
from .jobs import checkpoint
from .library import inside, install, project, snapshot
from .plates import Panels, Style
from .plates_io import load, require
from .state import EditError, Sheet

INK = "172C42"
WIDTH = 2160


def _prefix(letter: str, name: str) -> str:
    if len(name) > 158:
        name = name[:136] + "-" + sha256(name.encode()).hexdigest()[:16]
    return f"{letter}-{name}"


def _ink(layer: Layer, style: Style) -> None:
    """Match a named category and change only its dominant paint, preserving shading."""
    selected = style.colors.get(layer.label)
    if not selected or layer.role in {"ground", "background"}:
        return
    marks = [mark for mark in layer.marks if not mark.text and mark.opacity]
    colors = Counter((mark.fill or mark.stroke or "").upper() for mark in marks)
    if not colors:
        return
    original = colors.most_common(1)[0][0]
    for mark in marks:
        if (mark.fill or "").upper() == original:
            mark.fill = selected
        if (mark.stroke or "").upper() == original:
            mark.stroke = selected


def _place(
    target: Scene, source: Scene, area: Box, letter: str, style: Style, scale: float
) -> None:
    ids = {layer.id: _prefix(letter, layer.id) for layer in source.layers}
    bounds = union(
        [
            Box(0, 0, source.w, source.h),
            *(
                mark.box.grow(mark.width / 2) if mark.stroke else mark.box
                for layer in source.layers
                for mark in layer.marks
            ),
        ]
    )
    transform = Placement.fit(bounds, area)
    for layer in source.layers:
        if not layer.marks:
            continue
        _ink(layer, style)
        layer.id = ids[layer.id]
        layer.source, layer.target = (
            ids.get(layer.source, ""),
            ids.get(layer.target, ""),
        )
        layer.owner = ids.get(layer.owner, layer.owner)
        transform.apply(layer)
        for mark in layer.marks:
            mark.owner = ids.get(mark.owner, mark.owner)
            if not mark.text:
                continue
            if style.label_pt is not None:
                mark.size = style.label_pt * scale
                w = measure(mark.text, mark.size, mark.family, mark.bold)
                mark.box = Box(
                    mark.box.cx - w / 2,
                    mark.box.cy - 0.54 * mark.size,
                    w,
                    1.08 * mark.size,
                )
            if mark.box.outside(area, 0.01):
                raise EditError(
                    f"Panel {letter} needs more room for “{mark.text[:36]}”. Reduce label type or columns."
                )
        layer.frame = layer.bounds
        target.layers.append(layer)


def compose(root: Path, body: Panels) -> Scene:
    style = body.style
    columns = min(style.columns, len(body.sources))
    rows = ceil(len(body.sources) / columns)
    mm = WIDTH / style.width_mm
    point = 25.4 / 72 * mm
    margin, size = style.margin_mm * mm, style.font_pt * point
    cell = (WIDTH - (columns + 1) * margin) / columns
    if cell < 3 * size:
        raise EditError("Reduce margins, number of columns or panel type.")
    top, height = 1.55 * size, 0.82 * cell
    footer = 1.7 * size if style.legend else 0
    page = Scene(
        WIDTH, ceil(margin + rows * (height + top + margin) + footer), "Figure panels"
    )
    for n, src in enumerate(body.sources):
        checkpoint(f"Placing panel {n + 1} of {len(body.sources)}…")
        letter = "ABCDEF"[n]
        x = margin + n % columns * (cell + margin)
        y = margin + n // columns * (top + height + margin)
        label = page.layer(f"folio-{letter}", "note", f"Panel {letter}")
        label.text(letter, x, y + 0.6 * size, size, INK, True, align="left")
        label.frame = label.bounds
        source = load(project(root, src.key), src.revision).visible()
        _place(page, source, Box(x, y + top, cell, height), letter, style, point)
    if style.legend:
        if (
            not style.legend.isprintable()
            or measure(style.legend, size) > WIDTH - 2 * margin
        ):
            raise EditError("Shorten the shared key or reduce its font size.")
        legend = page.layer("shared-key", "note", "Shared key")
        legend.text(
            style.legend, margin, page.h - margin - 0.65 * size, size, INK, align="left"
        )
        legend.frame = legend.bounds
    return page


def draw(root: Path, folder: Path, body: Panels) -> dict:
    require(folder, body.expected)
    scene = compose(root, body)
    graph = Graph.model_validate(scene)
    if body.preview:
        report = preflight(scene, Profile(width_mm=body.style.width_mm))
        return {"svg": svg_text(scene), "report": report}
    warnings = (
        "This page uses visible source layers. Recompose it to include later source changes.",
    )
    sheet = Sheet(graph=graph, warnings=warnings)
    with install(root, sheet, name=f"Panels A–{'ABCDEF'[len(body.sources) - 1]}") as (
        stage,
        dest,
    ):
        (stage / "panels.json").write_text(body.model_dump_json(), encoding="utf8")
        for src in body.sources:
            require(project(root, src.key), src.revision)
        require(folder, body.expected)
        checkpoint()
        with TemporaryDirectory(dir=root) as tmp:
            preset = Path(tmp) / "style.json"
            preset.write_text(body.style.model_dump_json(), encoding="utf8")
            preset.replace(inside(root, "panel-style.json"))
    return snapshot(dest)
