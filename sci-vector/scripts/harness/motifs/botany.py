"""Botanical plates, with sections and surface views kept distinct."""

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
    reflect,
    shade,
    tint,
    transform,
)


def _plastid(p, x, y, angle, scale=1):
    green = shade(p.base, 0.25)
    p.shape(
        oval(x, y, 12 * scale, 5.6 * scale, math.radians(angle)),
        green,
        "Chloroplast",
        1.16,
    )
    if p.detail >= 2:
        p.stroke(
            transform(
                "M-6 -2 L-6 2 M-2 -3 L-2 3 M2 -3 L2 3 M6 -2 L6 2", x, y, angle, scale
            ),
            tint(p.base, 0.72),
            1.45 * scale,
            "Grana",
        )


def plant_cell(p):
    p.body(
        "M22 38 Q24 28 39 26 L133 15 Q145 13 151 22 L181 62 "
        "Q186 71 183 87 L173 146 Q171 159 160 163 L80 185 "
        "Q68 188 59 181 L21 142 Q15 134 16 122Z",
        p.base,
        "Cell wall",
        2.5,
    )
    p.accent(
        "M19 128 L66 174 L162 150 L181 84 L171 148 Q169 159 154 163 "
        "L77 183 Q65 186 58 177 L20 140Z",
        p.deep,
        0.43,
        "Wall thickness",
    )
    p.body(
        "M30 43 Q31 36 41 35 L133 24 Q142 23 146 30 L173 66 "
        "Q177 70 174 88 L164 145 Q162 153 155 155 L78 175 "
        "Q71 178 65 173 L29 137 Q24 131 25 121Z",
        tint(p.base, 0.76),
        "Cytoplasm",
        1.45,
    )
    p.grain(95, 92, 66, 57, 65, p.deep)
    p.body(
        "M52 63 C61 45 103 43 124 49 C151 57 158 82 146 111 "
        "C141 128 121 141 102 141 Q90 139 88 117 Q85 100 63 100 "
        "C49 99 44 79 52 63Z",
        tint(TEAL, 0.71),
        "Central vacuole",
        1.6,
    )
    p.accent(
        "M57 93 C102 105 81 117 117 122 Q135 123 149 96 "
        "Q139 136 106 140 Q95 142 89 122 Q85 102 57 98Z",
        TEAL,
        0.25,
        "Vacuole depth",
    )
    p.shine("M58 70 Q62 53 93 53 M100 52 L108 52", 3.4)
    p.hatch(
        [(91, 125), (99, 158), (144, 132), (150, 85)],
        [(93, 124), (107, 138), (135, 119), (148, 84)],
        30,
        opacity=0.47,
    )
    p.body(oval(63, 124, 21, 18, 0.38), tint(PLUM, 0.38), "Nucleus", 1.65)
    p.bead(60, 123, 8.7, PLUM, "Nucleolus")
    p.shine(arc(63, 124, 16, 14, 190, 268, 18), 1.7)
    for x, y, a in (
        (45, 53, -48),
        (82, 37, -9),
        (126, 36, 14),
        (157, 69, 61),
        (157, 116, 100),
        (136, 143, -20),
        (84, 160, -16),
        (37, 96, 94),
    ):
        _plastid(p, x, y, a)
    if p.detail >= 2:
        for x, y, a in ((109, 151, -19), (38, 74, 71), (147, 48, 46)):
            p.shape(oval(x, y, 7.5, 3.6, math.radians(a)), CORAL, "Mitochondrion", 1)
            p.stroke(
                transform("M-4 1 L-2 -1.5 L0 1.5 L2 -1.5 L4 1", x, y, a),
                p.deep,
                0.95,
                "Cristae",
            )
        p.stroke(
            "M42 128 Q50 154 78 146 M49 142 Q57 154 71 152 M87 118 Q87 137 79 141",
            shade(PLUM),
            1.65,
            "Endoplasmic reticulum",
        )
    if p.detail == 3:
        p.stroke(
            "M51 27 L52 34 M57 26 L58 33 M105 21 L106 28 M111 20 L112 27 "
            "M178 96 L171 94 M177 101 L170 99 M131 163 L133 170 M125 165 L127 171 "
            "M19 87 L26 87 M19 93 L26 93",
            p.deep,
            1.1,
            "Wall channels",
        )
        p.stroke(
            "M36 36 Q39 30 137 21 Q142 21 145 24 M178 74 Q178 89 168 146 "
            "M166 151 Q164 155 157 158 L77 180 Q70 183 64 179 L26 141 "
            "M28 42 L22 125 Q22 132 27 136",
            p.deep,
            0.98,
            "Wall lamellae",
            0.72,
        )
        p.stroke(
            "M53 119 Q59 111 70 114 M68 136 C73 137 81 129 79 123 "
            "M40 110 Q33 121 39 128 M39 131 Q42 139 47 141",
            shade(PLUM),
            1.18,
            "Nuclear envelope folds",
            0.72,
        )
        p.dots(
            [(67, 110, 1.2), (75, 118, 1.6), (51, 131, 1.2), (74, 128, 1.3)],
            shade(PLUM),
            "Chromatin foci",
            0.86,
        )


