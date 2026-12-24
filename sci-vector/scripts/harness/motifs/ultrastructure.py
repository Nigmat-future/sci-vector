"""Subcellular assemblies. Counts in the two microtubule views are structural."""

from __future__ import annotations

import math

from ._brush import (
    BLUE,
    CORAL,
    GOLD,
    PLUM,
    WHITE,
    arc,
    curve,
    oval,
    reflect,
    shade,
    tint,
    transform,
)


def ribosome(p):
    p.body(
        "M43 128 Q48 106 73 109 L139 112 Q166 108 164 140 "
        "C168 162 144 175 125 168 Q113 167 106 174 Q84 188 68 168 "
        "C45 167 35 148 43 128Z",
        tint(BLUE, 0.43),
        "Small subunit",
    )
    p.accent(
        "M44 137 Q54 160 76 157 Q99 175 116 156 Q148 161 163 132 "
        "C167 161 146 172 121 166 Q110 167 106 173 Q85 185 69 166 "
        "Q44 166 44 137Z",
        shade(BLUE),
        0.52,
        "Small subunit shade",
    )
    p.hatch(
        [(45, 148), (51, 168), (75, 163), (88, 176)],
        [(47, 147), (58, 157), (75, 155), (88, 174)],
        20,
    )
    p.hatch(
        [(109, 171), (121, 157), (144, 184), (161, 145)],
        [(109, 170), (125, 143), (143, 171), (159, 144)],
        21,
    )
    p.shine("M53 135 Q66 132 77 137 M111 140 Q125 136 136 138", 2.7)
    p.grain(103, 147, 47, 16, 33, shade(BLUE))
    p.tube(
        "M13 141 C39 120 65 129 90 126 C133 122 145 111 187 124",
        GOLD,
        6.7,
        "Messenger RNA",
        1.6,
    )
    if p.detail >= 2:
        p.stroke(
            "M18 132 L15 124 M27 128 L24 120 M36 124 L33 117 "
            "M166 116 L166 108 M176 117 L177 109 M185 120 L188 112",
            shade(GOLD, 0.34),
            2.8,
            "RNA bases",
        )
    p.body(
        "M37 112 C19 103 22 75 38 67 Q39 48 58 48 C79 34 88 59 99 55 "
        "C107 52 99 37 117 35 Q146 32 150 56 C171 59 182 87 166 103 "
        "Q163 120 143 115 C130 110 125 121 109 119 "
        "Q86 114 75 121 Q54 128 37 112Z",
        p.base,
        "Large subunit",
    )
    p.accent(
        "M28 87 C45 120 61 100 75 109 C88 92 110 119 128 100 "
        "Q150 111 172 84 Q171 101 164 104 Q160 117 141 114 "
        "Q123 119 112 118 Q80 115 67 122 Q28 122 28 87Z",
        p.deep,
        0.54,
        "Subunit interface",
    )
    p.accent(
        "M40 75 Q27 83 34 99 C38 96 55 104 60 85 Q68 65 95 65 "
        "Q75 47 57 53 Q43 53 40 75Z",
        p.pale,
        0.5,
        "Surface fold",
    )
    p.shine("M46 66 Q51 50 72 54 M113 44 Q130 36 141 54 M156 66 Q170 74 164 89", 3.35)
    p.hatch(
        [(31, 104), (43, 126), (60, 121), (77, 117)],
        [(32, 103), (47, 116), (54, 114), (77, 116)],
        21,
    )
    p.hatch(
        [(110, 117), (138, 110), (163, 127), (169, 93)],
        [(111, 116), (139, 105), (156, 114), (168, 93)],
        27,
        opacity=0.61,
    )
    p.grain(103, 83, 63, 30, 65, WHITE)
    p.stroke(
        "M77 112 Q71 93 87 87 Q100 84 102 72 M126 104 Q143 108 149 95",
        p.deep,
        2.25,
        "Subunit grooves",
    )
    p.shape(oval(85, 61, 10.6, 5.7, -0.07), p.deep, "Exit tunnel", 1.21)
    beads = [
        (85, 58),
        (80, 47),
        (90, 38),
        (101, 30),
        (94, 19),
        (81, 20),
        (69, 26),
        (56, 20),
    ]
    p.stroke(curve(beads), p.ink, 4.9, "Peptide backbone")
    for j, (x, y) in enumerate(beads):
        p.bead(
            x, y, 6.2, (CORAL, GOLD, tint(CORAL, 0.4))[j % 3], "Peptide residue", 1.27
        )
    if p.detail >= 2:
        p.stroke(
            "M46 75 C58 61 70 74 65 80 Q57 85 58 95 "
            "M112 62 Q126 53 134 73 Q138 83 125 87 "
            "M78 145 C91 138 90 154 106 146",
            p.deep,
            1.62,
            "Folded domains",
            0.84,
        )
    if p.detail == 3:
        p.dots(
            [
                (114, 86, 3.4),
                (65, 99, 2.6),
                (75, 82, 2.8),
                (151, 84, 4.3),
                (48, 82, 2.8),
                (114, 144, 2.3),
                (66, 143, 2.7),
                (127, 150, 2.4),
            ],
            p.deep,
            "Surface pockets",
            0.68,
        )
        p.stroke(
            "M35 90 Q35 80 40 79 M49 73 Q60 66 61 74 T55 88 Q54 95 46 94 "
            "M89 73 Q69 75 71 89 Q70 105 64 106 M119 52 Q133 47 141 61 "
            "M120 69 Q131 69 128 77 Q121 85 110 84 C93 82 92 101 102 105 "
            "M110 94 Q111 99 127 95 Q147 86 142 75 M150 71 Q158 95 137 100 "
            "M56 148 Q61 159 77 156 M101 152 Q104 164 119 158 M133 151 Q151 151 152 133",
            p.deep,
            1.1,
            "Ribosomal folds",
            0.84,
        )


