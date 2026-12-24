"""Whole subjects and selected organs. Human anatomy is shown from the front."""

from __future__ import annotations

import math

from ._brush import (
    BLUE,
    CORAL,
    GOLD,
    WHITE,
    arc,
    oval,
    reflect,
    shade,
    tint,
    transform,
)
from ._forms import along


def mouse(p):
    """Laboratory mouse in profile. The curling tail is about one body length."""
    skin = "E5A59A"
    tail = "M149 102 C178 104 196 132 165 147 C140 159 119 145 94 156"
    p.body(
        "M148 98 C181 102 198 133 166 148 C139 160 119 146 94 157 "
        "Q91 157 93 155 C118 142 141 156 164 145 C192 131 176 108 148 106Z",
        skin,
        "Tail",
        1.5,
    )
    if p.detail == 3:
        for i, (x, y, a) in enumerate(along(tail, count=43)):
            h = 3 * (1 - i / 50)
            p.stroke(
                transform(f"M0 {-h} Q0.7 0 0 {h}", x, y, a),
                p.ink,
                0.7,
                "Tail annulus",
                0.59,
            )
    p.shape("M59 81 C42 67 44 52 55 51 Q69 49 67 73Z", shade(skin, 0.22), "Far ear")
    p.shape(
        "M64 113 L63 122 Q48 120 47 127 L73 127 L77 112Z "
        "M122 109 Q124 118 115 122 Q106 122 107 129 L136 128 L144 109Z",
        shade(skin, 0.24),
        "Far paws",
        1.4,
    )
    p.shape(
        "M52 115 L50 126 Q35 126 33 133 Q35 136 42 133 Q47 135 53 133 "
        "Q60 134 61 128 L67 116Z M123 117 L113 128 Q99 126 95 134 "
        "Q95 137 103 135 Q110 137 117 135 L134 134 Q143 133 136 122Z",
        skin,
        "Paws",
        1.5,
    )
    p.body(
        "M14 101 C22 95 29 83 37 79 C44 75 53 72 61 71 C81 59 98 51 117 54 "
        "C141 56 156 75 156 96 C156 110 148 124 136 127 Q123 130 113 123 "
        "C99 126 85 123 66 118 L61 126 Q55 128 49 123 L51 114 "
        "Q30 117 19 108 Q15 108 14 101Z",
        p.light,
        "Fur",
    )
    p.accent(
        "M15 102 C29 108 41 99 55 112 Q76 107 96 112 Q114 119 132 112 "
        "L129 121 Q104 129 66 117 L61 125 L50 123 L52 113 Q29 116 15 102Z",
        WHITE,
        0.74,
        "Pale belly",
    )
    p.accent(
        "M147 70 Q165 102 139 125 C130 129 119 125 111 122 Q95 124 84 120 "
        "C94 113 90 99 108 89 Q112 110 132 111 Q153 103 147 70Z",
        p.deep,
        0.51,
        "Flank shade",
    )
    p.stroke(
        "M107 118 C94 100 110 79 130 85 M108 118 Q117 121 123 118 "
        "M66 118 Q76 109 67 101 M52 114 L55 108 M23 109 Q28 109 31 106",
        p.deep,
        1.35,
        "Haunch and forelimb",
    )
    p.shine("M78 67 Q102 52 123 59 M130 62 L135 65 M29 92 L37 85", 3.1)
    p.hatch(
        [(113, 122), (133, 136), (155, 119), (155, 96)],
        [(113, 118), (132, 122), (144, 111), (151, 95)],
        28,
    )
    p.body(
        "M52 80 C43 64 54 43 68 47 C83 52 81 73 63 81 Q58 85 52 80Z",
        tint(skin, 0.4),
        "Pinna",
        1.65,
    )
    p.accent(
        "M56 77 C50 63 58 48 68 52 C79 57 72 74 59 78 Q65 65 56 77Z",
        shade(skin, 0.22),
        0.75,
        "Ear bowl",
    )
    p.stroke("M56 76 Q60 68 65 72 C58 65 70 63 69 57", shade(skin), 1.25, "Ear fold")
    p.shine("M54 64 Q55 52 64 51", 1.8)
    p.shape(oval(39, 89, 5.1, 4.5, -0.24), p.ink, "Eye", 1.5)
    p.solid(oval(39, 89, 3.9, 3.7), p.ink, "Pupil")
    p.shine("M36.9 88 L38.3 87.4", 2.3, 1)
    p.shape("M12 100 Q18 98 18 102 Q17 108 13 105Z", skin, "Nose", 1.4)
    if p.detail >= 2:
        p.stroke(
            "M25 103 Q17 97 6 97 M26 104 Q12 102 4 109 M26 105 Q14 109 10 117 "
            "M30 106 Q18 113 18 122 M27 101 Q23 96 12 92",
            p.ink,
            0.72,
            "Whiskers",
        )
        p.stroke(
            "M39 133 L46 130 M48 133 L51 131 M102 135 L108 132 M111 135 L117 132",
            shade(skin),
            0.9,
            "Digits",
        )
    if p.detail == 3:
        hair = []
        for cx, cy, rx, ry in (
            (107, 75, 26, 12),
            (82, 91, 17, 14),
            (131, 98, 14, 11),
            (47, 99, 11, 6),
        ):
            for _ in range(37):
                a = p.rng.random() * math.tau
                r = math.sqrt(p.rng.random())
                x, y = cx + rx * r * math.cos(a), cy + ry * r * math.sin(a)
                hair.append([(x, y), (x + 2, y + 0.2), (x + 4, y + 1.5)])
        p.tapers(hair, p.deep, 0.73, "Guard hairs", 0.54)