def stoma(p):
    # A pair of opposed kidney-shaped guard cells in the epidermal mosaic.
    p.shape(
        "M20 53 Q36 60 37 43 C40 25 63 34 78 24 Q95 12 104 22 "
        "Q121 32 137 21 Q151 15 157 42 Q161 53 177 55 Q187 62 177 83 "
        "Q169 95 180 107 Q192 118 182 127 C155 130 171 160 151 162 "
        "Q129 159 126 173 Q121 186 102 177 Q87 167 77 176 Q65 184 54 167 "
        "Q43 149 27 149 Q12 146 21 126 Q31 110 18 101 Q9 94 20 82 Q26 73 20 53Z",
        p.pale,
        "Surrounding epidermis",
        1.3,
    )
    p.stroke(
        "M20 81 Q35 76 39 86 Q43 91 52 88 M37 42 Q55 42 63 58 "
        "M102 21 Q92 31 100 43 M151 27 Q143 44 150 57 M177 83 Q162 88 161 99 "
        "M180 127 Q164 121 153 133 M127 173 Q129 155 115 152 M54 167 Q63 152 58 141 "
        "M20 128 Q38 120 43 130 L51 122",
        p.deep,
        1.3,
        "Epidermal cell walls",
        0.72,
    )
    p.shape(
        "M100 41 C132 66 134 128 100 161 C66 128 68 66 100 41Z",
        shade(p.base, 0.82),
        "Stomatal pore",
        2.1,
    )
    for side in (-1, 1):

        def mirror(d, side=side):
            return reflect(transform(d, 100, 0), x=100 if side < 0 else None)

        p.body(
            mirror(
                "M0 43 C4 23 34 33 48 52 C75 84 66 136 37 156 "
                "C20 170 5 167 0 156 C-4 146 10 134 15 117 "
                "C21 97 16 78 7 63 Q0 52 0 43Z"
            ),
            p.light,
            "Guard cell",
        )
        p.accent(
            mirror("M1 43 Q44 91 16 137 L4 157 Q-1 152 6 141 C23 111 27 90 5 58Z"),
            p.deep,
            0.63,
            "Thick inner wall",
        )
        p.stroke(mirror("M3 46 C31 81 25 121 4 154"), p.deep, 2.1, "Inner wall")
        p.shine(mirror("M13 39 Q28 39 38 51 M51 70 Q61 90 55 114"), 2.9)
        p.hatch(
            [
                (100 + side * 60, 94),
                (100 + side * 63, 126),
                (100 + side * 30, 173),
                (100 + side * 10, 161),
            ],
            [
                (100 + side * 58, 94),
                (100 + side * 52, 122),
                (100 + side * 21, 164),
                (100 + side * 10, 159),
            ],
            27,
            opacity=0.44,
        )
        p.grain(100 + side * 38, 100, 14, 41, 23, p.deep)
        p.body(
            oval(100 + side * 40, 99, 9.4, 12, side * 0.17),
            tint(PLUM, 0.39),
            "Nucleus",
            1.4,
        )
        p.bead(100 + side * 42, 98, 3.55, PLUM, "Nucleolus", 0.95)
        for x, y, a in ((21, 53, 30), (39, 74, 57), (44, 123, -54), (22, 145, -42)):
            _plastid(p, 100 + side * x, y, a if side == 1 else 180 - a, 0.68)
        if p.detail >= 2:
            p.stroke(
                mirror(
                    "M28 89 L34 86 M29 96 L33 95 M26 111 L31 114 "
                    "M23 124 L28 129 M17 65 L23 61 M12 137 L18 142"
                ),
                p.deep,
                1.26,
                "Radial wall fibres",
                0.76,
            )
        if p.detail == 3:
            p.dots(
                [
                    (100 + side * x, y, 1.5)
                    for x, y in (
                        (19, 44),
                        (28, 73),
                        (49, 88),
                        (33, 123),
                        (21, 134),
                        (36, 139),
                        (50, 113),
                    )
                ],
                p.deep,
                "Cytoplasmic granules",
                0.76,
            )


