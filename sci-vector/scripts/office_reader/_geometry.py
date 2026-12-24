"""DrawingML coordinates and curves. Angles increase clockwise on the slide."""

from __future__ import annotations

import math
from dataclasses import dataclass

from harness.scene import Box, ellipse_ops, line_ops

from ._package import A

DEG = 60000
TURN = 360 * DEG
MOVE, LINE, CUBIC, QUAD, ARC, CLOSE = (
    A + tag for tag in ("moveTo", "lnTo", "cubicBezTo", "quadBezTo", "arcTo", "close")
)


def flag(value):
    return value in ("1", "true", "on", "True")


def number(value, default=0):
    if value is None:
        return default
    n = float(value)
    if not math.isfinite(n) or abs(n) > 1e13:
        raise ValueError("Invalid DrawingML number")
    return n


def pair(node, a="x", b="y"):
    return (number(node.get(a)), number(node.get(b))) if node is not None else (0, 0)


@dataclass(frozen=True, slots=True)
class Matrix:
    a: float = 1
    b: float = 0
    c: float = 0
    d: float = 1
    x: float = 0
    y: float = 0

    def __call__(self, x, y):
        return self.a * x + self.c * y + self.x, self.b * x + self.d * y + self.y

    def __matmul__(self, m):
        return Matrix(
            self.a * m.a + self.c * m.b,
            self.b * m.a + self.d * m.b,
            self.a * m.c + self.c * m.d,
            self.b * m.c + self.d * m.d,
            *self(m.x, m.y),
        )

    def transform(self, ops):
        return [(op, *(self(*p) for p in points)) for op, *points in ops]

    def bounds(self, w, h):
        xs, ys = zip(self(0, 0), self(w, 0), self(w, h), self(0, h))
        if not all(math.isfinite(v) and abs(v) <= 1e6 for v in (*xs, *ys)):
            raise ValueError("Unbounded DrawingML transform")
        return Box(
            min(xs),
            min(ys),
            max(0.001, max(xs) - min(xs)),
            max(0.001, max(ys) - min(ys)),
        )


def transform(parent, xfrm, *, group=False):
    """Map the shape box first, then the group's child coordinate system."""
    if xfrm is None:
        return parent, 0, 0, None
    x, y = pair(xfrm.find(A + "off"))
    w, h = pair(xfrm.find(A + "ext"), "cx", "cy")
    if w < 0 or h < 0:
        raise ValueError("Negative DrawingML extent")
    angle = math.radians(number(xfrm.get("rot")) / DEG)
    cs, sn = math.cos(angle), math.sin(angle)
    fx = -1 if flag(xfrm.get("flipH")) else 1
    fy = -1 if flag(xfrm.get("flipV")) else 1
    matrix = (
        parent
        @ Matrix(fx * cs, fx * sn, -fy * sn, fy * cs, x + w / 2, y + h / 2)
        @ Matrix(x=-w / 2, y=-h / 2)
    )
    frame = matrix.bounds(w, h)
    if group:
        ox, oy = pair(xfrm.find(A + "chOff"))
        cw, ch = pair(xfrm.find(A + "chExt"), "cx", "cy")
        matrix = (
            matrix
            @ Matrix(a=w / cw if cw and w else 1, d=h / ch if ch and h else 1)
            @ Matrix(x=-ox, y=-oy)
        )
    return matrix, w, h, frame


def _arc(start, rx, ry, angle, sweep):
    """Convert DrawingML polar angles to ellipse parameters before splitting."""
    if not rx or not ry or not sweep:
        return []
    if abs(sweep) > 2 * TURN:
        raise ValueError("Invalid sweep angle")

    def param(a):
        t = math.radians(a / DEG)
        return math.atan2(rx * math.sin(t), ry * math.cos(t))

    t = param(angle)
    delta = (param(angle + sweep) - t) % math.tau
    if sweep < 0:
        delta -= math.tau
    if abs(sweep) >= TURN:
        delta = math.copysign(math.tau, sweep) + (delta if abs(sweep) > TURN else 0)
    count = max(1, math.ceil(abs(delta) / (math.pi / 2)))
    step = delta / count
    k = 4 / 3 * math.tan(step / 4)
    x, y = start[0] - rx * math.cos(t), start[1] - ry * math.sin(t)

    def point(t, offset):
        return x + rx * (math.cos(t) - offset * math.sin(t)), y + ry * (
            math.sin(t) + offset * math.cos(t)
        )

    ops = []
    for _ in range(count):
        ops.append(("C", point(t, k), point(t + step, -k), point(t + step, 0)))
        t += step
    return ops