def human(p):
    """Adult in anatomical position, with palms forward and thumbs lateral."""

    def pair(d):
        return transform(d, 0, 0) + reflect(d, x=100)

    skin = tint(p.base, 0.32)
    arm = (
        "M79 40 Q73 41 71 47 C68 52 69 58 65 67 Q61 72 60 79 L53 97 "
        "L48 102 L45 108 Q46 110 49 106 L51 105 L49 114 Q49 118 52 116 Q56 115 58 110 "
        "L59 100 Q66 90 69 82 L73 72 Q78 65 80 55"
    )
    p.shape(pair(arm + "Z"), skin, "Arms and hands", 1.48)
    p.body(
        pair(
            "M81 100 Q82 115 88 130 Q85 141 88 154 L90 176 Q90 181 83 185 "
            "Q78 189 84 190 L95 190 Q98 189 96 180 Q95 172 98 156 "
            "Q100 144 97 134 C101 122 98 115 100 103Z"
        ),
        skin,
        "Legs and feet",
        1.52,
    )
    p.body(
        "M94 26 L93 34 Q90 37 79 40 L80 55 C82 64 88 72 85 83 "
        "L81 94 L119 94 L115 83 C112 72 118 64 120 55 L121 40 "
        "Q110 37 107 34 L106 26Z",
        skin,
        "Trunk",
        1.58,
    )
    shoulder = pair("M73 49 Q75 42 83 40 L84 51 L80 54Z")
    p.a.draw(shoulder, "FFFFFF" if p.style == "ink" else skin, name="Deltoids")
    p.accent(
        "M94 27 L107 26 L106 34 Q103 38 99 39 L94 35Z "
        "M117 48 Q120 57 114 66 Q110 75 114 86 L108 87 Q110 79 108 73Z",
        p.deep,
        0.42,
        "Trunk shade",
    )
    p.body(
        "M90 19 C88 4 112 4 110 19 Q114 17 110 24 L108 25 "
        "Q104 33 100 32 Q95 32 92 25 Q88 23 89 19Z",
        skin,
        "Head",
        1.35,
    )
    p.shape(
        "M90 20 C85 2 113 2 110 20 L107 15 Q103 14 101 15 L94 14Z", p.deep, "Hair", 1.15
    )
    p.body(
        "M84 86 Q100 88 116 86 Q121 97 120 110 L102 111 L100 103 L98 111 "
        "L80 110 Q79 97 84 86Z",
        BLUE,
        "Shorts",
        1.55,
    )
    p.accent(
        pair(
            "M83 90 L87 91 L85 109 L81 109Z M86 114 L92 129 L90 139 L90 153 L87 144 L89 130Z"
        ),
        shade(BLUE),
        0.33,
        "Leg shade",
    )
    p.shine("M75 48 Q76 44 83 42 M95 36 L98 41 M85 113 L88 125 M88 143 L90 156", 1.7)
    if p.detail >= 2:
        p.stroke(
            pair(
                "M83 43 Q90 42 98 46 M83 48 L80 55 M97 54 Q90 57 84 54 "
                "M73 72 Q67 77 64 86 M88 131 Q92 135 95 131 M95 141 Q91 156 93 174 "
                "M52 113 L54 109 M85 90 Q93 91 100 91"
            ),
            p.deep,
            0.92,
            "Surface landmarks",
            0.84,
        )
        p.stroke(
            "M94 20 L97 20 M103 20 L106 20 M100 21 L99 24 L101 24 M98 27 L102 27 "
            "M100 78 L100 79",
            p.ink,
            0.98,
            "Facial features and umbilicus",
        )
    if p.detail == 3:
        p.stroke(
            pair(
                "M75 56 Q75 63 70 68 M82 95 L91 101 M93 119 L95 128 M90 181 L86 186 "
                "M56 103 L54 106 M94 18 Q96 17 98 18 M89 65 Q90 70 89 74"
            ),
            p.deep,
            0.7,
            "Fine creases",
            0.75,
        )
        p.hatch(
            [(114, 84), (109, 73), (119, 62), (119, 54)],
            [(111, 83), (103, 74), (114, 61), (117, 54)],
            15,
        )