def pollen(p):
    # An echinate exine in surface view. Equal steps in height sample equal
    # areas on the hemisphere. Foreshorten the bases towards the silhouette.
    radius = 70
    count = 43
    gold_angle = math.pi * (3 - math.sqrt(5))
    pores = {1, 10, 11, 17, 21, 28}
    umber = shade(p.base, 0.61)
    p.body(oval(100, 100, radius, radius), p.base, "Pollen exine", 1.8)
    if p.style == "atlas":
        # Offset glazes keep the highlight inside the sphere and build a
        # denser shadow on the side opposite the incident light.
        p.accent(oval(100, 100, 69.4, 69.4), umber, 0.62, "Outer wall")
        for i in range(28):
            t = i / 28
            size = 69.6 - 46 * t
            p.accent(
                oval(100 - 24 * t, 100 - 31 * t, size, size),
                tint(p.base, t * 0.77),
                0.09,
                "Exine modelling",
            )
    p.hatch(
        [(42, 136), (78, 197), (185, 164), (167, 86)],
        [(44, 135), (81, 167), (164, 139), (165, 86)],
        74,
        opacity=0.59,
    )
    if p.detail >= 2:
        # Pits on the wall contract radially with the same projection as
        # the larger ornament. Each colour uses a single compound path.
        flecks, lights = [], []
        total = 350 if p.detail == 2 else 840
        for i in range(total):
            z = (i + 0.5) / total
            a = i * gold_angle + p.rng.uniform(-0.017, 0.017)
            r = (radius - 1.6) * math.sqrt(1 - z * z)
            x, y = 100 + r * math.cos(a), 100 + r * math.sin(a)
            d = 0.67 + 0.3 * math.sin(i * 19.23)
            flecks.append((x, y, max(z, 0.38) * d, d, a))
            if p.modelled:
                lights.append((x - 0.42, y + 0.69, 0.35 * z, 0.59 * d, a))
        p.dots(flecks, umber, "Exine perforations", 0.63)
        p.dots(lights, tint(GOLD, 0.94), "Perforation edges", 0.56)
    for i in reversed(range(count)):
        a = i * gold_angle + 0.3
        z = 1 - (i + 0.5) / count
        q = math.sqrt(1 - z * z)
        u, v = math.cos(a), math.sin(a)
        x, y = 100 + radius * q * u, 100 + radius * q * v
        angle = math.degrees(a)
        light = 0.14 - 0.27 * (u + v) * q
        c = tint(p.base, light) if light >= 0 else shade(p.base, -light)
        if i in pores:
            p.shape(oval(x, y, 11.5 * z, 11.5, a), c, "Aperture rim", 1.17)
            p.shape(oval(x, y, 7.4 * z, 7.4, a), umber, "Germ pore", 1.1)
            if p.detail == 3:
                ridges = []
                for j in range(26):
                    t = j * math.tau / 26
                    dx = z * math.cos(t) * u - math.sin(t) * v
                    dy = z * math.cos(t) * v + math.sin(t) * u
                    ridges.extend(
                        [
                            ("M", (x + 8.1 * dx, y + 8.1 * dy)),
                            ("L", (x + 10.3 * dx, y + 10.3 * dy)),
                        ]
                    )
                p.stroke(ridges, umber, 0.61, "Annular ridges", 0.78)
            p.shine(arc(x, y, 9.2 * z, 9.2, 170 - angle, 272 - angle, angle), 1.6)
            if p.detail == 3:
                p.stroke(
                    arc(x, y, 5.4 * z, 5.4, 11 - angle, 130 - angle, angle),
                    p.light,
                    0.96,
                    "Inner lip",
                    0.8,
                )
            continue

        def place(d, x=x, y=y, angle=angle):
            return transform(d, x, y, angle)

        r = 6.25 + 0.81 * math.cos(i * 11.1)
        h = (15.3 + 2.1 * math.sin(i * 8.91)) * q
        b = 1.32 * r * z
        if z > 0.42:
            p.accent(
                oval(x + 1.38, y + 1.67, r * z + 1.48, r + 0.93, a),
                umber,
                0.28,
                "Spine shadow",
            )
        if z > 0.84:
            p.shape(oval(x, y, r * z, r, a), c, "Spine base", 0.96)
            p.shine(arc(x, y, r * z - 1, r - 1, 193 - angle, 261 - angle, angle), 0.87)
            r *= 0.71
            b *= 0.71
        spine = (
            f"M0 {-r} C{h * 0.54} {-r * 0.85} {h * 0.61} -1.2 {h} -0.52 "
            f"Q{h + 1.85} 0 {h} 0.52 C{h * 0.61} 1.2 {h * 0.48} {r * 0.89} 0 {r} "
            f"C{-b} {r} {-b} {-r} 0 {-r}Z"
        )
        p.shape(place(spine), c, "Exine spine", 0.92)
        sign = 1 if u > v else -1
        p.accent(
            place(
                f"M{-b * 0.59} {r * 0.34 * sign} Q0 0 {h - 1} 0 "
                f"C{h * 0.54} {1.1 * sign} {h * 0.35} {r * sign} 0 {r * sign} Q{-b * 0.52} {r * sign} {-b * 0.59} {r * 0.34 * sign}Z"
            ),
            umber,
            0.45,
            "Spine facet",
        )
        if p.detail >= 2:
            p.shine(
                place(
                    f"M{-b * 0.47} {-sign * r * 0.49} Q0 {-sign * r * 0.73} {h * 0.65} {-sign * 1.15}"
                ),
                1.22,
            )
        if p.detail == 3:
            p.stroke(
                place(
                    f"M{-b * 0.3} {sign * r * 0.58} Q{h * 0.11} {sign * r * 0.53} {h * 0.67} {sign * 0.86}"
                ),
                umber,
                0.68,
                "Spine rib",
                0.89,
            )


