"""A small path and live-text scene shared by all output formats."""

from __future__ import annotations

import math
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from fontTools.pens.basePen import BasePen
from fontTools.svgLib.path import parse_path
from PIL import ImageFont

from .jobs import checked


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    w: float
    h: float

    @property
    def right(self):
        return self.x + self.w

    @property
    def bottom(self):
        return self.y + self.h

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2

    @property
    def center(self):
        return self.cx, self.cy

    def grow(self, amount):
        return Box(
            self.x - amount, self.y - amount, self.w + 2 * amount, self.h + 2 * amount
        )

    def overlap(self, other):
        return max(0, min(self.right, other.right) - max(self.x, other.x)) * max(
            0, min(self.bottom, other.bottom) - max(self.y, other.y)
        )

    def contains(self, p, pad=0):
        return (
            self.x - pad <= p[0] <= self.right + pad
            and self.y - pad <= p[1] <= self.bottom + pad
        )

    def outside(self, other, tolerance=0):
        return not (
            other.contains((self.x, self.y), tolerance)
            and other.contains((self.right, self.bottom), tolerance)
        )

    def coords(self):
        return [round(v, 3) for v in (self.x, self.y, self.w, self.h)]

    def on_border(self, toward):
        dx, dy = toward[0] - self.cx, toward[1] - self.cy
        k = max(abs(dx) / (self.w / 2), abs(dy) / (self.h / 2), 1e-9)
        return self.cx + dx / k, self.cy + dy / k


def union(boxes: Iterable[Box]) -> Box:
    items = list(boxes)
    x = min(b.x for b in items)
    y = min(b.y for b in items)
    return Box(x, y, max(b.right for b in items) - x, max(b.bottom for b in items) - y)


def mix(a: str, b: str, k: float) -> str:
    k = max(0, min(k, 1))
    return "".join(
        f"{round(int(a[i : i + 2], 16) * (1 - k) + int(b[i : i + 2], 16) * k):02X}"
        for i in (0, 2, 4)
    )


CJK = re.compile(r"[\u3000-\u30ff\u3400-\u9fff\uf900-\ufaff\uff00-\uffef]")


@lru_cache(maxsize=8)
def typeface(family="sans", bold=False):
    # Prefer installed fonts shared by desktop PowerPoint and resvg.
    base = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    linux = Path("/usr/share/fonts/truetype")
    # Debian and Ubuntu renamed the folder between releases of the package.
    liberation = ("liberation2", "liberation")
    apple = Path("/System/Library/Fonts/Supplemental")
    if family == "cjk":
        options = [
            base / ("msyhbd.ttc" if bold else "msyh.ttc"),
            Path("/System/Library/Fonts/PingFang.ttc"),
            Path("/usr/share/fonts/opentype/noto")
            / ("NotoSansCJK-Bold.ttc" if bold else "NotoSansCJK-Regular.ttc"),
        ]
    elif family == "serif":
        options = [
            base / ("georgiab.ttf" if bold else "georgia.ttf"),
            apple / ("Georgia Bold.ttf" if bold else "Georgia.ttf"),
            *(
                linux
                / folder
                / (
                    "LiberationSerif-Bold.ttf"
                    if bold
                    else "LiberationSerif-Regular.ttf"
                )
                for folder in liberation
            ),
            linux / "dejavu" / ("DejaVuSerif-Bold.ttf" if bold else "DejaVuSerif.ttf"),
        ]
    else:
        options = [
            base / ("arialbd.ttf" if bold else "arial.ttf"),
            apple / ("Arial Bold.ttf" if bold else "Arial.ttf"),
            *(
                linux
                / folder
                / ("LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf")
                for folder in liberation
            ),
            linux / "dejavu" / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),
        ]
    if family == "cjk" and os.getenv("SCIVECTOR_CJK_FONT"):
        options.insert(0, Path(os.environ["SCIVECTOR_CJK_FONT"]))
    for file in options:
        if file.is_file():
            font = ImageFont.truetype(str(file), 128)
            return str(file), font.getname()[0], font
    raise ValueError(
        f"No usable local {family} font. Install Arial/Georgia, DejaVu, or a CJK font as appropriate."
    )


def font_for(text, family, bold):
    return typeface("cjk" if CJK.search(text) else family, bold)


