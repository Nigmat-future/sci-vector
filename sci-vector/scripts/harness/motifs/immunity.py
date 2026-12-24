"""Blood and immune cells. Receptors and nuclei tell the lymphocytes apart.

T and B cells look nearly alike under a light microscope. The T cell here has
paired-chain receptors and a nucleus that fills it. The B cell has Y-shaped
membrane immunoglobulin and a wider rim of cytoplasm. The natural killer cell
is larger, has granules and carries neither receptor.
"""

from __future__ import annotations

import math

from ._brush import (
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
from ._forms import chromatin, crescent, knots, rim_hatch, ripple


def _mitochondrion(p, x, y, angle, size=1.0):
    p.shape(
        transform(
            "M-8.6 0 C-8.6 -3.6 -4 -4 0 -3.7 C5 -4 8.6 -3 8.6 0.2 "
            "C8.6 3.6 4 3.9 0 3.6 C-5 4 -8.6 3.4 -8.6 0Z",
            x,
            y,
            angle,
            size,
        ),
        CORAL,
        "Mitochondrion",
        1.05,
    )
    p.stroke(
        transform("M-5.4 1 L-3.2 -1.6 L-0.4 1.6 L2.6 -1.6 L5.4 1", x, y, angle, size),
        p.ink,
        0.85,
        "Cristae",
    )


def _lymphocyte(p, r, waves, tone):
    """The round body, with a soft crescent of shade at the lower right."""
    p.body(curve(ripple(100, 100, r, r, waves), True), tone, "Cell membrane")
    p.accent(
        crescent(100, 100, r - 1, r - 1, 8, 172, r * 0.13),
        p.base,
        0.3,
        "Cytoplasm shade",
    )
    rim_hatch(p, 100, 100, r - 1.5, r - 1.5, 22, 138, r * 0.13, 46, opacity=0.45)
    p.shine(arc(100, 100, r - 5, r - 5, 199, 262), 3)
    p.shine(arc(100, 100, r - 5, r - 5, 268, 274), 3)


def t_cell(p):
    # Each receptor is a pair of chains, alpha and beta, of two domains each.
    for angle in (11, 50, 92, 130, 169, 211, 252, 291, 331):
        for side, color in ((-1, CORAL), (1, GOLD)):

            def local(d, angle=angle):
                return transform(transform(d, 66, 0), 100, 100, angle)

            p.tube(
                local(f"M-7 {2.9 * side} L6 {2.9 * side}"),
                color,
                2.5,
                "Receptor chain",
                0.95,
            )
            p.shape(local(oval(9, 3.6 * side, 4.4, 3.4)), color, "Constant domain", 1.1)
            p.shape(
                local(oval(17.6, 4.4 * side, 5.2, 4.1, 0.13 * side)),
                tint(color, 0.3),
                "Variable domain",
                1.15,
            )
            if p.detail == 3:
                p.shape(local(oval(3.4, 9.6 * side, 3, 2.5)), PLUM, "CD3 domain", 0.95)
    _lymphocyte(
        p, 66, ((1.2, 9, 0.4), (0.9, 14, 2.0), (0.6, 5, 1.1)), tint(p.base, 0.66)
    )
    if p.detail >= 2:
        _mitochondrion(p, 49, 137, 48, 0.82)
        p.dots(
            [(157, 118, 1.7), (152, 129, 1.2), (43, 87, 1.5), (44, 105, 1.2)],
            p.deep,
            "Vesicles",
            0.7,
        )
    # The nucleus leaves only a thin rim. A shallow notch is common.
    p.body(
        "M100 48 C122 46 142 58 149 78 C152 88 147 93 147 101 C148 108 152 112 149 121 "
        "C142 141 122 153 100 152 C73 151 50 131 49 101 C48 71 70 49 100 48Z",
        p.base,
        "Nucleus",
        1.75,
    )
    chromatin(
        p,
        "M61 72 C70 58 84 53 91 57 C93 65 81 66 78 74 C75 81 63 82 61 72Z "
        "M106 53 C122 52 134 61 136 69 C130 76 122 67 114 68 C105 68 100 58 106 53Z "
        "M54 96 C61 91 69 97 67 106 C67 114 73 119 68 125 C59 125 53 109 54 96Z "
        "M80 141 C78 133 89 131 96 134 C104 138 112 131 119 137 C115 148 88 150 80 141Z "
        "M132 126 C130 118 137 116 144 113 C147 121 138 137 128 140 C122 137 131 132 132 126Z "
        "M95 92 C102 86 113 90 112 98 C113 105 103 108 99 114 C91 117 86 108 91 102 "
        "C93 99 91 95 95 92Z",
        p.deep,
    )
    p.accent(crescent(100, 100.5, 49, 50, 20, 160, 12), p.ink, 0.28, "Nuclear shade")
    rim_hatch(p, 100, 100.5, 49.5, 50.5, 28, 136, 9, 34, opacity=0.5)
    p.grain(100, 98, 42, 42, 50, tint(p.base, 0.8))
    p.shine("M58 88 Q63 62 88 54 M96 52 L102 52", 2.8)
    if p.detail >= 2:
        p.bead(121, 84, 6.4, PLUM, "Nucleolus", 1.15)
    if p.detail == 3:
        p.stroke(
            "M145 80 C148 88 143 94 143 101 C143 108 147 113 145 119 M72 137 Q83 147 99 147 "
            "M54 87 Q57 71 70 60",
            p.deep,
            0.95,
            "Nuclear envelope",
            0.75,
        )


def b_cell(p):
    # Membrane immunoglobulin: a paired stem and two arms, each with a heavy
    # and a light chain. The arms end in the two antigen-binding sites.
    for angle in (22, 67, 112, 157, 202, 247, 292, 337):

        def local(d, angle=angle):
            return transform(transform(d, 60, 0), 100, 100, angle)

        for side in (-1, 1):
            p.tube(
                local(f"M-5 {2.2 * side} L6 {2.2 * side}"),
                GOLD,
                2.4,
                "Heavy chain",
                0.95,
            )
            p.shape(local(oval(9.5, 2.9 * side, 4.8, 2.9)), GOLD, "Stem domain", 1.05)

            def arm(d, side=side):
                return local(transform(d, 15, 2.6 * side, 41 * side))

            p.shape(arm(oval(5, 2.7 * side, 4.5, 2.6)), CORAL, "Light chain", 1)
            p.shape(arm(oval(13.4, 2.9 * side, 4.5, 2.7)), CORAL, "Light chain", 1)
            p.shape(arm(oval(5, -2.5 * side, 4.5, 2.6)), GOLD, "Heavy chain", 1)
            p.shape(
                arm(oval(13.4, -2.6 * side, 4.5, 2.7)),
                tint(GOLD, 0.3),
                "Heavy chain",
                1,
            )
    _lymphocyte(
        p, 61, ((1.0, 8, 1.4), (0.7, 13, 0.3), (0.7, 5, 2.2)), tint(p.base, 0.68)
    )
    # Rough endoplasmic reticulum in the wider rim, ready to make antibody.
    if p.detail >= 2:
        folds = [
            "M52 118 C57 137 73 151 93 154",
            "M58 117 C62 132 76 145 94 148",
        ]
        for d in folds[: p.detail - 1]:
            p.tube(d, p.light, 2.7, "Rough endoplasmic reticulum", 0.85)
        p.dots(
            [
                (100 + r * math.cos(a / 57.3), 100 + r * math.sin(a / 57.3), 1)
                for r in (56, 50.5)
                for a in range(102, 160, 7)
            ],
            p.ink,
            "Ribosomes",
            0.8,
        )
        _mitochondrion(p, 145, 125, 122, 0.84)
        p.dots(
            [(52, 82, 1.7), (57, 73, 1.2), (121, 150, 1.6), (131, 145, 1.1)],
            p.deep,
            "Vesicles",
            0.7,
        )
    p.body(
        "M108 54 C131 55 147 74 146 97 C145 121 127 138 104 137 C81 136 64 118 65 95 "
        "C66 71 85 53 108 54Z",
        p.base,
        "Nucleus",
        1.75,
    )
    chromatin(
        p,
        "M75 77 C82 65 93 60 100 63 C101 71 90 71 88 78 C86 85 76 86 75 77Z "
        "M115 60 C128 63 137 72 138 82 C132 87 127 78 120 77 C112 76 109 64 115 60Z "
        "M69 100 C75 95 82 101 81 109 C82 115 88 119 84 124 C76 123 69 111 69 100Z "
        "M127 113 C129 105 136 105 141 102 C142 112 134 124 126 129 C119 128 126 119 127 113Z "
        "M96 129 C94 122 103 120 110 124 C115 128 113 133 107 134 C102 134 98 133 96 129Z",
        p.deep,
    )
    p.accent(crescent(105.5, 95.8, 40, 40.5, 20, 160, 10), p.ink, 0.28, "Nuclear shade")
    rim_hatch(p, 105.5, 95.8, 40.5, 41, 28, 136, 8, 30, opacity=0.5)
    p.grain(105, 94, 34, 34, 40, tint(p.base, 0.8))
    p.shine("M73 86 Q79 66 98 59 M105 58 L110 58", 2.6)
    p.bead(107, 96, 7.4, PLUM, "Nucleolus", 1.2)
    if p.detail == 3:
        p.stroke(
            "M141 85 C143 101 135 122 118 130 M70 92 Q71 77 82 67",
            p.deep,
            0.95,
            "Nuclear envelope",
            0.75,
        )


def nk_cell(p):
    # Single-chain receptors with two small domains, and no Y or paired form.
    for i in range(13):
        angle = 360 / 13 * i + 6

        def local(d, angle=angle):
            return transform(transform(d, 78, 0), 100, 100, angle)

        p.tube(local("M-7 0 L4 0"), TEAL, 2.5, "Killer receptor stem", 0.95)
        p.shape(local(oval(7, 0, 3.7, 3.1)), TEAL, "Killer receptor domain", 1.05)
        p.shape(
            local(oval(13.4, 0.8, 3.8, 3.3)),
            tint(TEAL, 0.4),
            "Killer receptor domain",
            1.05,
        )
    outline = ripple(
        100, 100, 78, 77, ((1.5, 7, 0.8), (1.0, 12, 2.4), (0.7, 17, 0.2)), 52
    )
    p.body(curve(outline, True), tint(p.base, 0.7), "Cell membrane")
    p.accent(crescent(100, 100, 77, 76, 8, 172, 11), p.base, 0.36, "Cytoplasm shade")
    rim_hatch(p, 100, 100, 76.5, 75.5, 22, 138, 11, 52, opacity=0.45)
    p.shine(arc(100, 100, 72, 71, 200, 256), 3.1)
    p.shine(arc(100, 100, 72, 71, 261, 266), 3.1)
    p.grain(118, 104, 47, 55, 44, p.deep, size=1.1)
    # A kidney-shaped nucleus sits to one side of the abundant cytoplasm.
    p.body(
        "M84 43 C101 44 111 56 108 70 C106 82 97 87 97 99 C97 112 108 116 110 129 "
        "C112 146 97 157 80 154 C52 150 36 126 37 97 C38 66 57 42 84 43Z",
        shade(p.base, 0.2),
        "Nucleus",
        1.8,
    )
    chromatin(
        p,
        "M52 73 C59 59 73 51 81 54 C84 62 71 65 68 73 C65 81 52 83 52 73Z "
        "M91 54 C101 56 104 66 100 73 C94 77 88 68 88 61 C88 57 88 54 91 54Z "
        "M42 98 C49 92 58 99 56 109 C55 117 61 123 57 128 C48 126 41 111 42 98Z "
        "M71 143 C70 135 80 134 87 138 C93 141 100 135 103 141 C98 152 80 151 71 143Z "
        "M76 92 C83 88 90 94 87 101 C84 107 79 113 72 109 C67 104 71 95 76 92Z",
        p.ink,
        0.38,
    )
    p.accent(
        "M40 116 C50 143 78 156 107 137 C101 155 82 157 66 149 C52 142 43 130 40 116Z",
        p.ink,
        0.3,
        "Nuclear shade",
    )
    p.hatch(
        [(41, 118), (50, 150), (88, 164), (107, 141)],
        [(43, 117), (56, 141), (86, 150), (104, 138)],
        32,
        opacity=0.5,
    )
    p.shine("M46 82 Q53 57 77 50", 2.9)
    # Perforin and granzyme are stored in these large granules.
    granules = [
        (131, 70, 6.6), (149, 86, 5.4), (127, 93, 5.2), (143, 108, 7), (122, 113, 5.6),
        (160, 107, 4.6), (134, 131, 6.2), (152, 128, 5), (121, 145, 5.2), (117, 60, 4.4),
        (141, 148, 4.3), (163, 90, 3.8), (112, 95, 3.6),
    ]  # fmt: skip
    for x, y, r in granules[: 9 if p.detail == 1 else None]:
        p.bead(x, y, r, CORAL, "Cytotoxic granule", 1.15)
        if p.detail == 3 and r > 5:
            p.dots([(x + 0.8, y + 1, r * 0.34)], shade(CORAL, 0.6), "Granule core", 0.8)
    if p.detail >= 2:
        _mitochondrion(p, 115, 163, 14, 0.86)
        _mitochondrion(p, 142, 52, 38, 0.86)
        p.stroke(
            "M116 77 Q124 81 121 86 M112 123 Q114 131 122 131 M154 72 Q160 74 164 80",
            p.deep,
            1.15,
            "Cytoplasmic folds",
            0.7,
        )


def dendritic_cell(p):
    outline = knots(
        "39.6 10.6 41.8 17.9 42.8 21.9 41.8 24.5 39.4 24.9 32.1 20.5 22.7 13.1 20.6 11.8 "
        "20.2 13.3 27.3 21.1 37.6 32.1 42.2 38.2 43.1 40.6 41 41.5 30.8 39.3 22.4 37.5 11.4 "
        "38.9 9.1 39.6 10.2 40.8 20.9 40.8 28.8 43 41.8 48.4 52.8 52.8 60.4 61.8 66.8 73.9 "
        "68 77.4 67.2 80.1 64.4 80.8 50.8 78.9 36.9 77.6 31.4 75.6 21.9 69.4 15.9 68.4 9.6 "
        "68.2 7.9 69.2 11 70.3 18.9 71.6 26.9 78.3 34.1 83.2 47.1 87.6 59.6 94.1 63.3 96.7 "
        "64.5 99.4 63.8 101.8 57 107.1 45.2 113.4 36.6 114.4 23.5 110.3 17.7 107.8 9.3 "
        "109.3 6.5 110.2 6.5 111.6 13.2 111 17 110.9 26.5 116.9 31.9 120.3 33.2 122.4 32.3 "
        "125.5 28.5 129.3 19.4 133.3 10.5 142.1 8.2 144.8 8.6 146.2 13.8 142.4 20.8 137.1 "
        "30.4 135.4 38.7 131.2 50.9 125 64.3 121.5 68.9 121.3 71.2 122.5 73 124.9 72.8 "
        "130.9 69.2 144.2 63.9 153.2 55.2 160.1 48.5 170.1 40.8 177.5 34.8 182.3 33.9 184.1 "
        "36.5 183.3 47.6 176.3 56.1 167.3 62 162.7 66.5 161.2 69 161.7 70.7 164 70.9 166.9 "
        "66.9 176.8 66.5 180.8 68.7 189.9 69.8 192.2 70.7 190.7 70.1 181.4 71.1 177.8 77.4 "
        "168.4 79.2 159.6 82.8 147.1 88.5 137.9 91.2 135.8 96.8 135.1 101.1 136.3 108.9 145 "
        "114.8 154.1 118.2 163.5 119.9 167.6 117.8 175.8 116.3 180.8 119 189.6 120.2 192.7 "
        "121.5 192.7 120.6 185.3 120.3 181.3 125 173.2 127.6 170.4 130.3 169.5 133.1 170.6 "
        "135.8 173.6 139.4 181.3 146.9 186.8 151.6 190 153.2 189.8 149.7 186.1 142.9 180.3 "
        "140.2 172.3 137.6 167 129.3 156.8 125 146.2 121.5 135.7 121.4 132.6 122.9 130.7 "
        "126.1 130.5 138.1 135.4 150 143.4 160.6 151.5 172.3 157.3 181.6 164.6 187.2 169.5 "
        "189.1 170.1 187.6 167.2 178 156.4 167.2 147.8 163.2 142.8 162.3 140 163.4 137.8 "
        "169.1 135.2 178.5 128.9 183.6 127.6 191.1 127.8 193.2 127.1 191.3 126 181.1 124.7 "
        "174.2 127.2 166 130.6 156.3 130.1 145.5 123.5 136.5 115.5 134.7 112.7 134.5 109.6 "
        "135.8 106.6 140.8 103.3 154.2 98.9 166 97.7 176.1 100.2 189.6 99.9 192.6 99.6 "
        "192.7 98.3 184.1 96.9 176 95.2 172.9 93 171.6 90.5 172.9 88 182.9 78.3 190.8 70.4 "
        "192.2 68.3 190.4 68.2 181.1 74.6 170.6 81.2 157.5 85.3 143.2 87.4 135 87.2 132.4 "
        "85.9 130.7 83.8 130.1 80.5 133.6 72 140.4 59.6 147.2 52.4 158.1 47.8 166.5 41.1 "
        "173.1 35.7 184.3 32.7 187.5 31.9 187.6 30.4 180.8 31.1 171.4 32.5 162 38.8 156.9 "
        "42 154 42.2 151.6 41.2 150.8 38.5 153.5 27.5 159.3 18.7 163.6 12.9 163.9 10.8 "
        "161.4 12.4 151.6 22.4 145.4 33 138.7 41.7 132.2 50 122.9 60.5 115.9 67 112.1 68.2 "
        "109.2 67.8 106.7 66.1 102.6 58.2 98.1 46 98.2 38.9 102.5 29.1 103 19.8 102.8 13.5 "
        "101.7 11.9 100.5 15.9 98.8 25.5 94.9 30.7 92.7 32.3 89.9 31.9 87.6 29.4 84.8 19.3 "
        "83.2 11.6 81.9 9.8 81.2 12.3 81 27 82.7 35.7 86.2 47.9 88 61.1 87.7 64.4 86 66.2 "
        "83.2 65.8 74.3 58.2 65.4 48 58.8 40.7 49.8 31.5 46.8 23.1 42.2 12.7 40.8 10.1"
    )
    # Antigen-loaded MHC class II stands between the processes.
    if p.detail >= 2:
        for x, y, angle in (
            (64, 72, 212), (66, 100, 180), (134, 82, -28),
            (113, 67, -72), (71, 122, 136), (97, 134, 92), (134, 109, 12),
        ):  # fmt: skip

            def local(d, x=x, y=y, angle=angle):
                return transform(d, x, y, angle)

            p.tube(local("M-3 0 L6 0"), TEAL, 2.4, "MHC class II stem", 0.9)
            for side in (-1, 1):
                p.shape(
                    local(oval(8.4, 2.7 * side, 3.3, 2.7)),
                    TEAL,
                    "MHC class II domain",
                    0.95,
                )
            p.shape(local(oval(12.2, 0, 1.9, 4)), CORAL, "Antigen peptide", 0.9)
    p.body(curve(outline, True), p.light, "Cell and dendrites", 1.95)
    p.accent(
        "M68 114 C72 135 96 143 117 129 C126 123 133 115 135 107 C139 117 131 126 122 134 "
        "C120 143 127 154 126 163 C119 156 116 144 108 138 C97 131 87 135 82 147 "
        "C79 156 80 164 74 168 C71 160 70 152 73 144 C76 134 68 128 68 114Z",
        p.deep,
        0.36,
        "Cortical shade",
    )
    p.hatch(
        [(70, 124), (78, 148), (118, 148), (136, 112)],
        [(72, 121), (82, 136), (113, 137), (133, 109)],
        38,
        opacity=0.48,
    )
    p.shine(
        "M72 81 Q71 69 61 56 M91 64 Q93 56 90 46 M121 68 Q131 58 139 45 M62 86 L49 83",
        2.2,
    )
    p.grain(100, 101, 33, 33, 42, p.deep, size=1.1)
    # The nucleus is folded and often lies off centre.
    p.body(
        "M80 89 C83 75 101 69 112 77 C117 81 117 87 123 92 C131 99 129 114 119 119 "
        "C111 123 107 116 99 118 C92 120 88 124 81 119 C71 112 76 101 80 89Z",
        shade(p.base, 0.2),
        "Folded nucleus",
        1.7,
    )
    chromatin(
        p,
        "M88 86 C93 78 102 77 105 81 C104 87 97 86 95 91 C92 95 86 92 88 86Z "
        "M83 105 C87 101 92 105 91 110 C89 116 84 116 81 112 C80 109 81 107 83 105Z "
        "M112 98 C119 96 123 101 121 108 C118 114 112 114 110 109 C108 105 108 100 112 98Z",
        p.ink,
        0.4,
    )
    p.accent(
        "M78 105 C84 116 97 111 105 111 C114 112 123 110 126 102 C127 112 119 119 113 119 "
        "C107 119 104 116 97 118 C90 121 84 121 80 117 C76 113 76 109 78 105Z",
        p.ink,
        0.3,
        "Nuclear shade",
    )
    p.shine("M84 92 Q88 79 101 77", 2.4)
    p.bead(103, 98, 5.4, PLUM, "Nucleolus", 1.1)
    if p.detail >= 2:
        # Antigen is digested in these compartments before it is displayed.
        for x, y, r in (
            (84, 74, 4.2),
            (127, 84, 3.8),
            (105, 128, 4.6),
            (124, 126, 3.6),
        ):
            p.bead(x, y, r, GOLD, "Antigen-processing vesicle", 1.05)
        _mitochondrion(p, 72, 98, 96, 0.72)
        _mitochondrion(p, 88, 130, 22, 0.72)
        _mitochondrion(p, 121, 75, 38, 0.66)
    if p.detail == 3:
        p.stroke(
            "M47 36 Q61 52 74 70 M85 31 Q92 46 95 64 M147 38 Q136 57 124 73 "
            "M170 85 Q152 93 137 96 M161 147 Q147 132 132 124 M124 164 Q121 149 112 136 "
            "M75 163 Q75 148 82 134 M34 130 Q48 119 66 112 M33 80 Q52 85 68 92 "
            "M53 48 L41 45 M93 41 L99 30 M143 48 L156 45 M163 93 L174 97 M154 137 L166 133 "
            "M124 160 L135 169 M70 154 L59 161 M41 120 L30 115",
            p.deep,
            0.92,
            "Actin bundles",
            0.75,
        )


def platelet(p):
    outline = knots(
        "82.5 10.1 79.2 18.6 77.1 27.9 78.1 42.6 76.3 48.3 68.3 54.5 62.3 56.3 55.3 53.9 "
        "43.3 44.3 34.2 39.4 23.9 36.2 20.9 36.6 20.5 39.1 26.1 42.3 34.8 46.4 40.5 55 "
        "46.5 68.1 46.7 80.1 43.1 95 38.4 106.3 27.4 115.8 23.5 117.8 14.1 116 9.4 115 "
        "7.2 116.6 8.5 119.1 20 124 26 124.9 39.6 123 45.7 124.7 53.6 133.4 56.6 140.9 "
        "54.7 148.8 47 161.6 43.2 172.4 41.1 182.3 41.7 185.3 44.3 185.3 47.3 178.4 50.8 168.7 "
        "59.1 161.4 70.9 154 82.9 153 98.2 154.8 108.2 157.7 116.1 166.9 119.7 173.4 118.5 180.5 "
        "116.1 188.7 116.9 191.5 119.6 191.2 123.5 183.3 127 174.4 125.9 161.4 126.9 151.1 "
        "133.7 143 140.6 139.3 148.7 140.2 162.1 146.6 174.1 150.4 184.6 152 187.4 151.1 "
        "187.2 148.5 180.3 146 170.4 143 160.8 133.7 153.2 123.3 151.9 111.7 153.7 96.4 "
        "157.4 89.1 169 80.7 179.6 72.8 188.3 63.1 189.8 60.3 188.3 58.2 184 60.5 173.7 69.7 "
        "165.6 72.2 152.2 73.4 146 71 140.3 64 138.6 54.9 142.1 40.3 146.9 26.3 150.6 16.2 "
        "150.6 13.2 148.2 12.3 144.4 17.9 137.3 31 128.1 43.2 122 48.2 113.3 48.9 99.6 45.3 "
        "90.5 37.4 84.3 27.1 84 21.8 85.8 12.5 85 9.8"
    )
    p.body(curve(outline, True), tint(p.base, 0.5), "Platelet and filopodia", 2.05)
    p.accent(
        "M45 98 C45 128 66 146 96 146 C124 146 146 130 153 104 C152 122 162 134 170 142 "
        "C152 135 138 135 128 147 C122 156 124 170 121 181 C122 160 110 154 90 152 "
        "C70 151 57 158 48 170 C56 154 60 140 54 131 C47 121 42 118 39 107Z",
        p.base,
        0.62,
        "Cytoplasm shade",
    )
    p.hatch(
        [(50, 126), (66, 158), (122, 164), (151, 118)],
        [(52, 122), (72, 143), (119, 147), (149, 113)],
        44,
        opacity=0.48,
    )
    p.shine("M52 78 Q55 65 67 60 M86 50 Q104 54 121 53 M85 34 L83 45", 2.7)
    p.grain(100, 101, 44, 42, 46, shade(p.base, 0.3), size=1.1)
    # Coiled microtubules run just inside the edge and hold the disc shape.
    if p.detail >= 2:
        for k in range(1 if p.detail == 2 else 3):
            p.stroke(
                oval(98, 101, 50.5 - 2.1 * k, 48.4 - 2.1 * k, 0.1),
                p.deep,
                1.2 if p.detail == 2 else 0.85,
                "Microtubule coil",
                0.72,
            )
    # Alpha granules are the most numerous. Dense granules have a dark centre.
    for x, y, r, angle in (
        (76, 80, 7.4, 20), (101, 72, 6.6, -35), (125, 83, 7.2, 10), (68, 104, 6.4, 70),
        (131, 108, 6.8, -50), (88, 126, 7, 15), (113, 124, 6.2, -20), (104, 98, 6.2, 40),
    ):  # fmt: skip
        p.shape(
            oval(x, y, r, r * 0.8, math.radians(angle)),
            tint(PLUM, 0.14),
            "Alpha granule",
            1.2,
        )
        if p.modelled:
            p.shine(
                p.level(arc(x, y, r * 0.55, r * 0.42, 190, 282, angle * 0.3), x, y),
                1.4,
                0.8,
            )
    for x, y in ((87, 98), (118, 102), (87, 64), (108, 139))[
        : 2 if p.detail == 1 else 4
    ]:
        p.shape(oval(x, y, 5, 5), tint(GOLD, 0.45), "Dense granule", 1.1)
        p.solid(oval(x + 0.6, y + 0.6, 2.7, 2.7), p.ink, "Dense core")
    if p.detail >= 2:
        _mitochondrion(p, 74, 118, 62, 0.66)
        _mitochondrion(p, 121, 66, 24, 0.66)
    if p.detail == 3:
        # The open canalicular system links the interior to the surface.
        p.stroke(
            "M56 92 C62 90 62 84 67 85 M139 92 C134 95 137 100 131 98 "
            "M98 113 C103 109 106 114 110 110 M100 84 C106 84 106 89 112 88 "
            "M80 142 C82 137 88 139 90 136",
            p.deep,
            1.7,
            "Open canalicular system",
            0.62,
        )
        p.dots(
            [
                (95, 89, 0.9),
                (98, 91, 0.7),
                (94, 92, 0.8),
                (78, 93, 0.9),
                (81, 90, 0.7),
                (123, 119, 0.9),
                (126, 121, 0.7),
                (122, 122, 0.8),
                (100, 119, 0.8),
                (112, 80, 0.8),
                (114, 77, 0.7),
                (110, 77, 0.8),
                (79, 109, 0.8),
                (77, 111, 0.7),
            ],
            p.ink,
            "Glycogen",
            0.7,
        )
        p.stroke(
            "M36 45 Q48 56 58 64 M82 22 Q81 40 86 52 M143 28 Q135 45 129 57 "
            "M178 70 Q162 79 150 85 M172 146 Q156 138 146 130 M121 178 Q123 162 118 150 "
            "M46 172 Q56 156 66 146 M18 119 Q36 117 50 112",
            p.deep,
            0.9,
            "Actin bundles",
            0.72,
        )