def centriole(p):
    # Project nine triplets in depth order. The top cross-section uses the
    # same locations as the longitudinal walls, avoiding floating open ends.
    tilt = math.radians(-32)
    u, v = math.cos(tilt), math.sin(tilt)

    def project(x, y):
        return 76 + x * u - y * v, 63 + x * v + y * u

    def ring(angle, k=0):
        x = 52 * math.cos(angle) - k * 8.6 * math.sin(angle + 0.37)
        y = 28 * math.sin(angle) + k * 5.2 * math.cos(angle + 0.37)
        return x, y

    triplets = sorted([math.tau * i / 9 for i in range(9)], key=math.sin)
    if p.modelled:
        p.body(
            transform("M-49 0 L-49 82 C-35 105 32 107 49 82 L49 0Z", 76, 63, -32),
            shade(p.base, 0.66),
            "Interior wall",
            1.15,
        )
    walls = sorted(
        (ring(a, k) + (k,) for a in triplets for k in (-1, 0, 1)),
        key=lambda tube: tube[1],
    )
    for x, y, k in walls:
        color = tint(p.base, 0.16 * (k + 1)) if y > 0 else shade(p.base, 0.25)
        wall = [
            project(x - 5.4, y),
            project(x - 5.4, y + 86),
            project(x + 5.4, y + 86),
            project(x + 5.4, y),
        ]
        p.shape(wall, color, "Triplet microtubule", 1.18)
        p.shape(oval(*project(x, y + 86), 5.4, 3.1, tilt), color, "Distal end", 0.95)
        if p.detail >= 2 and y >= 0:
            p.shine([project(x - 2.25, y + 6), project(x - 2.25, y + 80)], 1.48, 0.68)
    p.shape(oval(*project(0, 0), 47, 24, tilt), p.pale, "Proximal face", 1.35)
    for a in triplets:
        p.stroke([project(0, 0), project(*ring(a))], p.deep, 1.72, "Cartwheel spoke")
        for k in (-1, 0, 1):
            x, y = project(*ring(a, k))
            p.shape(oval(x, y, 5.6, 3.7, tilt), tint(p.base, 0.45), "Triplet rim", 1.06)
            p.solid(oval(x, y, 2.82, 1.78, tilt), p.deep, "Microtubule lumen")
    if p.detail == 3:
        inner = [
            project(0.56 * x, 0.56 * y)
            for x, y in (ring(i * math.tau / 9) for i in range(9))
        ]
        p.stroke(inner + [inner[0]], p.deep, 0.91, "Cartwheel connections", 0.69)
        p.dots(
            [(*point, 1.61, 1.06, tilt) for point in inner], p.deep, "Spoke junctions"
        )
    p.body(oval(*project(0, 0), 10, 6, tilt), p.base, "Cartwheel hub", 1.45)
    if p.detail >= 2:
        p.solid(oval(*project(0, 0), 5, 2.9, tilt), p.deep, "Hub core")
    if p.detail == 3:
        for height in (24, 66):
            p.stroke(
                arc(*project(0, height), 56.5, 31, 5, 175, -32),
                p.deep,
                1.55,
                "Intertriplet links",
                0.77,
            )


