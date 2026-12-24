"""Select geometry, motif treatment and a separate strip of cited methods."""

from __future__ import annotations

import re
from typing import Any

from harness.motifs import STYLES
from harness.scene import Box, fit, mix
from harness.spec import Component, FigureSpec

from . import LAYOUTS
from .plan import METHOD_PREFIX


def parse_mix(text: str) -> dict[str, Any]:
    """Return keyword arguments for compose. Reject ambiguous choices."""
    words = text.lower()
    result = {}
    if re.search(r"\b(?:workflow|methods?)\b|工作流|流程条|方法栏|实验流程", words):
        result["workflow"] = not bool(
            re.search(
                r"\b(?:without|no|remove|hide|omit|drop)\b|不加|不要|去掉|移除|隐藏",
                words,
            )
        )
        # A donor named in "workflow from Flow" does not change the chosen layout.
        words = re.sub(
            r"\bfrom (?:the )?flow\b|(?:来自|从)?(?:flow|流程图)\s*(?:的|中)?\s*(?=工作流|流程条|实验流程)",
            "",
            words,
        )
    for key, options, aliases in (
        ("layout_name", LAYOUTS, ("流程图", "聚焦|焦点", "分面|分栏", "景观|场景")),
        ("style", STYLES, ("图谱", "扁平|平涂", "墨线|线稿|墨绘", "水彩|淡彩", "浮雕")),
    ):
        hits = [
            s
            for s, zh in zip(options, aliases)
            if re.search(rf"(?<![a-z]){s}(?![a-z])|{zh}", words)
        ]
        if len(hits) > 1:
            raise ValueError(f"Choose one {key.replace('_name', '')}.")
        if hits:
            result[key] = hits[0]
    if not result:
        raise ValueError("Name a layout, motif style or workflow.")
    return result


def split_workflow(spec: FigureSpec) -> tuple[FigureSpec, list[Component]]:
    """Method names stay in the saved plan even when the strip is hidden."""
    steps = [
        c
        for c in spec.components
        if c.id.startswith(METHOD_PREFIX) and c.kind == "operation"
    ]
    if not steps:
        return spec, []
    ids = {c.id for c in steps}
    if (
        len(steps) > 4
        or len(steps) == len(spec.components)
        or any(c.group for c in steps)
        or any(r.source in ids or r.target in ids for r in spec.relations)
    ):
        raise ValueError(
            "Use up to four independent node-method- operations alongside the mechanism."
        )
    return spec.model_copy(
        update={"components": [c for c in spec.components if c.id not in ids]}
    ), steps


def strip(scene, body, steps, p, u):
    """Reserve a separate baseline. Do not imply a sequence between techniques."""
    from harness.glyphs import illustrate

    height = min(128 * u, body.h * 0.24)
    y = body.bottom - height
    layer = scene.layer("methods-strip", "extra", "Methods")
    layer.line(
        [(body.x, y), (body.right, y)],
        mix(p["paper"], p["ink"], 0.31),
        1.3 * u,
        name="Methods rule",
    )
    cy = y + 0.52 * height
    layer.text("METHODS", body.x, cy, 17 * u, p["muted"], bold=True, align="left")
    layer.frame = layer.bounds
    start = layer.marks[-1].box.right + 36 * u
    width = (body.right - start) / len(steps)
    for i, c in enumerate(steps):
        node = scene.layer(c.id, "node", c.label)
        x = start + i * width
        gap = 12 * u
        if c.glyph != "none":
            side = min(height * 0.8, width * 0.32)
            illustrate(c, node, Box(x, cy - side / 2, side, side), p)
            x += side + gap
        room = start + (i + 1) * width - gap - x
        lines, fs = fit(c.label, room, height * 0.84, 21 * u, 15 * u)
        node.paragraph(
            lines, x, cy - len(lines) * fs * 0.58, fs, p["ink"], align="left"
        )
        node.frame = node.bounds
    return Box(body.x, body.y, body.w, body.h - height - 14 * u)
