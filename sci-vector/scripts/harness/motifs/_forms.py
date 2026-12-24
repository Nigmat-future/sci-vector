"""Shapes shared by several subjects: soft contours, cell light, lipid leaflets."""

from __future__ import annotations

import itertools
import math

from ._brush import GOLD, WHITE, _ops, arc, curve, oval, shade, transform


def knots(text):
    """Read a flat list of coordinates as points."""
    values = [float(v) for v in text.split()]
    return list(zip(values[::2], values[1::2], strict=True))


def ripple(x, y, rx, ry, waves, count=44):
    """An ellipse with a gently uneven edge. Waves are (size, frequency, phase)."""
    points = []
    for i in range(count):
        a = i * math.tau / count
        k = sum(size * math.cos(n * a + phase) for size, n, phase in waves)
        points.append((x + (rx + k) * math.cos(a), y + (ry + k) * math.sin(a)))
    return points


def crescent(x, y, rx, ry, start, end, depth, tilt=0):
    """The shaded edge of a round body, tapering to a point at both ends."""
    a = math.radians(tilt)
    inner = []
    for i in range(9):
        t = i / 8
        b = math.radians(end + (start - end) * t)
        k = depth * math.sin(math.pi * t)
        u, v = (rx - k) * math.cos(b), (ry - k) * math.sin(b)
        inner.append(
            (
                x + u * math.cos(a) - v * math.sin(a),
                y + u * math.sin(a) + v * math.cos(a),
            )
        )
    return arc(x, y, rx, ry, start, end, tilt) + curve(inner)[1:] + [("Z",)]


def guide(x, y, rx, ry, start, end):
    """One cubic that follows an elliptical arc, for use as a hatching guide."""
    a, b = math.radians(start), math.radians(end)
    k = 4 / 3 * math.tan((b - a) / 4)

    def point(t, slope=0):
        return (
            x + rx * (math.cos(t) - slope * math.sin(t)),
            y + ry * (math.sin(t) + slope * math.cos(t)),
        )

    return [point(a), point(a, k), point(b, -k), point(b)]


def rim_hatch(p, x, y, rx, ry, start, end, length, count, **options):
    """Engrave the shaded side of a round body, longest in the middle."""
    outer = guide(x, y, rx, ry, start, end)
    middle = guide(x, y, rx - length, ry - length, start, end)
    p.hatch(outer, [outer[0], *middle[1:3], outer[3]], count, **options)


def ring(x, y, r, count, start=0, ry=None):
    """Evenly spaced stations on a circle, each with its outward angle."""
    ry = r if ry is None else ry
    for i in range(count):
        a = math.radians(start + 360 * i / count)
        yield x + r * math.cos(a), y + ry * math.sin(a), math.degrees(a)


def along(d, spacing=None, count=None):
    """Even stations on an open path, each as a point and its heading."""
    points = []
    for cmd, *pts in _ops(d):
        if cmd == "C":
            a, (b, c, e) = points[-1], pts
            for i in range(1, 25):
                t, s = i / 24, 1 - i / 24
                points.append(
                    tuple(
                        s**3 * w + 3 * s * s * t * x + 3 * s * t * t * y + t**3 * z
                        for w, x, y, z in zip(a, b, c, e)
                    )
                )
        elif pts:
            points.append(pts[0])
    steps = [math.dist(a, b) for a, b in itertools.pairwise(points)]
    total = sum(steps)
    count = count or max(1, round(total / spacing))
    result, i, done = [], 0, 0.0
    for j in range(count):
        target = total * (j + 0.5) / count
        while done + steps[i] < target:
            done += steps[i]
            i += 1
        (x, y), (u, v) = points[i], points[i + 1]
        t = (target - done) / steps[i]
        heading = math.degrees(math.atan2(v - y, u - x))
        result.append((x + (u - x) * t, y + (v - y) * t, heading))
    return result


def leaflet(p, stations, color, *, r=4.4, length=11, name="Lipid", tails=None):
    """One layer of lipids. A station is a head centre and its outward angle.

    The heads share one path and the tails another, so a whole layer can be
    recoloured at once. The heads just touch and never overlap.
    """
    hairs, heads, glints, cores = [], [], [], []
    for x, y, angle in stations:
        for side in (-0.42, 0.42):
            hairs.extend(
                transform(
                    f"M0 {side * r} L{-r - length * 0.3} {side * r * 1.25} "
                    f"L{-r - length * 0.62} {side * r * 0.75} L{-r - length} {side * r * 1.1}",
                    x,
                    y,
                    angle,
                )
            )
        heads.extend(oval(x, y, r, r))
        if p.modelled:
            glints.extend(
                p.level(oval(x - r * 0.3, y - r * 0.34, r * 0.36, r * 0.25), x, y)
            )
            cores.extend(
                p.level(
                    transform(
                        "M-0.9 0.2 C-0.5 0.72 0.5 0.7 0.92 -0.12 "
                        "C1 1.12 -0.7 1.3 -0.9 0.2Z",
                        x,
                        y,
                        scale=r,
                    ),
                    x,
                    y,
                )
            )
    p.stroke(hairs, tails or shade(GOLD, 0.12), r * 0.32, name + " tails")
    p.shape(heads, color, name + " heads", r * 0.24)
    if p.detail >= 2 and glints:
        p.a.draw(cores, shade(color, 0.7), opacity=0.4, name=name + " head shade")
        p.a.draw(glints, WHITE, opacity=0.62, name=name + " head light")


def chromatin(p, patches, color, opacity=0.62):
    """Condensed chromatin. Line art keeps only the outline of each patch."""
    if p.style == "ink":
        p.stroke(patches, p.ink, 0.95, "Condensed chromatin", 0.8)
    else:
        p.solid(patches, color, "Condensed chromatin", opacity)
