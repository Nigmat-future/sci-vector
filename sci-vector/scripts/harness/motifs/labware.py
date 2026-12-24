"""Glass, plastic and liquid, using native contour and reflection paths."""

from __future__ import annotations

from ._brush import BLUE, GOLD, STEEL, WHITE, arc, oval, shade, tint, transform


def flask(p):
    p.body(
        "M78 24 L122 24 L122 70 L174 159 Q183 177 160 181 "
        "Q100 190 40 181 Q17 177 26 159 L78 70Z",
        tint(p.base, 0.87),
        "Glass flask",
        2.3,
    )
    p.accent(
        "M112 31 L120 31 L120 71 L172 160 Q178 173 163 177 "
        "L147 178 L117 88 Q112 73 112 67Z",
        p.base,
        0.33,
        "Glass refraction",
    )
    p.body(
        "M61 112 Q104 105 139 112 L167 162 Q171 171 158 174 "
        "Q100 183 42 174 Q29 171 33 162Z",
        tint(p.base, 0.19),
        "Liquid",
        1.44,
    )
    p.accent(
        "M39 156 Q92 177 164 157 Q173 172 151 174 Q84 180 41 173 Q30 169 39 156Z",
        p.deep,
        0.46,
        "Liquid depth",
    )
    p.glaze(
        "M61 113 L139 113 L166 163 Q169 173 155 173 Q107 180 40 173 Q30 172 35 162Z",
        "M69 115 L89 115 L85 165 Q80 169 70 169 Q61 170 55 168 Q51 167 53 159Z",
        tint(p.base, 0.91),
        "Light through liquid",
        0.36,
    )
    p.hatch(
        [(34, 168), (45, 180), (149, 180), (166, 168)],
        [(35, 167), (49, 171), (143, 169), (165, 166)],
        49,
        color=p.deep,
        opacity=0.61,
        width=0.57,
    )
    p.shape(oval(100, 112, 39.1, 5.7), p.light, "Meniscus", 1.19)
    p.shine(arc(99, 112, 33, 3.4, 182, 276), 1.9)
    p.body(oval(100, 23, 28, 7), p.light, "Neck lip", 1.77)
    p.shape(oval(100, 22, 21, 3.65), shade(p.base, 0.35), "Flask mouth", 1.19)
    p.shine("M85 34 L85 68 Q84 74 80 81 L64 109 M59 119 L39 158", 4.13, 0.92)
    p.shine("M88 75 L71 107 M70 134 L61 151", 2.1, 0.74)
    p.stroke("M40 179 Q98 190 160 179", p.deep, 1.5, "Base rim", 0.88)
    if p.detail >= 2:
        for i in range(6):
            y = 83 + i * 12
            x = 119 + i * 7
            p.stroke(
                [(x - 13 if not i % 2 else x - 7, y), (x, y)],
                p.deep,
                1.81,
                "Graduation",
            )
        for x, y, r in (
            (93, 137, 5),
            (117, 155, 3.8),
            (77, 158, 2.6),
            (101, 124, 2.45),
        ):
            p.bead(x, y, r, tint(p.base, 0.65), "Bubble", 1.03)
    if p.detail == 3:
        p.stroke(
            "M80 29 Q100 36 120 29 M81 35 L81 68 Q81 71 78 76 L32 156 "
            "M118 34 L118 69 L168 157 M29 167 Q28 174 40 176 M172 167 Q170 175 158 176",
            p.deep,
            0.9,
            "Inner glass wall",
            0.66,
        )
        p.stroke(
            "M79 26 Q99 31 121 26 M69 113 Q95 119 131 114",
            p.deep,
            0.86,
            "Refracted rim",
            0.67,
        )
        p.stroke(
            "M92 34 L92 68 M105 33 L105 61 M159 167 L151 153",
            p.deep,
            0.98,
            "Refracted edge",
            0.68,
        )
        p.dots(
            [
                (89, 149, 1.6),
                (91, 157, 1.2),
                (126, 145, 1),
                (110, 133, 1.33),
                (85, 130, 1.21),
            ],
            p.pale,
            "Microbubbles",
        )


