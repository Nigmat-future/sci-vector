"""Drawing tools for small native illustrations in the Artist coordinate space.

Each contour remains a named PowerPoint path. Secondary marks are suppressed in
flat art and white shapes act as knockouts when drawing an ink illustration.
"""

from __future__ import annotations

import math
import random
from functools import lru_cache

from ..scene import ellipse_ops as oval
from ..scene import line_ops, mix, read_path

WHITE = "FFFEF8"
INK = "152C33"
TEAL = "218983"
CORAL = "D45E46"
GOLD = "E5A446"
PLUM = "85658F"
BLUE = "467FA5"
STEEL = "77919D"


def tint(c, amount=0.5):
    return mix(c, WHITE, amount)


def shade(c, amount=0.36):
    return mix(c, INK, amount)


def curve(points, closed=False, smooth=0.94):
    return line_ops(points, closed, smooth)


def arc(x, y, rx, ry, start, end, tilt=0):
    """Open elliptical arc. Angles are clockwise in degrees from the right."""
    a = math.radians(tilt)
    u, v = math.cos(a), math.sin(a)
    # Use analytic endpoint tangents. Two adjacent half-arcs then have the
    # same tangent even at the end of a very narrow, rotated ellipse.
    steps = max(1, math.ceil(abs(end - start) / 45))
    delta = math.radians(end - start) / steps
    k = 4 / 3 * math.tan(delta / 4)

    def point(angle, tangent=0):
        co, si = math.cos(angle), math.sin(angle)
        h, j = rx * (co - tangent * si), ry * (si + tangent * co)
        return x + h * u - j * v, y + h * v + j * u

    t = math.radians(start)
    ops = [("M", point(t))]
    for _ in range(steps):
        ops.append(("C", point(t, k), point(t + delta, -k), point(t + delta)))
        t += delta
    return ops


@lru_cache(maxsize=384)
def _parse(d):
    return read_path(d)


def _ops(d, closed=False):
    if isinstance(d, str):
        return _parse(d)
    if isinstance(d[0][0], str):
        return d
    return line_ops(d, closed)


def transform(d, x, y, angle=0, scale=1):
    """Scale and rotate local path commands about (0, 0), then translate."""
    a = math.radians(angle)
    u, v = scale * math.cos(a), scale * math.sin(a)
    return [
        (op[0], *((x + u * i - v * j, y + v * i + u * j) for i, j in op[1:]))
        for op in _ops(d)
    ]


def reflect(d, *, x=None, y=None):
    """Reflect a path across a vertical or horizontal guide."""
    return [
        (
            op[0],
            *(
                (2 * x - u if x is not None else u, 2 * y - v if y is not None else v)
                for u, v in op[1:]
            ),
        )
        for op in _ops(d)
    ]


