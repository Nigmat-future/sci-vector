"""A printed poster: hard flat inks on a page of one saturated colour.

The shapes are those of the cutout look. Every pigment comes as a fixed set of
shade, body and light, and the page itself shows as the seam between parts.
"""

from __future__ import annotations

from functools import cache

from harness.scene import mix

from .cutout import cutout

BONE, INK, RED, WINE, PINK = "F3EEE4", "0D0B10", "FF3B1D", "4A0712", "FFB4C4"
COBALT, BUTTER, MINT, LILAC, MOSS = "1F3BFF", "FFD84A", "8FE3C4", "BFA8FF", "0E3B2E"
CORAL = "FF8F7A"
SHADES = {
    BONE: ("CDB9A6", "FFFDF8"),
    PINK: ("EE6F8B", "FFDCE3"),
    RED: ("B01405", "FF7F62"),
    WINE: ("22030A", "93182B"),
    INK: ("000000", "40333F"),
    COBALT: ("0B1C9E", "7389FF"),
    BUTTER: ("EBA417", "FFF0B0"),
    MINT: ("41B08F", "D6F8EB"),
    LILAC: ("7C5BE0", "E6DCFF"),
    MOSS: ("04211A", "2E8069"),
    CORAL: ("D9523C", "FFC9BC"),
}
_NAMES = ("ink", "steel", "clay", "ochre", "sage", "blush", "stone")


def _suit(*inks):
    return dict(zip(_NAMES, inks, strict=True))


# Page colour, one ink per tone, and the ink that stands out most. No ink
# repeats the page.
PLATES = {
    "red": (RED, _suit(INK, WINE, PINK, BONE, CORAL, BUTTER, WINE), BONE),
    "pink": (PINK, _suit(INK, WINE, RED, BONE, COBALT, BUTTER, INK), RED),
    "cobalt": (COBALT, _suit(BONE, PINK, RED, BUTTER, MINT, LILAC, BONE), BUTTER),
    "mint": (MINT, _suit(MOSS, COBALT, RED, BONE, INK, PINK, MOSS), RED),
    "lilac": (LILAC, _suit(INK, WINE, RED, BONE, COBALT, BUTTER, INK), RED),
    "butter": (BUTTER, _suit(COBALT, INK, RED, PINK, MOSS, BONE, INK), RED),
    "bone": (BONE, _suit(INK, WINE, RED, PINK, COBALT, BUTTER, INK), RED),
    "ink": (INK, _suit(PINK, COBALT, RED, BONE, MINT, BUTTER, LILAC), RED),
}


def ink(color):
    """Shade, body and light of one pigment."""
    if color in SHADES:
        dark, bright = SHADES[color]
        return dark, color, bright
    return mix(color, WINE, 0.45), color, mix(color, BONE, 0.42)


@cache
def spot(page):
    """Each tone out of and in focus: tones of the page, and one contrasting ink."""
    bold = next(ink(spot) for ground, _, spot in PLATES.values() if ground == page)
    # Tones step away from the page: darker, or lighter on a black one.
    away = SHADES[page][page == INK]
    steps = (0.35, 0.6, 0.95) if page == INK else (0.8, 0.5, 0.22)
    soft = [mix(page, away, k) for k in steps]
    return dict(
        zip(("Shade", "Body", "Light"), zip(soft, bold, strict=True), strict=True)
    )


def poster(scene, subject, box, *, prefix="", tones=None, paper=None):
    """Three hard tones per part, on the page colour of the subject."""
    page, suit, _ = PLATES[subject.page]
    inks = {name: ink(color) for name, color in {**suit, **(tones or {})}.items()}
    cutout(scene, subject, box, prefix=prefix, paper=paper or page, inks=inks)
