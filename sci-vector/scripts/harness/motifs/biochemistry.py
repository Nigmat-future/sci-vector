"""Nucleic acids, an enzyme at work and a messenger RNA carrier.

Both DNA drawings are right-handed: strands that pass in front climb to the
right when the axis is vertical. Sequences are illustrative.
"""

from __future__ import annotations

import itertools
import math

from ._brush import (
    BLUE,
    CORAL,
    GOLD,
    PLUM,
    TEAL,
    arc,
    oval,
    shade,
    tint,
    transform,
)
from ._forms import along
from ._particles import lipid_nanoparticle

__all__ = ["double_helix", "enzyme", "lipid_nanoparticle", "mrna", "plasmid"]

_BASES = {"A": CORAL, "U": TEAL, "T": TEAL, "G": PLUM, "C": BLUE}


def _hexagon(x, y, r, tilt=0):
    return [
        (
            x + r * math.cos(math.radians(60 * i + tilt)),
            y + r * math.sin(math.radians(60 * i + tilt)),
        )
        for i in range(6)
    ]


def double_helix(p):
    # B-form proportions: ten base pairs in each turn, a turn 1.7 times as
    # long as the helix is wide, and grooves of unequal width.
    radius, pitch, half, length = 28.5, 92.0, 6.6, 183.0
    omega = math.tau / pitch
    strands = ((p.base, 0.35), (GOLD, 0.35 + 0.39 * math.tau))

    def local(d):
        return transform(d, 100 + 34.5, 100 - 85.5, 22)

    def across(u, phase):
        return radius * math.sin(phase - omega * u)

    def edge(start, end, phase, offset, back=False):
        """An exact-tangent cubic for each eighth of a turn."""
        steps = max(1, math.ceil(abs(end - start) / (pitch / 8)))
        size = (end - start) / steps
        ops = []
        for i in range(steps):
            u = start + size * i
            v = u + size
            a, b = across(u, phase), across(v, phase)
            da = -radius * omega * math.cos(phase - omega * u)
            db = -radius * omega * math.cos(phase - omega * v)
            if not ops:
                ops.append(("L" if back else "M", (a, u + offset)))
            ops.append(
                (
                    "C",
                    (a + da * size / 3, u + size / 3 + offset),
                    (b - db * size / 3, v - size / 3 + offset),
                    (b, v + offset),
                )
            )
        return ops

    pieces = []
    for color, phase in strands:
        first = math.ceil((phase - math.pi / 2 - omega * length) / math.pi)
        cuts = sorted(
            (phase - math.pi / 2 - math.pi * k) / omega
            for k in range(first - 1, first + 7)
        )
        cuts = [0.0, *(c for c in cuts if 3 < c < length - 3), length]
        for a, b in itertools.pairwise(cuts):
            front = math.cos(phase - omega * (a + b) / 2) > 0
            pieces.append((front, a, b, color, phase))

    def ribbon(a, b, phase, low, high):
        return edge(a, b, phase, low) + edge(b, a, phase, high, True) + [("Z",)]

    for front, a, b, color, phase in pieces:
        if front:
            continue
        p.body(
            local(ribbon(a, b, phase, -half, half)),
            shade(color, 0.4),
            "Backbone, far side",
            1.5,
        )
        if p.detail >= 2:
            p.stroke(
                local(edge(a, b, phase, 3.4)),
                tint(color, 0.45),
                0.9,
                "Backbone contour",
                0.6,
            )
    pairs = "ATGCCGTAAGCTTGCAGTCA"
    for i, base in enumerate(pairs):
        u = 4.6 + 9.2 * i
        if u > length - 2:
            break
        a, b = across(u, strands[0][1]), across(u, strands[1][1])
        if abs(a - b) < 6:
            continue
        # Purines, A and G, are the longer of the two partners.
        split = a + (b - a) * (0.58 if base in "AG" else 0.42)
        other = {"A": "T", "T": "A", "G": "C", "C": "G"}[base]
        for x0, x1, letter in ((a, split, base), (b, split, other)):
            p.shape(
                local(f"M{x0} {u - 2.6} H{x1} V{u + 2.6} H{x0}Z"),
                _BASES[letter],
                "Base " + letter,
                1.05,
            )
    for front, a, b, color, phase in pieces:
        if not front:
            continue
        p.body(
            local(ribbon(a, b, phase, -half, half)), color, "Backbone, near side", 1.7
        )
        p.accent(
            local(ribbon(a, b, phase, 1.6, half - 0.3)),
            shade(color, 0.66),
            0.42,
            "Ribbon shade",
        )
        span = b - a
        p.glaze(
            local(ribbon(a, b, phase, -half + 0.4, half - 0.4)),
            local(ribbon(a, b, phase, -3.4, -2.2)),
            tint(color, 0.9),
            "Ribbon light",
            0.5,
        )
        if span > 20:
            p.shine(
                local(edge(a + span * 0.16, b - span * 0.18, phase, -3.7)), 1.7, 0.8
            )
        if p.detail >= 2:
            # One phosphate for every base pair.
            dots = []
            n = max(1, round(span / 9.2))
            for j in range(n):
                u = a + span * (j + 0.5) / n
                dots.extend(oval(across(u, phase), u + 1.2, 1.35, 1.35))
            p.solid(local(dots), shade(color, 0.72), "Phosphates", 0.85)
        if p.detail == 3:
            p.stroke(
                local(edge(a, b, phase, 4.3)),
                shade(color, 0.7),
                0.85,
                "Backbone contour",
                0.75,
            )


