"""A schematic vesicle uptake sequence directed by either of two sentences."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sci-vector/scripts"))

from harness.motifs import draw
from harness.scene import Box, Layer, Scene, ellipse_ops, line_ops
from motion import animate
from motion.language import describe

EN = "Let this vesicle slowly approach the cell membrane, then show uptake, finally highlight the RNA inside."
ZH = "让这个囊泡缓慢靠近细胞膜，随后展示摄取过程，最后突出内部的 RNA。"


def bilayer(
    layer: Layer, points: list[tuple[float, float]], closed: bool = False
) -> None:
    """Place paired lipid heads along a flat, invaginated or closed membrane."""
    core = line_ops(points, closed)
    layer.path("Bilayer core", core, stroke="EDDBAD", width=18)
    for side in (1, -1):
        heads, tails, light = [], [], []
        last = None
        for i, (x, y) in enumerate(points):
            a = points[i - 1] if i or closed else points[0]
            b = (
                points[(i + 1) % len(points)]
                if closed
                else points[min(i + 1, len(points) - 1)]
            )
            angle = math.atan2(b[1] - a[1], b[0] - a[0])
            dx, dy = math.cos(angle), math.sin(angle)
            u, v = x - 9 * dy * side, y + 9 * dx * side
            if last and math.dist(last, (u, v)) < 8.8:
                continue
            last = u, v
            heads.extend(ellipse_ops(u, v, 4.65, 4.65))
            light.extend(ellipse_ops(u - 1, v - 1.5, 2.35, 1.35))
            for offset in (-1.65, 1.65):
                tails.extend(
                    line_ops(
                        [
                            (u + dx * offset, v + dy * offset),
                            (x + dx * offset, y + dy * offset),
                        ]
                    )
                )
        layer.path("Fatty acid tails", tails, stroke="B58041", width=1.55)
        layer.path(
            "Lipid heads", heads, "73ADAE" if side == 1 else "45979E", "285662", 1.2
        )
        layer.path("Head reflections", light, "DBF0E8", opacity=0.66)


def scene() -> Scene:
    view = Scene(960, 700, "Vesicle uptake")
    paper = view.layer("paper", "ground", "Paper")
    paper.rect(Box(0, 0, 960, 700), "FCFBF7")
    ink = "203D4D"
    legend = view.layer("legend", "legend", "Compartments")
    legend.text("Vesicle uptake", 39, 53, 33, ink, True, "serif", "left")
    legend.text("Schematic section", 40, 88, 18, "56767D", align="left")
    legend.text("Extracellular space", 40, 320, 20, ink, align="left")
    legend.text("Cytoplasm", 40, 405, 20, ink, align="left")
    legend.text("RNA cargo", 920, 54, 20, ink, align="right")
    legend.line([(759, 54), (770, 49), (781, 59), (792, 54)], "CC645F", 5, smooth=0.45)
    flat = view.layer("surface", "node", "Cell membrane")
    bilayer(flat, [(x, 360) for x in range(25, 937, 10)])
    bent = view.layer("pit", "uptake", "Open pit", owner=flat.id)
    points = []
    for x in range(25, 936):
        u = max(-1, min(1, (x - 480) / 205))
        points.append((x, 360 + 243 * (1 - u**4) ** 3))
    bilayer(bent, points)
    closed = view.layer("pocket", "enclosure", "Closed compartment", owner=flat.id)
    vesicle = view.layer("particle", "node", "Vesicle")
    draw(vesicle, "exosome", Box(374, 32, 212, 212), detail=2, seed=7)
    rna = view.layer("rna", "cargo", "RNA", owner=vesicle.id)
    rna.marks = [m for m in vesicle.marks if "RNA" in m.name or m.name == "Base pair"]
    vesicle.marks = [m for m in vesicle.marks if m not in rna.marks]
    for mark in rna.marks:
        if mark.name in {"MicroRNA", "Messenger RNA"}:
            mark.stroke = "CC534A"
    # The final compartment is a separate drawing at the arrival position.
    y = 535
    ring = [
        (480 + 117 * math.cos(i * math.tau / 72), y + 117 * math.sin(i * math.tau / 72))
        for i in range(72)
    ]
    bilayer(closed, ring, closed=True)
    for layer in view.layers:
        layer.frame = layer.bounds
    return view


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--out", type=Path, required=True)
    parser.add_argument("--say", default=ZH)
    parser.add_argument("--formats", nargs="+", default=["html"])
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--fps", type=int, default=24)
    args = parser.parse_args()
    view = scene()
    timeline = describe(view, args.say)
    print(
        json.dumps(
            animate(
                view,
                args.out,
                timeline,
                formats=args.formats,
                width=args.width,
                fps=args.fps,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
