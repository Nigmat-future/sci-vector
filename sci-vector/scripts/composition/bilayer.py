"""A cut edge of two leaflets, sampled by distance along a cubic curve."""

from bisect import bisect_left
from itertools import pairwise
from math import dist, hypot

from harness.scene import Layer, ellipse_ops, line_ops, mix


def draw(layer: Layer, points, thickness, color):
    a, b, c, d = points
    if not a[0] < b[0] < c[0] < d[0]:
        raise ValueError(
            f"{layer.id}: order the four control points from left to right."
        )

    def curve(t):
        s = 1 - t
        x, y = (
            s**3 * u + 3 * s * s * t * v + 3 * s * t * t * w + t**3 * z
            for u, v, w, z in zip(*points)
        )
        dx, dy = (
            s * s * (v - u) + 2 * s * t * (w - v) + t * t * (z - w)
            for u, v, w, z in zip(*points)
        )
        length = hypot(dx, dy)
        return x, y, dx / length, dy / length

    # The offsets must progress forward on both sides of the cut. A tight bend
    # can fold one leaflet onto itself even though the centre line is regular.
    samples = [curve(i / 512) for i in range(513)]
    arc = [0.0]
    half = thickness / 2
    for p, q in pairwise(samples):
        ds = dist(p[:2], q[:2])
        if ds < 1e-5 or dist(p[2:], q[2:]) * half >= 0.72 * ds:
            raise ValueError(f"{layer.id}: soften the bend or reduce the thickness.")
        arc.append(arc[-1] + ds)
    count = round(arc[-1] / (thickness * 0.195))
    if not 4 <= count <= 320:
        raise ValueError(
            f"{layer.id}: use 4 to 320 lipids per leaflet. Adjust thickness."
        )
    step = arc[-1] / count

    def offset(p, depth, along=0):
        x, y, ux, uy = p
        return x - uy * depth + ux * along, y + ux * depth + uy * along

    edge = samples[::8]
    contour = [offset(p, -half) for p in edge] + [
        offset(p, half) for p in reversed(edge)
    ]
    layer.path("Bilayer core", line_ops(contour, True), "F8EACB")
    # Compound paths keep long membranes light in PowerPoint. The two leaflets
    # and their highlights remain separate marks inside the membrane group.
    for side, name in ((-1, "Upper"), (1, "Lower")):
        heads, lights, tails, glints = [], [], [], []
        for index in range(count):
            length = (index + 0.5) * step
            k = bisect_left(arc, length)
            t = ((k - 1) + (length - arc[k - 1]) / (arc[k] - arc[k - 1])) / 512
            p = curve(t)

            # Head spacing contracts on the inner side and opens on the outer.
            def centre(v, depth=side * half):
                return offset(curve(v), depth)

            radius = (
                min(
                    0.51,
                    0.45
                    * dist(centre(t - 0.0001), centre(t + 0.0001))
                    / dist(curve(t - 0.0001)[:2], curve(t + 0.0001)[:2]),
                )
                * step
            )
            x, y = centre(t)
            heads += ellipse_ops(x, y, radius, radius)
            lights += ellipse_ops(
                x - 0.15 * radius, y - 0.16 * radius, 0.73 * radius, 0.68 * radius
            )
            glints += ellipse_ops(
                x - 0.32 * radius,
                y - 0.40 * radius,
                0.36 * radius,
                0.21 * radius,
                -0.46,
            )
            for way in (-1, 1):
                tips = [
                    offset(p, side * half * depth, radius * way * lateral)
                    for depth, lateral in [
                        (1, 0.37),
                        (0.72, 0.42),
                        (0.52, 0.23),
                        (0.35, 0.47),
                        (0.1 if way == 1 else 0.06, 0.34),
                    ]
                ]
                tails.extend(line_ops(tips, smooth=0.84))
        ink = mix(color, "142C40", 0.53)
        layer.path(name + " tail contours", tails, stroke="AE7844", width=0.25 * step)
        layer.path(name + " tail pigment", tails, stroke="F5C77E", width=0.124 * step)
        layer.path(name + " head groups", heads, ink, ink, 0.052 * step)
        layer.path(
            name + " colour", lights, mix(color, "FFFFFF", 0.24 if side == -1 else 0.09)
        )
        layer.path(name + " reflection", glints, "F7FFF6")