def mrna(p):
    # One strand, read from the cap at the top left to the tail at the lower
    # right. The coding region is darker. Its bases stand in groups of three.
    lead = "M38 45 C44 49 50 49 55 46 C59 43 60 40 60 34 L60 27 C52 21 56 9 65 9 C74 9 78 21 70 27 L70 34 C70 41 73 45 80 46"
    coding = "M80 46 C108 50 124 22 150 30 C180 40 182 80 152 84 C122 88 104 72 74 78 C40 84 20 100 28 122 C36 144 66 142 84 134"
    trailer = "M84 134 C98 128 108 122 122 126"
    tail = "M122 126 C146 134 134 158 116 160 C94 162 92 184 114 186 C140 188 152 170 186 178"
    soft = tint(p.base, 0.42)

    def bases(d, letters, size, name):
        for (x, y, angle), letter in zip(along(d, count=len(letters)), letters):
            if letter == " ":
                continue
            p.shape(
                transform(
                    f"M-1.75 -2 L-1.75 {-size} C-1.6 {-size - 1.6} 1.6 {-size - 1.6} 1.75 {-size} L1.75 -2Z",
                    x,
                    y,
                    angle,
                ),
                _BASES[letter],
                name,
                0.95,
            )

    if p.detail >= 2:
        for y in (28, 32.4, 36.8):
            p.stroke([(61, y), (69, y)], p.ink, 1.5, "Hairpin base pair")
    bases(tail, "A" * (20 if p.detail > 1 else 13), 7.6, "Poly(A) tail base")
    message = "AUG GCA UCG GAU ACC GUA CUG AAC GGU UCA CGA UUG CAU AGC UAA"
    bases(coding, message if p.detail > 1 else message[::2], 8.8, "Coding base")
    p.tube(tail, soft, 4.1, "Poly(A) tail", 1.25)
    p.tube(trailer, soft, 4.1, "3' untranslated region", 1.25)
    p.tube(lead, soft, 4.1, "5' untranslated region", 1.25)
    p.tube(coding, p.base, 5.8, "Coding region", 1.45)
    p.shine(transform(coding, -0.9, -1.2), 1.4, 0.62)
    if p.detail >= 2:
        for d in (tail, trailer, lead):
            p.shine(transform(d, -0.7, -0.9), 1, 0.6)
    if p.detail == 3:
        p.dots(
            [(x, y + 0.6, 0.9) for x, y, _ in along(coding, spacing=4.6)],
            shade(p.base, 0.62),
            "Phosphates",
            0.7,
        )
        p.dots(
            [
                (x, y + 0.4, 0.75)
                for d in (lead, trailer, tail)
                for x, y, _ in along(d, spacing=4.6)
            ],
            shade(p.base, 0.62),
            "Phosphates",
            0.7,
        )
    # The cap is a guanosine joined backwards through three phosphates. Its
    # methyl group is what the initiation factors recognise.
    for x, y in ((35.6, 43.6), (30.6, 39.4), (26.4, 34.4)):
        p.bead(x, y, 3.3, GOLD, "Cap phosphate", 1.05)
    p.body(_hexagon(16.5, 16.2, 8.2, 8), PLUM, "Cap guanine", 1.5)
    p.body(
        [(24.3, 17.2), (31.2, 16.6), (33.4, 23.2), (27.8, 27.4), (22, 23.6)],
        tint(PLUM, 0.22),
        "Cap guanine",
        1.5,
    )
    p.stroke("M27.8 27.8 L26.8 31.6 M32.4 15.8 L36.4 12.8", p.ink, 1.7, "Cap bond")
    p.bead(38.6, 11.2, 3.9, CORAL, "Methyl group", 1.15)
    p.shine("M11.4 14.6 L15 10.6", 1.7)


