"""Non-destructive inspection at final print size."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Final

from harness.scene import Box, Scene
from pydantic import JsonValue

from .colour import palette_check
from .profile import PRESETS, Profile, PublicationError, journal
from .raster import Press, color_info, dimensions, press_profile
from .report import Report, draft, flag, versions
from .typography import check_text

_HEX: Final = re.compile("[0-9a-fA-F]{6}")


def _art(scene: Scene, profile: Profile, report: Report) -> None:
    scale = report["dimensions"]["pt_per_unit"]
    widths: list[float] = []
    sheet = Box(0, 0, scene.w, scene.h)
    transparent = count = visible = 0
    for layer in scene.layers:
        thin = off_sheet = 0
        for i, m in enumerate(layer.marks, 1):
            count += 1
            if any(c is not None and not _HEX.fullmatch(c) for c in (m.fill, m.stroke)):
                raise PublicationError(f"{layer.id}--{i} needs six-digit RGB colours.")
            if not 0 <= m.opacity <= 1:
                raise PublicationError(f"Invalid opacity on {layer.id}--{i}.")
            transparent += m.opacity < 1
            if m.text and (not m.fill or not math.isfinite(m.size) or m.size <= 0):
                raise PublicationError(f"Invalid text style on {layer.id}--{i}.")
            if m.stroke:
                if not math.isfinite(m.width) or m.width <= 0:
                    raise PublicationError(f"Invalid stroke width on {layer.id}--{i}.")
                pt = round(m.width * scale, 8)
                widths.append(pt)
                thin += pt < profile.min_line_pt
            bounds = m.box.grow(m.width / 2) if m.stroke else m.box
            if m.opacity > 0:
                if bounds.overlap(sheet) > 0:
                    visible += 1
                else:
                    off_sheet += 1
        if off_sheet:
            flag(
                report,
                "off_canvas",
                f"{off_sheet} mark(s) outside the canvas.",
                layer.id,
            )
        if thin:
            flag(
                report,
                "line_too_thin",
                f"{thin} stroke(s) below {profile.min_line_pt:g} pt at final size.",
                layer.id,
            )
    if not visible:
        flag(
            report,
            "empty_scene",
            "There are no visible marks on the canvas.",
            block=True,
        )
    report["metrics"].update(
        mark_count=count,
        transparent_marks=transparent,
        stroke_count=len(widths),
        smallest_line_pt=min(widths, default=None),
    )


def _rules(profile: Profile, report: Report) -> None:
    height = report["dimensions"]["height_mm"]
    if profile.max_height_mm is not None and height > profile.max_height_mm + 1e-8:
        flag(
            report,
            "height_limit",
            f"Height {height:.2f} mm exceeds the {profile.max_height_mm:g} mm limit.",
        )
    if profile.color_mode == "CMYK" and profile.icc_path is None:
        flag(
            report,
            "unmanaged_cmyk",
            "CMYK is an unprofiled approximation. Request a press ICC profile and proof the TIFF.",
        )
    rules = journal(profile.id)
    if rules is None:
        return
    if profile.color_mode != "RGB":
        flag(report, "journal_rgb", "Use RGB for this journal preset.")
    if profile.width_mm != PRESETS[profile.id]["width_mm"]:
        flag(report, "width_override", "The selected width differs from the journal preset.")
    changed = [
        field
        for field in ("max_height_mm", "min_font_pt", "max_font_pt", "min_line_pt")
        if field in PRESETS[profile.id] and report["profile"][field] != PRESETS[profile.id][field]
    ]
    if changed:
        flag(
            report,
            "journal_override",
            "Verify overridden journal settings for " + ", ".join(changed) + ".",
        )
    low, high = rules.dpi
    if profile.dpi < low or (high and profile.dpi > high):
        limit = f"{low}–{high} DPI" if high else f"at least {low} DPI"
        flag(report, "journal_dpi", f"{rules.name} specifies {limit} for raster art.")
    if profile.id.startswith("plos-") and not 66.8 <= profile.width_mm <= 190.5:
        flag(report, "journal_width", "PLOS ONE specifies a width of 66.8–190.5 mm.")
    report["notes"].append(rules.note)


def compare(scene: Scene) -> list[dict[str, JsonValue]]:
    """Show which presets the same artwork already meets."""
    rows = []
    for key, preset in PRESETS.items():
        report = inspect(scene, Profile(id=key))
        codes = Counter(i["code"] for i in report["issues"])
        rows.append(
            {
                "id": key,
                "label": preset["label"],
                "width_mm": preset["width_mm"],
                "height_mm": round(report["dimensions"]["height_mm"], 1),
                "status": report["status"],
                "smallest_font_pt": report["metrics"]["smallest_font_pt"],
                "smallest_line_pt": report["metrics"]["smallest_line_pt"],
                "findings": dict(codes),
            }
        )
    return rows


def inspect(scene: Scene, profile: Profile, *, press: Press | None = None) -> Report:
    """Collect blocking representation errors separately from author review items."""
    size = dimensions(scene, profile)
    if press is None:
        press = press_profile(profile.icc_path)
    settings = profile.model_dump(mode="json")
    if profile.icc_path:
        settings["icc_path"] = profile.icc_path.name
    report = Report(
        format="sci-vector.publication/1",
        versions=versions(),
        status="pass",
        profile=settings,
        dimensions=size,
        metrics={},
        fonts=[],
        color=color_info(profile, press),
        color_vision={},
        issues=[],
        warnings=[],
        errors=[],
        notes=[
            (
                "Check current journal instructions and proof the final artwork. "
                "These checks cannot certify acceptance, scientific accuracy or press colour."
            ),
            (
                "Stroke and simulated colour-distance thresholds are local review settings. "
                "Colour screening compares the 32 most frequent source colours before compositing."
            ),
            (
                "Contrast samples 15 positions per text box against non-text artwork on white. "
                "Review busy backgrounds, occlusion and overlapping labels visually."
            ),
            "SVG and PPTX keep live text. Install the listed fonts on the receiving system.",
        ],
        caption=draft(scene),
        files={},
    )
    _rules(profile, report)
    _art(scene, profile, report)
    check_text(scene, profile, report)
    palette_check(scene, profile.min_cvd_delta_e, report)
    return report
