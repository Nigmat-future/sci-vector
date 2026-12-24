"""Conventional physics symbols. No measured values or simulated trajectories."""

from __future__ import annotations

import math

from ._brush import (
    BLUE,
    CORAL,
    GOLD,
    STEEL,
    WHITE,
    arc,
    oval,
    shade,
    tint,
    transform,
)


def atom(p):
    # Conventional atom emblem. The three far arcs pass behind the cluster.
    orbits = [(-14, 29), (46, 206), (106, 14)]
    for tilt, _ in orbits:
        p.stroke(
            arc(100, 100, 86, 29, 180, 360, tilt),
            shade(p.light, 0.23),
            2.14,
            "Orbital, far side",
        )
    for i, (x, y) in enumerate(
        ((91, 83), (111, 84), (80, 102), (120, 102), (94, 117), (111, 114), (100, 99))
    ):
        c = CORAL if i % 2 else p.base
        p.body(oval(x, y, 11.8, 11.8), c, "Nucleon", 1.4)
        p.accent(
            transform("M-11 -1 C-6 9 8 6 11 -3 C13 12 -9 18 -11 -1Z", x, y),
            shade(c, 0.68),
            0.59,
            "Nucleon shadow",
        )
        p.shine(arc(x, y, 8.4, 8.4, 191, 265), 1.85, 0.79)
        if p.detail == 3:
            p.stroke(
                arc(x, y, 8.6, 8.6, 12, 89),
                shade(c, 0.55),
                1.34,
                "Nucleon contour",
                0.71,
            )
    for tilt, _ in orbits:
        p.stroke(arc(100, 100, 86, 29, 0, 180, tilt), p.deep, 3.3, "Orbital, near side")
        p.shine(arc(100, 100, 86, 29, 4, 171, tilt), 0.91, 0.58)
    for tilt, position in orbits:
        t, a = math.radians(position), math.radians(tilt)
        u, v = 86 * math.cos(t), 29 * math.sin(t)
        x = 100 + u * math.cos(a) - v * math.sin(a)
        y = 100 + u * math.sin(a) + v * math.cos(a)
        p.bead(x, y, 8.6, GOLD, "Electron", 1.6)
        if p.detail >= 2:
            p.stroke(
                p.level([(x - 3.6, y + 0.6), (x + 3.6, y + 0.6)], x, y),
                p.ink,
                1.68,
                "Negative charge",
            )


def magnet(p):
    # Field lines leave the north pole and return to the south pole. Each
    # arrow is tangent to its line, in the same direction on both sides.
    for sign in (-1, 1):
        for i in range(5):
            if (p.detail == 1 and i % 2) or (p.detail == 2 and i == 3):
                continue
            y, start = 100 + sign * (36 + i * 12), 100 + sign * (17 - i * 3.7)
            x, shoulder = 32 - 7 * i, 100 + sign * (25 - i * 3.5)
            d = (
                f"M40 {start} C{x} {shoulder} {x} {y} 100 {y} "
                f"C{200 - x} {y} {200 - x} {shoulder} 160 {start}"
            )
            field = shade(BLUE, 0.44)
            p.stroke(d, field, 1.89, "Magnetic field line", 0.91)
            p.solid(
                [(105, y), (95, y - 3.58), (97, y), (95, y + 3.58)],
                field,
                "Field direction",
            )
    p.body("M38 79 L162 79 L162 121 L38 121Z", p.base, "North pole", 1.82)
    p.body("M100 79 L162 79 L162 121 L100 121Z", BLUE, "South pole", 1.82)
    p.accent("M39 113 L161 113 L161 120 L39 120Z", p.ink, 0.28, "Lower bevel")
    p.shine("M42 83 L96 83 M104 83 L158 83", 2.31)
    # Engraved pole labels stay native paths, including in monochrome art.
    p.stroke(
        p.level("M61 109 L61 90 L76 109 L76 90", 68.5, 99.5),
        WHITE,
        3.66,
        "North designation",
    )
    p.stroke(
        p.level(
            "M138 93 C133 87 122 90 124 96 C125 100 137 98 138 104 "
            "C138 111 126 112 123 106",
            130.5,
            99.5,
        ),
        WHITE,
        3.66,
        "South designation",
    )
    if p.detail == 3:
        p.stroke("M41 115 L97 115 M103 115 L159 115", p.ink, 1.02, "Edge bevel", 0.67)
        p.hatch(
            [(40, 120), (80, 120), (120, 120), (159, 120)],
            [(42, 116), (82, 116), (122, 116), (161, 116)],
            44,
        )