def petri_dish(p):
    # An offset translucent lid behind the shallow base distinguishes this
    # shape from a bowl in both monochrome and colored views.
    def lid(d):
        return transform(d, 111, 65, -17)

    glass = tint(BLUE, 0.76)
    p.body(
        lid("M-77 0 L-77 15 C-77 49 77 49 77 15 L77 0Z"),
        tint(BLUE, 0.54),
        "Lid wall",
        1.8,
    )
    p.body(lid(oval(0, 0, 77, 26.5)), tint(BLUE, 0.9), "Petri dish lid", 1.97)
    p.stroke(lid(oval(0, 0, 71, 22)), shade(BLUE, 0.21), 1.25, "Lid inner rim", 0.82)
    p.shine(lid(arc(0, 0, 68, 19, 196, 291)), 2.89)
    p.accent(
        lid("M-50 9 Q-39 -6 -28 -17 L4 -19 L-12 18Z M-4 18 L10 -19 L22 -18 L9 18Z"),
        WHITE,
        0.88,
        "Lid reflection",
    )
    if p.detail >= 2:
        p.stroke(
            lid("M-66 14 L-66 25 M67 14 L67 26"), shade(BLUE, 0.31), 1.28, "Lid bevel"
        )
    if p.detail == 3:
        p.shine(lid("M-57 10 L-48 -4 M36 6 L44 -12"), 2.12)
        p.stroke(lid(arc(0, 6, 75, 26, 0, 178)), shade(BLUE), 0.91, "Lid lip", 0.7)
    p.body(
        "M14 112 L14 138 C14 181 177 181 177 138 L177 112Z", glass, "Glass wall", 2.1
    )
    p.shape(
        "M20 118 L20 137 C20 171 171 171 171 137 L171 118Z",
        p.base,
        "Medium, side view",
        1.23,
    )
    p.body(oval(95.5, 112, 81.5, 31), tint(BLUE, 0.83), "Dish rim", 1.85)
    p.body(oval(95.5, 113.5, 75.5, 25.5), tint(p.base, 0.28), "Medium surface", 1.4)
    p.glaze(
        oval(95.5, 113.5, 74.6, 24.8),
        oval(80, 108, 43, 9),
        tint(p.base, 0.93),
        "Light through medium",
        0.51,
    )
    p.hatch(
        [(20, 140), (34, 170), (158, 170), (171, 140)],
        [(22, 138), (37, 160), (155, 161), (168, 138)],
        59,
        color=shade(p.base, 0.42),
    )
    p.accent(
        "M24 119 C47 98 136 94 168 118 Q173 111 160 102 C127 82 20 87 21 114Z",
        p.deep,
        0.27,
        "Wall refraction",
    )
    p.shine(arc(95.5, 113, 69, 21, 189, 295), 2.57)
    p.shine(
        "M23 131 L23 143 M31 137 L31 149 M151 139 L151 149 M163 135 L163 144", 3.1, 0.86
    )
    if p.detail >= 2:
        p.stroke("M22 148 C56 170 144 168 169 147", p.deep, 1.43, "Glass foot", 0.78)
        p.shine(arc(96, 116, 67, 18, 6, 90), 2.7, 0.8)
    if p.detail == 3:
        p.stroke(
            "M19 114 Q18 126 44 132 M170 112 Q171 124 150 130",
            p.deep,
            1.07,
            "Meniscus",
            0.69,
        )
        p.stroke(
            "M18 129 C31 153 157 155 174 129 M24 143 C44 163 151 163 168 143",
            shade(p.base, 0.27),
            0.94,
            "Double glass edge",
            0.67,
        )
        p.stroke(arc(95, 114, 72, 22.3, 173, 358), p.deep, 0.93, "Surface rim", 0.72)


