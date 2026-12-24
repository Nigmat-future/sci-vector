"""Original vector miniatures. Each glyph lives in its owner's native group.

All glyphs work in a local 200 x 200 coordinate system. The same primitives are
available to Codex for new subjects through the component.paths contract.
"""

from __future__ import annotations

import hashlib
import math
import random
import re

from . import motifs
from .scene import Box, Layer, ellipse_ops, line_ops, mix, read_path
from .spec import Component

THEMES = {
    # paper, ink, secondary ink, accent, secondary accent, warm, lilac
    "estuary": ("FCFAF2", "132F35", "475E62", "057F72", "4380A4", "E47748", "896CA1"),
    "marine": ("F7FAFD", "132A49", "485F76", "2761BB", "1B979A", "C86638", "9068CF"),
    "umber": ("FCF6EC", "3F261F", "755449", "B04426", "2D837D", "DD9D31", "81628C"),
    "nocturne": ("0D222C", "F1F0E3", "A5C4C9", "5CE2C3", "78B5F0", "FBC06C", "DF9FBF"),
    "graphite": ("FFFFFF", "152029", "42545D", "374B5B", "527076", "62636A", "313740"),
    "herbarium": ("F5F7F0", "1E3029", "4D6559", "287457", "456792", "D46B49", "AD7751"),
}
NAMES = ("paper", "ink", "muted", "accent", "blue", "warm", "violet")


def palette(key, colors=None):
    if key not in THEMES:
        raise ValueError("Unknown theme. Choose from " + ", ".join(THEMES))
    p = dict(zip(NAMES, THEMES[key]))
    for k, v in (colors or {}).items():
        if k not in p or not re.fullmatch(r"#[0-9a-fA-F]{6}|[0-9a-fA-F]{6}", v):
            raise ValueError(f"Invalid palette entry {k!r}")
        p[k] = v.lstrip("#").upper()
    return p


def pigment(p, key):
    if key == "none":
        return None
    if key in p:
        return p[key]
    if re.fullmatch(r"#[0-9a-fA-F]{6}|[0-9a-fA-F]{6}", key):
        return key.lstrip("#").upper()
    raise ValueError(f"Unknown pigment {key!r}. Use a theme name or #RRGGBB.")


def auto_glyph(c):
    if c.paths:
        return "custom"
    if c.glyph != "auto":
        return c.glyph
    hint = (c.label + " " + c.note).lower()
    for key, words in [
        ("antibody", r"antibod|igg"),
        ("membrane", r"membrane|bilayer|receptor"),
        ("vesicle", r"vesicle|exosome|liposome"),
        ("tissue", r"tissue|biopsy|histolog"),
        ("rna", r"\brna\b|mrna|transcript|sequence"),
        ("dna", r"\bdna\b|genom"),
        ("cell", r"\bcell|nucleu"),
        ("protein", r"protein|protein fold|enzyme"),
        ("microscope", r"microscop|imaging"),
        ("cloud", r"embedding|cluster|projection|manifold"),
        ("matrix", r"matrix|heatmap|expression|feature|token"),
        ("network", r"network|fusion|connect|graph|learn"),
        ("stack", r"model|transformer|encoder|layers?|decoder|cohort"),
        ("document", r"paper|text|document|report|readout|review"),
        ("lens", r"select|filter|inspection|assess|search|verif"),
        ("sensor", r"sensor|camera|capture"),
        ("field", r"field|wave|signal|spectr|pulse"),
        ("volume", r"volume|lattice|3d|voxel"),
    ]:
        if re.search(words, hint):
            return key
    return {
        "input": "stack",
        "output": "document",
        "data": "matrix",
        "loss": "field",
        "operation": "lens",
        "module": "network",
        "other": "volume",
    }[c.kind]


