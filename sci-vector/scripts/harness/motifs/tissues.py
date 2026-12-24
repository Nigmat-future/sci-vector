"""Examples of tissue organization at several scales, without data encodings."""

from __future__ import annotations

import math

from ._brush import (
    BLUE,
    CORAL,
    GOLD,
    PLUM,
    TEAL,
    arc,
    curve,
    oval,
    shade,
    tint,
    transform,
)


def epithelium(p):
    def top(x):
        return 48 + 7 * math.sin((x - 12) * 0.043)

    def foot(x):
        return 134 + 4.2 * math.cos(x * 0.051)

    upper = [(x, foot(x)) for x in range(14, 188, 9)]
    lower = [(x, y + 22) for x, y in upper]
    p.body(
        curve(upper + lower[::-1], True, 0.33),
        tint(p.base, 0.62),
        "Lamina propria",
        1.55,
    )
    p.tube(curve(upper), shade(p.base, 0.21), 4.6, "Basement membrane", 1.12)
    if p.detail >= 2:
        for y in (6, 12, 18):
            p.stroke(
                curve(
                    [
                        (x, foot(x) + y + 2.9 * math.cos(x * 0.075 + y * 0.2))
                        for x in range(15, 186, 12)
                    ]
                ),
                shade(p.base, 0.31),
                1.95,
                "Matrix fibre",
                0.77,
            )

    def wall(index):
        x = 15 + 24 * index
        if index == 3:
            return (x - 12, 72), (x + 8, 88)
        if index == 4:
            return (x + 12, 72), (x - 8, 88)
        delta = 3 * math.sin(index * 2.2)
        return (x + delta, 80), (x - delta, 99)

    for j in range(7):
        x = 15 + 24 * j
        t, b = top(x), foot(x)
        u, v = top(x + 24), foot(x + 24)
        # Adjacent cells use the same side-wall control points.
        left, right = wall(j), wall(j + 1)
        d = [
            ("M", (x, t)),
            ("C", (x + 8, t - 3), (x + 16, u - 3), (x + 24, u)),
            ("C", *right, (x + 24, v - 3)),
            ("C", (x + 16, v), (x + 8, b), (x, b - 3)),
            ("C", *left[::-1], (x, t)),
            ("Z",),
        ]
        if j == 3:
            p.body(d, tint(TEAL, 0.67), "Goblet cell", 1.53)
            p.shine("M87 50 Q83 59 86 68", 1.52)
            p.dots(
                [
                    (91, 54, 4.7),
                    (102, 51, 4.1),
                    (109, 60, 3.4),
                    (93, 66, 4.7),
                    (103, 70, 4.2),
                    (99, 80, 3.4),
                ],
                TEAL,
                "Mucin granules",
                0.85,
            )
            p.shape(oval(99, 114, 6, 9.3, 0.05), PLUM, "Goblet cell nucleus", 1.08)
            continue
        p.body(d, tint(p.base, 0.27 + 0.12 * (j % 3)), "Columnar epithelial cell", 1.42)
        p.shine([(x + 4.7, t + 6), (x + 4.3, t + 19)], 1.83)
        p.grain(x + 12, t + 25, 7, 18, 12, p.deep)
        cx = x + 12 + math.sin(j * 0.72)
        cy = b - 27 + math.sin(j * 2.1) * 4.5
        p.shape(
            oval(cx, cy, 7.2, 13.5, 0.13 * math.cos(j)),
            tint(PLUM, 0.11),
            "Nucleus",
            1.2,
        )
        p.shine(arc(cx, cy, 4.8, 10, 174, 241), 1.45)
        cilia = []
        for i in range(5 if p.detail == 1 else 7):
            h = x + 2 + i * (20 / (4 if p.detail == 1 else 6))
            k = top(h) - 1.75
            cilia.append(
                [
                    (h, k),
                    (h + 0.24, k - 5.7),
                    (h + 1.91 + 1.17 * math.cos(0.12 * h), k - 12),
                    (
                        h + 5 + 1.39 * math.cos(0.31 * h),
                        k - 16 - 2.4 * math.sin(0.21 * h),
                    ),
                ]
            )
        p.tapers(cilia, p.deep, 1.62, "Apical cilia", tip=0.28)
        if p.detail == 3:
            p.hatch(
                [(x + 2, b - 5), (x + 7, b - 2), (x + 17, v - 2), (x + 22, v - 5)],
                [(x + 2, b - 10), (x + 7, b - 12), (x + 18, v - 13), (x + 22, v - 9)],
                8,
                opacity=0.61,
            )
            p.stroke(
                [(x + 2, t + 6), (x + 8, t + 5), (x + 20, u + 6)],
                p.deep,
                0.98,
                "Apical junction",
            )
            p.dots(
                [(x + 4 + 3.2 * i, top(x + 4 + i * 3.2) + 2, 1) for i in range(6)],
                p.ink,
                "Basal bodies",
            )
            p.dots(
                [(cx - 1, cy - 2, 2.5), (cx + 2, cy + 6, 1.1)],
                shade(PLUM),
                "Nuclear granules",
            )


