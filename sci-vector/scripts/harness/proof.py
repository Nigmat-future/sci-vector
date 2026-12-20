"""Preview boards assemble the actual exported candidates, including failed drafts."""

from __future__ import annotations

import math
from base64 import b64encode
from xml.sax.saxutils import escape

from .exports import render_png
from .scene import typeface


def board(root, spec, items, choice=None):
    count = len(items)
    cols = 1 if count == 1 else (3 if spec.aspect_ratio < 0.92 and count > 4 else 2)
    rows = math.ceil(count / cols)
    tile = min(900, round(900 * spec.aspect_ratio))
    high = round(tile / spec.aspect_ratio)
    gap = 28
    label = 50
    w = tile * cols + gap * (cols + 1)
    h = rows * (high + label + gap) + gap
    face = escape(typeface()[1])
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{w}" height="{h}">',
        f'<rect width="{w}" height="{h}" fill="#EBEEEC"/>',
    ]
    for i, (key, item) in enumerate(items.items()):
        x = gap + (i % cols) * (tile + gap)
        y = gap + (i // cols) * (high + label + gap)
        image = root / "versions" / key / "figure.png"
        if image.is_file():
            body = b64encode(image.read_bytes()).decode("ascii")
            parts.append(
                f'<image x="{x}" y="{y}" height="{high}" width="{tile}" xlink:href="data:image/png;base64,{body}"/>'
            )
        else:
            parts.append(
                f'<rect x="{x}" y="{y}" width="{tile}" height="{high}" fill="#FAF7F1"/>'
            )
            parts.append(
                f'<text x="{x + 15}" y="{y + 50}" font-family="{face}" font-size="19" fill="#A0312D">Layout needs revision</text>'
            )
        title = f"{key}    {item['style'].title()}  /  {item['theme'].title()}"
        status = (
            "REVIEW"
            if item["status"] != "pass"
            else ("RECOMMENDED" if key == choice else "")
        )
        col = "#A0312D" if item["status"] != "pass" else "#23684F"
        sz = min(21, tile / 24)
        parts.append(
            f'<text x="{x}" y="{y + high + 32}" font-family="{face}" font-size="{sz}" font-weight="700" fill="#132F35">{escape(title)}</text>'
        )
        parts.append(
            f'<text x="{x + tile}" y="{y + high + 32}" text-anchor="end" font-family="{face}" font-size="{sz * 0.76}" font-weight="700" fill="{col}">{status}</text>'
        )
    parts.append("</svg>")
    (root / "proof.png").write_bytes(render_png("".join(parts), w))


def instruction(spec, design, index):
    """An optional prompt for Codex image ideation, separate from the local renderer."""
    from .spec import spec_markdown

    briefs = {
        "folio": "an orderly editorial plate with aligned subjects and generous space",
        "current": "a flowing visual rhythm alternating higher and lower focal points",
        "focus": "an enlarged central subject with secondary elements held back",
        "orbit": "an arcing progression with staggered heights",
        "ledger": "a compact technical field guide",
        "ink": "a restrained monochrome line illustration",
    }
    if index is not None and index < len(spec.image_prompts):
        return spec.image_prompts[index]
    lines = [
        f"Compose {briefs[design.style]} in the {design.theme} colorway.",
        "Use the following entries as content. Draw only the exact visible titles and captions.",
        "The reference IDs and internal notes are for planning only. Preserve the meaning and direction of all relations.",
        "No incidental numbers, empirical data, publisher marks or invented findings.",
        "",
        spec_markdown(spec),
    ]
    if spec.subtitle:
        lines.append("Subtitle: " + spec.subtitle)
    if spec.kicker:
        lines.append("Section: " + spec.kicker)
    for c in spec.components:
        if c.detail:
            lines.append(c.id + " caption: " + c.detail)
        if c.plot:
            lines.append(
                c.id
                + " chart data: "
                + c.plot.model_dump_json(
                    exclude={"points": {"__all__": {"quote", "ref"}}}
                )
            )
    if spec.footer:
        lines.append("Caption: " + spec.footer)
    return "\n".join(lines)
