"""Check the faces actually used by the existing vector exporters."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fontTools.ttLib import TTFont, TTLibError
from harness.exports import _pdf_font
from harness.scene import Box, Layer, Mark, Scene, typeface
from harness.sources import fingerprint
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFError

from .colour import background
from .profile import Profile, PublicationError
from .report import Report, flag


@dataclass(frozen=True, slots=True)
class Face:
    name: str
    glyphs: frozenset[int]
    pdf: str


def font_paths(scene: Scene) -> tuple[str, ...]:
    return tuple(
        sorted(
            {
                typeface(m.family, m.bold)[0]
                for layer in scene.layers
                for m in layer.marks
                if m.text
            }
        )
    )


def _face(mark: Mark, profile: Profile, report: Report) -> Face:
    path, name, font = typeface(mark.family, mark.bold)
    if not name:
        raise PublicationError(f"Cannot identify the local {mark.family} typeface.")
    pdf = _pdf_font(mark.family, mark.bold)
    with TTFont(path, fontNumber=0, lazy=True) as face:
        glyphs = frozenset(face.getBestCmap() or {})
    report["fonts"].append(
        {
            "name": name,
            "style": font.getname()[1] or ("Bold" if mark.bold else "Regular"),
            "sha256": fingerprint(Path(path)),
            "pdf": pdf,
        }
    )
    if pdf == "STSong-Light":
        flag(
            report,
            "pdf_fallback",
            f"PDF substitutes a non-embedded CID font for {name}. Use a TrueType CJK font.",
        )
    if profile.id.startswith("plos-") and name not in {"Arial", "Times", "Symbol"}:
        flag(
            report,
            "font_family",
            f"PLOS ONE specifies Arial, Times or Symbol. Found {name}.",
        )
    if profile.id.startswith("nature-") and mark.family == "serif":
        flag(
            report,
            "font_family",
            f"Nature specifies sans serif for ordinary text. Found {name}.",
        )
    return Face(name, glyphs, pdf)


def _advance(
    mark: Mark, index: int, layer: Layer, sheet: Box, face: Face, report: Report
) -> float:
    """Compare independent font advances with the stored text box and frame."""
    missing = sorted({ord(c) for c in mark.text if ord(c) not in face.glyphs})
    if missing:
        codes = ", ".join(f"U+{c:04X}" for c in missing[:12])
        flag(
            report,
            "missing_glyph",
            f"{face.name} lacks {codes}. Choose a matching font.",
            layer.id,
            index,
            block=True,
        )
    font = typeface(mark.family, mark.bold)[2]
    advance = font.getlength(mark.text) * mark.size / 128
    width = max(advance, pdfmetrics.stringWidth(mark.text, face.pdf, mark.size))
    actual = Box(mark.box.cx - width / 2, mark.box.y, width, mark.box.h)
    tolerance = max(0.05, 0.02 * mark.size)
    if advance > mark.box.w + tolerance:
        flag(
            report,
            "text_width",
            f"{mark.text[:36]!r} exceeds its stored width in {face.name}. Reflow this label.",
            layer.id,
            index,
        )
    if actual.outside(sheet.grow(tolerance)) or actual.outside(
        layer.frame.grow(tolerance)
    ):
        flag(
            report,
            "text_overflow",
            f"{mark.text[:36]!r} extends beyond its frame or canvas.",
            layer.id,
            index,
        )
    return width


def check_text(scene: Scene, profile: Profile, report: Report) -> None:
    text = [
        (layer, i, m)
        for layer in scene.layers
        for i, m in enumerate(layer.marks, 1)
        if m.text
    ]
    faces: dict[tuple[str, bool], Face | None] = {}
    sheet = Box(0, 0, scene.w, scene.h)
    scale = report["dimensions"]["pt_per_unit"]
    sizes, widths, contrasts = [], [], []
    paper = background(scene) if text else None
    for layer, i, m in text:
        key = m.family, m.bold
        if key not in faces:
            try:
                faces[key] = _face(m, profile, report)
            except (OSError, ValueError, TTLibError, TTFError) as exc:
                faces[key] = None
                flag(
                    report,
                    "font_unavailable",
                    f"Cannot load {m.family} font for output. {exc}",
                    layer.id,
                    i,
                    block=True,
                )
        face = faces[key]
        if face is not None:
            width = _advance(m, i, layer, sheet, face, report)
            widths.append(width * profile.width_mm / scene.w)
        pt = round(m.size * scale, 8)
        sizes.append(pt)
        if pt < profile.min_font_pt:
            flag(
                report,
                "font_too_small",
                f"{m.text[:36]!r} is {pt:.2f} pt, below {profile.min_font_pt:g} pt.",
                layer.id,
                i,
            )
        if profile.max_font_pt is not None and pt > profile.max_font_pt:
            panel = (
                profile.id.startswith("nature-")
                and m.bold
                and len(m.text) == 1
                and m.text.islower()
                and abs(pt - 8) < 0.005
            )
            if not panel:
                flag(
                    report,
                    "font_too_large",
                    f"{m.text[:36]!r} is {pt:.2f} pt, above {profile.max_font_pt:g} pt.",
                    layer.id,
                    i,
                )
        if not 1 <= pt <= 4000:
            flag(
                report,
                "pptx_font_size",
                f"The {pt:.3f} pt label falls outside PowerPoint's 1–4000 pt range.",
                layer.id,
                i,
                block=True,
            )
        if paper and m.fill:
            contrast = paper.contrast(m, m.fill)
            contrasts.append(contrast)
            if contrast < profile.min_contrast:
                flag(
                    report,
                    "low_contrast",
                    f"{m.text[:36]!r} has sampled contrast {contrast:.2f} to 1, "
                    f"below {profile.min_contrast:g} to 1.",
                    layer.id,
                    i,
                )
    report["metrics"].update(
        text_count=len(text),
        smallest_font_pt=min(sizes, default=None),
        largest_font_pt=max(sizes, default=None),
        widest_text_mm=max(widths, default=None),
        minimum_text_contrast=min(contrasts, default=None),
    )
