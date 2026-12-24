"""English collection plates, composed from native artwork and live text.

Run `python -m harness.motifs.preview -o out/plates` with sci-vector/scripts
on PYTHONPATH. The same scenes can be exported with harness.exports.write_set.
"""

from __future__ import annotations

import argparse
from itertools import groupby
from pathlib import Path

from ..scene import Box, Scene, measure
from . import STYLES, catalog, draw

_PAPER = "FCFCF8"
_INK = "182132"
_MUTED = "475468"
_COBALT = "2146AC"
_MARGIN = 66
_WIDTH = 1600
_START = 264
_COLUMN = (_WIDTH - _MARGIN - _START) / 5
_HEAD = 186

_CATEGORIES = {
    "cells": "Cells",
    "immunity": "Blood cells",
    "pathology": "Pathology",
    "botany": "Botany",
    "organelles": "Organelles",
    "ultrastructure": "Ultrastructure",
    "tissues": "Tissues",
    "anatomy": "Anatomy",
    "physiology": "Physiology",
    "molecules": "Molecules",
    "biochemistry": "Biochemistry",
    "membranes": "Membranes",
    "labware": "Labware",
    "instruments": "Instruments",
    "bench": "At the bench",
    "physics": "Physics",
}


def _plate(height, title, folio, note, *, poster=False):
    scene = Scene(_WIDTH, height, title, poster=poster)
    page = scene.layer("ground", "extra", "Paper")
    page.rect(Box(0, 0, _WIDTH, height), _PAPER)
    head = scene.layer("heading", "extra", title)
    right = _WIDTH - _MARGIN
    head.text("SCI VECTOR", _MARGIN, 51, 21, _COBALT, True, align="left")
    head.text(title, _MARGIN - 2, 117, 84, _INK, family="serif", align="left")
    head.text(f"Plate {folio}", right, 133, 30, _INK, family="serif", align="right")
    head.line([(_MARGIN, _HEAD), (right, _HEAD)], _INK, 1.8)
    head.frame = head.bounds
    foot = scene.layer("colophon", "extra", "Plate note")
    foot.line([(_MARGIN, height - 86), (right, height - 86)], _INK, 1.55)
    foot.text(note, _MARGIN, height - 47, 23, _MUTED, family="serif", align="left")
    foot.frame = foot.bounds
    return scene


def _subject(scene, y, label):
    guide = scene.layer(f"section-{label.lower().replace(' ', '-')}", "extra", label)
    size = min(26, 191 / measure(label, 1, "serif"))
    guide.text(label, _MARGIN, y, size, _INK, family="serif", align="left")
    guide.frame = guide.bounds


def _draw(scene, item, x, y, size, style="atlas", *, suffix=""):
    box = Box(x - size / 2, y - size / 2, size, size)
    key = item["id"]
    layer = scene.layer("node-" + key + suffix, "node", item["label"], box)
    draw(layer, key, box, style=style, detail=3, seed=17)
    return layer


def atlas(part: int | None = None):
    """The full poster, or either of its two catalogue pages."""
    entries = catalog()
    rows = [
        (name, list(group))
        for name, group in groupby(entries, key=lambda e: e["category"])
    ]
    if part not in (None, 1, 2):
        raise ValueError("Choose catalogue page 1 or 2.")
    if part:
        half = len(rows) // 2
        rows = rows[:half] if part == 1 else rows[half:]
    rise = 250
    scene = _plate(
        _HEAD + rise * len(rows) + 107,
        "Scientific motifs",
        {None: "I", 1: "Ia", 2: "Ib"}[part],
        "Schematic illustrations at different scales.",
        poster=True,
    )
    for i, (category, items) in enumerate(rows):
        y = _HEAD + i * rise + 122
        _subject(scene, y, _CATEGORIES[category])
        for j, item in enumerate(items):
            x = _START + _COLUMN * (j + 0.5)
            layer = _draw(scene, item, x, y, 190)
            label = item["label"]
            size = min(22, (_COLUMN - 18) / measure(label, 1))
            layer.text(label, x, y + 105, size, _MUTED)
            layer.frame = layer.bounds
    return scene


