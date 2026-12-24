"""Sectioned organelles with recognizable envelope and membrane topology."""

from __future__ import annotations

import math

from ._brush import (
    GOLD,
    PLUM,
    TEAL,
    WHITE,
    arc,
    oval,
    shade,
    tint,
    transform,
)


def mitochondrion(p):
    def tilt(d):
        return transform(d, 100, 101, -24)

    p.body(
        tilt(
            "M-89 -1 C-87 -35 -58 -62 -21 -57 C7 -54 14 -42 40 -46 "
            "C74 -50 91 -25 89 1 C87 35 61 55 26 51 C4 48 -10 59 -36 54 "
            "C-71 49 -93 29 -89 -1Z"
        ),
        p.base,
        "Outer membrane",
        2.45,
    )
    p.accent(
        tilt(
            "M-87 8 Q-64 50 -13 41 Q6 36 41 41 Q72 42 87 1 "
            "C83 37 58 54 27 49 C5 46 -10 57 -35 52 Q-78 47 -87 8Z"
        ),
        p.deep,
        0.71,
        "Outer membrane shade",
    )
    p.shine(tilt("M-80 -15 Q-59 -60 -14 -49 M-6 -47 L5 -43 M39 -41 Q66 -44 77 -25"), 3)
    p.hatch(
        [(24, 143), (42, 174), (83, 171), (111, 152)],
        [(25, 142), (48, 164), (81, 163), (111, 150)],
        30,
    )
    p.hatch(
        [(113, 151), (150, 122), (190, 138), (183, 75)],
        [(115, 149), (145, 112), (187, 127), (182, 76)],
        33,
    )
    p.glaze(
        tilt(
            "M-83 -1 C-82 -38 -46 -65 -9 -52 Q21 -40 52 -44 C82 -36 80 10 60 23 L-67 33Z"
        ),
        tilt(
            "M-78 -11 C-70 -37 -42 -52 -13 -49 Q19 -39 47 -42 C61 -39 71 -35 72 -30 L-75 -8Z"
        ),
        tint(p.base, 0.91),
        "Outer membrane light",
        0.36,
    )
    # Cristae are folds of one continuous inner membrane. Keep each neck open
    # to the intermembrane space rather than scattering detached closed sacs.
    d = tilt(
        "M-75 -5 Q-71 -25 -57 -34 Q-49 -40 -52 -28 "
        "C-58 -13 -62 6 -54 8 C-44 12 -48 -10 -41 -31 "
        "Q-37 -48 -25 -44 Q-19 -42 -23 -34 "
        "C-32 -14 -27 8 -19 6 C-10 4 -21 -15 -12 -34 "
        "Q-10 -41 -3 -37 Q7 -34 4 -26 "
        "C-1 -9 6 12 13 5 Q17 2 14 -14 Q9 -33 22 -32 "
        "Q32 -33 31 -25 C28 -6 35 14 43 7 Q47 3 41 -15 "
        "Q37 -39 53 -31 Q63 -28 59 -19 C53 -2 59 11 66 5 "
        "Q70 2 68 -10 Q70 -19 74 -9 Q81 19 57 32 Q47 37 51 22 "
        "Q55 13 48 14 Q41 15 40 31 Q40 41 27 37 Q20 36 23 26 "
        "C28 12 17 9 15 18 Q14 38 6 38 Q-7 41 -5 28 "
        "C-1 14 -8 6 -14 15 Q-18 20 -15 34 Q-15 43 -27 43 "
        "Q-38 42 -36 33 C-30 9 -42 5 -45 17 Q-48 24 -47 30 "
        "Q-48 42 -60 31 Q-78 18 -75 -5Z"
    )
    p.body(d, tint(p.base, 0.68), "Inner membrane and cristae", 1.83)
    p.grain(99, 102, 68, 35, 82, shade(p.base, 0.27), -0.42, 1.45)
    if p.detail >= 2:
        p.stroke(
            tilt(
                "M-56 -20 Q-64 6 -56 12 M-26 -28 C-34 -9 -29 13 -17 10 "
                "M1 -20 Q-2 8 10 10 M29 -17 Q28 9 40 12 M-40 36 Q-37 17 -41 16 "
                "M-11 30 Q-10 18 -9 17 M20 32 Q20 22 22 19"
            ),
            p.base,
            1.58,
            "Crista edges",
            0.87,
        )
        p.shine(
            tilt("M-51 15 Q-54 20 -52 28 M9 -24 Q8 -7 12 -2 M45 -23 Q44 -15 48 -4"),
            1.65,
        )
        granules = []
        for x, y, r in (
            (-69, 8, 2.3),
            (-37, -3, 1.9),
            (-7, -15, 2.2),
            (30, 16, 2.5),
            (49, -5, 1.95),
        ):
            granules.extend(oval(x, y, r, r))
        p.solid(tilt(granules), p.deep, "Matrix granules", 0.76)
    if p.detail == 3:
        p.stroke(
            tilt(
                "M-77 20 Q-79 16 -81 7 M-50 44 Q-35 50 -20 47 "
                "M14 45 L37 46 M59 40 Q75 33 80 20"
            ),
            p.deep,
            1.1,
            "Intermembrane contour",
        )
        p.stroke(
            tilt(
                "M-69 -6 C-68 -15 -61 -15 -62 -7 C-63 1 -70 5 -69 -6Z M-67 -8 Q-65 -13 -64 -9"
            ),
            shade(TEAL),
            1.25,
            "Mitochondrial DNA loop",
        )
        p.stroke(
            tilt(
                "M-78 10 C-81 -16 -66 -35 -50 -40 M-42 -45 Q-29 -50 -13 -46 "
                "M6 -36 Q17 -34 29 -36 M36 -37 Q62 -43 72 -23 "
                "M-68 28 Q-55 41 -45 40 M57 36 Q75 26 77 8"
            ),
            shade(p.base, 0.45),
            0.94,
            "Inner membrane profiles",
            0.87,
        )
        p.stroke(
            tilt(
                "M-47 -18 Q-52 4 -45 7 M-18 -23 Q-21 -14 -16 3 M19 -20 Q16 -11 21 0 "
                "M47 -20 Q46 -14 51 0 M-31 33 Q-30 16 -33 14 M-2 29 Q0 23 -1 17 "
                "M26 31 Q30 22 29 16"
            ),
            shade(p.base, 0.29),
            0.85,
            "Crista profiles",
            0.87,
        )


