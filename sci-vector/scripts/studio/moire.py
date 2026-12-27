"""A rigid, equal-pitch pair of triangular lattices for the teaching workshop."""

from __future__ import annotations

from functools import lru_cache
from io import BytesIO
from math import floor, radians, sin, sqrt

from fastapi import APIRouter, Query, Response
from harness.exports import write_powerpoint
from harness.scene import Scene, ellipse_ops

# All distances in the shared drawing are in nearest-neighbour spacings.
RADIUS, DOT = 23, 0.282
BLUE, COPPER, OPACITY = "15364D", "C84E24", 0.83
INK, PAPER = "14384E", "F8F6ED"
MAX_ANGLE = 12


def rows():
    """Each row has centres at -half, -half + 1, ..., half on the same disc."""
    step = sqrt(3) / 2
    limit = RADIUS - DOT
    n = floor(limit / step)
    for i in range(-n, n + 1):
        y = i * step
        shift = (i % 2) / 2
        half = floor(sqrt(limit**2 - y**2) - shift) + shift
        if half >= 0:
            yield y, half


@lru_cache(maxsize=1)
def _layers() -> bytes:
    """One native compound path per row. Only cache the unrotated package."""
    scene = Scene(960, 540, "Moiré patterns")
    centre, pitch = 270, 10
    radius = DOT * pitch
    lower = scene.layer("lower", "node", "Lower lattice")
    upper = scene.layer("upper", "node", "Upper lattice")
    for y, half in rows():
        path = []
        for i in range(int(half * 2) + 1):
            x = centre + (i - half) * pitch
            path.extend(ellipse_ops(x, centre + y * pitch, radius, radius))
        lower.path(f"Lower row {y:+.2f}", path, BLUE)
        upper.path(f"Upper row {y:+.2f}", path, COPPER, opacity=OPACITY)
    out = BytesIO()
    write_powerpoint(scene, out)
    return out.getvalue()


def _caption(slide):
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE
    from pptx.util import Pt

    def text(
        name, words, y, h, size, face="Calibri", colour=INK, *, bold=False, x=546, w=377
    ):
        box = slide.shapes.add_textbox(Pt(x), Pt(y), Pt(w), Pt(h))
        box.name = name
        frame = box.text_frame
        frame.auto_size = MSO_AUTO_SIZE.NONE
        frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        frame.word_wrap = True
        frame.margin_left = frame.margin_right = 0
        frame.margin_top = frame.margin_bottom = 0
        p = frame.paragraphs[0]
        p.space_before = p.space_after = Pt(0)
        p.line_spacing = 1.02
        for word in words.split("|"):
            run = p.add_run()
            run.text = word
            run.font.name = face
            run.font.size = Pt(size)
            run.font.bold = bold
            run.font.italic = word in ("L", "a", "θ") or name == "Title"
            run.font.color.rgb = RGBColor.from_string(colour)

    text("Study", "SCI VECTOR    /    GEOMETRY", 58, 24, 12, colour="49606B", bold=True)
    text("Title", "Moiré patterns", 88, 60, 43, "Georgia")
    text(
        "Observation",
        "At 0° the dots coincide. Twisting one triangular lattice by |θ| reveals a larger pattern.",
        159,
        82,
        18,
    )
    for x, label, colour in [
        (546, "Lower lattice", BLUE),
        (718, "Upper lattice", COPPER),
    ]:
        dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Pt(x), Pt(263), Pt(10), Pt(10))
        dot.name = label + " key"
        dot.fill.solid()
        dot.fill.fore_color.rgb = RGBColor.from_string(colour)
        dot.line.fill.background()
        dot.shadow.inherit = False
        text(
            label + " label",
            label,
            254,
            28,
            15,
            colour=colour,
            bold=True,
            x=x + 17,
            w=148,
        )

    text("Envelope length", "L| / |a| = 1 / [2 sin(|θ| / 2)]", 300, 38, 26, "Cambria")
    text(
        "Variable key",
        "For 0° < |θ| ≤ 12°, |L| is the envelope length and |a| is the spacing between neighbouring dots.",
        342,
        48,
        14.5,
    )

    def example(degrees):
        ratio = 1 / (2 * sin(radians(degrees) / 2))
        return f"{degrees}° gives |L| ≈ {ratio:.2f}|a|."

    text(
        "Reference values",
        example(5) + "     " + example(9),
        395,
        30,
        16.5,
        "Cambria",
        "A23E1F",
    )
    text(
        "Edit instruction",
        "Select Upper lattice in the Selection Pane and change its rotation. The formula and examples stay fixed.",
        444,
        64,
        15,
    )


def powerpoint(angle: float) -> bytes:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT

    deck = Presentation(BytesIO(_layers()))
    # Discard the blank template's stock JPEG thumbnail as well.
    package = deck.part.package
    thumb = next((r for r in package.iter_rels() if r.reltype == RT.THUMBNAIL), None)
    if thumb:
        package.drop_rel(thumb.rId)
    slide = deck.slides[0]
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = RGBColor.from_string(PAPER)
    lower, upper = slide.shapes
    lower.name = "Lower lattice"
    upper.name = "Upper lattice"
    # Both groups have identical, symmetric child coordinates. Rotate only the group.
    upper.rotation = angle
    _caption(slide)
    slide.notes_slide.notes_text_frame.text = (
        f"Exported at {angle:.1f}°. Keep Lower lattice at 0° and rotate Upper lattice about the shared centre. "
        "The text is static. At 0° the layers coincide and there is no finite moiré length. "
        "The geometric envelope describes two rigid lattices of equal spacing. It does not imply an exact "
        "atomic supercell, lattice relaxation or any change in electronic structure."
    )
    out = BytesIO()
    deck.save(out)
    return out.getvalue()


def register(router: APIRouter) -> None:
    @router.get("/teaching/moire")
    def model():
        return {
            "rows": list(rows()),
            "radius": RADIUS,
            "dot": DOT,
            "lower": BLUE,
            "upper": COPPER,
            "opacity": OPACITY,
            "maxAngle": MAX_ANGLE,
        }

    @router.get("/teaching/moire.pptx")
    def export(
        angle: float = Query(
            5, ge=0, le=MAX_ANGLE, multiple_of=0.1, allow_inf_nan=False
        ),
    ):
        return Response(
            powerpoint(angle),
            media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            headers={
                "Content-Disposition": f'attachment; filename="moire-{angle:.1f}deg.pptx"'
            },
        )