def measure(text, size, family="sans", bold=False):
    return font_for(text, family, bold)[2].getlength(text) * size / 128


def wrap(text, width, size, family="sans", bold=False):
    """Preserve words and split CJK by character. Never ellipsize or drop content."""
    lines = []
    for para in text.splitlines():
        current = ""
        for part in re.findall(
            r"[\u3000-\u30ff\u3400-\u9fff\uf900-\ufaff\uff00-\uffef]|\s+|[^\s\u3000-\u30ff\u3400-\u9fff\uf900-\ufaff\uff00-\uffef]+",
            para,
        ):
            if (
                current
                and measure((current + part).rstrip(), size, family, bold) > width
            ):
                lines.append(current.rstrip())
                current = ""
            if current or part.strip():
                current += part
        if current.strip():
            lines.append(current.strip())
    return lines


def fit(text, width, height, size, minimum, family="sans", bold=False, leading=1.16):
    while True:
        lines = wrap(text, width, size, family, bold)
        if size <= minimum or (
            len(lines) * size * leading <= height
            and all(measure(t, size, family, bold) <= width for t in lines)
        ):
            return lines, size
        size = max(minimum, size - 1)


def _box_for(ops):
    # Include every control point. Avoid transposing large contours twice.
    x = y = math.inf
    r = b = -math.inf
    for op in ops:
        for u, v in op[1:]:
            if not (-1e6 <= u <= 1e6 and -1e6 <= v <= 1e6):
                raise ValueError("Non-finite or unbounded path.")
            # Four min/max calls per point dominate dense illustrations.
            x, r = (u if u < x else x), (u if u > r else r)  # noqa: FURB136
            y, b = (v if v < y else y), (v if v > b else b)  # noqa: FURB136
    if x == math.inf:
        raise ValueError("A path must have coordinates.")
    return Box(x, y, max(0.001, r - x), max(0.001, b - y))


class Pen(BasePen):
    """Convert standard SVG path commands, including arcs, to editable cubic segments."""

    def __init__(self):
        super().__init__(None)
        self.ops = []

    def _moveTo(self, p):
        self.ops.append(("M", p))

    def _lineTo(self, p):
        self.ops.append(("L", p))

    def _curveToOne(self, p, q, r):
        self.ops.append(("C", p, q, r))

    def _closePath(self):
        self.ops.append(("Z",))

    def _endPath(self):
        pass


def read_path(d):
    pen = Pen()
    try:
        parse_path(d, pen)
    except (TypeError, AssertionError, IndexError, ValueError, ZeroDivisionError) as e:
        raise ValueError(f"Invalid SVG path {d[:42]!r}") from e
    if not any(c[0] in ("L", "C") for c in pen.ops):
        raise ValueError("Path has no stroke or area.")
    _box_for(pen.ops)
    return pen.ops


def line_ops(points, closed=False, smooth: float = 0):
    p = list(points)
    if len(p) < 2:
        raise ValueError("Need at least two points")
    ops = [("M", p[0])]
    if smooth:
        for i in range(len(p) if closed else len(p) - 1):
            a = p[i - 1] if closed or i else p[0]
            b = p[i]
            c = p[(i + 1) % len(p)]
            d = p[(i + 2) % len(p)] if closed or i + 2 < len(p) else p[-1]
            u = (b[0] + (c[0] - a[0]) * smooth / 6, b[1] + (c[1] - a[1]) * smooth / 6)
            v = (c[0] - (d[0] - b[0]) * smooth / 6, c[1] - (d[1] - b[1]) * smooth / 6)
            ops.append(("C", u, v, c))
    else:
        ops.extend(("L", pt) for pt in p[1:])
    if closed:
        ops.append(("Z",))
    return ops


def ellipse_ops(x, y, rx, ry, a: float = 0):
    k = 0.55228474983
    cs, sn = math.cos(a), math.sin(a)

    def q(u, v):
        return x + u * rx * cs - v * ry * sn, y + u * rx * sn + v * ry * cs

    return [
        ("M", q(1, 0)),
        ("C", q(1, k), q(k, 1), q(0, 1)),
        ("C", q(-k, 1), q(-1, k), q(-1, 0)),
        ("C", q(-1, -k), q(-k, -1), q(0, -1)),
        ("C", q(k, -1), q(1, -k), q(1, 0)),
        ("Z",),
    ]