def axoneme(p):
    p.body(oval(100, 100, 85, 85), p.base, "Ciliary membrane")
    p.body(oval(100, 100, 78, 78), p.pale, "Ciliary matrix", 1.55)
    p.shine(arc(100, 100, 81.5, 81.5, 194, 285), 2.3)
    p.grain(100, 100, 73, 73, 62, p.base)
    if p.detail == 3:
        p.stroke(
            arc(100, 100, 81.2, 81.2, 0, 360), p.deep, 1.0, "Inner membrane face", 0.82
        )
        p.hatch(
            [(39, 145), (69, 185), (139, 186), (171, 127)],
            [(40, 146), (76, 174), (140, 177), (170, 127)],
            46,
            opacity=0.43,
        )
    p.shape(oval(100, 100, 27, 22, -0.12), tint(p.base, 0.54), "Central sheath", 1.7)
    for j in range(9):
        a = math.tau * j / 9 - math.pi / 2
        x, y = 100 + 57 * math.cos(a), 100 + 57 * math.sin(a)

        def at(u, v, x=x, y=y, a=a):
            return x + u * math.cos(a) - v * math.sin(a), y + u * math.sin(
                a
            ) + v * math.cos(a)

        p.tube([at(-5, -6), at(-26, -3)], tint(p.base, 0.28), 3.1, "Radial spoke", 1.1)
        p.stroke([at(-26, -8), at(-26, 2)], p.deep, 3.1, "Spoke head")
        if p.detail >= 2:
            p.stroke(
                curve([at(2, 11), at(-2, 18), at(-5, 24)]), p.deep, 1.95, "Nexin link"
            )
            p.stroke(
                curve([at(8, -4), at(14, -10), at(10, -16)]),
                shade(CORAL, 0.16),
                3.3,
                "Dynein arm",
            )
        for k, (r, t) in enumerate(((-2, 6), (2, -6))):
            cx, cy = at(r, t)
            p.shape(
                oval(cx, cy, 8.25, 8.25),
                p.base if k else p.light,
                "Outer doublet",
                1.46,
            )
            p.shape(oval(cx, cy, 4.15, 4.15), p.pale, "Tubule lumen", 0.95)
        if p.detail == 3:
            p.stroke(
                curve([at(-4, -11), at(-9, -16), at(-12, -13)]),
                shade(CORAL, 0.2),
                2.2,
                "Inner dynein arm",
            )
            p.dots(
                [(*at(10, -16), 2.5), (*at(-12, -13), 1.75)],
                shade(CORAL, 0.18),
                "Dynein heads",
            )
            p.stroke([at(-25, -3), at(-32, -3)], p.deep, 1.11, "Spoke stalk", 0.82)
    for i in (-1, 1):
        x, y = 100 + i * 10, 100 - i * 1.65
        p.shape(oval(x, y, 8.6, 8.6), GOLD, "Central microtubule", 1.51)
        p.shape(oval(x, y, 4.6, 4.6), tint(GOLD, 0.79), "Central lumen", 1.1)


