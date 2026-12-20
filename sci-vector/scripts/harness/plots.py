"""A numerical plot must come from typed, quoted observations in the frozen plan."""

from __future__ import annotations

from .scene import measure, mix
from .spec import Plot


def dots(layer, b, plot: Plot, p, u, poster=False):
    rows = plot.points
    lo, hi = plot.domain
    tickvals = [v for v in (lo, plot.guide, hi) if v is not None]
    size = min((23 if not poster else 30) * u, b.h / (len(rows) + 1.6) * 0.68)
    while True:
        labels = max(measure(r.label, size, "sans", True) for r in rows)
        vals = max(measure(r.value, size, "sans", True) for r in rows)
        left = b.x + labels + size * 1.25
        right = b.right - vals - size * 1.25
        if right - left >= max(b.w * 0.34, 5.7 * size):
            break
        size -= 0.5
        if size < 13 * u:
            raise ValueError(
                f"{layer.id}: increase the plot width or shorten the data labels."
            )
    if size < 13 * u:
        raise ValueError(f"{layer.id}: too many rows for this height.")

    def x(v):
        return left + (right - left) * (float(v) - lo) / (hi - lo)

    dy = min((b.h - 2.3 * size) / len(rows), size * 3.25)
    if dy < 1.36 * size:
        raise ValueError(f"{layer.id}: plot rows would collide.")
    top = b.cy - (dy * len(rows) + 1.75 * size) / 2
    end = top + len(rows) * dy
    rule = mix(p["paper"], p["ink"], 0.28)
    if plot.guide is not None:
        a = x(plot.guide)
        layer.line([(a, top), (a, end)], p["muted"], 1.6 * u, name="Reference")
    for i, r in enumerate(rows):
        y = top + (i + 0.5) * dy
        layer.line([(left, y), (right, y)], rule, u, name="Scale")
        c = p["accent"] if i % 2 == 0 else p["blue"]
        if r.low is not None:
            layer.line([(x(r.low), y), (x(r.high), y)], c, u * 3.4, name="Interval")
            for z in (r.low, r.high):
                layer.line(
                    [(x(z), y - size * 0.21), (x(z), y + size * 0.21)],
                    c,
                    u * 2,
                    name="Interval cap",
                )
        layer.oval(
            x(r.value),
            y,
            size * 0.36,
            size * 0.36,
            c,
            p["paper"],
            u * 1.6,
            name="Estimate · " + r.label,
        )
        layer.text(
            r.label, b.x, y, size, p["ink"], True, align="left", name="Plot label"
        )
        layer.text(
            r.value, b.right, y, size, p["ink"], True, align="right", name="Plot value"
        )
    layer.line([(left, end), (right, end)], p["muted"], u * 1.6, name="Axis")
    for z, t in zip(tickvals, plot.ticks()):
        layer.line([(x(z), end), (x(z), end + 5 * u)], p["muted"], u * 1.5, name="Tick")
        layer.text(t, x(z), end + size * 0.93, size * 0.8, p["muted"], name="Plot tick")