def _guides(geom, w, h):
    """Evaluate a bounded list of arithmetic guides, never an expression string."""
    size = min(w, h)
    vals = {
        "l": 0,
        "t": 0,
        "r": w,
        "b": h,
        "w": w,
        "h": h,
        "hc": w / 2,
        "vc": h / 2,
        "ss": size,
        "ls": max(w, h),
    }
    for d in (2, 3, 4, 5, 6, 8, 10, 12, 16, 32):
        vals.update(
            {f"wd{d}": w / d, f"hd{d}": h / d, f"ssd{d}": size / d, f"cd{d}": TURN / d}
        )
    for i in (3, 5, 7):
        vals[f"{i}cd8"] = TURN * i / 8
    vals["3cd4"] = TURN * 3 / 4
    for group in (geom.find(A + "avLst"), geom.find(A + "gdLst")):
        if group is None:
            continue
        if len(group) > 512:
            raise ValueError("Too many geometry guides")
        for gd in group:
            expr = gd.get("fmla", "").split()
            if not 2 <= len(expr) <= 4:
                raise ValueError("Unsupported geometry guide")
            args = [vals[v] if v in vals else number(v) for v in expr[1:]]
            a, b, c = (args + [0, 0])[:3]
            op = expr[0]
            if op == "val":
                value = a
            elif op == "*/":
                value = a * b / c if c else 0
            elif op == "+-":
                value = a + b - c
            elif op == "+/":
                value = (a + b) / c if c else 0
            elif op == "?:":
                value = b if a > 0 else c
            elif op == "pin":
                value = min(c, max(a, b))
            elif op == "sqrt":
                value = math.sqrt(max(a, 0))
            elif op == "abs":
                value = abs(a)
            elif op == "min":
                value = min(a, b)
            elif op == "max":
                value = max(a, b)
            elif op == "mod":
                value = math.hypot(a, b, c)
            elif op == "at2":
                value = math.degrees(math.atan2(b, a)) * DEG
            elif op in ("sin", "cos", "tan"):
                value = a * getattr(math, op)(math.radians(b / DEG))
            elif op in ("cat2", "sat2"):
                value = a * (math.cos if op == "cat2" else math.sin)(math.atan2(c, b))
            else:
                raise ValueError("Unsupported geometry guide")
            vals[gd.get("name")] = number(value)
    return vals


def custom_paths(geom, matrix, w, h):
    # Built-in guides are used only for coordinates containing a name.
    guides = (
        _guides(geom, w, h)
        if any(
            geom.find(A + k + "/" + A + "gd") is not None for k in ("avLst", "gdLst")
        )
        else {}
    )
    for path in geom.findall(A + "pathLst/" + A + "path"):
        pw, ph = number(path.get("w"), w), number(path.get("h"), h)
        m = matrix @ Matrix(a=w / pw if pw else 1, d=h / ph if ph else 1)
        ops = _decode_path(path, m, guides, w, h)
        if any(op[0] in ("L", "C") for op in ops):
            yield ops, path.get("fill", "norm"), flag(path.get("stroke", "1"))


def _decode_path(path, m, guides, w, h):
    def coord(v):
        if v is None:
            raise ValueError("Missing path coordinate")
        if v and v[0].isalpha() and not guides:
            guides.update(_guides(path, w, h))
        return guides[v] if v in guides else number(v)

    # A dense tracing typically reuses the same pixel columns and rows
    # thousands of times. Share the floats, not mutable lists or Marks.
    if not m.c and not m.b:
        xs, ys = {}, {}

        def point(node):
            x = node.get("x")
            y = node.get("y")
            if x not in xs:
                xs[x] = m.a * coord(x) + m.x
            if y not in ys:
                ys[y] = m.d * coord(y) + m.y
            return xs[x], ys[y]
    else:

        def point(node):
            return m(coord(node.get("x")), coord(node.get("y")))

    ops = []
    start = previous = last = None
    for step in path:
        tag = step.tag
        if tag == MOVE:
            start = step[0]
            ops.append(("M", point(start)))
        elif start is None:
            raise ValueError("Path must start with a move")
        elif tag == LINE:
            ops.append(("L", point(step[0])))
        elif tag == CUBIC:
            ops.append(("C", point(step[0]), point(step[1]), point(step[2])))
        elif tag == QUAD:
            p = ops[-1][-1] if ops[-1][0] != "Z" else point(start)
            q, r = point(step[0]), point(step[1])
            ops.append(
                (
                    "C",
                    tuple((u + 2 * v) / 3 for u, v in zip(p, q)),
                    tuple((u + 2 * v) / 3 for u, v in zip(r, q)),
                    r,
                )
            )
        elif tag == ARC:
            prev = previous[-1] if len(previous) else start
            if previous.tag != ARC:
                last = (coord(prev.get("x")), coord(prev.get("y")))
            arc = _arc(
                last, *(coord(step.get(k)) for k in ("wR", "hR", "stAng", "swAng"))
            )
            if arc:
                last = arc[-1][-1]
                ops.extend(m.transform(arc))
        elif tag == CLOSE:
            ops.append(("Z",))
        else:
            raise ValueError("Unsupported path operation")
        previous = step
    return ops