def chromosome(p):
    p.body(
        "M50 22 C67 11 78 32 84 52 Q91 72 104 82 Q116 90 115 102 "
        "C108 129 79 154 72 174 C63 193 35 184 39 163 "
        "Q46 133 75 102 Q81 94 73 85 Q55 68 43 43 Q38 29 50 22Z",
        p.base,
        "Left sister chromatid",
        2.34,
    )
    p.body(
        "M147 17 C162 20 163 36 152 53 Q135 76 124 95 Q150 126 159 158 "
        "C164 178 142 190 128 176 C118 166 115 147 106 133 "
        "Q92 110 91 95 Q94 79 107 64 Q118 47 125 31 Q133 14 147 17Z",
        tint(p.base, 0.19),
        "Right sister chromatid",
        2.34,
    )
    p.accent(
        "M47 34 Q68 73 90 83 Q100 95 93 106 C70 132 48 164 55 181 "
        "Q31 177 46 149 Q59 122 78 101 Q85 93 70 80 Q50 58 47 34Z "
        "M151 26 Q154 38 129 64 Q101 93 121 111 Q152 156 148 177 "
        "Q164 168 151 141 Q139 116 121 96 Q129 78 150 51 Q162 33 151 26Z",
        p.deep,
        0.6,
        "Chromatid contour",
    )
    p.glaze(
        "M44 36 C49 18 68 11 80 44 L94 80 Q74 91 44 36Z",
        "M51 33 C54 25 61 23 66 30 L81 70 Q66 55 51 33Z",
        p.pale,
        "Short arm light",
        0.43,
    )
    p.glaze(
        "M95 94 C110 72 165 152 155 170 L137 177 Q119 151 95 94Z",
        "M102 101 C112 107 138 153 139 165 L138 167 Q126 143 102 101Z",
        p.pale,
        "Long arm light",
        0.34,
    )
    p.hatch(
        [(41, 166), (42, 189), (63, 184), (69, 175)],
        [(43, 165), (46, 178), (58, 177), (68, 173)],
        13,
    )
    p.hatch(
        [(105, 124), (123, 152), (127, 193), (149, 178)],
        [(106, 123), (130, 150), (131, 184), (148, 177)],
        23,
    )
    p.shine(
        "M52 32 Q60 21 69 35 M128 42 Q135 20 147 26 "
        "M80 115 Q55 145 52 162 M106 108 Q112 126 121 136",
        3.7,
        0.68,
    )
    pairs = [
        (65, 48, -29),
        (77, 70, -35),
        (60, 147, 31),
        (74, 124, 38),
        (137, 45, 29),
        (123, 68, 32),
        (127, 126, -33),
        (141, 153, -25),
    ]
    for i, (x, y, a) in enumerate(pairs):
        if p.detail == 1 and i % 2:
            continue
        p.stroke(
            transform("M-12 1 Q-3 -4 12 1", x, y, a),
            p.deep,
            3.45 if p.style != "ink" else 1.6,
            "Chromatin band",
            0.73,
        )
        p.shine(transform("M-10 5 Q-2 1 10 5", x, y, a), 1.78, 0.61)
        if p.detail == 3:
            p.stroke(
                transform("M-10 -8 Q-4 -11 9 -9 M-10 8 Q-4 5 9 8", x, y, a),
                p.deep,
                0.82,
                "Chromatid striations",
                0.83,
            )
            p.stroke(
                transform("M-9 -6 Q0 -10 10 -6", x, y, a),
                p.deep,
                1.18,
                "Fine bands",
                0.77,
            )
    p.shape(oval(100, 96, 12, 8, -0.06), tint(GOLD, 0.3), "Centromeric region", 1.6)
    for x in (84, 116):
        p.shape(oval(x, 96, 4.4, 9), GOLD, "Kinetochore", 1.2)