def _arrow(p, start, end, radius, width, color, name):
    """A gene on the plasmid map, pointing in its reading direction."""
    way = 1 if end > start else -1
    neck = end - way * 11
    a, b = radius + width / 2, radius - width / 2

    def at(r, angle):
        t = math.radians(angle)
        return 100 + r * math.cos(t), 100 + r * math.sin(t)

    p.body(
        [
            *arc(100, 100, a, a, start, neck),
            ("L", at(a + 3.4, neck)),
            ("L", at(radius, end)),
            ("L", at(b - 3.4, neck)),
            ("L", at(b, neck)),
            *arc(100, 100, b, b, neck, start)[1:],
            ("Z",),
        ],
        color,
        name,
        1.5,
    )
    p.accent(
        [
            *arc(100, 100, b + 2.4, b + 2.4, start, neck),
            ("L", at(b, neck)),
            *arc(100, 100, b, b, neck, start)[1:],
            ("Z",),
        ],
        shade(color, 0.66),
        0.4,
        "Gene shade",
    )
    if p.detail == 3:
        p.stroke(
            arc(100, 100, radius + 1.9, radius + 1.9, start + way * 5, neck - way * 4),
            tint(color, 0.62),
            1.2,
            "Gene light",
            0.85,
        )


def plasmid(p):
    # The closed duplex. A half-turn passes in front where the strand moves
    # towards the centre as it runs clockwise.
    radius, swing, turns = 63.0, 6.6, 20
    quarter = 180 / turns

    def strand(index, phase):
        """Half a turn, from one side of the duplex to the other."""
        a0 = math.radians((index + phase) * quarter)
        a1 = a0 + math.radians(quarter)
        sign = 1 if index % 2 == 0 else -1
        r0, r1 = radius + sign * swing, radius - sign * swing
        third = (a1 - a0) * 0.3642

        def at(r, a):
            return 100 + r * math.cos(a), 100 + r * math.sin(a)

        return [
            ("M", at(r0, a0)),
            ("C", at(r0, a0 + third), at(r1, a1 - third), at(r1, a1)),
        ]

    halves = 2 * turns
    for index in range(halves):
        if index % 2:
            p.tube(strand(index, 0), shade(p.base, 0.3), 3.5, "First strand", 1.15)
            p.tube(strand(index, 1), shade(GOLD, 0.24), 3.5, "Second strand", 1.15)
    if p.detail >= 2:
        rungs = []
        for index in range(halves):
            for t in (-0.2, 0, 0.2):
                a = math.radians((index + t) * quarter)
                k = swing * math.cos(math.pi * t) - 1.4
                rungs.extend(
                    [
                        (
                            "M",
                            (
                                100 + (radius - k) * math.cos(a),
                                100 + (radius - k) * math.sin(a),
                            ),
                        ),
                        (
                            "L",
                            (
                                100 + (radius + k) * math.cos(a),
                                100 + (radius + k) * math.sin(a),
                            ),
                        ),
                    ]
                )
        p.stroke(rungs, p.ink, 1.05, "Base pairs", 0.72)
    for index in range(halves):
        if index % 2 == 0:
            p.tube(strand(index, 0), p.base, 3.7, "First strand", 1.15)
            p.tube(strand(index, 1), GOLD, 3.7, "Second strand", 1.15)
            if p.detail >= 2:
                for phase in (0, 1):
                    p.shine(transform(strand(index, phase), -0.6, -0.8), 1, 0.62)
    _arrow(p, 196, 292, 85, 10, CORAL, "Resistance gene")
    _arrow(p, -40, 62, 85, 10, BLUE, "Inserted gene")
    inner = arc(100, 100, 80.5, 80.5, 150, 104)
    p.body(
        [*arc(100, 100, 89.5, 89.5, 104, 150), ("L", inner[0][1]), *inner[1:], ("Z",)],
        tint(PLUM, 0.2),
        "Origin of replication",
        1.5,
    )
    if p.detail >= 2:
        # A bent arrow marks the promoter in front of the inserted gene.
        def local(d):
            return transform(transform(d, 0, -79), 100, 100, 44)

        p.stroke(local("M0 9 L0 -13 L9 -13"), p.ink, 2, "Promoter")
        p.solid(local("M8 -17 L16 -13 L8 -9Z"), p.ink, "Promoter")
    if p.detail == 3:
        ticks = []
        for angle in (72, 76, 80, 84, 88):
            t = math.radians(angle)
            ticks.extend(
                [
                    ("M", (100 + 74 * math.cos(t), 100 + 74 * math.sin(t))),
                    ("L", (100 + 82 * math.cos(t), 100 + 82 * math.sin(t))),
                ]
            )
        p.stroke(ticks, p.ink, 1.3, "Restriction sites")
        p.stroke(arc(100, 100, 48, 48, 0, 359.9), p.ink, 0.9, "Map scale", 0.62)
        marks = []
        for i in range(24):
            t = math.radians(i * 15)
            r = 43.4 if i % 6 == 0 else 45.6
            marks.extend(
                [
                    ("M", (100 + 48 * math.cos(t), 100 + 48 * math.sin(t))),
                    ("L", (100 + r * math.cos(t), 100 + r * math.sin(t))),
                ]
            )
        p.stroke(marks, p.ink, 0.95, "Map scale", 0.72)