def artery(p):
    # The front ellipse and vessel wall share a projected transverse axis.
    a = math.radians(57)

    def local(d):
        return transform(d, 66, 122, 57)

    p.body(
        local(
            "M-59 0 L-59 -78 C-59 -102 -33 -121 0 -121 C33 -121 59 -102 59 -78 "
            "L59 0 Q0 56 -59 0Z"
        ),
        p.base,
        "Vessel wall",
        2.45,
    )
    p.accent(
        local("M27 -26 L30 -109 Q57 -104 58 -76 L58 -1 L24 20Z"),
        p.deep,
        0.52,
        "Wall shadow",
    )
    p.shine(local("M-52 -21 L-52 -76 Q-50 -101 -33 -105"), 3.55)
    if p.detail >= 2:
        p.stroke(
            local(
                "M-42 -12 Q-43 -53 -38 -90 M-29 -31 Q-30 -58 -27 -102 "
                "M-9 -28 Q-12 -63 -4 -104 M8 -29 Q4 -69 16 -97 "
                "M38 -25 Q32 -71 42 -92 M49 -14 L50 -76"
            ),
            p.deep,
            1.5,
            "Longitudinal fibres",
            0.69,
        )
        p.shine(local("M-19 -90 L-19 -49 M20 -99 L20 -43"), 1.8, 0.43)
    if p.detail == 3:
        p.glaze(
            local("M-53 -2 L-53 -80 Q-40 -113 -2 -117 L-2 -14Z"),
            local("M-39 -13 L-38 -79 Q-34 -98 -29 -100 L-32 -18Z"),
            tint(p.base, 0.88),
            "Adventitial light",
            0.48,
        )
        p.tapers(
            [
                [(118, 41), (110, 53), (114, 65), (115, 79), (113, 92)],
                [(114, 65), (125, 66), (137, 62), (142, 66)],
                [(115, 79), (132, 75), (139, 80), (152, 82)],
                [(110, 53), (103, 53), (94, 56), (81, 57)],
                [(132, 75), (134, 72), (140, 70)],
                [(146, 95), (154, 97), (167, 93), (174, 94)],
                [(154, 97), (152, 104), (144, 109)],
            ],
            shade(p.base, 0.61),
            1.92,
            "Vasa vasorum",
            0.79,
        )
        p.hatch(
            [(102, 150), (121, 134), (154, 118), (163, 109)],
            [(101, 148), (122, 122), (148, 112), (163, 108)],
            23,
            opacity=0.71,
        )
    for rx, ry, c, name in (
        (59, 44, tint(p.base, 0.54), "Tunica externa"),
        (52, 38, p.base, "Tunica media"),
        (41, 29, tint(GOLD, 0.58), "Tunica intima"),
        (35, 24, shade(p.base, 0.62), "Lumen"),
    ):
        p.shape(oval(66, 122, rx, ry, a), c, name, 1.65)
    p.accent(
        local(
            "M-33 -2 C-32 -20 0 -31 23 -14 Q5 -17 -13 -7 Q-21 -3 -23 13 Q-32 8 -33 -2Z"
        ),
        p.ink,
        0.58,
        "Lumen depth",
    )
    p.shine(arc(66, 122, 55, 40.5, 102, 225, 57), 2.25)
    for x, y, r in ((60, 111, -0.37), (72, 131, 0.27)):
        p.shape(oval(x, y, 11.4, 6.7, r), tint(CORAL, 0.1), "Red blood cell", 1.2)
        p.solid(
            oval(x, y - 0.5, 6.1, 3.1, r), shade(CORAL, 0.29), "Cell depression", 0.85
        )
        p.shine(arc(x, y, 9.4, 5, 191, 259, math.degrees(r)), 1.35)
    if p.detail >= 2:
        for j in range(13):
            p.stroke(
                arc(66, 122, 46.5, 33.6, 27.69 * j, 27.69 * j + 14, 57),
                p.deep,
                1.83,
                "Smooth muscle",
                0.88,
            )
    if p.detail == 3:
        p.stroke(
            arc(66, 122, 38.2, 26.8, 0, 360, 57), p.deep, 0.9, "Elastic lamina", 0.72
        )
        p.stroke(
            local("M-46 -52 Q-29 -64 -17 -72 T21 -77 Q46 -74 51 -50"),
            p.deep,
            1.24,
            "Adventitial fibre",
            0.6,
        )
        lamellae = []
        for j in range(43):
            t = j * math.tau / 43
            lamellae.extend(
                [
                    ("M", (54 * math.cos(t), 39 * math.sin(t))),
                    ("L", (57 * math.cos(t + 0.04), 42 * math.sin(t + 0.04))),
                ]
            )
        p.stroke(local(lamellae), p.deep, 0.89, "Outer lamellae", 0.75)