def leaf_section(p):
    p.body(
        "M13 61 L53 33 L187 47 L188 145 L147 172 L13 154Z", p.pale, "Leaf cross section"
    )
    p.shape("M147 75 L187 47 L188 145 L147 172Z", shade(p.base, 0.18), "Cut edge", 1.5)
    p.shape("M13 61 L53 33 L187 47 L147 75Z", p.base, "Upper cuticle", 1.55)
    p.shine("M23 59 L54 38 L156 48", 2.8)
    if p.detail >= 2:
        p.stroke(
            "M35 48 Q90 51 166 60 M76 51 L66 42 M100 53 L90 45 "
            "M120 55 L111 47 M89 52 L62 62 M118 56 L95 65 M144 58 L122 67",
            p.pale,
            1.45,
            "Surface veins",
            0.76,
        )
    p.shape("M13 140 L147 156 L147 172 L13 154Z", p.light, "Lower epidermis", 1.4)
    p.stroke("M147 90 L186 64 M147 154 L186 131", p.pale, 2.6, "Epidermal layers")
    for i in range(9):
        x = 20.5 + i * 14.85
        y = 73 + i * 1.55
        p.shape(
            oval(x, y + 19, 7.2, 18.9, -0.055), tint(p.base, 0.3), "Palisade cell", 1.03
        )
        if p.detail >= 2:
            p.dots(
                [
                    (x - 3, y + 10, 1.65, 3.2),
                    (x + 2.7, y + 18, 1.65, 3.1),
                    (x - 2, y + 29, 1.7, 3.3),
                ],
                p.deep,
                "Chloroplasts",
                0.92,
            )
    for x, y, rx, ry, a in [
        (27, 119, 11, 6, 0.4),
        (48, 122, 9, 5, -0.6),
        (39, 134, 10, 6, -0.2),
        (20, 134, 6, 5, 0.4),
        (58, 140, 7, 5, 0.45),
        (110, 129, 9, 5, 0.6),
        (118, 144, 13, 5, -0.2),
        (135, 132, 10, 6, -0.7),
        (139, 149, 7, 5, 0.37),
    ]:
        p.shape(oval(x, y, rx, ry, a), p.light, "Spongy mesophyll", 1)
    p.body(oval(82, 124, 23, 22, 0.1), tint(p.base, 0.64), "Bundle sheath", 1.56)
    for x, y, r in ((74, 117, 6.5), (88, 115, 7.7), (82, 125, 4.4), (94, 124, 3.5)):
        p.shape(oval(x, y, r, r), tint(BLUE, 0.49), "Xylem vessel", 1.05)
    for x, y, r in ((72, 130, 4), (80, 135, 4.7), (90, 133, 4.4), (96, 130, 2)):
        p.shape(oval(x, y, r, r), tint(GOLD, 0.25), "Phloem", 1)
    p.shape("M13 61 L147 75 L147 90 L13 75Z", p.light, "Upper epidermis", 1.36)
    if p.detail >= 2:
        for j in range(1, 7):
            x = 13 + j * 19.1
            p.stroke(
                [(x, 61 + 2 * j), (x + 1.3, 75 + 2.15 * j)], p.deep, 1.2, "Cell wall"
            )
            p.stroke(
                [(x, 140 + 2.25 * j), (x + 0.5, 154 + 2.6 * j)],
                p.deep,
                1.2,
                "Cell wall",
            )
        p.stroke(
            "M155 89 L155 143 M164 83 L164 124 M173 76 L173 116 M181 70 L181 102",
            p.light,
            1.4,
            "Cell edges",
        )
    if p.detail == 3:
        p.stroke(
            "M39 51 L167 63 M65 43 L81 45 M118 47 L137 49", p.deep, 0.95, "Vein shade"
        )
        p.tapers(
            [
                [(62, 62), (53, 60), (45, 61)],
                [(74, 57), (71, 61), (67, 64)],
                [(110, 58), (106, 63), (100, 66)],
                [(132, 63), (140, 65), (145, 69)],
                [(98, 51), (88, 49), (84, 46)],
                [(117, 52), (121, 49), (125, 49)],
                [(142, 57), (137, 53), (139, 50)],
                [(149, 56), (154, 54), (164, 54)],
            ],
            p.pale,
            1.24,
            "Minor veins",
            0.93,
        )
        for x, y, r in ((74, 117, 4.3), (88, 115, 5.35), (82, 125, 2.7), (94, 124, 2)):
            p.shape(oval(x, y, r, r), tint(BLUE, 0.84), "Xylem lumen", 0.79)
        p.stroke(
            "M154 73 L154 83 M162 67 L162 78 M171 62 L171 71 M180 55 L180 66 "
            "M155 153 L155 165 M163 149 L163 159 M172 143 L172 154 M180 137 L180 149",
            p.deep,
            1.02,
            "Epidermal cross walls",
        )
        p.stroke(
            "M148 131 Q153 122 157 125 T167 119 Q171 114 176 117 T186 109 "
            "M148 146 Q155 136 161 137 T172 129 Q178 122 186 121 "
            "M155 124 Q160 129 155 137 M171 117 Q168 125 176 124 M166 119 L165 131",
            p.pale,
            1.03,
            "Air spaces",
            0.85,
        )
        p.dots(
            [(x, 64 + (x - 13) * 0.11, 1) for x in range(19, 145, 8)],
            p.deep,
            "Cuticular specks",
        )