def lung(p):
    """Right lung with two fissures and left lung with a cardiac notch."""
    p.body(
        "M81 33 C69 12 46 33 32 57 C16 85 6 132 11 166 Q13 183 30 176 "
        "C54 165 71 173 83 154 Q96 131 91 99 L88 65 Q87 42 81 33Z",
        p.base,
        "Right lung",
    )
    p.body(
        "M119 36 C132 13 151 37 166 62 Q191 107 189 164 Q187 182 172 179 "
        "Q150 170 128 170 Q113 170 111 155 C141 138 128 115 112 103 Q102 85 119 36Z",
        p.base,
        "Left lung and cardiac notch",
    )
    p.accent(
        "M12 131 Q17 163 43 157 Q73 151 91 114 Q91 159 71 162 Q42 168 27 176 Q7 184 12 131Z "
        "M112 155 Q156 162 182 96 Q194 154 185 174 Q180 182 165 175 Q146 169 127 169 Q114 169 112 155Z",
        p.deep,
        0.49,
        "Basal shade",
    )
    p.grain(52, 104, 29, 56, 83, p.deep)
    p.grain(151, 100, 21, 54, 58, p.deep)
    p.stroke(
        "M19 99 Q45 106 59 104 M24 75 Q49 93 59 104 Q79 128 82 155 "
        "M175 81 Q162 113 143 134 Q130 151 116 163",
        p.deep,
        2,
        "Lobar fissures",
    )
    p.shine("M21 106 C30 53 62 19 75 36 M18 119 L17 127 M122 52 Q131 18 153 54", 3.1)
    p.hatch(
        [(12, 164), (13, 185), (37, 168), (63, 166)],
        [(14, 161), (19, 171), (36, 156), (62, 161)],
        23,
    )
    p.hatch(
        [(118, 164), (138, 168), (173, 179), (184, 174)],
        [(122, 161), (141, 159), (174, 164), (185, 162)],
        25,
    )
    cartilage = tint(GOLD, 0.75)
    p.body(
        "M91 10 Q100 7 109 10 L109 60 Q109 69 118 73 L151 90 L145 101 "
        "L111 86 Q101 80 94 88 L62 109 L54 100 L86 75 Q91 70 91 60Z",
        cartilage,
        "Trachea and main bronchi",
        1.85,
    )
    p.accent(
        "M103 11 L109 11 L109 60 Q109 70 118 74 L150 91 L148 94 "
        "L112 78 Q103 74 103 64Z",
        shade(GOLD),
        0.36,
        "Tracheal shade",
    )
    if p.detail >= 2:
        for y in range(14, 65, 6):
            p.stroke(f"M92 {y} q8 2 16 0", shade(GOLD), 1, "Cartilage ring")
        p.shine("M95 13 L95 59 Q95 69 91 73", 2.4)
    branches = [
        [(80, 88), (62, 85), (50, 72), (50, 55)],
        [(60, 105), (49, 117), (43, 138), (31, 152)],
        [(53, 112), (64, 131), (60, 151)],
        [(131, 87), (141, 68), (138, 50)],
        [(147, 95), (151, 115), (163, 131), (167, 152)],
        [(148, 97), (164, 98), (170, 111)],
    ]
    p.tapers(branches, p.ink, 9.8, "Bronchial wall")
    p.tapers(branches, cartilage, 7.3, "Bronchial tree", knockout=True)
    for x, y, a in ((80, 88, -34), (60, 103, -34), (131, 87, 26), (147, 95, 26)):
        p.a.draw(
            oval(x, y, 6.3, 5.2, math.radians(a)),
            "FFFFFF" if p.style == "ink" else cartilage,
            name="Bronchial junction",
        )
    if p.detail == 3:
        p.tapers(
            [
                [(50, 75), (42, 74), (36, 82)],
                [(61, 84), (67, 72), (65, 56)],
                [(51, 115), (37, 117), (27, 131)],
                [(44, 136), (48, 148), (42, 159)],
                [(141, 69), (153, 73), (157, 82)],
                [(151, 116), (141, 121), (139, 129)],
                [(162, 130), (176, 137), (178, 151)],
            ],
            p.ink,
            2.05,
            "Bronchioles",
            0.83,
        )


