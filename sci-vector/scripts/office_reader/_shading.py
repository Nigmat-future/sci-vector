"""Small vector approximations for large gradients on a solid-paint Scene."""

from __future__ import annotations

import math

from harness.scene import line_ops

from ._geometry import Matrix
from ._paint import Color, Gradient


def _polygon(ops):
    points = []
    for op in ops:
        if op[0] in ("M", "L"):
            points.append(op[1])
        elif op[0] == "C":
            p, q, r, s = points[-1], *op[1:]
            for t in (0.25, 0.5, 0.75, 1):
                u = 1 - t
                points.append(
                    tuple(
                        u**3 * a + 3 * u * u * t * b + 3 * u * t * t * c + t**3 * d
                        for a, b, c, d in zip(p, q, r, s)
                    )
                )
    return points


def _clip(poly, dx, dy, limit):
    """Intersect a polygon with the half-plane dot(p, direction) <= limit."""
    points = []
    x0, y0 = poly[-1]
    a = x0 * dx + y0 * dy - limit
    for x, y in poly:
        b = x * dx + y * dy - limit
        if (a > 0) != (b > 0):
            t = a / (a - b)
            points.append((x0 + t * (x - x0), y0 + t * (y - y0)))
        if b <= 0:
            points.append((x, y))
        x0, y0, a = x, y, b
    return points


def _reverse_ellipse(ops):
    """Reverse the four cubics to cut a hole with the nonzero winding rule."""
    return [
        ops[0],
        *[("C", ops[i][2], ops[i][1], ops[i - 1][-1]) for i in range(4, 0, -1)],
        ("Z",),
    ]


def bands(paint, ops, matrix, w, h, budget):
    """Preserve the outside path. Only subdivide bounded, single-contour fills."""
    if not isinstance(paint, Gradient):
        yield ops, paint
        return
    width = w * math.hypot(matrix.a, matrix.b)
    height = h * math.hypot(matrix.c, matrix.d)
    span = math.sqrt(width * height)
    if paint.center:
        # Even tiny circles can contain a strong, off-centre highlight.
        count = min(28, max(4, round(span / 4)), budget // max(8, len(ops)))
    else:
        count = min(96, int(span / 5), budget // max(8, len(ops) * 2))
    if (
        span < (7 if paint.center else 65)
        or count < 4
        or len(ops) > 650
        or sum(op[0] == "M" for op in ops) != 1
    ):
        yield ops, paint.at(0.46 if paint.center else 0.5)
        return

    # For translucent glows use incremental alpha so overlapping contours
    # composite to the requested opacity rather than accumulating a dark disk.
    if paint.center:
        x, y = paint.center
        cx, cy = matrix(w * x, h * y)
        # A translucent multicolour ellipse may get *less* opaque towards
        # its centre. Paint annuli to avoid darkening the colours underneath.
        rings = (
            len(ops) == 6
            and all(op[0] == "C" for op in ops[1:5])
            and ops[-1][0] == "Z"
            and len({c.rgb for _, c in paint.stops}) > 1
            and any(c.alpha < 1 for _, c in paint.stops)
        )

        def contour(scale):
            return (
                ops
                if scale == 1
                else Matrix(
                    a=scale, d=scale, x=cx * (1 - scale), y=cy * (1 - scale)
                ).transform(ops)
            )

        alpha = 0
        for i in range(count, 0, -1):
            scale = (i / count) ** 1.25
            color = paint.at(((i - 0.5) / count) ** 1.25 / math.sqrt(2))
            if rings:
                ring = contour(scale)
                if i > 1:
                    ring = ring + _reverse_ellipse(contour(((i - 1) / count) ** 1.25))
                yield ring, color
                continue
            opacity = (color.alpha - alpha) / (1 - alpha) if alpha < 1 else color.alpha
            alpha = max(alpha, color.alpha)
            if opacity <= 0:
                continue
            yield contour(scale), Color(color.rgb, opacity)
        return

    if any(c.alpha < 1 for _, c in paint.stops) or not width or not height:
        yield ops, paint.at(0.5)
        return
    # Transform the gradient normal by the inverse transpose. Scaling the
    # angle means the original direction was specified on a unit square.
    dx, dy = math.cos(paint.angle), math.sin(paint.angle)
    if paint.scaled:
        dx, dy = dx / w, dy / h
    m = matrix
    det = m.a * m.d - m.b * m.c
    if not det:
        yield ops, paint.at(0.5)
        return
    dx, dy = (m.d * dx - m.b * dy) / det, (-m.c * dx + m.a * dy) / det
    poly = _polygon(ops)
    values = [x * dx + y * dy for x, y in poly]
    lo, hi = min(values), max(values)
    yield ops, paint.at(1 - 0.5 / count)
    overlap = math.hypot(dx, dy) * 1.25
    for i in range(count - 1, 0, -1):
        clipped = _clip(poly, dx, dy, lo + (hi - lo) * i / count)
        if clipped and i > 1:
            clipped = _clip(
                clipped, -dx, -dy, -lo - (hi - lo) * (i - 1) / count + overlap
            )
        if len(clipped) >= 3:
            yield line_ops(clipped, True), paint.at((i - 0.5) / count)
