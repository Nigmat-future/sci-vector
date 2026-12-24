"""Live type for the four narrative layouts. Keep copy and evidence intact."""

from __future__ import annotations

from harness.gate import ratio
from harness.scene import Box, fit, measure, mix, union


def _balanced(lines, size, width):
    """Move a word or two down if a right-aligned deck has an orphan line."""
    if len(lines) != 2:
        return lines
    first, second = lines
    while " " in first and measure(first, size) > measure(second, size):
        shorter, word = first.rsplit(" ", 1)
        longer = word + " " + second
        if measure(longer, size) >= min(width, measure(first, size)):
            break
        first, second = shorter, longer
    return [first, second]


def heading(scene, spec, p, u):
    """Set the same masthead across views, balancing short titles with a side deck."""
    w, h = scene.w, scene.h
    poster = scene.poster
    margin = w * (0.05 if poster else 0.045)
    width = w - 2 * margin
    y = min(h * 0.043, (72 if poster else 44) * u)
    title = scene.layer("heading", "title", spec.title)
    if spec.kicker:
        size = (25 if poster else 18) * u
        lines, fs = fit(spec.kicker, width, 2.4 * size, size, 0.78 * size, bold=True)
        color = mix(p["ink"], p["warm"], 0.53)
        if ratio(color, p["paper"]) < 4.5:
            color = p["warm"]
        y = (
            title.paragraph(
                lines, margin, y, fs, color, True, align="left", name="Section"
            )
            + 9 * u
        )

    size = (88 if poster else 76) * u
    if spec.mode == "plate":
        size = 98 * u
    lines, fs = fit(
        spec.title, width, 2.24 * size, size, 0.53 * size, "serif", leading=1.1
    )
    top = y
    y = title.paragraph(
        lines, margin, y, fs, p["ink"], False, "serif", "left", "Title", 1.1
    )
    if spec.subtitle:
        size = (31 if poster else 24) * u
        # The deck sits beside the title only when the two can breathe. A
        # manuscript excerpt or a narrow page can use the entire next line.
        free = width - max(m.box.right - margin for m in title.marks) - 65 * u
        beside = len(lines) == 1 and free >= width * 0.31 and w > h
        if beside:
            deck_width = min(free, width * 0.38)
            lines, fs = fit(
                spec.subtitle, deck_width, y - top, size, size, leading=1.29
            )
            beside = len(lines) * fs * 1.29 <= y - top and all(
                measure(line, fs) <= deck_width for line in lines
            )
        if beside:
            title.paragraph(
                _balanced(lines, fs, deck_width)
                if "\n" not in spec.subtitle
                else lines,
                w - margin,
                y - len(lines) * fs * 1.29 - 6 * u,
                fs,
                p["muted"],
                align="right",
                name="Subtitle",
                leading=1.29,
            )
        else:
            lines, fs = fit(spec.subtitle, width, 2.6 * size, size, size * 0.75)
            y = title.paragraph(
                lines, margin, y + 9 * u, fs, p["muted"], align="left", name="Subtitle"
            )
    y += (27 if poster else 21) * u
    title.line(
        [(margin, y), (w - margin, y)],
        mix(p["paper"], p["ink"], 0.47),
        1.35 * u,
        name="Title rule",
    )
    title.frame = title.bounds

    bottom = h - min(h * 0.041, (64 if poster else 36) * u)
    if spec.footer:
        foot = scene.layer("caption", "legend", spec.footer)
        size = (24 if poster else 19) * u
        lines, fs = fit(spec.footer, width, 2.6 * size, size, size * 0.76)
        bottom -= fs * len(lines) * 1.16
        foot.paragraph(
            lines, margin, bottom, fs, p["muted"], align="left", name="Caption"
        )
        bottom -= 16 * u
        foot.line(
            [(margin, bottom), (w - margin, bottom)],
            mix(p["paper"], p["ink"], 0.33),
            1.2 * u,
            name="Caption rule",
        )
        foot.frame = foot.bounds
        bottom -= 16 * u
    y += u * (34 if spec.groups else 17)
    return Box(margin, y, width, bottom - y)


def group_heading(layer, b, p, u, *, right=False):
    """A rule describes the extent of one group, with a gap around its live label."""
    lines, fs = fit(layer.label, b.w, 54 * u, 22 * u, 15 * u, bold=True)
    end = layer.paragraph(
        lines,
        b.right if right else b.x,
        b.y,
        fs,
        mix(p["ink"], p["accent"], 0.5),
        True,
        align="right" if right else "left",
        name="Group label",
    )
    start = layer.bounds.right + 18 * u
    end_rule = b.right
    if right:
        start, end_rule = b.x, layer.bounds.x - 18 * u
    if start < end_rule - 32 * u:
        cy = layer.bounds.cy
        layer.line(
            [(start, cy), (end_rule, cy)],
            mix(p["paper"], p["muted"], 0.44),
            1.3 * u,
            name="Group rule",
        )
    return end


def group_frames(scene, spec, members, p, u):
    """In a flow the artwork determines the group's extent after placement."""
    for item in spec.groups:
        layer = scene.get(item.id)
        art = union(scene.get(k).bounds for k in members[item.id])
        b = Box(art.x - u * 5, art.y - 35 * u, art.w + 10 * u, 35 * u)
        group_heading(layer, b, p, u)
        layer.frame = union([layer.bounds, art]).grow(3 * u)


def specimen(scene, c, slot, p, u, focal):
    """Give a single illustrated subject its full drawing area and a single caption.

    Multi-line copy, plots and posters continue to use the harness text fitter.
    """
    from harness.glyphs import auto_glyph, illustrate

    if scene.poster or c.detail or c.plot or "\n" in c.label or auto_glyph(c) == "none":
        return None
    b = slot.cell
    face = "serif" if focal else "sans"
    size = (35 if focal else 26) * u
    label_width = measure(c.label, size, face)
    gap = (16 if focal else 14) * u
    if slot.side:
        side = min(b.w * 0.46, b.h * 0.91, b.w - label_width - gap)
        if side < 0.33 * min(b.w, b.h):
            return None
        ax, ay = b.x + side / 2, b.cy
        x, cy, align = b.x + side + gap, ay, "left"
    else:
        if label_width > b.w * 0.96:
            return None
        avail = b.h - size * 1.14 - gap
        side = min(b.w * (0.95 if focal else 0.77), avail * (0.96 if focal else 0.87))
        ax, ay = b.cx, b.cy - (size * 1.14 + gap) / 2
        x, cy, align = ax, ay + side / 2 + gap + size * 0.57, "center"
    if side < 36 * u:
        return None
    node = scene.layer(c.id, "node", c.label, b, owner=c.group or "")
    illustrate(c, node, Box(ax - side / 2, ay - side / 2, side, side), p)
    art = node.bounds
    node.text(c.label, x, cy, size, p["ink"], family=face, align=align)
    node.frame = node.bounds
    return art
