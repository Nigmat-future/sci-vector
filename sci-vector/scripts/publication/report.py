"""Machine-readable findings and their author-facing summary."""

from __future__ import annotations

from html import escape
from platform import python_version
from typing import Literal, TypedDict

import fontTools
import PIL
import pptx
import reportlab
import resvg_py
from harness.scene import Scene
from PIL import features
from pydantic import JsonValue


class Dimensions(TypedDict):
    width_mm: float
    height_mm: float
    width_px: int
    height_px: int
    dpi: int
    pt_per_unit: float


class Issue(TypedDict):
    code: str
    severity: Literal["error", "warning"]
    message: str
    layer: str
    mark: int | None


class ColorMatch(TypedDict):
    first: str
    second: str
    normal_delta_e: float
    simulated_delta_e: float


class Report(TypedDict):
    format: str
    versions: dict[str, str]
    status: Literal["pass", "review", "blocked"]
    profile: dict[str, JsonValue]
    dimensions: Dimensions
    metrics: dict[str, float | None]
    fonts: list[dict[str, str]]
    color: dict[str, str]
    color_vision: dict[str, ColorMatch]
    issues: list[Issue]
    warnings: list[str]
    errors: list[str]
    notes: list[str]
    caption: str
    files: dict[str, str]


def versions() -> dict[str, str]:
    """Record the rendering stack without user or machine-specific paths."""
    return {
        "Python": python_version(),
        "Pillow": PIL.__version__,
        "FreeType": features.version("freetype2") or "unknown",
        "LittleCMS": features.version("littlecms2") or "unknown",
        "libtiff": features.version("libtiff") or "unknown",
        "fontTools": fontTools.__version__,
        "python-pptx": pptx.__version__,
        "reportlab": reportlab.Version,
        "resvg_py": resvg_py.__version__,
    }


def flag(
    report: Report,
    code: str,
    message: str,
    layer: str = "",
    mark: int | None = None,
    *,
    block: bool = False,
) -> None:
    """Keep the structured and readable views of a finding together."""
    where = f"{layer}--{mark}" if mark else layer
    detail = f"{where} · {message}" if where else message
    report["issues"].append(
        Issue(
            code=code,
            severity="error" if block else "warning",
            message=message,
            layer=layer,
            mark=mark,
        )
    )
    if block:
        report["errors"].append(detail)
        report["status"] = "blocked"
    else:
        report["warnings"].append(detail)
        if report["status"] == "pass":
            report["status"] = "review"


def draft(scene: Scene) -> str:
    """Quote the author's titles, labels and legends without inventing findings."""
    title = scene.title.strip()
    labels = dict.fromkeys(
        layer.label.strip()
        for layer in scene.layers
        if layer.role in {"node", "group", "panel", "label"}
        and layer.label.strip()
        and layer.label.strip() != title
        and layer.marks
    )
    legends = [
        layer.label.strip()
        for layer in scene.layers
        if layer.role == "legend" and layer.label.strip()
    ]
    body = [title or "[Supply figure title]"]
    if labels:
        body.append("Labels include " + ", ".join(list(labels)[:12]) + ".")
    body.extend(legends)
    body.append(
        "[Author draft. Verify labels and panel order. Add relevant units, scale bars, "
        "abbreviations, sample sizes, statistics, uncertainty and attribution.]"
    )
    return "\n\n".join(body)


def _plain(value: str) -> str:
    """Keep labels from an imported scene inert when previewing Markdown."""
    text = escape(" ".join(value.splitlines()), quote=False)
    return text.translate({ord(c): "\\" + c for c in "\\[]*_`|"})


def markdown(report: Report) -> str:
    d = report["dimensions"]
    profile = report["profile"]
    m = report["metrics"]
    lines = [
        "# Figure preflight",
        "",
        f"**{report['status'].upper()}** · {_plain(str(profile['label']))}",
        "",
        (
            f"{d['width_mm']:.3f} × {d['height_mm']:.3f} mm · "
            f"{d['width_px']} × {d['height_px']} px · {d['dpi']} DPI · "
            f"{profile['color_mode']} TIFF"
        ),
        "",
        "## Checks at final size",
        "",
        "| Check | Measured | Rule |",
        "| --- | ---: | ---: |",
    ]
    for label, metric, rule in (
        ("Smallest text (pt)", "smallest_font_pt", "min_font_pt"),
        ("Largest text (pt)", "largest_font_pt", "max_font_pt"),
        ("Thinnest stroke (pt)", "smallest_line_pt", "min_line_pt"),
        ("Widest text (mm)", "widest_text_mm", ""),
        ("Minimum text contrast", "minimum_text_contrast", "min_contrast"),
        ("Lowest simulated ΔE76", "minimum_cvd_delta_e", "min_cvd_delta_e"),
    ):
        value = m.get(metric)
        reading = "—" if value is None else f"{value:.3f}"
        limit = profile.get(rule)
        lines.append(f"| {label} | {reading} | {limit if limit is not None else '—'} |")
    lines.extend(["", "## Review", ""])
    findings = report["errors"] + report["warnings"]
    lines.extend(
        f"- {_plain(s)}" for s in findings or ["No configured checks flagged an issue."]
    )
    lines.extend(["", "## Fonts and colour", ""])
    lines.extend(
        f"- {_plain(font['name'])} ({_plain(font['style'])})"
        for font in report["fonts"]
    )
    lines.extend(
        f"- {('ICC SHA-256 ' if key == 'icc_sha256' else '')}{s}"
        for key, s in report["color"].items()
    )
    if report["color_vision"]:
        lines.extend(["", "## Closest simulated pairs", ""])
        for mode, pair in report["color_vision"].items():
            lines.append(
                f"- {mode.capitalize()} · #{pair['first']} and #{pair['second']} · "
                f"ΔE76 {pair['normal_delta_e']:.1f} → {pair['simulated_delta_e']:.1f}"
            )
    lines.extend(["", "## Scope", ""])
    lines.extend(f"- {s}" for s in report["notes"])
    sources = profile.get("sources")
    if isinstance(sources, list):
        lines.extend(
            f"- <{url}>"
            for url in sources
            if isinstance(url, str)
            and url.startswith("https://")
            and not any(c.isspace() or c in "<>" for c in url)
        )
    lines.extend(["", "## Files", ""])
    lines.extend(f"- `{name}`" for name in report["files"])
    return "\n".join(lines) + "\n"