class Artist:
    def __init__(self, layer: Layer, box: Box, pal, index=0):
        self.layer = layer
        self.scale = min(box.w, box.h) / 200
        self.x = box.cx - 100 * self.scale
        self.y = box.cy - 100 * self.scale
        self.p = pal
        self.ink = pal["ink"]
        self.bg = pal["paper"]
        self.dark = sum(int(self.bg[i : i + 2], 16) for i in (0, 2, 4)) < 360
        self.out = "0C202B" if self.dark else self.ink
        self.main = pal["accent"]
        self.blue = pal["blue"]
        self.orange = pal["warm"]
        self.lilac = pal["violet"]
        self.white = "FFFDF2"
        self.shades = [self.main, self.blue, self.orange, self.lilac]
        self.r = random.Random(
            int.from_bytes(hashlib.sha256(layer.id.encode()).digest()[:4], "little")
        )
        self.name = "Illustration"

    def point(self, x, y):
        return self.x + x * self.scale, self.y + y * self.scale

    def draw(self, ops, fill=None, line=None, width=1.5, opacity=1, name=None):
        self.layer.path(
            name or self.name,
            [(op[0], *[self.point(x, y) for x, y in op[1:]]) for op in ops],
            fill,
            line,
            width * self.scale,
            opacity,
        )

    def path(self, d, *args, **kwargs):
        self.draw(read_path(d), *args, **kwargs)

    def oval(
        self, x, y, rx, ry, fill=None, line=None, width=1.5, opacity=1, a=0, name=None
    ):
        self.draw(ellipse_ops(x, y, rx, ry, a), fill, line, width, opacity, name)

    def line(self, points, c=None, width=1.5, opacity=1, smooth=0, name=None):
        self.draw(
            line_ops(points, smooth=smooth), None, c or self.ink, width, opacity, name
        )

    def poly(self, points, c, line=None, width=1.5, opacity=1, smooth=0, name=None):
        self.draw(line_ops(points, True, smooth), c, line, width, opacity, name)

    def rect(self, x, y, w, h, c, line=None, width=1.5, opacity=1):
        self.poly(
            [(x, y), (x + w, y), (x + w, y + h), (x, y + h)], c, line, width, opacity
        )

    def organic(
        self,
        x,
        y,
        r,
        c,
        ratio=0.85,
        irregular=0.09,
        edge=1.6,
        texture=0,
        name="Cytoplasm",
    ):
        phase = self.r.random() * math.tau
        pts = []
        for i in range(28):
            t = i * math.tau / 28
            rr = r * (
                1
                + irregular
                * (
                    math.sin(t * 3 + phase)
                    + 0.54 * math.cos(t * 7 - phase)
                    + self.r.uniform(-0.13, 0.13)
                )
            )
            pts.append((x + rr * math.cos(t), y + rr * ratio * math.sin(t)))
        self.poly(pts, c, self.out, edge, smooth=0.89, name=name)
        shade = mix(self.out, c, 0.42)
        arc = pts[3:13]
        rim = arc + [
            (x + (u - x) * self.r.uniform(0.76, 0.90), y + (v - y) * 0.84)
            for u, v in arc[::-1]
        ]
        self.poly(rim, shade, opacity=0.29, smooth=0.8, name="Pigment pool")
        self.line(pts[15:20], self.white, edge * 0.95, 0.72, 0.88, "Edge light")
        if texture:
            for col in (self.white, shade):
                specks = []
                for i in range(texture):
                    a = self.r.uniform(0, math.tau)
                    d = r * math.sqrt(self.r.uniform(0.04, 0.62))
                    s = r * self.r.uniform(0.006, 0.024)
                    specks += ellipse_ops(
                        x + math.cos(a) * d, y + math.sin(a) * d * ratio, s, s * 0.72
                    )
                self.draw(specks, col, opacity=0.45, name="Pigment")

    def cell_body(self, x, y, r, c):
        self.organic(
            x,
            y,
            r,
            mix(c, self.white, 0.51),
            0.94,
            0.07,
            max(0.8, r * 0.028),
            int(r * 0.96),
        )
        self.organic(
            x - r * 0.12,
            y + r * 0.026,
            r * 0.48,
            mix(c, self.lilac, 0.30),
            0.96,
            0.095,
            1.18,
            int(r * 0.69),
            "Nucleus",
        )
        self.oval(
            x - r * 0.21,
            y - r * 0.05,
            0.12 * r,
            0.145 * r,
            mix(self.lilac, self.out, 0.48),
            a=0.35,
            name="Nucleolus",
        )
        for j in range(max(2, int(r / 13))):
            a = 2.8 + j * 5.3 / max(2, int(r / 13))
            u = x + math.cos(a) * r * 0.72
            v = y + math.sin(a) * r * 0.69
            self.oval(
                u,
                v,
                0.155 * r,
                0.066 * r,
                self.orange,
                self.out,
                0.87,
                a=a + 1.45,
                name="Organelle",
            )
            if r > 32:
                self.line(
                    [
                        (
                            u
                            + 0.043 * r * math.cos(a) * (-1) ** q
                            + 0.044 * r * (q - 2) * math.sin(a),
                            v
                            + 0.043 * r * math.sin(a) * (-1) ** q
                            - 0.044 * r * (q - 2) * math.cos(a),
                        )
                        for q in range(5)
                    ],
                    self.out,
                    0.71,
                    name="Cristae",
                )

    def cell(self):
        self.cell_body(100, 101, 77, self.main)

    def tissue(self):
        # A cut edge and a gently undulating apical surface.
        upper = [(11 + i * 11.8, 52 + 10 * math.sin(i / 2)) for i in range(16)]
        lower = [(x, y + 92 + 11 * math.sin(x / 42)) for x, y in upper]
        self.poly(
            upper + [(188, 133)] + lower[::-1],
            mix(self.orange, self.white, 0.48),
            self.out,
            2,
            name="Tissue section",
        )
        for j in range(8):
            pts = [(x, y + 5 * math.cos(x * 0.08 + j) + 2 * j) for x, y in lower]
            self.line(
                pts,
                mix(self.orange, self.out, self.r.uniform(0.06, 0.65)),
                1.3,
                0.8,
                0.8,
                "Fiber",
            )
        for row in range(3):
            for col in range(6 - (row % 2)):
                x = 25 + 29 * col + 14 * (row % 2)
                y = (
                    64
                    + row * 30
                    + 10 * math.sin((x - 11) / 23.6)
                    + row * 3.3 * math.sin(x / 42)
                )
                pigment = (self.main, self.orange, self.lilac)[row]
                self.organic(
                    x, y, 14.7, mix(pigment, self.white, 0.57), 1.09, 0.1, 0.9, 5
                )
                self.oval(
                    x - 2,
                    y + 1,
                    6.9,
                    7.7,
                    mix(pigment, self.out, 0.20),
                    self.out,
                    0.9,
                    a=self.r.random(),
                    name="Nucleus",
                )
                self.oval(x - 4, y - 1, 2.2, 2.6, self.white, opacity=0.52)
        for x, y in upper:
            self.line(
                [(x, y - 6), (x + 3, y - 12), (x - 1, y - 18)],
                self.main,
                2,
                0.85,
                1,
                "Surface",
            )

    def antibody(self):
        for angle in (-0.74, 0.74, math.pi):

            def pos(u, v, angle=angle):
                return 100 + u * math.cos(angle) + v * math.sin(
                    angle
                ), 104 + u * math.sin(angle) - v * math.cos(angle)

            self.line([pos(0, 0), pos(1, 17), pos(0, 34)], self.out, 15, name="Hinge")
            self.line(
                [pos(0, 0), pos(1, 17), pos(0, 34)], self.orange, 10, name="Hinge"
            )
            for sign in (-1, 1):
                for j in range(2):
                    u, v = pos(sign * (9 + j * 1.5), 32 + 33 * j)
                    c = (
                        (
                            self.orange
                            if sign == -1
                            else mix(self.orange, self.white, 0.30)
                        )
                        if angle != math.pi
                        else self.main
                    )
                    self.oval(
                        u,
                        v,
                        10.5,
                        18.8,
                        c,
                        self.out,
                        1.6,
                        a=angle - 0.055 * sign,
                        name="Immunoglobulin domain",
                    )
                    self.oval(
                        u - 2.8,
                        v - 2.2,
                        4.5,
                        13.5,
                        self.white,
                        opacity=0.31,
                        a=angle - 0.055 * sign,
                        name="Domain wash",
                    )
                    self.oval(u + 3, v + 5, 2, 1.5, self.out, opacity=0.28)
        self.line([(95, 105), (105, 103)], self.out, 2, name="Disulfide bridge")

    def membrane(self):
        def y(x):
            return 112 + 12 * math.sin((x - 28) / 28)

        m = [(12 + i * 11, y(12 + i * 11)) for i in range(17)]
        self.poly(
            [(u, v - 19) for u, v in m] + [(u, v + 19) for u, v in m[::-1]],
            mix(self.blue, self.out, 0.40),
            name="Membrane core",
        )
        for sign in (-1, 1):
            for x, h in m:
                for dx in (-2, 2):
                    self.line(
                        [
                            (x + dx, h + sign * 19),
                            (x + dx - 2, h + sign * 12),
                            (x + dx, h + sign * 8),
                            (x + dx + 1, h),
                        ],
                        mix(self.blue, self.white, 0.7),
                        1.5,
                        smooth=0.45,
                        name="Lipid tail",
                    )
                self.oval(
                    x,
                    h + 21 * sign,
                    5.8,
                    5.5,
                    mix(self.main, self.white, 0.23),
                    self.out,
                    1,
                    name="Lipid head",
                )
                self.oval(x - 1, h + 21 * sign - 1, 2, 1.5, self.white, opacity=0.54)
        for x in (52, 141):
            h = y(x)
            for side in (-1, 1):
                path = [
                    (x + side * 9, h + 42),
                    (x + side * 4, h + 16),
                    (x + side * 4, h - 20),
                    (x + side * 11, h - 55),
                ]
                self.line(path, self.out, 10, smooth=1, name="Receptor")
                self.line(path, self.lilac, 7, smooth=1, name="Receptor")
                self.organic(
                    x + side * 11,
                    h - 51,
                    11,
                    mix(self.lilac, self.white, 0.28),
                    1.49,
                    0.11,
                    1.3,
                    6,
                    "Receptor head",
                )
        self.organic(141, y(141) - 74, 12, self.orange, 0.83, 0.15, 1.5, 15, "Ligand")

    def vesicle(self):
        self.oval(
            100,
            100,
            78,
            78,
            mix(self.main, self.out, 0.32),
            self.out,
            1.5,
            name="Bilayer",
        )
        self.oval(
            100,
            100,
            55,
            55,
            mix(self.orange, self.white, 0.69),
            self.out,
            1.6,
            name="Lumen",
        )
        for i in range(40):
            a = math.tau * i / 40

            def q(t, d=0, a=a):
                return (
                    100 + t * math.cos(a) - d * math.sin(a),
                    100 + t * math.sin(a) + d * math.cos(a),
                )

            for sign, r in ((1, 77), (-1, 56)):
                for d in (-1.7, 1.7):
                    self.line(
                        [q(r, d), q(r - 6 * sign, d * 0.4), q(r - 11 * sign, d + 1)],
                        mix(self.main, self.white, 0.74),
                        1.24,
                        name="Lipid tail",
                    )
                self.oval(
                    *q(r),
                    5.5 if sign < 0 else 6,
                    6.35,
                    mix(self.main, self.white, 0.21 if i % 2 else 0.43),
                    self.out,
                    1.1,
                    a=a,
                    name="Lipid head",
                )
                self.oval(*q(r + 1, -1), 1.55, 1.7, self.white, opacity=0.5)
        self.rna_chain(100, 100, 0.53)
        for angle in (-0.94, 2.22, 3.89):
            self.oval(
                100 + 67 * math.cos(angle),
                100 + 67 * math.sin(angle),
                22,
                8,
                self.lilac,
                self.out,
                1.9,
                a=angle,
                name="Receptor",
            )
            self.organic(
                100 + 86 * math.cos(angle),
                100 + 86 * math.sin(angle),
                9.6,
                self.orange,
                0.97,
                0.15,
                1.4,
                4,
                "Receptor head",
            )

    def rna_chain(self, x, y, sc):
        p = [
            (
                x + sc * (t - 80),
                y + sc * (32 * math.sin(t / 17) + 13 * math.cos(t / 10)),
            )
            for t in range(0, 161, 4)
        ]
        for i in range(1, len(p) - 1, 2):
            u, v = p[i]
            a = (
                math.atan2(p[i + 1][1] - p[i - 1][1], p[i + 1][0] - p[i - 1][0])
                - 0.5 * math.pi
            )
            end = u + math.cos(a) * sc * 21, v + math.sin(a) * sc * 21
            self.line([(u, v), end], self.out, 6 * sc, name="Base")
            self.line([(u, v), end], self.shades[i // 2 % 4], 3.3 * sc, name="Base")
        self.line(p, self.out, 10 * sc, smooth=1, name="Backbone")
        self.line(p, self.orange, 5.5 * sc, smooth=1, name="Backbone")

    def rna(self):
        self.rna_chain(100, 107, 1)

    def dna(self):
        for side in (-1, 1):
            for n in range(4):
                seq = []
                for i in range(17):
                    t = n * math.pi + i * math.pi / 16
                    x = 16 + 168 * t / (4 * math.pi)
                    a = math.sin(t) * 37
                    seq.append((x, 100 + side * a))
                    if side == 1 and i % 3 == 2:
                        self.line(
                            [(x, 100 - a), (x, 100 + a)],
                            mix(self.main, self.blue, i / 16),
                            3.2,
                            name="Base pair",
                        )
                self.line(seq, self.out, 11, smooth=0.9, name="Double helix")
                self.line(
                    seq,
                    self.orange if side > 0 else self.main,
                    7,
                    smooth=0.9,
                    name="Double helix",
                )

    def protein(self):
        for i in range(22):
            a = i * 2.4
            r = math.sqrt(i) * 13
            x = 100 + r * math.cos(a)
            y = 100 + r * math.sin(a) * 0.89
            self.organic(
                x,
                y,
                self.r.uniform(16, 28),
                mix(self.main, self.blue, self.r.random()),
                self.r.uniform(0.66, 1.12),
                0.14,
                1.25,
                18,
                "Fold",
            )
        self.organic(112, 91, 19, self.orange, 1.06, 0.19, 1.4, 16, "Binding site")

    def microscope(self):
        self.path("M104 64 C183 61 185 151 125 157 L88 157", None, self.out, 22)
        self.path("M104 64 C183 61 185 151 125 157 L88 157", None, self.blue, 16)
        self.poly(
            [(56, 146), (130, 146), (159, 174), (36, 174)],
            mix(self.blue, self.white, 0.31),
            self.out,
            2,
        )
        self.rect(30, 171, 138, 9, self.main, self.out)
        self.rect(44, 119, 84, 9, self.main, self.out)
        self.rect(45, 111, 75, 6, mix(self.blue, self.white, 0.77), self.out)
        self.oval(78, 110, 11, 3, self.orange, self.out, 1)
        self.line([(71, 116), (124, 25)], self.out, 17)
        self.line([(71, 116), (124, 25)], mix(self.blue, self.white, 0.5), 12)
        self.line([(79, 98), (112, 43)], self.out, 34)
        self.line([(79, 98), (112, 43)], self.main, 29)
        self.line([(80, 94), (107, 46)], self.white, 5, 0.4)
        self.line([(114, 21), (134, 33)], self.out, 9)
        self.oval(127, 72, 15, 15, self.orange, self.out, 2)
        self.oval(127, 72, 8, 8, mix(self.orange, self.white, 0.44), self.out, 1)

    def matrix(self):
        n = 9
        for i in range(n):
            for j in range(n):
                x, y = 34 + j * 16, 29 + i * 16
                val = (
                    self.r.uniform(-0.32, 0.23)
                    + 0.45 * math.sin(i * 1.32 + j / 3)
                    + 0.32 * math.cos(j * 0.89 - i / 4)
                )
                c = mix(
                    self.bg,
                    self.orange if val > 0 else self.main,
                    min(abs(val) + 0.12, 1),
                )
                self.rect(x, y, 14, 14, c)
        for j in range(3):
            self.rect(22, 29 + j * 48, 7, 46, self.shades[j])
            self.rect(34 + j * 48, 17, 46, 7, self.shades[j])

    def cloud(self):
        for i, (x, y, s, a) in enumerate(
            [
                (50, 109, 38, -0.63),
                (120, 58, 43, 0.26),
                (139, 138, 39, -0.76),
                (69, 157, 21, 0.11),
            ]
        ):
            c = self.shades[i]
            op = []
            for j in range(63):
                t = self.r.uniform(0, math.tau)
                r = math.sqrt(self.r.random()) * s
                u = r * math.cos(t)
                v = r * 0.63 * math.sin(t) + 0.006 * u * u
                xx = x + u * math.cos(a) - v * math.sin(a)
                yy = y + u * math.sin(a) + v * math.cos(a)
                op += ellipse_ops(xx, yy, 2.55, 2.55)
            self.draw(op, c, None, opacity=0.95, name="Illustrative cluster")

    def network(self):
        prev = []
        for i, n in enumerate((4, 6, 5, 3)):
            ys = [100 + (j - (n - 1) / 2) * 28 for j in range(n)]
            x = 23 + i * 51
            for py in prev:
                for y in ys:
                    if abs(py - y) < 87:
                        self.line(
                            [(x - 51, py), (x, y)], self.blue, 1.18, 0.52, name="Link"
                        )
            prev = ys
        for i, n in enumerate((4, 6, 5, 3)):
            for j in range(n):
                x, y = 23 + i * 51, 100 + (j - (n - 1) / 2) * 28
                self.oval(
                    x,
                    y,
                    9.8,
                    9.8,
                    mix(self.shades[i], self.white, (j % 3) * 0.13),
                    self.out,
                    1.5,
                    name="Unit",
                )
                self.oval(x - 2.7, y - 2.7, 3.4, 3, self.white, opacity=0.48)

    def stack(self):
        for j in range(3):
            y = 125 - j * 34
            c = (self.blue, self.main, self.orange)[j]
            face = [(17, y), (100, y - 35), (183, y), (100, y + 35)]
            self.poly(
                [face[0], face[3], face[2], (183, y + 11), (100, y + 46), (17, y + 11)],
                mix(c, self.out, 0.24),
                self.out,
                1.6,
            )
            self.poly(face, mix(c, self.white, 0.38), self.out, 1.6)
            self.line([(100, y + 35), (100, y + 45)], self.out, 1.4)
            for k in range(1, 5):
                dx = 83 * k / 5
                dy = 35 * k / 5
                self.line([(17 + dx, y - dy), (100 + dx, y + 35 - dy)], c, 1.75)
                self.line([(17 + dx, y + dy), (100 + dx, y - 35 + dy)], c, 1.75)

    def document(self):
        for i in range(3):
            x, y = 60 - 15 * i, 18 + i * 10
            c = [self.blue, self.main, self.white][i]
            self.poly(
                [
                    (x, y),
                    (x + 86, y),
                    (x + 103, y + 17),
                    (x + 103, y + 141),
                    (x, y + 141),
                ],
                c,
                self.out,
                1.8,
            )
            self.poly(
                [(x + 86, y), (x + 86, y + 17), (x + 103, y + 17)],
                mix(c, self.out, 0.18),
                self.out,
            )
        self.rect(42, 55, 55, 8, self.main)
        for y, w in [
            (73, 76),
            (80, 69),
            (87, 73),
            (140, 72),
            (147, 76),
            (154, 56),
            (161, 69),
        ]:
            self.line([(42, y), (42 + w, y)], self.out, 2)
        self.poly(
            [(42, 130), (42, 116), (57, 103), (78, 120), (94, 97), (119, 130)],
            self.blue,
        )
        self.oval(65, 100, 6, 6, self.orange)

    def lens(self):
        for j in range(4):
            y = 61 + j * 24
            for i in range(6):
                x = 21 + i * 24
                self.oval(x, y, 6.7, 6.7, mix(self.blue, self.bg, 0.62))
        self.line([(123, 119), (177, 173)], self.out, 21)
        self.line([(123, 119), (177, 173)], self.main, 15)
        self.oval(86, 85, 60, 60, mix(self.blue, self.bg, 0.15), self.out, 3)
        self.oval(86, 85, 52, 52, mix(self.main, self.white, 0.84), self.out, 1.6)
        for j in range(-1, 2):
            for i in range(-1, 2):
                self.oval(
                    86 + i * 24,
                    85 + j * 24,
                    7.5,
                    7.5,
                    self.orange if i == j == 0 else self.main,
                    self.out,
                    1,
                )
        self.path("M49 68 Q57 47 79 44", None, self.white, 6, 0.69)

    def field(self):
        for i in range(17):
            pts = []
            for j in range(35):
                t = j / 34
                a = math.sin(math.pi * t) ** 1.2
                pts.append(
                    (
                        13 + 174 * t,
                        47
                        + i * 6.3
                        + 27 * a * math.sin(11 * t + i * 0.20)
                        + 12 * a * math.cos(5 * t + i * 0.42),
                    )
                )
            self.line(pts, mix(self.main, self.blue, i / 16), 2.1, 0.9, 1)
        pts = [
            (13 + j * 4.35, 100 + math.sin(j * 0.47) * math.sin(j * math.pi / 40) * 59)
            for j in range(41)
        ]
        self.line(pts, self.bg, 8, smooth=1)
        self.line(pts, self.orange, 4, smooth=1)

    def volume(self):
        for z in range(3):
            for j in range(3):
                for i in range(3):
                    if z == 2 and i == 1 and j > 0:
                        continue
                    x = 100 + (i - j) * 27
                    y = 91 + (i + j) * 13 - z * 30
                    c = self.shades[(z + (i + j) % 2) % 4]
                    self.poly(
                        [(x - 24, y), (x, y + 11), (x, y + 39), (x - 24, y + 27)],
                        mix(c, self.out, 0.12),
                        self.out,
                        1,
                    )
                    self.poly(
                        [(x + 24, y), (x, y + 11), (x, y + 39), (x + 24, y + 27)],
                        mix(c, self.out, 0.35),
                        self.out,
                        1,
                    )
                    self.poly(
                        [(x, y - 11), (x + 24, y), (x, y + 11), (x - 24, y)],
                        mix(c, self.white, 0.44),
                        self.out,
                        1,
                    )

    def sensor(self):
        self.poly(
            [
                (20, 58),
                (60, 58),
                (72, 40),
                (124, 40),
                (137, 58),
                (180, 58),
                (180, 160),
                (20, 160),
            ],
            self.blue,
            self.out,
            2,
        )
        self.rect(23, 80, 154, 72, mix(self.out, self.blue, 0.38))
        self.rect(141, 64, 26, 10, self.orange, self.out)
        for r, c in [
            (44, self.white),
            (38, self.out),
            (32, self.main),
            (23, self.blue),
            (16, self.out),
        ]:
            self.oval(97, 108, r, r, c, self.out, 1.2)
        self.oval(88, 96, 8, 6, self.white, opacity=0.72)
        self.oval(114, 127, 4, 4, self.white, opacity=0.64)

    def custom(self, paths):
        for item in paths:
            self.draw(
                read_path(item.d),
                pigment(self.p, item.fill),
                pigment(self.p, item.line),
                item.width,
                item.opacity,
                name="Custom path",
            )


_LEGACY_GLYPHS = (
    "cell",
    "tissue",
    "vesicle",
    "antibody",
    "membrane",
    "rna",
    "dna",
    "protein",
    "microscope",
    "matrix",
    "cloud",
    "network",
    "stack",
    "document",
    "lens",
    "field",
    "volume",
    "sensor",
    "immunoglobulin",
    "globule",
    "custom",
    "none",
)
GLYPHS = _LEGACY_GLYPHS + tuple(
    item["id"] for item in motifs.catalog() if item["id"] not in _LEGACY_GLYPHS
)


# Older drawings that float free. Copies of these may face any way.
_LOOSE = {"cell", "vesicle", "antibody", "protein", "immunoglobulin", "globule"}


def illustrate(c: Component, layer: Layer, box: Box, pal: dict):
    key = auto_glyph(c)
    if key not in GLYPHS:
        raise ValueError(
            f"{c.id}: unknown glyph {key!r}. Choose one of {', '.join(GLYPHS)}"
        )
    if key == "none":
        return
    if key not in _LEGACY_GLYPHS:
        motifs.draw(
            layer,
            key,
            box,
            style=c.glyph_style,
            color=c.glyph_color,
            detail=c.glyph_detail,
            seed=c.glyph_seed,
            angle=c.glyph_angle,
            count=c.glyph_count,
        )
        return

    def once(layer, box, turn=0, seed=0):
        a = Artist(layer, box, pal)
        a.name = key.capitalize()
        if key == "custom":
            a.custom(c.paths)
        elif key in ("immunoglobulin", "globule"):
            from .sculpt import paint

            paint(a, key)
        else:
            getattr(a, key)()

    if not c.glyph_angle and c.glyph_count == 1:
        once(layer, box)
        return
    from .motifs._arrange import arrange

    arrange(
        layer,
        box,
        once,
        angle=c.glyph_angle,
        count=c.glyph_count,
        seed=c.glyph_seed,
        loose=key in _LOOSE,
    )
