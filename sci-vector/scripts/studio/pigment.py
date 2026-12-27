"""Palette transfer shared by the native patcher and the vector renderer."""

from __future__ import annotations

from colorsys import rgb_to_hls
from functools import lru_cache
from typing import Final

from harness.graph import ObjectLayer
from harness.scene import mix

COLORS: Final = {
    "blue": "2459B6",
    "cobalt": "2044A9",
    "copper": "B66032",
    "indigo": "4C4694",
    "red": "CA432D",
    "orange": "E47A27",
    "green": "12825B",
    "purple": "8045B5",
    "yellow": "EEB735",
    "pink": "D05686",
    "brown": "875534",
    "teal": "1A878B",
    "gray": "82878C",
    "white": "FFFFFF",
    "black": "14181F",
}
ALIASES: Final = {
    "朱红": "red",
    "红": "red",
    "蓝": "blue",
    "绿": "green",
    "橙": "orange",
    "深蓝": "blue",
    "紫": "purple",
    "黄": "yellow",
    "金": "yellow",
    "粉": "pink",
    "棕": "brown",
    "青": "teal",
    "灰": "gray",
    "白": "white",
    "黑": "black",
    "grey": "gray",
}


@lru_cache(maxsize=8192)
def hls(value: str) -> tuple[float, float, float]:
    r, g, b = bytes.fromhex(value)
    return rgb_to_hls(r / 255, g / 255, b / 255)


def primary(obj: ObjectLayer) -> str:
    """Use prominent midtone fills. Avoid treating black text as a palette."""
    # A traced mask has a base fill followed by detail patches. The bounding
    # box of a thin, nearly black rim can be as large as the whole mask.
    if obj.marks:
        base = obj.marks[0]
        if (
            base.name == "Outline"
            and base.fill
            and not base.stroke
            and any(m.name.startswith("Paint ") for m in obj.marks[1:])
        ):
            return base.fill
    colors: dict[str, float] = {}
    for m in obj.marks:
        color = m.fill or m.stroke
        if not color or m.text:
            continue
        _, light, saturation = hls(color)
        weight = max(1, m.box.w * m.box.h) * (m.width if not m.fill else 1)
        score = weight * m.opacity * (0.12 + saturation) * (1 - abs(light - 0.52))
        colors[color] = colors.get(color, 0) + score
    if colors:
        return max(colors, key=colors.__getitem__)
    return next((m.fill for m in obj.marks if m.fill), "1A2028")


def family(value: str) -> str:
    hue, light, sat = hls(value)
    if light < 0.09 or light > 0.94 or sat < 0.13:
        return "black" if light < 0.17 else "white" if light > 0.86 else "gray"
    a = hue * 360
    if 13 <= a < 52 and light < 0.36:
        return "brown"
    for limit, name in (
        (16, "red"),
        (42, "orange"),
        (69, "yellow"),
        (161, "green"),
        (194, "teal"),
        (258, "blue"),
        (295, "purple"),
        (344, "pink"),
    ):
        if a < limit:
            return name
    return "red"


def dye(value: str, base: str, target: str) -> str:
    """Map the main fill exactly, retaining relative highlights and deep ink."""
    if value.upper() == base.upper():
        return target.upper()
    _, light, sat = hls(value)
    pivot = hls(base)[1]
    if (sat < 0.14 and hls(base)[2] > 0.17) or light < 0.105 or light > 0.96:
        return value
    if light < pivot:
        return mix("07101C", target, light / pivot)
    return mix(target, "FFFDFA", (light - pivot) / max(0.0001, 1 - pivot))