def prism(p):
    p.body(
        "M21 145 L84 25 L104 35 L167 155 L41 155Z",
        tint(p.base, 0.67),
        "Glass prism",
        2.12,
    )
    p.shape("M21 145 L147 145 L167 155 L41 155Z", p.light, "Prism base", 1.31)
    p.shape("M84 25 L104 35 L167 155 L147 145Z", p.base, "Side face", 1.53)
    p.body("M21 145 L84 25 L147 145Z", tint(p.base, 0.85), "Refracting face", 1.82)
    p.accent(
        "M32 141 L84 40 L89 53 L44 141Z M54 141 L94 63 L97 70 L61 141Z",
        WHITE,
        0.93,
        "Glass reflection",
    )
    p.shine("M95 36 L103 40 L161 149 M41 148 L141 148", 2.15)

    # Intersect every boundary of the fan with the same two faces. This
    # keeps the colour bands contiguous. The spread is exaggerated for print.
    def rays(t):
        entry_y, exit_y = 87 + 5 * t, 88 + 11 * t
        return (
            (84 - (entry_y - 25) * 63 / 120, entry_y),
            (84 + (exit_y - 25) * 63 / 120, exit_y),
            (192, 109 + 49 * t),
        )

    entry = rays(0.5)[0]
    p.tube([(9, 100.5), entry], WHITE, 5.4, "Incident beam", 1.1)
    colors = ("CD4534", "E58332", "E8B640", "51945B", "308BA2", "4767A0", "705194")
    if p.style != "ink":
        first, last = rays(0), rays(1)
        p.solid([*first, *last[::-1]], WHITE, "Beam ground")
    for i, c in enumerate(colors):
        a, b, d = rays(i / len(colors))
        e, f, g = rays((i + 1) / len(colors))
        if p.style == "ink":
            if not i % 2:
                p.stroke(rays((i + 0.5) / len(colors)), p.ink, 1.03, "Dispersed ray")
        else:
            p.solid([a, b, f, e], c, "Refracted ray")
            p.solid([b, d, g, f], c, "Spectral band")
    if p.detail >= 2:
        p.stroke(
            "M32 80 L38 83 M43 85.5 L47 87.5 M55 91.5 L59 93.5 M64 96 L70 99 "
            "M101 104 L106 101.4 M111 98.8 L116 96.2 M124 92 L129 89.4 M134 86.8 L139 84.2",
            p.deep,
            1.12,
            "Surface normals",
        )
    if p.detail == 3:
        p.stroke(
            "M34 94 Q32 89 35 82 M68 90 Q68 94 66 97 M106 92 Q106 96 108 99 "
            "M135 86 Q138 92 135 98",
            p.deep,
            1.06,
            "Incidence and refraction arcs",
        )
        p.stroke("M100 39 L154 140 M47 152 L145 152", p.deep, 0.76, "Bevel line", 0.66)


def crystal(p):
    # A slightly oblique projection keeps the interior and corner sites
    # separate. Paint one depth plane at a time so bonds end behind atoms.
    def site(i, j, k):
        return 100 + 40 * (i - 1) - 24 * (j - 1), 100 + 10 * (i - 1) + 22 * (
            j - 1
        ) - 40 * (k - 1)

    size = 3 if p.detail >= 2 else 2
    stride = 2 if size == 2 else 1
    r = 7.67 if size == 3 else 11.6
    nodes = [
        (i, j, k)
        for i in range(0, 3, stride)
        for j in range(0, 3, stride)
        for k in range(0, 3, stride)
    ]
    for depth in range(7):
        plane = [ijk for ijk in nodes if sum(ijk) == depth]
        bonds = []
        for i, j, k in plane:
            for di, dj, dk in ((stride, 0, 0), (0, stride, 0), (0, 0, stride)):
                if min(i - di, j - dj, k - dk) >= 0:
                    x, y = site(i - di, j - dj, k - dk)
                    u, v = site(i, j, k)
                    fraction = (r + 1.2) / math.hypot(u - x, v - y)
                    bonds.extend(
                        [
                            ("M", (x + (u - x) * fraction, y + (v - y) * fraction)),
                            ("L", (u, v)),
                        ]
                    )
        if bonds:
            p.tube(bonds, tint(STEEL, 0.49), 3.72, "Lattice bonds", 0.97)
        for i, j, k in plane:
            x, y = site(i, j, k)
            pigment = p.base if (depth // stride) % 2 == 0 else CORAL
            pigment = tint(pigment, max(0, 0.12 * (3 - depth)))
            p.bead(x, y, r, pigment, "Lattice site", 1.27)
            if p.detail == 3 and depth >= 3:
                p.stroke(
                    arc(x, y, 5.67, 5.67, 15, 88),
                    shade(pigment),
                    1.26,
                    "Site edge",
                    0.73,
                )


def diffraction(p):
    # Match the wavefront spacing on the two sides of a narrow opening.
    spacing = 13.5
    for i in range(5):
        x = 90 - (6 - i) * spacing
        p.stroke(
            [(x, 19), (x, 181)], tint(p.base, 0.12 * (4 - i)), 2.63, "Plane wavefront"
        )
    for i in range(7):
        r = spacing * (i + 1)
        angle = math.degrees(math.asin(min(1, 81 / r)))
        p.stroke(
            arc(90, 100, r, r, -angle, angle),
            tint(p.base, 0.061 * i),
            2.63,
            "Diffracted wavefront",
        )
    for y in (15, 109):
        p.body(
            [(77, y), (90, y), (90, y + 76), (77, y + 76)],
            shade(STEEL, 0.42),
            "Barrier",
            1.75,
        )
        p.shine([(80, y + 4), (80, y + 71)], 1.72)
        if p.detail >= 2:
            p.stroke([(86, y + 4), (86, y + 71)], p.ink, 1.32, "Barrier edge", 0.79)
    if p.detail >= 2:
        p.stroke([(15, 100), (57, 100)], p.deep, 2.41, "Incident direction")
        p.solid([(65, 100), (55, 95.8), (55, 104.2)], p.deep, "Propagation direction")
    if p.detail == 3:
        for angle in (-33, 33):
            p.stroke(
                transform(
                    "M5 0 L12 0 M16 0 L23 0 M27 0 L34 0 M38 0 L45 0 M49 0 L56 0",
                    90,
                    100,
                    angle,
                ),
                p.deep,
                1.53,
                "Radial guide",
            )
            p.solid(
                transform("M66 0 L55 -4 L55 4Z", 90, 100, angle),
                p.deep,
                "Propagation direction",
            )
