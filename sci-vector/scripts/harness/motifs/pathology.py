"""Sections of a virion, a bacterium, a malignant cell and two tissue models."""

from __future__ import annotations

import math

from ._brush import (
    BLUE,
    CORAL,
    GOLD,
    PLUM,
    TEAL,
    WHITE,
    arc,
    curve,
    oval,
    shade,
    tint,
    transform,
)
from ._forms import chromatin, crescent, leaflet, rim_hatch, ring, ripple
from .immunity import _mitochondrion


def virus(p):
    """A section through an enveloped particle with an angular capsid."""
    p.body(oval(100, 100, 69, 69), tint(p.base, 0.82), "Envelope")
    if p.detail == 1:
        p.shape(oval(100, 100, 60, 60), p.pale, "Inner leaflet")
    else:
        leaflet(
            p, ring(100, 100, 67, 66), p.light, r=2.9, length=4, name="Outer leaflet"
        )
        inner = [(x, y, a + 180) for x, y, a in ring(100, 100, 54, 53)]
        leaflet(p, inner, p.light, r=2.9, length=4, name="Inner leaflet")
    for i, (x, y, angle) in enumerate(ring(100, 100, 62, 16, -6)):

        def local(d, x=x, y=y, angle=angle, i=i):
            return transform(d, x, y, angle + 5 * math.sin(i * 3.6))

        p.tube(local("M-9 0 C0 1 10 -1 16 0"), p.base, 4.5, "Spike stalk", 1.25)
        p.shape(
            local(
                "M12 -2 C15 -5 16 -10 21 -9 Q27 -8 25 -4 C33 -5 33 5 26 5 "
                "C27 12 18 11 16 6 L12 2Z"
            ),
            p.base,
            "Envelope glycoprotein",
            1.5,
        )
        if p.detail >= 2:
            p.stroke(
                local("M17 -1 Q20 -4 25 -4 M19 1 Q24 2 26 5"),
                p.deep,
                1.1,
                "Spike lobes",
            )
            p.shine(local("M18 -6 Q21 -9 23 -6 M27 -2 L29 -1"), 1.5)

    shell = [(x, y) for x, y, _ in ring(100, 100, 48, 6, -19)]
    p.body(shell, BLUE, "Capsid", 1.8)
    for i, (x, y) in enumerate(shell):
        u, v = shell[(i + 1) % 6]
        p.shape(
            [(x, y), (u, v), (100, 100)],
            tint(BLUE, 0.16 + 0.3 * (i % 2)),
            "Capsid face",
            1,
        )
        if p.detail == 3:
            for t in (0.12, 0.31, 0.5, 0.69, 0.88):
                a, b = x + (u - x) * t, y + (v - y) * t
                p.bead(
                    a * 0.91 + 9, b * 0.91 + 9, 2.7, tint(BLUE, 0.65), "Capsomer", 0.95
                )
    p.shape(
        [(x, y) for x, y, _ in ring(100, 100, 37, 6, -19)],
        tint(BLUE, 0.87),
        "Core",
        1.8,
    )
    p.tube(
        "M82 106 C68 96 88 76 95 85 S77 105 89 114 S113 127 119 116 "
        "C125 106 104 120 101 109 S127 105 125 92 S99 73 102 87 Q103 93 110 92",
        GOLD,
        4.1,
        "Viral genome",
        1.25,
    )