def chloroplast(p):
    p.body(oval(100, 101, 88, 57, -0.36), p.base, "Outer envelope", 2.4)
    p.body(oval(100, 101, 80, 49, -0.36), tint(p.base, 0.71), "Stroma", 1.65)
    p.shine(arc(100, 101, 84, 53, 189, 298, -20.6), 2.6)
    p.glaze(
        oval(100, 101, 78, 47, -0.36),
        oval(80, 88, 23, 11, -0.36),
        tint(p.base, 0.97),
        "Stromal light",
        0.54,
    )
    p.hatch(
        [(34, 149), (72, 184), (168, 131), (177, 83)],
        [(36, 148), (78, 158), (159, 127), (176, 83)],
        53,
        opacity=0.51,
    )
    p.grain(100, 101, 77, 47, 90, p.deep, -0.36, 1.2)
    p.tube(
        "M44 113 Q76 103 92 82 Q104 76 133 79 "
        "M56 120 Q79 128 104 121 Q138 117 149 92 M84 93 Q90 103 109 111",
        p.light,
        4.3,
        "Stroma lamellae",
        1.1,
    )
    for x, y, n in (
        (53, 109, 4),
        (89, 79, 4),
        (136, 77, 5),
        (148, 108, 3),
        (103, 118, 5),
    ):
        for j in reversed(range(n)):
            cy = y + 5.4 * (j - (n - 1) / 2)
            p.shape(
                oval(x, cy, 15, 4.95, -0.1),
                shade(p.base, 0.11 * j),
                "Thylakoid disc",
                1.05,
            )
            if p.detail >= 2 and j:
                p.shine(arc(x, cy, 13.6, 3.7, 48, 142, -5.7), 1.1, 0.72)
        p.shine(arc(x, cy, 12.5, 3, 191, 285, -5.7), 1.6)
        if p.detail == 3:
            p.stroke(
                arc(x, cy, 12.4, 3.1, 18, 169, -5.7),
                p.deep,
                0.97,
                "Thylakoid rim",
                0.78,
            )
            p.dots(
                [
                    (x - 4, cy + 0.75, 1.15),
                    (x + 1, cy - 1.65, 1.1),
                    (x + 6, cy - 0.4, 0.8),
                ],
                p.pale,
                "Thylakoid surface",
                0.8,
            )
    if p.detail >= 2:
        p.shape(oval(73, 137, 12, 6.35, -0.41), tint(GOLD, 0.67), "Starch grain", 1.2)
        p.shine(arc(73, 137, 8.3, 4, 188, 266, -23), 1.75)
        p.dots(
            [
                (111, 70, 2.15),
                (70, 97, 1.8),
                (122, 126, 2.2),
                (42, 131, 1.7),
                (65, 84, 1.7),
                (114, 96, 2.3),
                (126, 102, 1.7),
            ],
            p.deep,
            "Plastoglobules",
            0.84,
        )
    if p.detail == 3:
        p.stroke(
            "M43 90 C32 86 49 75 57 76 Q66 77 59 84 C55 87 48 82 43 90Z "
            "M51 79 Q58 77 58 81 M132 54 Q140 48 153 52 "
            "M110 139 Q145 130 163 105 M29 117 Q29 103 38 91",
            p.deep,
            0.97,
            "Stromal contours and DNA loop",
            0.77,
        )
        p.stroke(
            arc(73, 137, 9.35, 4.76, 14, 165, -23), shade(GOLD), 1.11, "Starch lamella"
        )


