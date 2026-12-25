"""Vector drawings of deposited molecular structures."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    from harness.scene import Box, Layer, Scene


def place(
    layer_or_scene: Layer | Scene,
    source: str | Path,
    box: Box,
    *,
    look: str = "auto",
    color: str | None = None,
    focus: Sequence[str] | None = None,
    offline: bool = False,
) -> list[Layer]:
    """Fit a small structure in a figure. A scene keeps the individual chain layers.

    `focus` colours the named parts and sets the rest in grey. An empty list
    takes the parts that the curated view features.
    """
    from harness.scene import Box, Layer, Scene, mix

    from .common import TONES
    from .deliver import resolve
    from .library import choose, prepare
    from .looks import GROUNDED, draw, page_of

    if color:
        color = color.removeprefix("#")
        if not re.fullmatch("[0-9a-fA-F]{6}", color):
            raise ValueError("Supply a six-digit hex colour.")
    side = min(box.w, box.h)
    if side <= 0:
        raise ValueError("The drawing box needs a positive width and height.")
    square = Box(box.cx - side / 2, box.cy - side / 2, side, side)
    model, recipe = resolve(str(source), offline=offline)
    look = choose(model, recipe, look)
    page = recipe.page if recipe else "red"
    if recipe and recipe.preferred == "ribbon" and look != "ribbon":
        recipe = None
    subject = prepare(model, recipe, trace=look == "ribbon")
    subject.page = page
    single = isinstance(layer_or_scene, Layer)
    prefix = f"pdb-{0 if single else len(layer_or_scene.layers)}-"
    art = Scene(round(side), round(side), model.title)
    options = {}
    if look in GROUNDED:
        ground = art.layer(prefix + "ground", "extra", GROUNDED[look], square)
        ground.rect(square, page_of(look, subject))
    if look == "darkfield":
        options["lines"] = 0.065
        if color:
            pair = (color, mix(color, "FFFFFF", 0.8))
            options["cool"] = options["warm"] = dict.fromkeys(TONES, pair)
    elif look == "engraving":
        if color:
            options["ink"] = options["spot"] = color
    else:
        if look == "ribbon":
            options["compact"] = True
        else:
            subject.folds = False
            subject.least = max(subject.least, 320)
        if color:
            options["tones"] = dict.fromkeys(TONES, color)
    draw(
        art, subject, look, square, ground=False, focus=focus, prefix=prefix, **options
    )
    if single:
        for layer in art.layers:
            for mark in layer.marks:
                mark.owner = layer_or_scene.id
                layer_or_scene.marks.append(mark)
        return [layer_or_scene]
    layer_or_scene.layers.extend(art.layers)
    return art.layers
