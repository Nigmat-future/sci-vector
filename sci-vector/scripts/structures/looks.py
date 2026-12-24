"""Choose a look and append one drawing to a scene."""

from __future__ import annotations

from harness.scene import Box, Layer, Scene

from .common import PAPER
from .cutout import cutout
from .darkfield import darkfield
from .engraving import engraving
from .library import Subject

LOOKS = {"cutout": cutout, "engraving": engraving, "darkfield": darkfield}


def draw(
    scene: Scene, subject: Subject, look: str, box: Box | None = None, **options
) -> list[Layer]:
    """Draw a prepared subject inside a square box and return the new layers.

    Cutout and engraving leave the page transparent, so the art can sit on any
    light slide. Darkfield needs its ground and adds it as a separate layer.
    Pass ``ground=False`` when a scene already has a dark page.
    """
    if look not in LOOKS:
        raise ValueError(f"Unknown look {look!r}. Choose from {', '.join(LOOKS)}.")
    box = box or Box(0, 0, scene.w, scene.h)
    before = len(scene.layers)
    ground = options.pop("ground", True)
    if ground and look == "darkfield":
        page = scene.layer(options.get("prefix", "") + "ground", "extra", "Dark ground")
        page.rect(Box(0, 0, scene.w, scene.h), PAPER["darkfield"])
    LOOKS[look](scene, subject, box, **options)
    return scene.layers[before:]