def bacterium(p):
    """Oblique cutaway of a rod with pili, a nucleoid and polar flagella."""

    def local(d):
        return transform(d, 110, 81, -33, 0.93)

    for tail in (
        "M-59 -6 C-95 -2 -84 32 -111 34 C-137 34 -124 11 -140 15",
        "M-61 0 C-90 9 -76 39 -95 49 C-120 63 -135 24 -149 41",
        "M-59 7 C-80 21 -60 51 -79 61 C-100 72 -107 46 -125 61",
    ):
        p.tube(local(tail), p.light, 2.5, "Flagellum", 1.05)
    pili = []
    for i in range(19):
        a = i * math.tau / 19
        x, y = 64 * math.cos(a), 37 * math.sin(a)
        u, v = math.cos(a), math.sin(a)
        pili.extend(
            local(
                curve(
                    [
                        (x, y),
                        (x + 7 * u - 3 * v, y + 7 * v),
                        (x + 13 * u, y + 13 * v + 2),
                    ]
                )
            )
        )
    p.stroke(pili, p.deep, 1.65, "Pili")

    def rod(r):
        return local(
            f"M-29 {-r} H29 C{29 + 1.333 * r} {-r} {29 + 1.333 * r} {r} 29 {r} H-29 "
            f"C{-29 - 1.333 * r} {r} {-29 - 1.333 * r} {-r} -29 {-r}Z"
        )

    p.body(rod(39), p.light, "Capsule")
    p.shape(rod(34), p.base, "Cell wall", 1.5)
    p.body(rod(28.8), p.pale, "Cytoplasm", 1.45)
    p.shine(local("M-57 -24 Q-46 -37 -29 -36 H5 M12 -36 H19"), 2.1)
    p.accent(
        local("M-54 9 Q-45 22 -29 22 H32 Q51 20 56 4 Q52 28 29 28 H-29 Q-48 27 -54 9Z"),
        p.base,
        0.38,
        "Cytoplasm shade",
    )
    p.tube(
        local(
            "M-32 -3 C-44 -26 -5 -17 -17 -2 S-32 22 -11 12 S6 -19 -4 -13 "
            "S13 25 19 10 S5 -17 23 -12 S31 16 17 3 S-44 19 -32 -3Z"
        ),
        PLUM,
        2.6,
        "Nucleoid",
        0.8,
    )
    if p.detail >= 2:
        for x, y, tilt in ((-43, 9, -0.5), (42, -5, 0.65)):
            p.tube(local(oval(x, y, 7, 4.2, tilt)), CORAL, 1.6, "Plasmid", 0.65)
        dots = []
        for i in range(34):
            x = p.rng.uniform(-37, 37)
            y = p.rng.uniform(17, 25) * (-1 if i % 2 else 1)
            dots.extend(local(oval(x, y, p.rng.uniform(0.65, 1.4), 1)))
        p.solid(dots, p.deep, "Ribosomes", 0.72)
    if p.detail == 3:
        p.stroke(
            local("M-30 31 H29 Q51 31 58 12 M-59 -11 Q-52 -31 -30 -31 H12"),
            p.deep,
            0.9,
            "Inner membrane",
        )
        p.stroke(
            local(
                [
                    op
                    for x in range(-31, 31, 3)
                    for op in (("M", (x, 34)), ("L", (x - 1, 38)))
                ]
            ),
            p.deep,
            0.72,
            "Capsule striations",
            0.7,
        )