def golgi(p):
    # Vary both lip thickness and curvature across the stack, with small
    # detached vesicles on the concave and convex faces.
    for x, y, r in (
        (52, 37, 9),
        (82, 51, 5.6),
        (113, 52, 7.1),
        (144, 30, 10.4),
        (167, 46, 4.7),
    ):
        p.bead(x, y, r, tint(p.base, 0.47), "Transport vesicle")
    sacs = [
        (
            (
                "M32 57 C42 40 52 63 69 68 Q113 82 142 55 C161 35 175 61 151 68 "
                "Q101 93 58 80 C39 73 23 75 32 57Z"
            ),
            "M37 58 Q41 53 47 59 M64 71 Q105 85 139 62",
        ),
        (
            (
                "M22 84 Q23 66 43 81 C71 102 132 94 159 72 C179 56 185 81 169 84 "
                "C132 91 130 105 83 106 Q53 104 37 95 Q17 104 22 84Z"
            ),
            "M27 84 Q28 77 38 84 M58 95 Q111 107 153 84",
        ),
        (
            (
                "M31 107 C41 90 53 111 77 113 Q125 116 155 94 C178 79 185 107 163 108 "
                "Q119 128 72 125 C46 122 23 128 31 107Z"
            ),
            "M36 106 Q41 102 52 109 M66 116 Q110 124 145 106",
        ),
        (
            (
                "M40 134 Q42 120 62 129 Q121 144 151 119 C171 103 181 128 158 132 "
                "Q122 152 78 143 C64 141 34 155 40 134Z"
            ),
            "M45 133 Q48 128 57 131 M81 137 Q126 145 149 127",
        ),
        (
            (
                "M62 155 C75 142 92 155 113 152 Q131 151 143 140 C156 132 167 150 150 155 "
                "C122 163 107 156 86 166 C70 173 54 166 62 155Z"
            ),
            "M67 156 Q76 151 88 155 M113 156 Q132 155 144 146",
        ),
    ]
    margins = [
        [(35, 66), (60, 77), (88, 81), (117, 78), (146, 67)],
        [(33, 92), (55, 98), (85, 102), (116, 99), (145, 88), (166, 82)],
        [(37, 117), (68, 121), (98, 122), (130, 116), (162, 104)],
        [(53, 138), (80, 140), (105, 141), (136, 136), (158, 128)],
        [(69, 165), (89, 161), (107, 157), (135, 155), (152, 151)],
    ]
    for i, (sac, edge) in enumerate(sacs):
        color = tint(p.base, 0.5 - 0.12 * i)
        p.body(sac, color, "Golgi cisterna", 1.8)
        if p.modelled and p.detail == 3:
            p.tapers(
                [margins[i]],
                shade(p.base, 0.62),
                2.43,
                "Cisternal depth",
                0.44,
                tip=0.51,
            )
        p.shine(edge, 2.55, 0.86)
    for x, y, r in (
        (25, 128, 6.5),
        (45, 164, 9),
        (106, 176, 7.3),
        (159, 169, 5.9),
        (179, 119, 4.4),
    ):
        p.bead(x, y, r, p.base, "Budding vesicle")
    if p.detail >= 2:
        for x, y, r in (
            (21, 55, 3.1),
            (66, 48, 3.2),
            (133, 44, 3.7),
            (180, 91, 3.4),
            (31, 153, 3),
            (126, 169, 4.2),
            (135, 179, 2.7),
        ):
            p.bead(x, y, r, tint(GOLD, 0.1), "Small vesicle", 1.1)
        p.stroke(
            "M40 69 Q69 87 99 81 M77 102 Q110 108 137 93 "
            "M79 121 Q124 122 153 108 M92 141 Q128 147 154 130",
            p.deep,
            1.2,
            "Cisternal folds",
            0.72,
        )
    if p.detail == 3:
        p.dots(
            [
                (x, y, 1.3)
                for x, y in (
                    (48, 65),
                    (53, 68),
                    (84, 78),
                    (100, 78),
                    (35, 92),
                    (46, 92),
                    (121, 96),
                    (138, 91),
                    (135, 114),
                    (95, 119),
                    (73, 120),
                    (62, 137),
                    (72, 139),
                    (83, 159),
                    (108, 155),
                    (139, 151),
                )
            ],
            p.deep,
            "Luminal granules",
            0.71,
        )


