"""Ribbon, strand and domain conventions, with no implied atom coordinates."""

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


def trna(p):
    # One open RNA backbone. The terminal residues and anticodon are
    # highlighted without assigning a sequence to the schematic.
    stems = []
    for i in range(7):
        y = 33 + 5.6 * i
        stems.append(((90, y), (110, y)))
    for y in range(119, 144, 6):
        stems.append(((90, y), (110, y)))
    for x in (55, 62, 69, 76):
        stems.append(((x, 82), (x, 102)))
    for x in (124, 130, 136, 142, 148):
        stems.append(((x, 80), (x, 100)))
    for i, (a, b) in enumerate(stems):
        c = (PLUM, BLUE, CORAL)[i % 3]
        p.stroke([a, b], c, 2.32 if p.detail == 3 else 3.25, "Stem base pair")
    backbone = (
        "M90 30 L90 68 Q90 82 76 82 L50 82 "
        "C27 58 8 96 27 109 Q40 120 52 102 L78 102 Q90 102 90 119 "
        "L90 143 C66 162 89 188 107 181 Q132 173 110 143 L110 119 "
        "Q118 110 127 119 C143 130 151 110 136 108 Q127 108 124 100 "
        "L150 100 C168 120 191 96 177 76 Q164 60 149 80 L125 80 "
        "Q110 80 110 65 L110 24 Q111 14 126 14"
    )
    p.tube(
        backbone, p.base, 6.23 if p.detail == 3 else 8.15, "Transfer RNA backbone", 1.36
    )
    p.shine(
        "M87 35 L87 65 M107 29 L107 61 M24 92 Q26 78 37 80 "
        "M154 77 Q171 63 176 85 M88 118 L88 143 M108 124 L108 141",
        2.06,
        0.69,
    )
    for x, y in ((92, 180), (101, 182), (110, 180)):
        p.bead(x, y, 4.46, GOLD, "Anticodon residue", 1.03)
    for x, y in ((111, 22), (117, 15), (127, 14)):
        p.bead(x, y, 4.46, CORAL, "Acceptor end residue", 1.03)
    if p.detail >= 2:
        loops = [
            (43, 77),
            (36, 74),
            (29, 76),
            (23, 81),
            (20, 88),
            (19, 95),
            (21, 103),
            (27, 109),
            (33, 113),
            (41, 112),
            (47, 108),
            (156, 105),
            (163, 107),
            (171, 106),
            (177, 101),
            (181, 95),
            (181, 86),
            (179, 79),
            (174, 73),
            (168, 69),
            (160, 70),
            (154, 74),
            (84, 150),
            (80, 158),
            (80, 167),
            (85, 175),
            (117, 175),
            (120, 167),
            (119, 158),
            (115, 150),
            (118, 115),
            (127, 119),
            (136, 122),
            (144, 117),
            (140, 109),
            (130, 107),
        ]
        p.dots([(x, y, 1.66) for x, y in loops], p.deep, "Loop residues", 0.83)
    if p.detail == 3:
        # Paired residues sit on opposite sides of each stem. The line
        # between them marks the interaction, not an additional residue.
        for a, b in stems:
            for x, y in (a, b):
                p.shape(
                    oval(x, y, 2.26, 2.26), tint(p.base, 0.43), "Paired residue", 0.74
                )


def alpha_helix(p):
    # A ribbon with a continuous tangent at each turn. Longitudinal hydrogen
    # bonds sit behind both faces and show only in the gaps between them.
    def turn(d, i):
        return transform(transform(d, 0, -90 + 47 * i), 100, 100, 14)

    if p.detail == 3:
        bonds = []
        for x in (-26, -9, 9, 26):
            for y in range(-72, 70, 6):
                bonds.extend([("M", (x, y)), ("L", (x, y + 2.6))])
        p.stroke(transform(bonds, 100, 100, 14), BLUE, 1.24, "Hydrogen bonds", 0.76)
    for i in range(4):
        reverse = turn(
            "M45 0 C45 12 -45 11.5 -45 23.5 L-45 39 C-45 27 45 27.5 45 15.5Z", i
        )
        p.body(reverse, shade(p.base, 0.43), "Helix reverse face", 1.54)
        p.accent(
            turn("M-44 24 C-39 13 41 13 44 1 L44 8 C33 18 -40 18 -44 30Z", i),
            p.ink,
            0.32,
            "Ribbon underside",
        )
        if p.detail >= 2:
            p.stroke(
                turn("M-40 31 C-20 23 24 25 41 14", i),
                p.pale,
                0.91,
                "Ribbon fold",
                0.76,
            )
    for i in range(3):
        front = turn(
            "M-45 23.5 C-45 35.5 45 35 45 47 L45 62.5 C45 50.5 -45 51 -45 39Z", i
        )
        p.body(front, p.base, "Helix ribbon", 1.71)
        p.accent(
            turn("M-44 31 C-32 44 34 41 44 54 L44 61 C28 49 -38 50 -44 39Z", i),
            p.deep,
            0.36,
            "Ribbon shade",
        )
        p.glaze(
            front,
            turn("M-34 34 C-11 39 14 38 32 45 L32 46 C7 40 -12 41 -34 35Z", i),
            tint(p.base, 0.92),
            "Ribbon light",
            0.54,
        )
        p.shine(turn("M-40 31 C-20 40 24 37 39 47", i), 1.95, 0.8)
        if p.detail >= 2:
            p.stroke(
                turn("M-42 38 C-27 48 21 45 42 58", i),
                p.deep,
                1.1,
                "Helical contour",
                0.82,
            )
    if p.detail >= 2:
        p.stroke(turn("M44 1 L44 14", 0), p.deep, 1.45, "Ribbon tip")
        p.shine(turn("M-41 25 Q-35 20 -15 19", 3), 1.8)


