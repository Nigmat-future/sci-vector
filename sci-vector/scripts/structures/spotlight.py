"""Leave the chosen parts in one strong colour and set everything else in grey.

This works on the colours of finished marks, so it fits every look and keeps
its shapes, relief and grouping.
"""

from __future__ import annotations

from functools import lru_cache

from harness.scene import mix

from . import poster
from .cif import StructureError

COLOR = "EE4F22"


def chosen(subject, names=()) -> tuple[str, ...]:
    """Keys of the named parts, or of the parts that the recipe accents."""
    listing = "; ".join(dict.fromkeys(p.label for p in subject.parts))
    if not names:
        if not subject.accent:
            raise StructureError(f"Name the parts to focus on. Choose from: {listing}.")
        return tuple(subject.accent)
    keys = []
    for name in names:
        text = name.strip().casefold()
        found = [p.key for p in subject.parts if text in (p.key, p.label.casefold())]
        found = found or [
            p.key for p in subject.parts if text and text in p.label.casefold()
        ]
        if not found:
            raise StructureError(f"No part is called {name!r}. Choose from: {listing}.")
        keys += found
    return tuple(dict.fromkeys(keys))


def _light(color):
    r, g, b = (int(color[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.299 * r + 0.587 * g + 0.114 * b


def grey(color):
    """The same lightness without the hue."""
    return mix(f"{round(255 * _light(color)):02X}" * 3, "8793A3", 0.12)


def quiet(color, page):
    """Grey, and set back toward the page."""
    return mix(grey(color), page, 0.42 if _light(page) > 0.5 else 0.25)


def loud(color):
    """The focus colour in the lightness of `color`: shade and highlight survive."""
    light, middle = _light(color), 0.52
    if light < middle:
        return mix("35100A", COLOR, 0.25 + 0.75 * light / middle)
    rise = (light - middle) / (1 - middle)
    return mix(COLOR, "FFF6E6", 0.97 * rise**2 * (3 - 2 * rise))


@lru_cache(maxsize=65536)
def pair(name, color, look, page) -> tuple[str, str]:
    """What the colour of a named mark becomes: out of focus, then in focus."""
    if look == "poster" and name in poster.spot(page):
        return poster.spot(page)[name]
    if name.startswith("Shadow"):  # falls on the page and stays neutral
        return grey(color), grey(color)
    return quiet(color, page), loud(color)


def table(layers, look, page) -> dict[str, tuple[str, str]]:
    """The pair for every colour of a drawing."""
    return {
        color: pair(mark.name, color, look, page)
        for layer in layers
        if layer.role == "node"
        for mark in layer.marks
        for color in filter(None, (mark.fill, mark.stroke))
    }


def spotlight(layers, lit, colors) -> None:
    """Recolour drawn layers in place."""
    focus = {id(layer) for layer in lit}
    for layer in layers:
        if layer.role != "node":
            continue
        place = int(id(layer) in focus)
        for mark in layer.marks:
            mark.fill, mark.stroke = (
                c and colors[c][place] for c in (mark.fill, mark.stroke)
            )