def coord(v):
    return f"{v:.3f}".rstrip("0").rstrip(".") or "0"


def d_path(ops):
    # The common commands carry exactly one or three points. Avoid creating
    # a slice and an inner generator for every command in a compound path.
    def point(p):
        return coord(p[0]) + " " + coord(p[1])

    parts = []
    for op in checked(ops, 4096):
        if len(op) == 4:
            parts.append(op[0] + point(op[1]) + " " + point(op[2]) + " " + point(op[3]))
        elif len(op) == 2:
            parts.append(op[0] + point(op[1]))
        else:
            parts.append(op[0] + " ".join(map(point, op[1:])))
    return " ".join(parts)


@dataclass
class Mark:
    name: str
    box: Box
    fill: str | None
    stroke: str | None = None
    width: float = 1
    opacity: float = 1
    ops: list = field(default_factory=list)
    text: str = ""
    size: float = 0
    family: str = "sans"
    bold: bool = False
    owner: str = ""


@dataclass
class Layer:
    id: str
    role: str
    label: str
    frame: Box
    owner: str = ""
    source: str = ""
    target: str = ""
    marks: list[Mark] = field(default_factory=list)
    plane: int = 0

    def rotate_art(self, center, angle, alpha):
        if angle == 0 and alpha == 1:
            return
        a = math.radians(angle)
        cs, sn = math.cos(a), math.sin(a)
        x, y = center

        def apply(u, v):
            return x + (u - x) * cs - (v - y) * sn, y + (u - x) * sn + (v - y) * cs

        for m in self.marks:
            if m.text:
                continue
            m.opacity *= alpha
            if angle:
                m.ops = [(op[0], *(apply(*point) for point in op[1:])) for op in m.ops]
                m.box = _box_for(m.ops)

    @property
    def bounds(self):
        return union(m.box for m in self.marks)

    def path(
        self, name, ops, fill=None, stroke=None, width: float = 1, opacity: float = 1
    ):
        if not fill and not stroke:
            raise ValueError(f"{name} must be visible.")
        self.marks.append(Mark(name, _box_for(ops), fill, stroke, width, opacity, ops))

    def line(
        self,
        points,
        color,
        width: float = 1,
        opacity: float = 1,
        smooth: float = 0,
        name="Line",
    ):
        self.path(name, line_ops(points, smooth=smooth), None, color, width, opacity)

    def rect(self, b, color, opacity: float = 1, name="Ground"):
        self.path(
            name,
            line_ops(
                [(b.x, b.y), (b.right, b.y), (b.right, b.bottom), (b.x, b.bottom)], True
            ),
            color,
            opacity=opacity,
        )

    def oval(
        self,
        x,
        y,
        rx,
        ry,
        fill,
        stroke=None,
        width: float = 1,
        opacity: float = 1,
        a: float = 0,
        name="Ellipse",
    ):
        self.path(name, ellipse_ops(x, y, rx, ry, a), fill, stroke, width, opacity)

    def text(
        self,
        txt,
        x,
        cy,
        size,
        color,
        bold=False,
        family="sans",
        align="center",
        name="Label",
    ):
        if not txt:
            return
        family = "cjk" if CJK.search(txt) else family
        width = measure(txt, size, family, bold)
        left = {"left": x, "right": x - width, "center": x - width / 2}[align]
        self.marks.append(
            Mark(
                name,
                Box(left, cy - size * 0.54, width, size * 1.08),
                color,
                text=txt,
                size=size,
                family=family,
                bold=bold,
                owner=self.id,
            )
        )

    def paragraph(
        self,
        lines,
        x,
        y,
        size,
        color,
        bold=False,
        family="sans",
        align="center",
        name="Label",
        leading=1.16,
    ):
        for j, t in enumerate(lines):
            self.text(
                t,
                x,
                y + size * leading * (j + 0.5),
                size,
                color,
                bold,
                family,
                align,
                name,
            )
        return y + size * leading * len(lines)


@dataclass
class Scene:
    w: int
    h: int
    title: str
    poster: bool = False
    layers: list[Layer] = field(default_factory=list)

    def layer(self, key, role, label, box=None, **attrs):
        item = Layer(key, role, label, box or Box(0, 0, self.w, self.h), **attrs)
        self.layers.append(item)
        return item

    def get(self, key):
        return next(a for a in self.layers if a.id == key)