def beta_sheet(p):
    def local(d):
        return transform(d, 100, 100, -12, 0.895)

    def strand(d, i):
        return local(transform(d, -57 + 38 * i, 0, 180 if i % 2 else 0))

    for i in range(3):
        end = 38 if not i % 2 else -38
        p.tube(
            strand(f"M0 -52 C0 -97 {end} -95 {end} -52", i),
            tint(PLUM, 0.48),
            4.6,
            "Hairpin turn",
            1.2,
        )
        if p.detail >= 2:
            bonds = []
            x = -57 + 38 * i
            for j in range(7):
                k = -42 + 14 * j
                bonds.extend(
                    [
                        ("M", (x + 12, k)),
                        ("L", (x + 18, k)),
                        ("M", (x + 21, k)),
                        ("L", (x + 26, k)),
                    ]
                )
            p.stroke(local(bonds), shade(BLUE, 0.16), 1.84, "Interstrand bonds")
    for i in range(4):
        pigment = tint(p.base, 0.06 if i % 2 else 0.29)
        arrow = strand(
            "M-12 61 L-12 31 L-9 6 L-12 -19 L-10 -34 L-19 -34 "
            "L0 -65 L19 -34 L10 -34 L12 -20 L9 5 L12 30 L12 61Z",
            i,
        )
        p.body(arrow, pigment, "Beta strand", 1.99)
        p.accent(
            strand("M-11 -19 L11 -19 L8 5 L-8 6Z M-11 31 L11 31 L11 60 L-11 60Z", i),
            p.deep,
            0.25,
            "Pleat shade",
        )
        p.shine(strand("M-5 -36 L0 -48 M-6 9 L-9 28", i), 2.57, 0.76)
        if p.detail >= 2:
            p.stroke(
                strand("M-11 -19 L11 -19 M-9 6 L9 5 M-11 31 L11 31", i),
                p.deep,
                1.23,
                "Pleat edges",
                0.74,
            )
        if p.detail == 3:
            p.glaze(
                strand(
                    "M-10 59 L-7 6 L-8 -34 L-13 -34 L0 -59 L13 -34 L7 -34 L8 6 L10 59Z",
                    i,
                ),
                strand(
                    "M-6 55 L-4 6 L-5 -33 L-6 -33 L0 -54 L-1 -33 L-2 -33 L-2 6 L-3 55Z",
                    i,
                ),
                tint(GOLD, 0.96),
                "Pleat reflection",
                0.4,
            )
            p.stroke(
                strand("M-8 36 L-8 55 M-6 -14 L-5 2 M6 -44 L10 -38", i),
                p.deep,
                1.08,
                "Ribbon ridges",
                0.69,
            )


def phospholipid(p):
    # Schematic zwitterionic phospholipid. The neighbouring carbons are on
    # the same side of the double bond in the kinked (cis) chain.
    straight = [(73 + (i % 2) * 7, 81 + 11.2 * i) for i in range(10)]
    bent = [
        (109, 81),
        (102, 92),
        (109, 103),
        (102, 114),
        (109, 125),
        (122, 125),
        (129, 136),
        (142, 136),
        (149, 147),
        (162, 147),
    ]
    for i, tail in enumerate((straight, bent)):
        pigment = tint(GOLD, 0.07 if i else 0.29)
        p.tube(tail, pigment, 7.85, "Acyl chain", 1.22)
        p.shine([(x - 1.14, y - 1.32) for x, y in tail], 1.83, 0.75)
        if p.detail == 3:
            for x, y in tail[1:]:
                p.bead(x, y, 3.77, pigment, "Carbon site", 0.67)
    if p.detail >= 2:
        p.stroke([(105, 113.4), (110.5, 122)], p.deep, 1.58, "Cis double bond")
    p.body(
        "M63 75 Q62 67 70 67 L113 67 Q121 67 121 75 Q121 82 113 82 L70 82 Q63 82 63 75Z",
        p.light,
        "Glycerol backbone",
        1.47,
    )
    p.tube("M91 54 L91 70", p.base, 7.19, "Head linkage", 1.11)
    p.body(oval(91, 37, 27.5, 25.5), p.base, "Polar head", 1.86)
    p.accent(
        "M65 37 Q78 61 117 32 Q119 58 96 61 Q71 66 65 37Z",
        p.deep,
        0.48,
        "Head shade",
    )
    p.glaze(oval(91, 37, 26, 24), oval(82, 26, 6, 4), p.pale, "Head reflection", 0.39)
    p.shine(arc(91, 37, 22, 20, 183, 266), 2.48)
    p.hatch(
        [(69, 51), (81, 68), (115, 63), (117, 34)],
        [(71, 50), (85, 58), (108, 56), (116, 34)],
        20,
    )
    p.grain(91, 37, 23, 20, 16, WHITE)
    if p.detail >= 2:
        for x in (75, 109):
            p.bead(x, 74.5, 4.69, CORAL, "Ester linkage", 1.13)
        p.stroke(
            p.level("M78 37 L88 37 ", 83, 37)
            + p.level("M95 37 L105 37 M100 32 L100 42", 100, 37),
            WHITE,
            2.76,
            "Zwitterionic head group",
        )