def stomach(p):
    """Anterior cutaway. The folds follow the curve towards the pylorus."""
    p.body(
        "M80 12 L102 9 C101 30 103 42 114 48 C130 20 163 28 178 51 "
        "C198 89 170 143 129 162 C95 181 68 159 56 137 "
        "C45 118 25 128 31 155 L11 160 C2 128 12 104 38 103 "
        "Q56 103 72 107 C97 111 106 87 92 63 Q80 44 80 12Z",
        p.base,
        "Stomach wall and duodenum",
    )
    p.accent(
        "M12 158 Q5 139 14 122 Q21 110 37 111 Q17 123 30 154Z "
        "M56 135 C85 165 119 159 150 127 Q178 106 183 69 "
        "C190 119 140 175 96 169 C75 166 65 152 56 135Z",
        p.deep,
        0.51,
        "Greater curvature",
    )
    p.shine(
        "M85 16 Q85 39 97 59 M119 48 Q139 25 163 44 M169 51 L173 57 "
        "M17 123 Q25 104 46 110",
        3.2,
    )
    p.hatch(
        [(60, 141), (82, 181), (134, 179), (169, 119)],
        [(63, 140), (87, 165), (128, 167), (165, 117)],
        48,
        opacity=0.57,
    )
    p.shape(
        "M51 115 C63 114 79 125 95 114 C119 98 99 67 124 52 "
        "C150 34 177 57 169 90 C164 126 122 159 93 150 Q69 147 51 122Z",
        tint(GOLD, 0.6),
        "Cut muscular wall",
        1.68,
    )
    p.body(
        "M55 119 C85 128 109 130 114 88 C115 51 145 44 158 63 "
        "C176 95 129 155 92 144 Q70 139 55 119Z",
        tint(p.base, 0.36),
        "Gastric mucosa",
        1.28,
    )
    p.tube("M47 109 Q44 118 50 128", tint(p.base, 0.45), 5.2, "Pyloric sphincter", 1.05)
    folds = [
        "M74 127 Q113 142 120 93 T149 61",
        "M85 134 C104 141 128 121 127 101 S142 80 135 65",
        "M109 138 Q131 125 137 102 C148 92 139 70 156 73",
        "M127 131 C133 115 157 105 154 84",
    ]
    for d in folds:
        p.tube(d, tint(p.base, 0.55), 3.4, "Ruga", 0.83)
        p.shine(transform(d, -0.7, -0.8), 0.82)
    if p.detail >= 2:
        p.stroke(
            "M94 19 Q94 43 105 54 M89 21 L90 36 M18 151 L17 139 M25 151 L23 145 "
            "M74 131 Q80 141 94 141 M124 84 Q127 71 130 71 M145 106 Q153 92 149 85",
            p.deep,
            1.05,
            "Longitudinal folds",
        )
    if p.detail == 3:
        p.grain(138, 91, 16, 28, 27, p.deep)
        p.tapers(
            [
                [(100, 42), (103, 57), (109, 63), (106, 83)],
                [(103, 56), (114, 54), (132, 42)],
                [(75, 149), (104, 160), (130, 153), (160, 131)],
                [(119, 156), (135, 146), (145, 135)],
            ],
            shade(CORAL, 0.25),
            2.15,
            "Gastric vessels",
            0.94,
        )
    p.shape(oval(91, 11, 11, 3, -0.13), p.deep, "Esophagus", 1.4)
    p.shape(oval(21, 157.5, 10.2, 3.6, -0.23), p.deep, "Duodenum", 1.4)