def pipette(p):
    def local(d):
        return transform(d, 100, 100, 40)

    p.body(
        local("M-8 46 L9 46 L6 74 L2 110 L-2 110 L-6 73Z"),
        tint(p.base, 0.76),
        "Disposable tip",
        1.75,
    )
    p.accent(local("M2 55 L8 52 L2 107 L0 107Z"), p.base, 0.51, "Tip refraction")
    p.shape(local("M-8 22 L8 22 L8 53 L-8 53Z"), tint(STEEL, 0.4), "Shaft", 1.6)
    p.shape(
        local("M-11 13 L11 13 L10 40 L-11 40Z"),
        tint(STEEL, 0.75),
        "Ejector sleeve",
        1.56,
    )
    p.shape(local("M-6 -98 L6 -98 L6 -77 L-6 -77Z"), STEEL, "Plunger rod", 1.47)
    p.body(
        local("M-13 -104 Q0 -109 13 -104 L13 -96 Q0 -92 -13 -96Z"), p.base, "Plunger"
    )
    p.shape(
        local("M18 -82 Q28 -87 30 -78 L29 -60 L18 -60Z"),
        tint(GOLD, 0.09),
        "Ejector button",
        1.51,
    )
    p.body(
        local(
            "M-18 -77 Q-15 -84 0 -84 Q20 -84 21 -72 L20 -57 "
            "Q20 -49 33 -47 Q43 -43 37 -37 Q31 -34 20 -36 "
            "L17 7 Q16 19 10 23 L-11 23 Q-18 12 -17 -14Z"
        ),
        tint(STEEL, 0.84),
        "Pipette body",
        2.13,
    )
    p.glaze(
        local("M-11 -63 Q6 -68 19 -59 L15 8 L10 20 L-5 18 L-12 1Z"),
        local("M8 -56 Q13 -58 18 -56 L14 6 L10 18 L7 17 L10 2Z"),
        shade(STEEL, 0.33),
        "Handle shade",
        0.43,
    )
    p.shape(
        local("M-18 -73 Q-16 -84 0 -84 Q21 -84 21 -72 L20 -62 Q1 -69 -18 -62Z"),
        p.base,
        "Collar",
        1.54,
    )
    p.shape(
        local("M-17 -56 L-9 -59 Q-15 -9 -6 16 L-14 16 L-17 -5Z"), p.base, "Grip", 1.16
    )
    p.accent(
        local("M12 -62 L19 -61 L15 9 L10 21 L4 21 Q14 -8 12 -62Z"),
        shade(STEEL, 0.42),
        0.35,
        "Housing bevel",
    )
    p.body(
        local("M-6 -44 Q2 -47 10 -44 L10 -17 Q3 -15 -6 -17Z"),
        shade(STEEL, 0.64),
        "Readout window",
        1.45,
    )
    p.shape(local("M-13 16 L13 16 L12 28 L-12 28Z"), p.base, "Shaft lock", 1.48)
    p.shine(
        local("M-10 -78 Q-2 -81 8 -78 M-15 -48 L-14 -16 M-6 32 L-6 37 M-4 56 L-2 81"),
        2.15,
        0.77,
    )
    if p.detail >= 2:
        for i in range(3):
            y = -40 + i * 8
            p.stroke(
                local(f"M-2 {y} L6 {y}"),
                WHITE if i < 2 else GOLD,
                2.67,
                "Readout segment",
            )
        p.stroke(
            local("M-9 49 L9 49 M-8 -100 L7 -100 M-5 59 L5 59"),
            p.deep,
            1.24,
            "Assembly seam",
        )
    if p.detail == 3:
        p.stroke(
            local("M-9 20 L-9 25 M-5 20 L-5 25 M-1 20 L-1 25 M3 20 L3 25 M7 20 L7 25"),
            p.deep,
            1.15,
            "Collar knurling",
        )
        p.shine(local("M13 -47 L12 -5 M-3 -93 L-3 -87"), 1.6)
        p.stroke(
            local(
                "M-12 -102 Q-6 -106 11 -103 M-5 -90 L5 -90 M-6 -86 L6 -86 "
                "M-16 -69 Q0 -75 19 -69 M-14 -62 L-11 -63 M-5 -12 L9 -12 "
                "M-8 31 L-8 37 M7 29 L7 39 M4 54 L1 101 M-4 62 L-1 96"
            ),
            p.deep,
            0.98,
            "Moulded edge and tip lumen",
            0.79,
        )
        p.stroke(
            local(
                "M-14 -39 L-12 -40 M-14 -32 L-12 -33 M-14 -25 L-12 -26 "
                "M-14 -18 L-12 -19 M-14 -11 L-12 -12 M-14 -4 L-12 -5"
            ),
            tint(p.base, 0.89),
            1.15,
            "Grip texture",
            0.84,
        )


