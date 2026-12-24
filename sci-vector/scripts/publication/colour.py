"""Sampling of painted backgrounds and an advisory colour-vision screen."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from io import BytesIO
from itertools import combinations
from math import dist
from typing import Final

from harness.exports import svg_text
from harness.gate import ratio
from harness.scene import Mark, Scene, mix
from PIL import Image

from .raster import pixels
from .report import ColorMatch, Report, flag


@dataclass(frozen=True, slots=True)
class Background:
    """A small rendering of the actual curves with all live text removed."""

    data: bytes
    width: int
    height: int
    scale_x: float
    scale_y: float

    def contrast(self, mark: Mark, fill: str) -> float:
        values = []
        for i in range(5):
            for j in range(3):
                x = int((mark.box.x + mark.box.w * (i + 0.5) / 5) * self.scale_x)
                y = int((mark.box.y + mark.box.h * (j + 0.5) / 3) * self.scale_y)
                if 0 <= x < self.width and 0 <= y < self.height:
                    offset = 3 * (y * self.width + x)
                    paper = self.data[offset : offset + 3].hex()
                    values.append(ratio(mix(paper, fill, mark.opacity), paper))
        return min(values, default=1.0)


def background(scene: Scene) -> Background:
    layers = [
        replace(layer, marks=[m for m in layer.marks if not m.text])
        for layer in scene.layers
    ]
    scale = 1600 / max(scene.w, scene.h)
    w, h = max(1, round(scene.w * scale)), max(1, round(scene.h * scale))
    svg = svg_text(replace(scene, layers=layers))
    with (
        BytesIO(pixels(svg, w, h, white=True)) as stream,
        Image.open(stream) as image,
        image.convert("RGB") as rgb,
    ):
        return Background(rgb.tobytes(), w, h, w / scene.w, h / scene.h)


# Machado, Oliveira & Fernandes (2009), supplementary Table 1, severity 1.0.
# https://www.inf.ufrgs.br/~oliveira/pubs_files/CVD_Simulation/CVD_Simulation.html
_CVD: Final = {
    "protanopia": (
        (0.152286, 1.052583, -0.204868),
        (0.114503, 0.786281, 0.099216),
        (-0.003882, -0.048116, 1.051998),
    ),
    "deuteranopia": (
        (0.367322, 0.860646, -0.227968),
        (0.280085, 0.672501, 0.047413),
        (-0.011820, 0.042940, 0.968881),
    ),
    "tritanopia": (
        (1.255528, -0.076749, -0.178779),
        (-0.078411, 0.930809, 0.147602),
        (0.004733, 0.691367, 0.303900),
    ),
}
_PALETTE_LIMIT: Final = 32


def _linear(colour: str) -> tuple[float, ...]:
    def decode(v: float) -> float:
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    return tuple(decode(c / 255) for c in bytes.fromhex(colour))


def _lab(rgb: tuple[float, ...]) -> tuple[float, float, float]:
    """Convert linear sRGB to CIE L*a*b* under D65."""

    def f(t: float) -> float:
        return t ** (1 / 3) if t > (6 / 29) ** 3 else t * 841 / 108 + 4 / 29

    r, g, b = rgb
    x = f((0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047)
    y = f(0.2126729 * r + 0.7151522 * g + 0.0721750 * b)
    z = f((0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883)
    return 116 * y - 16, 500 * (x - y), 200 * (y - z)


def palette_check(scene: Scene, threshold: float, report: Report) -> None:
    """Compare distinct palette colours, avoiding quadratic work on complex art."""
    counts = Counter(
        c.upper()
        for layer in scene.layers
        for m in layer.marks
        for c in (m.fill, m.stroke)
        if c and m.opacity > 0
    )
    colours = {c: _linear(c) for c, _ in counts.most_common(_PALETTE_LIMIT)}
    original = {c: _lab(rgb) for c, rgb in colours.items()}
    pairs = [
        (a, b)
        for a, b in combinations(colours, 2)
        if dist(original[a], original[b]) >= threshold
    ]
    distances = []
    for condition, rows in _CVD.items():
        simulated = {
            c: _lab(
                tuple(
                    max(
                        0.0, min(1.0, sum(x * y for x, y in zip(row, rgb, strict=True)))
                    )
                    for row in rows
                )
            )
            for c, rgb in colours.items()
        }
        if pairs:
            delta, a, b = min(
                (dist(simulated[a], simulated[b]), a, b) for a, b in pairs
            )
            distances.append(delta)
            report["color_vision"][condition] = ColorMatch(
                first=a,
                second=b,
                normal_delta_e=dist(original[a], original[b]),
                simulated_delta_e=delta,
            )
            if delta < threshold:
                flag(
                    report,
                    "cvd_pair",
                    f"#{a} and #{b} converge under simulated {condition} "
                    f"(ΔE76 {delta:.1f} < {threshold:g}). Check the key and add direct labels.",
                )
    report["metrics"].update(
        palette_size=len(counts),
        palette_tested=len(colours),
        minimum_cvd_delta_e=min(distances, default=None),
    )
