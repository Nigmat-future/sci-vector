"""Choose a look and append one drawing to a scene."""

from __future__ import annotations

from dataclasses import replace

from harness.scene import Box, Layer, Scene

from . import (
    atoms,
    bricks,
    embroidery,
    facets,
    layered,
    mesh,
    pattern,
    porcelain,
    poster,
    spotlight,
)
from .cif import StructureError
from .common import PAPER, TONES
from .cutout import cutout
from .darkfield import darkfield
from .engraving import engraving
from .library import Subject
from .ribbon import ribbon

LOOKS = {
    "ribbon": ribbon,
    "cutout": cutout,
    "poster": poster.poster,
    "layered": layered.layered,
    "porcelain": porcelain.porcelain,
    "facets": facets.facets,
    "pattern": pattern.pattern,
    "embroidery": embroidery.embroidery,
    "atoms": atoms.atoms,
    "mesh": mesh.mesh,
    "bricks": bricks.bricks,
    "engraving": engraving,
    "darkfield": darkfield,
}
# More parts than this cannot be told apart, or take too many marks.
CROWD = 120
LIMITS = {
    look: CROWD
    for look in LOOKS
    if look not in ("ribbon", "cutout", "poster", "darkfield")
}
# These bring their own page colour as a separate layer.
GROUNDED = {"darkfield": "Dark ground", "poster": "Page"}
_OWN = (atoms, bricks, embroidery, facets, layered, mesh, pattern, porcelain)
PALETTES = {module.__name__.rpartition(".")[2]: module.PALETTE for module in _OWN}


def page_of(look: str, subject: Subject) -> str:
    """The page colour that a look is drawn for."""
    return poster.PLATES[subject.page][0] if look == "poster" else PAPER[look]


def tones_of(look: str, subject: Subject) -> dict[str, str]:
    """The pigment that a look gives to each tone."""
    if look == "poster":
        return poster.PLATES[subject.page][1]
    return PALETTES.get(look, TONES)


def draw(
    scene: Scene,
    subject: Subject,
    look: str,
    box: Box | None = None,
    *,
    focus=None,
    ground=True,
    **options,
) -> list[Layer]:
    """Draw a prepared subject inside a square box and return the new layers.

    Most looks leave the page transparent, so the art can sit on any light
    slide. Darkfield and poster need their ground and add it as a separate
    layer. Pass ``ground=False`` when a scene already has that page.

    ``focus`` keeps the named parts in colour and sets the others in grey. An
    empty tuple takes the parts that the recipe accents.
    """
    if look not in LOOKS:
        raise ValueError(f"Unknown look {look!r}. Choose from {', '.join(LOOKS)}.")
    box = box or Box(0, 0, scene.w, scene.h)
    before = len(scene.layers)
    if len(subject.parts) > LIMITS.get(look, len(subject.parts)):
        raise StructureError(
            f"Too many separate parts for {look}. Choose cutout or a smaller assembly."
        )
    if focus is not None:
        subject = replace(subject, accent=spotlight.chosen(subject, focus))
    page = page_of(look, subject)
    prefix = options.get("prefix", "")
    if ground and look in GROUNDED:
        sheet = scene.layer(prefix + "ground", "extra", GROUNDED[look])
        sheet.rect(Box(0, 0, scene.w, scene.h), page)
    markers = [part for part in subject.parts if part.overlay]
    if markers:
        subject = replace(
            subject, parts=[part for part in subject.parts if not part.overlay]
        )
    LOOKS[look](scene, subject, box, **options)
    if markers:
        from .bound import paint

        paint(scene, subject, markers, box, prefix, tones_of(look, subject))
    drawn = scene.layers[before:]
    if focus is not None:
        keys = {prefix + key for key in subject.accent}
        # Darkfield layers are sections, already split by accent.
        dark = look == "darkfield"
        lit = [v for v in drawn if v.id in keys or (dark and v.id.endswith("-accent"))]
        spotlight.spotlight(drawn, lit, spotlight.table(drawn, look, page))
    return drawn