def tumor_cell(p):
    """A ruffled contour, irregular enlarged nucleus and prominent nucleoli."""
    lobes = ((5, 5, 1.2), (4, 9, 1.9), (2.7, 17, 1), (1.4, 26, 2.8))
    outline = ripple(100, 100, 81, 78, lobes, 88)
    p.body(curve(outline, True), p.light, "Cell membrane")
    inner = [(100 + (x - 100) * 0.87, 100 + (y - 100) * 0.88) for x, y in outline]
    p.accent(
        curve(outline[:45] + inner[:45][::-1], True), p.deep, 0.34, "Cortical shade"
    )
    for i in (47, 55, 65, 76):
        p.shine(
            curve([(0.94 * x + 6, 0.94 * y + 6) for x, y in outline[i : i + 6]]), 2.6
        )
    if p.detail >= 2:
        for x, y, a in ((44, 74, -65), (156, 69, 49), (138, 151, -35), (53, 142, 42)):
            _mitochondrion(p, x, y, a, 1.15)
        for x, y, r in (
            (144, 92, 5),
            (153, 102, 3.4),
            (160, 89, 2.7),
            (61, 52, 4),
            (70, 151, 3),
        ):
            p.bead(x, y, r, GOLD, "Vesicle", 1.1)
        for offset in (0, 5, 10):
            p.tube(
                transform("M137 116 C153 114 157 127 153 136", -offset, offset * 0.6),
                tint(TEAL, 0.39),
                2.7,
                "Golgi cisterna",
                0.78,
            )
    p.grain(99, 99, 72, 69, 90, p.deep)
    p.body(
        "M48 95 C47 66 75 54 90 54 C102 30 149 47 136 82 C131 93 119 99 126 112 "
        "C141 138 100 158 81 138 C61 143 43 123 48 95Z",
        p.base,
        "Pleomorphic nucleus",
    )
    p.accent(
        "M49 102 Q55 132 82 128 C101 143 123 127 124 110 C139 137 100 157 81 137 "
        "C61 142 46 121 49 102Z",
        p.deep,
        0.55,
        "Nuclear shade",
    )
    p.shine("M54 91 Q57 68 78 63 M94 58 Q104 42 122 52", 2.8)
    chromatin(
        p,
        "M55 104 Q65 90 69 110 T57 118Z M60 86 Q67 65 87 69 Q92 76 73 82 Q69 92 60 86Z "
        "M97 61 Q117 41 126 65 Q111 72 97 61Z M89 122 Q99 110 115 122 Q112 141 89 122Z",
        p.deep,
    )
    for x, y, r in ((84, 100, 13), (110, 81, 8.5)):
        p.bead(x, y, r, shade(PLUM, 0.25), "Nucleolus", 1.65)
    p.grain(90, 96, 36, 36, 44, WHITE)
    if p.detail == 3:
        p.stroke(
            "M59 123 Q68 136 82 133 Q98 148 114 134 M131 64 Q135 78 124 89 "
            "M51 100 Q50 70 76 61",
            p.deep,
            1,
            "Nuclear envelope",
        )
        p.hatch(
            [(82, 137), (97, 153), (129, 142), (127, 118)],
            [(84, 131), (97, 142), (121, 133), (125, 117)],
            21,
        )


def tumor(p):
    """A lobulated mass supplied by branching vessels."""
    # Paint deeper cell nests first. The superficial nests overlap their edges.
    nests = [
        (68, 52, 23),
        (109, 40, 24),
        (146, 58, 22),
        (167, 91, 20),
        (150, 130, 27),
        (121, 157, 22),
        (78, 163, 17),
        (41, 130, 21),
        (33, 93, 18),
        (72, 122, 34),
        (115, 119, 31),
        (128, 79, 26),
        (64, 82, 29),
        (96, 78, 31),
        (93, 126, 24),
    ]
    p.body(
        curve(ripple(100, 100, 73, 70, [(4, 7, 0), (2, 11, 1)]), True), p.deep, "Stroma"
    )
    for i, (x, y, r) in enumerate(nests):
        color = tint(p.base, (0.2, 0.42, 0.07, 0.28)[i % 4])
        p.shape(
            curve(ripple(x, y, r, r * 0.94, [(2, 5, i), (1.6, 9, 2 * i)], 26), True),
            color,
            "Tumor nest",
            1.45,
            surface=i >= 9,
        )
        p.accent(
            crescent(x, y, r - 1, r * 0.91, 5, 160, 0.36 * r),
            p.deep,
            0.46,
            "Nest shade",
        )
        p.shine(arc(x, y, r - 4, r * 0.94 - 4, 202, 261), 2.2)
        if p.detail >= 2:
            for j, (a, b, _) in enumerate(ring(x, y, r * 0.51, 6, i * 7)):
                p.shape(
                    oval(a, b, 0.15 * r, 0.11 * r, i + j),
                    shade(PLUM, 0.2),
                    "Nucleus",
                    0.7,
                )
            p.grain(x, y, r * 0.72, r * 0.68, 10, WHITE)
        if p.detail == 3:
            rim_hatch(p, x, y, r - 2, r * 0.94 - 2, 22, 121, 5, 12)
    vessels = [
        [
            (13, 170),
            (34, 151),
            (56, 146),
            (72, 122),
            (71, 94),
            (88, 72),
            (89, 48),
            (108, 24),
        ],
        [(56, 146), (85, 148), (101, 132), (129, 131), (147, 122), (164, 96)],
        [(71, 102), (58, 93), (51, 68), (37, 62)],
        [(82, 80), (109, 74), (130, 56), (146, 60)],
    ]
    p.tapers(vessels, p.ink, 7, "Vessel margins", tip=0.15)
    p.tapers(vessels, CORAL, 4.6, "Blood vessels", tip=0.09, knockout=True)
    if p.detail >= 2:
        p.tapers(
            [
                [(71, 117), (88, 109), (94, 91)],
                [(52, 75), (64, 59), (73, 54)],
                [(123, 131), (136, 107), (150, 99)],
                [(104, 75), (115, 88), (125, 91)],
                [(98, 134), (106, 115), (121, 106)],
                [(77, 148), (94, 158), (119, 165)],
            ],
            shade(CORAL, 0.4),
            2.3,
            "Capillaries",
        )