def _elbow(kind, w, h, adj):
    n = int(kind[-1])
    xs = [w * adj("adj1", 0.5), w * adj("adj3", 0.75)]
    y = h * adj("adj2", 0.5)
    if n == 2:
        inner = [(w, 0)]
    elif n == 3:
        inner = [(xs[0], 0), (xs[0], h)]
    elif n == 4:
        inner = [(xs[0], 0), (xs[0], y), (w, y)]
    else:
        inner = [(xs[0], 0), (xs[0], y), (xs[1], y), (xs[1], h)]
    if kind.startswith("bent"):
        return line_ops([(0, 0), *inner, (w, h)])
    ops = [("M", (0, 0))]
    for i, pt in enumerate(inner):
        end = (
            (w, h)
            if i == len(inner) - 1
            else tuple((a + b) / 2 for a, b in zip(pt, inner[i + 1]))
        )
        ops.append(("C", pt, pt, end))
    return ops


def preset(geom, w, h):
    """Common, editable primitives. Unknown presets get an explicit placeholder."""
    k = geom.get("prst", "rect") if geom is not None else "rect"
    vals = (
        _guides(geom, w, h)
        if geom is not None and geom.find(A + "avLst/" + A + "gd") is not None
        else {}
    )

    def adj(key, default):
        return vals[key] / 100000 if key in vals else default

    x, y, ss = w / 2, h / 2, min(w, h)
    if k in ("line", "lineInv", "straightConnector1"):
        return line_ops([(0, h), (w, 0)] if k == "lineInv" else [(0, 0), (w, h)])
    if k.startswith(("bentConnector", "curvedConnector")) and k[-1] in "2345":
        return _elbow(k, w, h, adj)
    if k in ("arc", "chord", "pie"):
        start_angle = vals.get("adj1", {"arc": 270, "chord": 45, "pie": 0}[k] * DEG)
        end_angle = vals.get("adj2", 0 if k == "arc" else 270 * DEG)
        angle = math.radians(start_angle / DEG)
        t = math.atan2(x * math.sin(angle), y * math.cos(angle))
        start = (x + x * math.cos(t), y + y * math.sin(t))
        curve = _arc(start, x, y, start_angle, (end_angle - start_angle) % TURN or TURN)
        if k == "pie":
            return [("M", (x, y)), ("L", start), *curve, ("Z",)]
        return [("M", start), *curve] + ([("Z",)] if k == "chord" else [])
    if k in ("ellipse", "flowChartConnector", "donut"):
        ops = ellipse_ops(x, y, x, y)
        if k == "donut":
            inset = ss * min(0.5, max(0, adj("adj", 0.25)))
            ops += ellipse_ops(x, y, inset - x, y - inset)
        return ops
    if k in ("roundRect", "flowChartTerminator"):
        r = ss * min(0.5, max(0, adj("adj", 0.16667 if k == "roundRect" else 0.5)))
        b = r * (1 - 0.55228474983)
        return [
            ("M", (r, 0)),
            ("L", (w - r, 0)),
            ("C", (w - b, 0), (w, b), (w, r)),
            ("L", (w, h - r)),
            ("C", (w, h - b), (w - b, h), (w - r, h)),
            ("L", (r, h)),
            ("C", (b, h), (0, h - b), (0, h - r)),
            ("L", (0, r)),
            ("C", (0, b), (b, 0), (r, 0)),
            ("Z",),
        ]
    if k in ("rect", "flowChartProcess"):
        points = [(0, 0), (w, 0), (w, h), (0, h)]
    elif k in ("diamond", "flowChartDecision"):
        points = [(x, 0), (w, y), (x, h), (0, y)]
    elif k == "triangle":
        points = [(w * adj("adj", 0.5), 0), (w, h), (0, h)]
    elif k == "rtTriangle":
        points = [(0, 0), (w, h), (0, h)]
    elif k in ("parallelogram", "trapezoid", "nonIsoscelesTrapezoid"):
        a = min(x, ss * adj("adj", 0.25))
        points = (
            [(a, 0), (w, 0), (w - a, h), (0, h)]
            if k == "parallelogram"
            else [(0, 0), (w, 0), (w - a, h), (a, h)]
        )
    elif k == "hexagon":
        a = min(x, ss * adj("adj", 0.25))
        points = [(a, 0), (w - a, 0), (w, y), (w - a, h), (a, h), (0, y)]
    elif k == "octagon":
        a = ss * adj("adj", 0.292893)
        points = [
            (a, 0),
            (w - a, 0),
            (w, a),
            (w, h - a),
            (w - a, h),
            (a, h),
            (0, h - a),
            (0, a),
        ]
    elif k == "pentagon" or k in (
        "star4",
        "star5",
        "star6",
        "star8",
        "star10",
        "star12",
    ):
        star = k != "pentagon"
        n = 2 * int(k[4:]) if star else 5
        points = []
        for i in range(n):
            a = math.tau * i / n
            f = 2 * adj("adj", 0.21) if star and i % 2 else 1
            points.append((x + x * f * math.sin(a), y - y * f * math.cos(a)))
    elif k in ("plus", "mathPlus"):
        a, b = x / 3, y / 3
        points = [
            (x - a, 0),
            (x + a, 0),
            (x + a, y - b),
            (w, y - b),
            (w, y + b),
            (x + a, y + b),
            (x + a, h),
            (x - a, h),
            (x - a, y + b),
            (0, y + b),
            (0, y - b),
            (x - a, y - b),
        ]
    elif k in ("chevron", "homePlate"):
        a = min(w, ss * adj("adj", 0.5))
        points = [(0, 0), (w - a, 0), (w, y), (w - a, h), (0, h)]
        if k == "chevron":
            points.append((a, y))
    elif k in (
        "rightArrow",
        "leftArrow",
        "upArrow",
        "downArrow",
        "leftRightArrow",
        "upDownArrow",
    ):
        vertical = k in ("upArrow", "downArrow", "upDownArrow")
        double = k in ("leftRightArrow", "upDownArrow")
        u, v = (h, w) if vertical else (w, h)
        a = min(u / (2 if double else 1), ss * adj("adj2", 0.5))
        b = v * (1 - adj("adj1", 0.5)) / 2
        left = a if double else 0
        points = [
            (left, b),
            (u - a, b),
            (u - a, 0),
            (u, v / 2),
            (u - a, v),
            (u - a, v - b),
            (left, v - b),
        ]
        if double:
            points += [(a, v), (0, v / 2), (a, 0)]
        if k in ("leftArrow", "upArrow"):
            points = [(u - p, q) for p, q in points]
        if vertical:
            points = [(q, p) for p, q in points]
    else:
        raise ValueError("Unsupported preset")
    return line_ops(points, True)


def arrowhead(ops, end, width, head):
    """The head is at the start of a DrawingML path, the tail at its end."""
    if end is None or end.get("type", "none") == "none":
        return None
    points = (
        (pt for op in ops for pt in op[1:])
        if head
        else (pt for op in reversed(ops) for pt in reversed(op[1:]))
    )
    tip = next(points, None)
    second = next((p for p in points if p != tip), None)
    if not second:
        return None
    dx, dy = second[0] - tip[0], second[1] - tip[1]
    size = math.hypot(dx, dy)
    scale = {"sm": 2, "med": 3, "lg": 5}
    length = width * scale.get(end.get("len"), 3)
    half = width * scale.get(end.get("w"), 3) / 2
    m = Matrix(dx / size, dy / size, -dy / size, dx / size, *tip)
    kind = end.get("type")
    if kind == "oval":
        return m.transform(ellipse_ops(0, 0, length / 2, half))
    if kind == "diamond":
        pts = [(0, -half), (length / 2, 0), (0, half), (-length / 2, 0)]
    else:
        pts = [(length, half), (0, 0), (length, -half)]
        if kind == "stealth":
            pts.append((length * 0.7, 0))
    return m.transform(line_ops(pts, kind != "arrow"))