def enzyme(p):
    # Two lobes close over a chain of sugars, as lysozyme does. The bond that
    # breaks lies between two catalytic side chains.
    p.body(
        "M88 28 C112 20 146 36 154 70 C160 110 148 152 118 162 C92 152 74 110 88 28Z",
        shade(p.base, 0.62),
        "Substrate cleft",
        1.4,
    )
    if p.detail >= 2:
        p.stroke(
            "M96 60 C92 78 96 96 104 112 M122 56 C126 74 122 96 126 116 M108 128 C112 136 118 140 122 148",
            shade(p.base, 0.8),
            1.3,
            "Cleft folds",
            0.8,
        )
    chain = [
        (121, 13),
        (117, 31.5),
        (111, 49.5),
        (106, 68),
        (104, 87),
        (109, 105.5),
        (117.5, 122.5),
    ]
    for (x, y), (u, v) in itertools.pairwise(chain):
        p.stroke([(x, y), (u, v)], p.ink, 2.7, "Glycosidic bond")
    for i, (x, y) in enumerate(chain):
        color = GOLD if i < 4 else tint(GOLD, 0.42)
        p.shape(_hexagon(x, y, 8.6, 17 + 6 * i), color, "Sugar residue", 1.35)
        if p.modelled:
            p.shine([(x - 4.4, y + 0.6), (x - 2.4, y - 4)], 1.5, 0.85)
        if p.detail >= 2:
            a = math.radians(17 + 6 * i + 300)
            p.dots(
                [(x + 5.1 * math.cos(a), y + 5.1 * math.sin(a), 1.35)],
                CORAL,
                "Ring oxygen",
            )
    left = (
        "M90 21 C77 9 53 14 46 31 C30 31 17 47 21 64 C9 76 11 98 25 106 C17 122 25 142 43 146 "
        "C47 165 67 179 87 173 C99 187 125 185 133 171 C141 160 136 150 126 146 "
        "C112 142 103 132 100 119 C97 106 90 98 91 84 C92 69 99 61 102 49 C105 37 100 27 90 21Z"
    )
    right = (
        "M129 36 C142 25 163 33 168 49 C184 54 192 74 183 90 C193 106 185 128 169 133 "
        "C159 143 141 139 137 127 C125 122 117 110 121 97 C114 85 116 68 124 60 C118 50 120 42 129 36Z"
    )
    p.body(left, p.base, "Large lobe", 2.15)
    p.accent(
        "M25 106 C35 116 49 108 60 118 C68 130 82 126 92 138 C104 152 124 142 137 160 "
        "C137 175 120 189 97 180 C91 175 87 173 87 173 C67 179 47 165 43 146 C25 142 17 122 25 106Z",
        p.deep,
        0.52,
        "Lower surface",
    )
    p.accent(
        "M26 72 C26 48 42 39 56 36 C68 24 84 22 90 29 C96 40 84 48 72 52 C56 58 52 76 40 82 C32 86 27 80 26 72Z",
        p.pale,
        0.42,
        "Upper surface",
    )
    p.body(right, tint(p.base, 0.24), "Small lobe", 2.15)
    p.accent(
        "M121 104 C131 112 141 104 152 112 C164 118 174 108 185 98 C190 114 182 129 169 133 "
        "C159 143 141 139 137 127 C127 123 121 115 121 104Z",
        p.deep,
        0.48,
        "Lower surface",
    )
    p.shine(
        "M27 66 Q30 45 46 39 M53 30 Q65 17 80 21 M133 45 Q143 34 157 42 M173 60 Q182 68 180 79",
        3.1,
    )
    p.grain(58, 88, 33, 40, 62, "FFFEF8")
    p.grain(152, 84, 24, 32, 34, "FFFEF8")
    p.hatch(
        [(44, 146), (48, 164), (67, 178), (87, 172)],
        [(46, 145), (56, 155), (71, 167), (87, 164)],
        21,
        opacity=0.55,
    )
    p.hatch(
        [(87, 172), (99, 186), (124, 184), (132, 171)],
        [(87, 164), (101, 173), (121, 173), (131, 168)],
        20,
        opacity=0.55,
    )
    p.hatch(
        [(139, 129), (150, 147), (180, 134), (185, 104)],
        [(141, 126), (153, 137), (171, 126), (181, 104)],
        26,
        opacity=0.55,
    )
    # Two acidic side chains reach into the cleft.
    for d, x, y in (
        ("M88 92 C93 90 94 95 97.6 92.6", 97.4, 92.6),
        ("M124 80 C119 82 119 77 115.4 78.6", 115.6, 78.6),
    ):
        p.stroke(d, p.ink, 4.4, "Catalytic side chain")
        p.stroke(d, tint(p.base, 0.62), 2.2, "Catalytic side chain")
        p.bead(x, y, 3.5, CORAL, "Catalytic oxygen", 1.05)
    if p.detail >= 2:
        p.stroke(
            "M46 32 C50 46 64 42 66 56 M22 65 C34 66 40 60 50 66 M26 106 C36 100 48 106 54 96 "
            "M44 146 C46 136 58 134 60 124 M87 172 C84 160 92 154 88 144 "
            "M168 50 C160 54 162 64 152 66 M183 90 C174 88 168 94 160 90 M138 127 C142 118 152 120 154 110",
            p.deep,
            1.9,
            "Domain grooves",
            0.85,
        )
        p.dots(
            [
                (66, 74, 3.4),
                (44, 92, 2.6),
                (78, 108, 3),
                (58, 152, 2.6),
                (104, 164, 3),
                (146, 86, 3.2),
                (166, 112, 2.6),
                (74, 34, 2.4),
            ],
            p.deep,
            "Surface pockets",
            0.6,
        )
    if p.detail == 3:
        p.stroke(
            "M58 58 C66 60 62 72 72 72 C80 72 78 62 84 60 M34 80 C42 76 48 86 56 80 C62 76 68 84 76 84 "
            "M36 120 C46 114 50 126 62 122 M62 96 C70 92 74 100 82 96 M68 134 C74 130 80 138 78 146 "
            "M60 162 C68 156 76 164 82 160 M104 152 C110 156 104 166 114 170 M56 24 C62 28 72 24 76 32 "
            "M134 58 C142 54 146 62 154 58 M132 98 C140 92 146 102 154 98 M164 74 C170 72 172 80 178 78 "
            "M150 128 C156 124 162 130 168 124 M136 76 C142 74 144 80 150 76",
            p.deep,
            1,
            "Surface folds",
            0.78,
        )