def styles():
    """Compare the same subject, detail and seed across the five styles."""
    sample = ("mitochondrion", "neutrophil", "heart", "flask")
    entries = {item["id"]: item for item in catalog()}
    rise = 228
    scene = _plate(
        _HEAD + 74 + rise * len(sample) + 136,
        "Drawing styles",
        "II",
        "Each row shows one subject at the same level of detail.",
    )
    cols = scene.layer("styles", "extra", "Styles")
    for j, style in enumerate(STYLES):
        x = _START + _COLUMN * (j + 0.5)
        cols.text(style.capitalize(), x, _HEAD + 43, 27, _INK, family="serif")
    cols.frame = cols.bounds
    for i, key in enumerate(sample):
        item = entries[key]
        y = _HEAD + 74 + (i + 0.5) * rise
        _subject(scene, y, item["label"])
        for j, style in enumerate(STYLES):
            x = _START + _COLUMN * (j + 0.5)
            layer = _draw(scene, item, x, y, 215, style, suffix="-" + style)
            layer.label += " / " + style
    return scene


def detail():
    """A 4:5 anterior view. Leaders use the same coordinates as the artwork."""
    scene = _plate(
        2000,
        "The human heart",
        "III",
        "Anterior view. The right side of the heart is on the viewer’s left.",
    )
    subject = next(item for item in catalog() if item["id"] == "heart")
    heart = _draw(scene, subject, 800, 1060, 1430)
    scale = heart.frame.w / 200
    labels = scene.layer("annotations", "extra", "Anatomical landmarks")

    def identify(text, side, y, elbow, target):
        x = _MARGIN if side == "left" else _WIDTH - _MARGIN
        point = (heart.frame.x + scale * target[0], heart.frame.y + scale * target[1])
        if y is None:
            y = point[1]
        # Leave room for the horizontal part of every leader, including with
        # wider fallback fonts on systems without Arial.
        limit = point[0] if elbow is None else elbow
        size = min(33, (abs(limit - x) - 61) / measure(text, 1))
        labels.text(text, x, y, size, _INK, align=side)
        edge = labels.marks[-1].box
        start = edge.right + 17 if side == "left" else edge.x - 17
        leader = [(start, y), (elbow, y), point] if elbow else [(start, y), point]
        labels.line(leader, _INK, 1.8, name=text + " leader")
        labels.oval(*point, 4.9, 4.9, _INK, _PAPER, 1.8, name=text + " landmark")

    identify("Superior vena cava", "left", 365, 442.5, (50, 40))
    identify("Right atrium", "left", None, None, (34, 88))
    identify("Right ventricle", "left", 1615, 444, (79, 144))
    identify("Aortic arch", "right", 365, 1195, (122, 35))
    identify("Pulmonary artery", "right", 532, 1183, (146, 51))
    identify("Left ventricle", "right", 1615, 1245, (153, 144))
    labels.frame = labels.bounds
    return scene


def main(argv=None):
    """Rebuild the published PNGs directly from the editable scenes."""
    from ..exports import render_png, svg_text

    parser = argparse.ArgumentParser(description="Render the English motif collection.")
    parser.add_argument(
        "-o", "--out", type=Path, required=True, help="PNG destination directory"
    )
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, build, width in (
        ("motifs", lambda: atlas(1), 2400),
        ("motifs-continued", lambda: atlas(2), 2400),
        ("motifs-styles", styles, 2000),
        ("motifs-detail", detail, 1600),
    ):
        dest = args.out / (name + ".png")
        dest.write_bytes(render_png(svg_text(build()), width))
        print(dest)


if __name__ == "__main__":
    main()