def nucleosome(p):
    def local(d):
        return transform(d, 100, 100, -15, 0.95)

    # Two DNA strands make two near-side crossings, joined by a rear pass.
    p.tube(
        local(
            "M-77 -52 C-23 -42 57 -76 71 -26 "
            "M-71 -26 C-68 6 70 -34 71 20 M-71 15 Q-68 57 -9 45 Q55 34 82 57"
        ),
        TEAL,
        10.6,
        "Wrapped DNA, far side",
        1.45,
    )
    p.stroke(
        local("M-77 -56 C-23 -46 58 -80 73 -29 M-71 11 Q-68 53 -9 41 Q55 30 82 53"),
        GOLD,
        3.04,
        "DNA backbone, far side",
    )
    p.stroke(
        local(
            "M-51 -33 L-61 -62 L-51 -72 L-61 -78 M-14 -39 L-9 -68 L3 -74 "
            "M19 -45 L31 -69 L48 -66 M54 38 L47 71 L57 80"
        ),
        shade(PLUM),
        3.24,
        "Histone tails",
    )
    histones = [
        (-35, -20, 0),
        (-10, -29, 1),
        (16, -27, 2),
        (39, -16, 3),
        (-38, 12, 3),
        (-12, 20, 2),
        (17, 22, 1),
        (39, 15, 0),
    ]
    for x, y, i in histones:
        c = (p.base, tint(p.base, 0.29), tint(PLUM, 0.1), tint(CORAL, 0.32))[i]
        p.body(local(oval(x, y, 23, 27, -0.25 + i * 0.17)), c, "Histone domain", 1.75)
        p.shine(local(arc(x, y, 17.8, 21, 196, 266)), 2.6)
        if p.detail == 3:
            p.stroke(local(arc(x, y, 16, 18, 4, 74)), shade(c), 1.36, "Histone fold")
    if p.detail == 3:
        for offset in (-22, 19):
            bridge = transform("M-65 -10 Q-80 -5 -65 0 M65 -7 Q77 -4 65 2", 0, offset)
            p.tube(local(bridge), TEAL, 5.94, "DNA turns", 0.81)
            _duplex(p, local, offset)
        return

    for offset in (-22, 19):

        def band(d, offset=offset):
            return local(transform(d, 0, offset))

        p.body(
            band("M-71 -12 C-67 16 57 23 71 -6 L72 9 C62 39 -68 33 -71 3Z"),
            tint(TEAL, 0.51),
            "DNA wrap",
            1.5,
        )
        if p.detail >= 2:
            for i in range(13):
                x = -60 + i * 10
                y = 11 - 0.003 * (x - 3) ** 2
                p.stroke(band(f"M{x} {y} l-2 11"), shade(TEAL, 0.3), 2.04, "Base pair")
        p.tube(band("M-71 -12 C-67 16 57 23 71 -6"), GOLD, 4.25, "DNA backbone", 1.06)
        p.tube(band("M-71 3 C-68 33 62 39 72 9"), TEAL, 4.25, "DNA backbone", 1.06)
    p.tube(
        local("M-71 -34 Q-76 -46 -81 -40 M71 -6 Q75 3 71 11"),
        GOLD,
        4.25,
        "DNA turns",
        1.06,
    )


def _duplex(p, local, offset):
    """The front of a DNA turn. Alternate which backbone passes in front."""

    def at(t, sign):
        x = 66.5 * (2 * t - 1)
        mid = offset + 20.5 - 0.00525 * (x - 2.5) ** 2
        return x, mid + sign * 5.95 * math.cos(t * math.tau * 5)

    pairs = []
    for j in range(50):
        t = j / 50
        pairs.extend([("M", at(t, -1)), ("L", at(t, 1))])
    p.stroke(local(pairs), shade(TEAL), 1.13, "DNA base pairs", 0.86)
    for j in range(10):
        for sign in (1, -1) if j % 2 else (-1, 1):
            strand = curve([at((j + k / 6) / 10, sign) for k in range(7)])
            pigment = GOLD if sign < 0 else TEAL
            p.tube(local(strand), pigment, 3.76, "DNA backbone", 0.69)