def lymph_node(p):
    """Cortical follicles surround a paler medulla with a vascular hilum."""
    for d in (
        "M57 58 Q55 27 39 15",
        "M97 46 Q110 30 108 9",
        "M40 103 Q26 101 8 88",
        "M65 140 Q38 154 29 179",
        "M106 135 Q126 162 121 188",
    ):
        p.tube(d, p.light, 7.3, "Afferent lymphatic", 1.35)
        if p.detail >= 2:
            x, y, a = along(d, count=3)[1]
            p.stroke(transform("M4 -3 L-2 0 L4 3", x, y, a), p.deep, 1.3, "Valve")
    p.body(
        "M140 43 C106 14 46 32 32 75 C14 133 68 180 119 160 "
        "C148 151 156 122 133 111 Q116 99 134 87 Q162 67 140 43Z",
        p.base,
        "Capsule",
    )
    p.body(
        "M134 48 C102 22 53 40 40 78 C25 127 69 170 115 153 "
        "C142 147 146 125 129 117 Q102 100 129 81 Q152 67 134 48Z",
        p.pale,
        "Subcapsular sinus",
        1.43,
    )
    p.shape(
        "M108 46 C65 38 34 85 49 119 Q74 162 121 142 Q144 127 107 112 "
        "Q95 93 122 80 Q145 56 108 46Z",
        p.light,
        "Cortex",
        1.15,
    )
    for i, (x, y, r) in enumerate(
        (
            (118, 62, 12),
            (87, 56, 13),
            (62, 74, 11),
            (56, 103, 12),
            (72, 129, 11),
            (102, 135, 13),
        )
    ):
        p.shape(oval(x, y, r, r), p.deep, "Lymphoid follicle", 1.35)
        p.shape(
            oval(x + 1, y + 1, r * 0.63, r * 0.58, i),
            tint(GOLD, 0.69),
            "Germinal center",
            0.9,
        )
        p.grain(x, y, r - 1, r - 1, 19, WHITE)
        p.shine(arc(x, y, r - 2, r - 2, 197, 270), 1.52)
    p.tapers(
        [
            [(37, 90), (57, 88), (73, 90)],
            [(71, 40), (74, 60), (81, 76)],
            [(86, 154), (88, 131), (81, 113)],
            [(41, 125), (54, 119), (66, 115)],
        ],
        p.base,
        4.4,
        "Trabeculae",
    )
    p.tube(
        "M79 95 C110 84 120 106 150 98 Q176 91 187 100",
        p.light,
        10.5,
        "Efferent lymphatic",
        1.6,
    )
    p.tube("M104 84 Q133 86 151 74 Q166 63 187 70", CORAL, 6.3, "Artery", 1.3)
    p.tube("M102 113 Q130 102 151 119 Q167 134 186 131", BLUE, 8.2, "Vein", 1.3)
    p.shine(
        "M52 58 Q72 32 108 35 M159 96 Q178 91 185 98 M154 118 Q169 132 185 129", 2.1
    )
    if p.detail >= 2:
        p.stroke(
            "M154 94 L161 97 L155 102 M173 92 L180 96 L172 100", p.deep, 1.24, "Valve"
        )
        p.tapers(
            [
                [(110, 84), (94, 77), (85, 81), (76, 72)],
                [(103, 84), (85, 88), (70, 83)],
                [(109, 113), (93, 106), (76, 113)],
                [(103, 113), (92, 115), (86, 124)],
            ],
            p.deep,
            2.3,
            "Medullary vessels",
        )
    if p.detail == 3:
        p.hatch(
            [(45, 139), (67, 167), (110, 174), (137, 147)],
            [(46, 137), (70, 159), (110, 164), (134, 145)],
            36,
        )
        p.grain(92, 97, 21, 22, 34, p.deep)