def microtube(p):
    def local(d):
        return transform(d, 86, 102, 14)

    glass = tint(p.base, 0.83)
    p.body(
        local("M-30 -49 L30 -49 L27 25 L9 77 Q0 90 -9 77 L-27 25Z"),
        glass,
        "Conical tube",
        2.2,
    )
    p.accent(
        local("M12 -39 L27 -40 L24 28 L5 77 Q9 26 12 -39Z"),
        p.base,
        0.31,
        "Plastic wall",
    )
    p.body(
        local("M-23 12 L23 12 L22 24 L6 72 Q0 81 -6 72 L-22 24Z"),
        p.base,
        "Liquid",
        1.52,
    )
    p.glaze(
        local("M-22 13 L22 13 L21 24 L5 72 Q0 79 -5 72 L-21 24Z"),
        local("M-16 15 L-5 15 L-6 24 L-3 63 Q-3 67 -4 64 L-15 24Z"),
        p.pale,
        "Light through sample",
        0.58,
    )
    p.shape(local(oval(0, 12, 23, 5)), p.light, "Meniscus", 1.23)
    p.shine(local("M-21 -31 L-19 11 M-17 21 L-6 59"), 3.73)
    p.body(
        local("M-35 -54 L35 -54 L35 -43 Q2 -30 -35 -43Z"),
        tint(p.base, 0.54),
        "Reinforced rim",
        1.7,
    )
    p.body(local(oval(0, -54, 35, 9)), tint(p.base, 0.65), "Tube mouth", 1.76)
    p.shape(local(oval(0, -54, 27, 5.65)), shade(p.base, 0.36), "Opening", 1.37)
    p.shine(local(arc(0, -53, 30, 6.5, 14, 149)), 2.05)
    p.tube("M129 65 Q142 71 151 65 L155 59", p.light, 7, "Cap hinge", 1.27)

    def lid(d):
        return transform(d, 157, 43, -53, 0.93)

    p.body(lid("M-35 -5 L-34 5 Q-2 19 35 5 L35 -5Z"), p.base, "Cap skirt", 1.64)
    p.body(lid(oval(0, -5, 35, 10)), p.light, "Flip cap", 1.82)
    p.shape(
        lid("M-26 -14 L26 -14 L26 -6 Q0 6 -26 -6Z"),
        tint(p.base, 0.37),
        "Cap seal",
        1.22,
    )
    p.shape(lid(oval(0, -14, 26, 6.3)), glass, "Cap underside", 1.36)
    p.shine(lid(arc(0, -14, 20, 4, 162, 283)), 1.9)
    if p.detail >= 2:
        for i in range(5):
            y = -25 + 11 * i
            p.stroke(
                local(f"M{5 if i % 2 == 0 else 9} {y} L18 {y}"),
                p.deep,
                1.68,
                "Graduation",
            )
        p.shine(local(arc(0, 12, 18, 3, 180, 294)), 1.7)
    if p.detail == 3:
        p.stroke(
            local("M-30 -47 Q-12 -42 0 -42 M-23 25 L-15 48 M15 48 L23 25"),
            p.deep,
            1.22,
            "Moulded edge",
            0.73,
        )
        p.stroke(
            local(
                "M-26 -35 L-24 23 L-6 74 M25 -35 L24 21 L7 70 "
                "M-9 71 Q-1 87 9 73 M-33 -49 Q0 -36 33 -49"
            ),
            p.deep,
            0.98,
            "Inner wall and lip",
            0.79,
        )
        p.stroke(
            lid("M-31 3 Q2 13 32 2 M-22 -9 Q1 -3 22 -9"),
            p.deep,
            1.13,
            "Seal moulding",
            0.79,
        )


def well_plate(p):
    p.body(
        "M10 91 L66 37 L190 78 L190 110 L134 164 L10 123Z",
        tint(p.base, 0.51),
        "Plate body",
        2.11,
    )
    p.shape(
        [(134, 132), (190, 78), (190, 110), (134, 164)],
        shade(p.base, 0.18),
        "Side wall",
        1.5,
    )
    p.accent(
        "M12 113 L134 153 L189 100 L189 109 L134 162 L12 122Z",
        p.deep,
        0.55,
        "Plate foot",
    )
    if p.detail == 3:
        for i in range(6):
            x, y = 20 + i * 124 / 6, 96 + i * 41 / 6
            p.accent(
                f"M{x - 8} {y - 5} L{x + 8} {y} L{x + 8} {y + 16} Q{x} {y + 21} {x - 8} {y + 12}Z",
                tint(p.base, 0.98),
                0.37,
                "Well silhouette",
            )
        for i in range(4):
            x, y = 141 + i * 14, 129 - i * 13.5
            p.stroke([(x, y + 3), (x, y + 19)], p.deep, 1.28, "Side ribs", 0.82)
            p.shine([(x + 2, y + 2), (x + 2, y + 17)], 1.1, 0.68)
    p.body("M10 91 L66 37 L190 78 L134 132Z", tint(p.base, 0.84), "Plate deck", 1.83)
    for j in range(4):
        for i in range(6):
            x = 66 + (i + 0.5) * 124 / 6 - (j + 0.5) * 14
            y = 37 + (i + 0.5) * 41 / 6 + (j + 0.5) * 13.5
            p.shape(oval(x, y, 9.69, 6.46, -0.08), p.base, "Well", 1.15)
            if p.detail >= 2:
                p.shape(
                    oval(x + 0.35, y + 0.61, 7.14, 4.16, -0.08),
                    tint(p.base, 0.64),
                    "Well floor",
                    0.84,
                )
                p.shine(arc(x, y, 8.48, 5.13, 176, 280, -5), 1.07)
            if p.detail == 3:
                p.stroke(
                    arc(x, y, 5.95, 3.71, 193, 325, -5),
                    p.deep,
                    0.86,
                    "Well bevel",
                    0.72,
                )
    p.shine("M15 97 L129 135 M15 103 L82 125", 2.1, 0.83)
    if p.detail >= 2:
        p.stroke("M12 113 L134 153 L189 100", p.deep, 1.39, "Skirt edge", 0.88)
        for i in range(6):
            x, y = 20 + i * 124 / 6, 100 + i * 41 / 6
            p.stroke([(x, y), (x, y + 11)], p.base, 1.2, "Side ribs", 0.72)