def root_tip(p):
    for sign in (-1, 1):
        for i, (y, reach, dy) in enumerate(
            ((25, 75, -10), (36, 87, -6), (46, 76, 5), (57, 81, 4), (69, 69, 9))
        ):
            x = 100 + sign * 32
            if sign > 0:
                y += 4
                reach += [5, -7, 7, -11, -6][i]
                dy += [-5, 4, 3, 2, 8][i]
            end = 100 + sign * reach
            path = curve(
                [
                    (x, y),
                    (x + sign * 13, y - 4 + i),
                    (end - sign * 11, y + dy + 3 * sign),
                    (end, y + dy),
                ]
            )
            p.tube(path, p.light, 2.8, "Root hair", 0.95)
    p.body(
        "M63 18 Q99 9 137 18 L137 91 C137 126 123 170 100 188 C78 171 63 132 63 91Z",
        tint(p.base, 0.52),
        "Root cortex",
    )
    p.shape(
        "M75 22 L125 22 L123 103 Q122 145 100 169 Q78 148 77 103Z",
        tint(p.base, 0.76),
        "Inner cortex",
        1.4,
    )
    p.body(
        "M88 22 L112 22 L111 111 Q111 130 100 145 Q89 132 89 111Z",
        p.base,
        "Vascular cylinder",
        1.5,
    )
    p.shape(
        "M64 106 C68 146 81 175 100 188 Q129 162 136 106 "
        "Q127 147 100 158 Q72 144 64 106Z",
        p.base,
        "Root cap",
    )
    p.shape(oval(100, 18, 37, 7.4), p.light, "Cut surface", 1.75)
    p.shape(oval(100, 18, 12, 3.7), shade(p.base, 0.22), "Stele", 1.1)
    p.stroke("M94 27 L96 115 M106 27 L104 115", p.deep, 1.35, "Vascular strands")
    p.shine("M68 26 Q66 73 69 104 M71 117 L74 133", 2.7)
    if p.detail >= 2:
        for i, (y, w) in enumerate(
            (
                (46, 36),
                (72, 36),
                (94, 35),
                (108, 34),
                (120, 30),
                (130, 27),
                (139, 22),
                (147, 15),
            )
        ):
            for side in (-1, 1):
                p.stroke(
                    curve(
                        [
                            (100 + side * w, y),
                            (100 + side * w * 0.67, y + 3),
                            (100 + side * 10, y + 3),
                        ]
                    ),
                    p.deep,
                    1.1,
                    "Cortical cell wall",
                    0.86,
                )
        p.stroke(
            "M76 136 Q100 183 124 136 M84 160 Q100 185 116 160",
            p.deep,
            1.35,
            "Root cap layers",
        )
        p.dots(
            [
                (100 + s * 18, y, 1.8, 2.8)
                for s in (-1, 1)
                for y in (34, 60, 87, 103, 119, 130)
            ],
            p.deep,
            "Cortical nuclei",
            0.74,
        )
    if p.detail == 3:
        p.stroke(
            "M81 28 L82 92 L85 128 M119 28 L118 92 L115 128 "
            "M100 148 L100 157 M92 159 L93 166 M108 159 L107 166",
            p.deep,
            0.95,
            "Longitudinal cell walls",
        )
        p.dots(
            [
                (100 + s * x, y, 1.1)
                for s in (-1, 1)
                for x, y in ((7, 135), (5, 141), (9, 144), (3, 150))
            ],
            p.deep,
            "Meristematic nuclei",
        )
        p.stroke(
            "M68 20 Q76 13 99 13 Q122 13 132 19 M69 20 Q98 27 131 20 "
            "M91 18 Q100 15 109 18 M68 28 Q67 103 75 125 M132 28 Q134 103 125 125 "
            "M97 28 L99 101 L98 132 M103 28 L102 101 L102 132 "
            "M92 121 Q100 125 108 121 M92 127 Q100 131 108 127 "
            "M95 133 Q100 136 105 133 M96 139 L104 139",
            p.deep,
            0.98,
            "Stele and epidermis",
            0.76,
        )
        p.hatch(
            [(67, 122), (79, 171), (100, 185), (100, 185)],
            [(69, 122), (81, 157), (100, 175), (101, 184)],
            27,
            opacity=0.59,
        )
        p.hatch(
            [(100, 185), (112, 173), (127, 154), (133, 122)],
            [(100, 183), (104, 170), (122, 151), (131, 122)],
            27,
            opacity=0.59,
        )