def synapse(p):
    # At high detail, the fusion pore is an opening in the presynaptic
    # membrane, continuous with the membrane of the releasing vesicle.
    release = (
        "Q77 117 96 116 C97 111 89 111 91 102 C94 90 110 93 109 103 "
        "Q109 108 104 112 L104 116 Q121 117 141 119 "
        if p.detail == 3
        else "Q100 114 141 119 "
    )
    p.body(
        "M75 16 Q78 39 55 57 C37 69 17 82 25 110 Q30 123 58 119 "
        f"{release}Q179 125 177 98 Q176 76 145 58 "
        "Q122 46 124 16Z",
        tint(p.base, 0.47),
        "Presynaptic terminal",
    )
    p.accent(
        "M76 18 Q84 46 62 62 Q32 82 31 105 Q42 113 69 111 "
        "Q88 109 92 115 L54 119 Q20 125 25 97 "
        "Q26 78 53 58 Q79 40 76 18Z",
        p.base,
        0.62,
        "Bouton edge",
    )
    p.accent(
        "M109 114 C126 107 160 119 175 97 Q177 119 150 118 L110 115Z",
        p.base,
        0.52,
        "Active zone edge",
    )
    p.hatch(
        [(34, 114), (48, 122), (64, 115), (78, 115)],
        [(35, 113), (51, 115), (62, 110), (78, 114)],
        18,
    )
    p.hatch(
        [(130, 117), (160, 119), (174, 123), (174, 101)],
        [(130, 116), (159, 112), (166, 114), (173, 101)],
        21,
    )
    p.shine("M82 23 Q86 47 66 60 M55 68 Q36 82 35 94", 3.4)
    p.grain(101, 86, 57, 15, 37, p.deep)
    p.body(
        "M18 161 Q81 142 182 159 L182 182 Q110 168 18 185Z",
        tint(BLUE, 0.48),
        "Postsynaptic dendrite",
        1.96,
    )
    p.stroke("M24 168 Q103 148 176 165", shade(BLUE), 1.84, "Postsynaptic density")
    for x, y in ((49, 155), (81, 151), (115, 151), (150, 154)):
        for side in (-1, 1):
            profile = reflect(
                "M1 7 L1 -4 Q1 -7 4 -11 C7 -16 12 -13 10 -9 L5 -3 L5 7 Q3 9 1 7Z",
                x=0 if side < 0 else None,
            )
            p.shape(
                transform(profile, x + 1.2, y),
                tint(PLUM, 0.09),
                "Receptor subunit",
                1.09,
            )
            if p.detail == 3:
                p.stroke(
                    [(x + 1.2 + side * 3, y - 2), (x + 1.2 + side * 3, y + 6)],
                    shade(PLUM),
                    0.91,
                    "Receptor channel",
                )
    for x, y, r in (
        (51, 95, 11.8),
        (76, 77, 11),
        (78, 101, 9.5),
        (121, 89, 12.5),
        (147, 99, 10.4),
    ):
        p.shape(oval(x, y, r, r), tint(GOLD, 0.64), "Synaptic vesicle", 1.48)
        p.dots(
            [
                (x - 0.34 * r, y - 0.3 * r, 2.1),
                (x + 0.38 * r, y - 0.1 * r, 1.9),
                (x, y + 0.39 * r, 2.1),
            ],
            shade(CORAL, 0.14),
            "Vesicle contents",
        )
        p.shine(arc(x, y, r - 1.9, r - 1.9, 195, 264), 1.18)
    p.dots(
        [
            (47, 131, 2.65),
            (57, 139, 2.56),
            (71, 125, 2.6),
            (81, 135, 2.65),
            (96, 129, 2.8),
            (113, 126, 2.35),
            (113, 139, 2.5),
            (127, 133, 2.6),
            (150, 136, 2.85),
            (157, 126, 2.51),
        ],
        shade(CORAL, 0.12),
        "Neurotransmitter",
    )
    if p.detail >= 2:
        p.body(oval(109, 61, 22, 10, 0.34), CORAL, "Mitochondrion", 1.4)
        p.stroke(
            transform("M-15 2 Q-12 -7 -9 0 T-3 0 T3 0 T9 0 T15 0", 109, 61, 19),
            shade(CORAL, 0.58),
            1.92,
            "Cristae",
        )
        p.stroke(
            "M50 113 Q71 110 89 112 M113 112 L149 115", p.deep, 2.06, "Active zone"
        )
    if p.detail == 3:
        p.dots(
            [(96.5, 102, 2.1), (103, 105, 2.1), (99, 111, 1.97), (101, 119, 2.2)],
            shade(CORAL, 0.12),
            "Transmitter release",
        )
        p.stroke(
            "M32 174 Q98 157 171 171 M32 179 Q98 162 171 176",
            shade(BLUE),
            1.1,
            "Dendritic fibres",
            0.78,
        )
        p.stroke(
            "M90 22 Q89 46 81 54 M98 21 L96 42 M106 23 L108 41",
            p.deep,
            1.4,
            "Axonal fibres",
        )
        p.dots(
            [(x, 167 + 0.0008 * (x - 95) ** 2, 1.5) for x in range(35, 171, 8)],
            shade(BLUE),
            "Density granules",
            0.81,
        )