class Brush:
    """Keep painting decisions independent of the subject's geometry."""

    def __init__(self, artist, color, style, detail, seed, turn=0):
        self.a = artist
        self.base = color
        self.light = tint(color, 0.45)
        self.pale = tint(color, 0.78)
        self.deep = shade(color, 0.47)
        self.ink = mix(INK, color, 0.18)
        self.style = style
        self.detail = detail
        self.rng = random.Random(seed)
        self.modelled = style in ("atlas", "wash", "relief")
        # The finished drawing will be turned clockwise by this many degrees.
        # Computed light, spheres and letters allow for it in advance.
        self.turn = turn
        self.underlit = math.sin(math.radians(turn - 125.6)) > 0.26
        self.ground = color

        # Fine contours let the internal drawing carry more weight in large
        # reproductions. Keep the small, low-detail silhouettes robust.
        self.weight = (1, 0.91, 0.74)[detail - 1]

    def shape(self, d, color, name, width=1.8, *, surface=False):
        ops = _ops(d, True)
        self.ground = color
        contour = self.ink
        if self.style == "ink":
            color = "FFFFFF"
        elif self.style == "flat":
            contour = shade(color, 0.68)
            width *= 0.84
        elif self.style == "wash":
            contour = shade(color, 0.72)
            width *= 0.77
            color = tint(color, 0.21)
        elif self.style == "relief":
            width *= 0.75
        self.a.draw(ops, color, contour, width * self.weight, name=name)
        if surface and self.style in ("wash", "relief"):
            from ._surface import model

            model(self, ops, color, name)

    def body(self, d, color, name, width=2.15):
        """A principal, closed surface, eligible for wash and relief lighting."""
        self.shape(d, color, name, width, surface=True)

    def stroke(self, d, color, width, name, opacity=1):
        if self.style == "ink":
            color = self.ink
        elif self.style == "wash":
            width *= 0.93
            opacity *= 0.89
        self.a.draw(_ops(d), None, color, width * self.weight, opacity, name=name)

    def tube(self, d, color, width, name, rim=1.55):
        """An outlined, round-ended strand with a continuous inner stroke."""
        ops = _ops(d)
        self.a.draw(
            ops, None, self.ink, width + rim * 2 * self.weight, name=name + " outline"
        )
        if self.style == "ink":
            color = "FFFFFF"
        elif self.style == "wash":
            color = tint(color, 0.28)
        self.a.draw(ops, None, color, width, name=name)
        if self.style == "relief":
            self.a.draw(ops, None, WHITE, width * 0.54, 0.31, name=name + " sheen")

    def solid(self, d, color, name, opacity=1):
        """Unoutlined silhouette or detail. Ink uses solid dark pigment."""
        if self.style == "ink":
            color = self.ink
        self.a.draw(_ops(d, True), color, opacity=opacity, name=name)

    def relight(self, color):
        """Exchange light and shade once a turn puts the painted light below."""
        if not self.underlit:
            return color
        dark, ground = (
            sum(int(c[i : i + 2], 16) * k for i, k in ((0, 3), (2, 6), (4, 1)))
            for c in (color, self.ground)
        )
        return tint(self.ground, 0.5) if dark < ground else shade(self.ground, 0.5)

    def level(self, d, x, y):
        """Letters and signs. They stay upright about (x, y) at any angle."""
        if not self.turn:
            return d
        return transform(transform(d, -x, -y), x, y, -self.turn)

    def accent(self, d, color, opacity=0.54, name="Shade"):
        if self.modelled:
            self.a.draw(_ops(d, True), self.relight(color), opacity=opacity, name=name)

    def shine(self, d, width=2.5, opacity=0.78):
        if self.modelled and not self.underlit:
            if self.style == "atlas":
                opacity *= 0.78
            self.a.draw(
                _ops(d), None, WHITE, width * self.weight, opacity, name="Edge light"
            )

    def tapers(self, lines, color, width, name, opacity=1, *, tip=0.1, knockout=False):
        """Group related tapering fibres in one editable, closed compound path.

        Offset each knot along the normal to the centre line, then join the
        two sides with separate splines so the tips remain sharp.
        """
        paths = []
        for line in lines:
            left, right = [], []
            for i, (x, y) in enumerate(line):
                u, v = line[max(0, i - 1)]
                a, b = line[min(len(line) - 1, i + 1)]
                t = i / (len(line) - 1)
                r = width * (1 - t + t * tip) / (2 * math.hypot(a - u, b - v))
                dx, dy = (b - v) * r, (u - a) * r
                left.append((x + dx, y + dy))
                right.append((x - dx, y - dy))
            paths.extend(curve(left))
            paths.append(("L", right[-1]))
            paths.extend(curve(right[::-1])[1:])
            # A round root makes a clean junction when a thinner branch
            # emerges from a trunk at an oblique angle.
            dx = (left[0][1] - right[0][1]) * 2 / 3
            dy = (right[0][0] - left[0][0]) * 2 / 3
            paths.append(
                (
                    "C",
                    (right[0][0] + dx, right[0][1] + dy),
                    (left[0][0] + dx, left[0][1] + dy),
                    left[0],
                )
            )
            paths.append(("Z",))
        if knockout and self.style == "ink":
            self.a.draw(paths, "FFFFFF", opacity=opacity, name=name)
        else:
            self.solid(paths, color, name, opacity)

    def glaze(self, outer, inner, color, name, strength=0.42):
        """Model a volume with nested native colour washes in the atlas.

        Matching anchors make the light follow a bend in a vessel or a
        muscle rather than fading radially from a circular highlight.
        """
        if self.style != "atlas" or self.detail != 3:
            return
        a, b = _ops(outer, True), _ops(inner, True)
        count = 12
        opacity = 1 - (1 - strength) ** (1 / count)
        for j in range(count):
            t = j / count
            ops = []
            for (cmd, *pts), (_, *targets) in zip(a, b, strict=True):
                ops.append(
                    (
                        cmd,
                        *(
                            (x + (u - x) * t, y + (v - y) * t)
                            for (x, y), (u, v) in zip(pts, targets, strict=True)
                        ),
                    )
                )
            self.accent(ops, color, opacity, name)

    def hatch(self, outer, inner, count, *, color=None, opacity=0.52, width=0.68):
        """Tapered engraving between two hand-drawn cubic guides."""
        if self.detail < 3 or self.underlit or self.style not in ("atlas", "ink"):
            return

        def point(guide, t):
            s = 1 - t
            return tuple(
                s**3 * a + 3 * s * s * t * b + 3 * s * t * t * c + t**3 * d
                for a, b, c, d in zip(*guide)
            )

        lines = []
        for i in range(count):
            t = (i + 0.5) / count
            x, y = point(outer, t)
            u, v = point(inner, t)
            lines.append(
                [
                    (x, y),
                    ((x + u) / 2 + (y - v) * 0.075, (y + v) / 2 + (u - x) * 0.075),
                    (u, v),
                ]
            )
        self.tapers(lines, color or self.ink, width, "Contour hatching", opacity)

    def dots(self, points, color, name, opacity=1):
        """Keep related stipples editable together, in a single compound path."""
        marks = []
        for point in points:
            if len(point) == 3:
                x, y, r = point
                marks.extend(oval(x, y, r, r))
            else:
                marks.extend(oval(*point))
        if marks:
            self.solid(marks, color, name, opacity)

    def grain(self, x, y, rx, ry, count, color, angle=0, size=1.2):
        """Fine flecks within a chosen elliptical patch of an organic surface."""
        if not self.modelled or self.detail == 1:
            return
        specks = []
        co, si = math.cos(angle), math.sin(angle)
        for _ in range(count * (self.detail - 1)):
            a = self.rng.uniform(0, math.tau)
            r = math.sqrt(self.rng.random())
            u, v = r * rx * math.cos(a), r * ry * math.sin(a)
            s = size * self.rng.uniform(0.36, 1.1)
            specks.append(
                (x + u * co - v * si, y + v * co + u * si, s, s * 0.68, angle)
            )
        self.dots(specks, color, "Surface grain", 0.31)

    def bead(self, x, y, r, color, name, width=1.35):
        self.shape(
            oval(x, y, r, r),
            color,
            name,
            width,
            surface=r >= 7 and self.style == "wash",
        )
        if self.modelled and r >= 3.5:
            # A sphere looks the same from any side, so only its light is drawn.
            if self.style == "atlas" and r >= 5:
                self.a.draw(
                    transform(
                        "M-0.93 0 C-0.58 0.62 0.54 0.67 0.93 -0.21 "
                        "C1 1.17 -0.73 1.39 -0.93 0Z",
                        x,
                        y,
                        -self.turn,
                        r,
                    ),
                    shade(color, 0.75),
                    opacity=0.55,
                    name=name + " shadow",
                )
            glint = oval(x - 0.26 * r, y - 0.32 * r, r * 0.41, r * 0.26, -0.53)
            self.a.draw(
                self.level(glint, x, y), WHITE, opacity=0.52, name=name + " highlight"
            )
            if self.style == "relief":
                self.stroke(
                    arc(x, y, r * 0.76, r * 0.76, 1 - self.turn, 100 - self.turn),
                    shade(color, 0.65),
                    0.25 * r,
                    name + " shade",
                    0.48,
                )
