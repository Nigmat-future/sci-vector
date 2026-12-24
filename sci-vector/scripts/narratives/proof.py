"""A contact sheet of the exported PNGs. Each figure stays complete and unaltered."""

from __future__ import annotations

from math import ceil

from harness.scene import typeface
from PIL import Image, ImageDraw, ImageFont


def board(root, spec, items):
    cols = min(2, len(items))
    rows = ceil(len(items) / cols)
    width = min(1024, round(1024 * spec.aspect_ratio))
    height = round(width / spec.aspect_ratio)
    gutter = 36
    label = 66
    sheet = Image.new(
        "RGB",
        (
            cols * (width + gutter) + gutter,
            rows * (height + gutter + label) + gutter,
        ),
        "#EAE9E2",
    )
    draw = ImageDraw.Draw(sheet)
    caption = ImageFont.truetype(typeface("serif")[0], 32)
    status = ImageFont.truetype(typeface("sans", True)[0], 18)
    for i, (key, entry) in enumerate(items.items()):
        x = gutter + i % cols * (width + gutter)
        y = gutter + i // cols * (height + gutter + label)
        with Image.open(root / "versions" / key / "figure.png") as src:
            sheet.paste(src.resize((width, height), Image.Resampling.LANCZOS), (x, y))
        baseline = y + height + 43
        draw.text(
            (x, baseline), key.capitalize(), font=caption, anchor="ls", fill="#203632"
        )
        if entry["status"] != "pass":
            draw.text(
                (x + width, baseline),
                "REVIEW",
                font=status,
                anchor="rs",
                fill="#8E2D20",
            )
    sheet.save(root / "proof.png")