def sarcomere(p):
    p.body(
        "M15 37 L185 37 L185 162 L15 162Z",
        tint(p.base, 0.92),
        "Myofibril segment",
        1.05,
    )
    p.shape(
        [(47, 37), (153, 37), (153, 162), (47, 162)], tint(p.base, 0.71), "A band", 0.86
    )
    p.shape([(84, 37), (116, 37), (116, 162), (84, 162)], p.pale, "H zone", 1.04)
    p.stroke([(100, 39), (100, 160)], p.deep, 2.54, "M line")
    if p.detail == 3:
        p.stroke("M97 38 L97 161 M103 38 L103 161", p.deep, 0.85, "M-band links", 0.71)
    for side in (-1, 1):
        x = 100 + side * 83
        p.tube(
            [(x + side * (-1) ** i * 2, 37 + i * 12.5) for i in range(11)],
            p.base,
            4.9,
            "Z disc",
            1.21,
        )
        for j in range(4):
            y = 47 + j * 35
            p.stroke(
                [(x, y), (100 + side * 16, y)], shade(TEAL, 0.16), 3.4, "Thin filament"
            )
            if p.detail >= 2:
                for turn in (-1, 1):
                    points = [
                        (
                            x - side * (3 + 4.55 * i),
                            y + turn * 1.65 * math.sin(i * 0.97),
                            2.1,
                        )
                        for i in range(15)
                    ]
                    p.dots(
                        points,
                        shade(TEAL, 0.37) if turn < 0 else TEAL,
                        "Actin subunits",
                    )
                if p.detail == 3:
                    path = curve(
                        [
                            (x - side * (3 + i * 4.55), y + 2.1 * math.cos(i * 0.97))
                            for i in range(15)
                        ]
                    )
                    p.stroke(path, tint(GOLD, 0.36), 1.44, "Tropomyosin")
        if p.detail == 3:
            for y in (64.5, 99.5, 134.5):
                p.stroke(
                    curve(
                        [
                            (x - side * (3 + 3 * i), y + (-1) ** i * 2.3)
                            for i in range(10)
                        ]
                    ),
                    p.deep,
                    1.32,
                    "Titin",
                )
    for y in (64.5, 99.5, 134.5):
        p.tube([(48, y), (152, y)], p.base, 6.15, "Thick filament", 1.16)
        for side in (-1, 1):
            heads = []
            for i in range(4):
                x = 100 + side * (17 + i * 10)
                for d in (-1, 1):
                    heads.extend(
                        curve(
                            [
                                (x, y + d * 2),
                                (x + side * 3, y + d * 9),
                                (x + side * 6, y + d * 10),
                            ]
                        )
                    )
            p.stroke(heads, p.deep, 2.15, "Myosin heads")
            if p.detail == 3:
                p.dots(
                    [
                        (
                            100 + side * (23 + i * 10),
                            y + d * 10.79,
                            1.97,
                            2.65,
                            -side * d * 0.31,
                        )
                        for d in (-1, 1)
                        for i in range(4)
                    ],
                    shade(p.base, 0.41),
                    "Myosin motor domains",
                )
                p.shine([(52, y - 1.4), (148, y - 1.4)], 1.28)