def nucleus(p):
    p.body(oval(100, 100, 81, 79, -0.26), p.base, "Nuclear envelope", 2.2)
    p.accent(
        "M27 76 C42 28 109 4 153 46 Q74 16 27 76Z", WHITE, 0.48, "Envelope reflection"
    )
    p.shine("M49 46 Q73 26 105 27", 2.8)
    p.body(oval(97, 104, 67.5, 65.5, -0.19), tint(p.base, 0.69), "Nucleoplasm", 1.8)
    p.glaze(
        oval(97, 104, 66, 64, -0.19),
        oval(84, 86, 34, 31, -0.19),
        tint(PLUM, 0.94),
        "Nucleoplasm light",
        0.57,
    )
    p.hatch(
        [(38, 133), (64, 190), (153, 166), (161, 115)],
        [(40, 133), (68, 166), (137, 150), (159, 114)],
        52,
        opacity=0.4,
    )
    p.stroke(arc(97, 104, 70.8, 69, 265, 380), p.deep, 1.45, "Inner nuclear membrane")
    p.grain(97, 104, 63, 60, 100, p.deep, size=1.38)
    for i in range(14):
        a = i * math.tau / 14
        x = 100 + 74 * math.cos(a)
        y = 100 + 72.2 * math.sin(a)
        p.shape(oval(x, y, 3.5, 5.6, a), p.light, "Nuclear pore complex", 1.1)
        p.solid(oval(x, y, 1.5, 2.95, a), p.deep, "Pore channel")
    strands = (
        (
            "M55 71 C60 49 91 71 78 77 C63 86 55 44 106 50 Q139 51 117 66 "
            "C102 73 115 38 143 75 Q149 88 135 94"
        ),
        (
            "M46 85 Q65 71 69 92 C73 111 33 113 42 90 Q49 83 55 112 "
            "C62 145 94 136 83 118 Q73 104 65 130 Q60 144 81 150"
        ),
        (
            "M99 153 C83 140 103 126 111 138 Q123 155 139 130 "
            "C154 105 112 105 125 121 Q135 134 148 114 Q160 96 145 86"
        ),
    )
    for d in strands:
        p.tube(d, tint(p.base, 0.17), 3.25, "Chromatin fibre", 0.88)
    p.body(oval(99, 98, 25, 23.5, -0.39), p.base, "Nucleolus", 1.9)
    p.accent(
        "M77 97 Q98 118 121 92 C126 123 80 132 77 97Z", p.deep, 0.62, "Nucleolar shade"
    )
    p.shine("M81 90 Q87 79 98 80", 2.65)
    p.hatch(
        [(78, 107), (87, 125), (114, 125), (122, 98)],
        [(79, 106), (92, 116), (110, 116), (120, 98)],
        20,
    )
    p.glaze(
        oval(99, 98, 24, 22, -0.39), oval(90, 88, 7, 5), p.pale, "Nucleolar light", 0.48
    )
    p.grain(99, 98, 20, 19, 39, WHITE)
    if p.detail >= 2:
        p.dots(
            [(93, 98, 4.3), (106, 92, 3.1), (103, 105, 4.2), (111, 103, 1.4)],
            p.deep,
            "Nucleolar domains",
            0.78,
        )
        for x, y, r in (
            (68, 81, 3.3),
            (95, 60, 3.5),
            (54, 116, 4.8),
            (127, 76, 3.1),
            (117, 139, 3.9),
        ):
            p.bead(x, y, r, tint(PLUM, 0.19), "Chromatin focus", 0.95)
    if p.detail == 3:
        p.stroke(
            "M48 126 C46 146 77 144 61 127 M91 55 Q79 56 89 68 "
            "M137 97 Q126 100 146 103 M99 147 Q106 161 120 152",
            p.deep,
            1.37,
            "Fine chromatin",
            0.76,
        )
        patches = []
        for j in range(17):
            t = math.tau * j / 17
            for _ in range(10):
                a = t + p.rng.uniform(-0.098, 0.098)
                r = 64 - p.rng.uniform(1, 7)
                patches.append(
                    (
                        97 + r * math.cos(a),
                        104 + (r - 1.5) * math.sin(a),
                        p.rng.uniform(0.49, 1.52),
                    )
                )
        p.dots(patches, p.deep, "Peripheral heterochromatin", 0.53)