def organoid(p):
    """Section through a budding epithelial cyst with one continuous lumen."""
    waves = [(10, 4, 0.4), (8, 6, 1.1), (3, 9, 2.7)]
    outer = ripple(100, 100, 77, 77, waves, 80)
    inner = ripple(
        100, 100, 43, 43, [(s * 0.76, n, phase) for s, n, phase in waves], 80
    )
    p.body(curve(outer, True), tint(p.base, 0.45), "Epithelium", 2.5)
    for i in range(0, len(outer), 2):
        j = (i + 2) % len(outer)
        a, b, c = outer[i], outer[i + 1], outer[j]
        u, v, w = inner[i], inner[i + 1], inner[j]
        color = tint(p.base, (0.14, 0.32, 0.48, 0.24, 0.38)[(i // 2) % 5])
        if i % 18 == 4:
            color = tint(TEAL, 0.57)
        p.shape(
            [*curve([a, b, c]), ("L", w), *curve([w, v, u])[1:], ("Z",)],
            color,
            "Epithelial cell",
            1.05,
        )
        x, y = (0.67 * z + 0.33 * t for z, t in zip(b, v))
        angle = (i + 1) * math.tau / len(outer)
        p.shape(oval(x, y, 6.6, 3.3, angle), PLUM, "Basal nucleus", 0.9)
        if p.detail >= 2:
            p.shine(oval(x - 0.8, y - 0.7, 2.2, 0.65, angle), 0.6)
            if i % 18 == 4:
                p.shape(
                    oval((x + v[0]) / 2, (y + v[1]) / 2, 5, 3.3, angle),
                    tint(TEAL, 0.82),
                    "Mucin",
                    0.9,
                )
        if p.detail == 3:
            p.stroke([u, v, w], p.deep, 3.6, "Apical border", 0.68)
    for i in range(4, 34, 2):
        a, b, c = outer[i : i + 3]
        edge = [(x * 0.91 + 9, y * 0.91 + 9) for x, y in (c, b, a)]
        p.accent(
            [*curve([a, b, c]), ("L", edge[0]), *curve(edge)[1:], ("Z",)],
            p.deep,
            0.25,
            "Basal shade",
        )
    for i in (43, 52, 66):
        p.shine(curve([(0.96 * x + 4, 0.96 * y + 4) for x, y in outer[i : i + 6]]), 2.2)
    p.body(curve(inner, True), tint(GOLD, 0.88), "Lumen", 1.65)
    p.grain(100, 100, 28, 28, 15, p.deep)
    if p.detail >= 2:
        for x, y, r in ((92, 90, 4.6), (111, 112, 3.1), (110, 87, 1.9), (84, 104, 2.6)):
            p.bead(x, y, r, p.light, "Luminal debris", 1)