def alveoli(p):
    p.body(
        "M68 18 Q84 62 77 72 Q57 77 45 110 L76 119 Q78 98 96 99 "
        "Q117 97 130 117 L152 96 Q123 80 112 64 L99 12Z",
        tint(p.base, 0.44),
        "Alveolar duct",
    )
    p.stroke("M76 38 L105 31 M82 56 L111 48", p.deep, 1.9, "Duct folds")
    p.shine("M79 23 Q97 59 90 73", 3.1)
    sacs = [
        (58, 82, 22),
        (37, 109, 21),
        (43, 139, 22),
        (70, 157, 24),
        (108, 156, 26),
        (141, 141, 26),
        (160, 112, 22),
        (144, 83, 24),
        (115, 92, 22),
        (78, 111, 24),
        (112, 122, 25),
        (71, 137, 22),
    ]
    for i, (x, y, r) in enumerate(sacs):
        c = tint(p.base, 0.54 - 0.13 * (i % 3))
        pts = []
        for k in range(9):
            a = k * math.tau / 9
            d = r * (1 + 0.076 * math.sin(i + k * 2.44))
            pts.append((x + d * math.cos(a), y + d * math.sin(a)))
        p.body(curve(pts, True), c, "Alveolar sac", 1.68)
        p.accent(
            oval(x + 1.6, y + 1.8, r * 0.68, r * 0.72, 0.1), p.pale, 0.64, "Air space"
        )
        p.shine(arc(x, y, r * 0.79, r * 0.75, 189, 275), 2.2)
        if p.detail == 3:
            p.hatch(
                [
                    (x - 0.6 * r, y + 0.66 * r),
                    (x - 0.3 * r, y + 1.05 * r),
                    (x + 0.8 * r, y + 0.92 * r),
                    (x + 0.89 * r, y),
                ],
                [
                    (x - 0.58 * r, y + 0.64 * r),
                    (x - 0.2 * r, y + 0.75 * r),
                    (x + 0.6 * r, y + 0.51 * r),
                    (x + 0.86 * r, y),
                ],
                12,
                opacity=0.58,
                width=0.58,
            )
            p.stroke(
                arc(x, y, r * 0.77, r * 0.75, 24, 111),
                p.deep,
                1.22,
                "Alveolar wall",
                0.68,
            )
            p.grain(x, y, r * 0.68, r * 0.64, 7, p.deep)
    p.tube(
        "M47 29 Q60 47 49 59 C36 69 15 78 23 96 "
        "C31 111 57 89 67 111 C78 136 54 140 61 167",
        BLUE,
        5.1,
        "Pulmonary arteriole",
        1.15,
    )
    p.tube(
        "M122 17 Q119 44 145 58 Q176 69 160 96 C150 111 123 99 133 126 "
        "Q144 154 120 170",
        shade(CORAL, 0.08),
        5.1,
        "Pulmonary venule",
        1.15,
    )
    if p.detail >= 2:
        p.stroke(
            "M28 101 Q10 127 44 132 Q61 134 64 151 M65 110 Q63 87 80 84 "
            "Q112 77 99 111 Q79 130 89 152 Q92 169 105 175",
            shade(BLUE, 0.12),
            2.64,
            "Capillary plexus",
        )
        p.stroke(
            "M162 86 Q193 108 164 126 Q139 143 129 116 "
            "M151 105 Q130 71 114 90 Q107 105 117 120 Q134 147 105 151 L92 149",
            shade(CORAL, 0.13),
            2.64,
            "Capillary plexus",
        )
        p.stroke(
            "M43 132 Q39 157 64 155 Q81 158 88 149 M105 175 Q113 153 125 155",
            PLUM,
            2.05,
            "Capillary branches",
        )
    if p.detail == 3:
        p.stroke(
            "M28 82 C47 72 52 64 64 71 Q70 74 80 84 "
            "M45 99 Q38 88 56 77 Q73 65 83 77 L88 84 "
            "M43 100 Q38 112 58 124 M30 127 Q45 100 64 125 "
            "M60 167 Q82 179 92 163 M28 111 Q41 110 40 99",
            shade(BLUE, 0.12),
            1.42,
            "Arteriolar capillaries",
            0.86,
        )
        p.stroke(
            "M145 58 Q130 70 142 80 L150 101 M145 76 Q157 77 165 87 "
            "M150 76 Q110 59 112 96 M144 129 Q156 122 164 126 "
            "M158 129 Q159 156 137 154 M133 140 Q144 164 120 170 "
            "M128 127 Q123 116 112 112",
            shade(CORAL, 0.14),
            1.45,
            "Venular capillaries",
            0.82,
        )
        p.stroke(
            "M80 84 Q86 67 103 75 Q111 81 119 86 M99 111 Q107 104 117 104 "
            "M93 119 Q111 128 116 120 M92 119 Q94 140 114 129 "
            "M102 129 Q104 147 116 150 M92 149 C72 145 85 124 71 118 "
            "M82 145 Q83 124 60 126 M89 158 Q104 163 111 157 "
            "M99 151 L103 162 M61 164 L72 155",
            shade(PLUM, 0.13),
            1.46,
            "Alveolar capillary network",
            0.88,
        )