def rough_er(p):
    # Tubular subdomains connect the sheets to the outer nuclear membrane.
    p.body(oval(75, 74, 52, 49, -0.36), tint(PLUM, 0.55), "Nuclear envelope")
    p.shape(oval(74, 74, 46, 43, -0.4), tint(PLUM, 0.77), "Nucleoplasm", 1.25)
    p.grain(72, 72, 40, 37, 54, PLUM)
    p.shine("M38 56 Q48 36 73 36", 3.1)
    p.body(oval(67, 65, 15, 14, 0.2), tint(PLUM, 0.15), "Nucleolus", 1.4)
    p.shine(arc(67, 65, 11, 10, 204, 266), 2)
    p.tube(
        "M103 63 Q115 47 121 48 Q137 44 143 31 Q159 27 148 51 M48 115 Q36 116 24 132",
        p.light,
        9,
        "Nuclear connection",
        1.5,
    )
    for i in (2, 1, 0):
        k = 14 * i
        d = (
            f"M{25 + k / 3} {104 + k * 1.65} "
            f"C{64 + k} {90 + k * 1.65} {95 + k} {100 + k * 1.65} {103 + k} {72 + k * 1.65} "
            f"Q{112 + k} {48 + k * 1.65} {138 + k} {48 + k * 1.65} "
            f"Q{158 + k} {49 + k * 1.65} {151 + k} {62 + k * 1.65} "
            f"C{116 + k} {62 + k * 1.65} {132 + k} {99 + k * 1.65} {98 + k} {105 + k * 1.65} "
            f"Q{67 + k} {110 + k * 1.65} {43 + k / 3} {123 + k * 1.65} "
            f"Q{19 + k / 3} {130 + k * 1.65} {25 + k / 3} {104 + k * 1.65}Z"
        )
        p.body(d, tint(p.base, 0.48 - 0.19 * i), "ER cisterna", 1.78)
        p.stroke(
            f"M{29 + k / 3} {113 + k * 1.65} C{64 + k} {101 + k * 1.65} {100 + k} {116 + k * 1.65} "
            f"{110 + k} {78 + k * 1.65} Q{120 + k} {51 + k * 1.65} {146 + k} {55 + k * 1.65}",
            p.deep,
            2.1,
            "ER lumen",
            0.89,
        )
        p.shine(
            f"M{33 + k / 3} {108 + k * 1.65} Q{52 + k / 3} {103 + k * 1.65} {73 + k} {100 + k * 1.65}",
            2.35,
        )
        dots = [
            (28 + k / 3, 103 + k * 1.65, 2.6),
            (42 + k / 2, 99 + k * 1.65, 2.7),
            (56 + k * 0.65, 97 + k * 1.65, 2.35),
            (70 + k, 95 + k * 1.65, 2.45),
            (84 + k, 91 + k * 1.65, 2.65),
            (96 + k, 83 + k * 1.65, 2.5),
            (102 + k, 70 + k * 1.65, 2.5),
            (110 + k, 58 + k * 1.65, 2.6),
            (122 + k, 49 + k * 1.65, 2.5),
            (134 + k, 46 + k * 1.65, 2.65),
        ]
        p.dots(dots if p.detail >= 2 else dots[::2], p.ink, "Bound ribosomes")
        if p.detail == 3:
            p.dots(
                [(x + 1.6, y - 1.95, 1.15) for x, y, _ in dots],
                p.deep,
                "Ribosomal subunits",
            )
            p.stroke(
                f"M{32 + k / 3} {118 + k * 1.65} Q{57 + k} {109 + k * 1.65} {84 + k} {109 + k * 1.65} "
                f"M{104 + k} {93 + k * 1.65} Q{111 + k} {91 + k * 1.65} {117 + k} {77 + k * 1.65}",
                p.deep,
                0.96,
                "ER membrane folds",
                0.71,
            )
    if p.detail >= 2:
        p.stroke(
            "M38 68 Q46 46 60 50 M79 49 Q99 44 98 66 Q98 81 88 73 M48 78 Q58 92 75 84",
            shade(PLUM, 0.13),
            1.35,
            "Chromatin fibres",
            0.66,
        )
        for x, y, r in (
            (41, 177, 4.2),
            (71, 167, 3.4),
            (156, 146, 6.8),
            (173, 130, 4.3),
            (166, 69, 3.4),
        ):
            p.bead(x, y, r, tint(TEAL, 0.42), "Transport vesicle", 1.15)
        p.dots(
            [
                (37, 82, 2.5),
                (50, 90, 2),
                (149, 158, 2.6),
                (87, 172, 2.45),
                (104, 165, 2.25),
                (164, 159, 2.1),
                (162, 41, 2.75),
                (174, 50, 2.3),
            ],
            p.ink,
            "Free ribosomes",
        )