def villus(p):
    p.body(
        "M15 156 Q25 135 36 144 Q48 154 53 135 C58 116 56 76 62 56 "
        "C65 33 79 17 100 17 C121 17 135 33 138 56 "
        "C144 76 142 116 147 135 Q152 154 164 144 "
        "Q177 135 185 156 L185 184 L15 184Z",
        p.light,
        "Intestinal epithelium",
    )
    p.body(
        "M22 178 Q34 155 48 162 C60 168 67 154 69 138 "
        "C72 119 71 77 76 60 C79 45 87 35 100 35 "
        "C113 35 121 45 124 60 C129 77 128 119 131 138 "
        "C133 154 140 168 152 162 Q166 155 178 178Z",
        tint(p.base, 0.81),
        "Lamina propria",
        1.48,
    )
    p.grain(101, 112, 22, 59, 45, p.deep)
    p.body(
        "M90 174 C94 127 87 59 100 56 Q109 55 109 87 L111 174Z",
        tint(TEAL, 0.38),
        "Central lacteal",
        1.65,
    )
    p.shine("M97 72 L98 144", 2.05)
    p.tube(
        "M62 178 Q85 167 82 130 C80 78 86 44 100 44 Q107 44 113 57",
        CORAL,
        4.4,
        "Arteriole",
        1.05,
    )
    p.tube("M137 177 Q118 169 118 134 Q122 82 113 57", BLUE, 4.4, "Venule", 1.05)
    if p.detail >= 2:
        p.stroke(
            "M82 100 Q68 117 81 135 M82 123 Q71 143 78 160 M82 79 Q75 74 85 62",
            shade(CORAL, 0.08),
            1.9,
            "Capillary branches",
        )
        p.stroke(
            "M118 96 Q132 109 119 128 M118 123 Q128 131 120 154 M117 77 Q124 70 112 55",
            shade(BLUE, 0.08),
            1.9,
            "Capillary branches",
        )
    cells, goblets = [], []
    for side in (-1, 1):
        for i in range(7):
            y = 60 + i * 13
            x = 100 + side * (34.4 - 3.1 * math.exp(-i / 1.45) + 4.2 * (i / 6) ** 3)
            if p.detail == 3 and (side, i) in ((-1, 2), (1, 4)):
                goblets.append((x, y, side))
            cells.append((x, y, side * 0.09))
        for j in range(3):
            a = side * (0.4 + j * 0.38)
            cells.append(
                (100 + 30 * math.sin(a), 57 - 30 * math.cos(a), a - math.pi / 2)
            )
    cells.append((100, 27, -math.pi / 2))
    p.dots(
        [(x, y, 4.35, 2.55, a) for x, y, a in cells],
        shade(PLUM),
        "Epithelial nuclei",
        0.92,
    )
    if p.detail >= 2:
        for x, y, a in cells:
            p.stroke(
                transform("M-6.6 5.9 L6.6 5.9", x, y, math.degrees(a)),
                p.deep,
                1.03,
                "Cell border",
                0.83,
            )
        p.stroke(
            "M26 150 Q45 167 57 146 M143 146 Q155 167 174 150",
            p.deep,
            1.44,
            "Crypt epithelium",
            0.77,
        )
    if p.detail == 3:
        for x, y, side in goblets:
            p.shape(
                transform(
                    "M-4.8 2 Q-6.8 0 -4.8 -2 C-1 -2 -2 -6 5 -4 L7 -3 L7 3 "
                    "Q2 5 0 4 Q-2 2 -4.8 2Z",
                    x,
                    y,
                    0 if side == 1 else 180,
                ),
                tint(TEAL, 0.66),
                "Goblet cell",
                0.88,
            )
            p.dots(
                [(x - side * 4, y, 1.5, 1.08, 0)], shade(PLUM), "Goblet cell nucleus"
            )
            p.dots(
                [(x + side * u, y + v, 1.1) for u, v in ((1, 0), (4, -1.7), (4, 1.7))],
                TEAL,
                "Mucin granules",
            )
        # The brush border is a fringe of projections on the apical side
        # of the epithelium. Continue it over the dome as well as the flanks.
        border = []
        for side in (-1, 1):
            for i in range(27):
                y = 57 + 3.1 * i
                r = 43.5 - 5.5 * math.exp(-i / 5.25) + 3.8 * (i / 26) ** 5
                x = 100 + side * r
                border.extend([("M", (x, y)), ("L", (x + side * 3.9, y - 0.54))])
            for i in range(19):
                a = side * (i + 0.5) * math.pi / 38
                border.extend(
                    [
                        ("M", (100 + 37.9 * math.sin(a), 57 - 40 * math.cos(a))),
                        ("L", (100 + 42.4 * math.sin(a), 57 - 44 * math.cos(a))),
                    ]
                )
        p.stroke(border, p.deep, 0.96, "Brush border", 0.84)
        p.stroke(
            "M94 94 Q95 142 94 166 M105 69 L107 169 "
            "M84 156 Q90 162 85 171 M116 150 Q110 162 120 171",
            shade(TEAL, 0.27),
            0.97,
            "Longitudinal fibres",
            0.79,
        )
