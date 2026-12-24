"""Membranes in section, with the proteins that cross them.

The outside of the cell is always at the top. Counts of helices, chains and
subunits are structural. Shapes of the domains are schematic.
"""

from __future__ import annotations

import math

from ._brush import (
    CORAL,
    GOLD,
    PLUM,
    STEEL,
    TEAL,
    oval,
    reflect,
    shade,
    tint,
    transform,
)
from ._forms import leaflet
from ._particles import exosome

__all__ = ["exosome", "gpcr", "ion_channel", "lipid_bilayer", "receptor"]

_LIPID = tint(STEEL, 0.2)


def _membrane(p, top, bottom, gap):
    """A flat patch of bilayer, open where the protein crosses it."""
    left, right = 11.0, 189.0
    count = 20
    xs = [left + (right - left) * i / (count - 1) for i in range(count)]
    if p.style != "ink":
        p.solid(
            [
                (left - 2, top),
                (right + 2, top),
                (right + 2, bottom),
                (left - 2, bottom),
            ],
            tint(GOLD, 0.8),
            "Hydrophobic core",
        )
    kept = [x for x in xs if not gap[0] < x < gap[1]]
    length = (bottom - top) / 2 - 5.4
    leaflet(p, [(x, top, -90) for x in kept], _LIPID, r=4.6, length=length)
    leaflet(p, [(x, bottom, 90) for x in kept], _LIPID, r=4.6, length=length)


def _helix(p, top, bottom, width, color, name="Transmembrane helix"):
    """A helix as a rounded rod. Its front ridges climb to the right."""
    dx, dy = bottom[0] - top[0], bottom[1] - top[1]
    length = math.hypot(dx, dy)
    angle = math.degrees(math.atan2(dy, dx)) - 90
    w = width / 2

    def local(d):
        return transform(d, *top, angle)

    p.body(
        local(
            f"M{-w} {w * 0.7} C{-w} {-w * 0.6} {w} {-w * 0.6} {w} {w * 0.7} "
            f"L{w} {length - w * 0.7} C{w} {length + w * 0.6} {-w} {length + w * 0.6} "
            f"{-w} {length - w * 0.7}Z"
        ),
        color,
        name,
        1.6,
    )
    p.accent(
        local(
            f"M{w * 0.98} {w} L{w * 0.98} {length - w * 0.7} "
            f"C{w} {length + w * 0.5} {-w * 0.7} {length + w * 0.5} {-w * 0.8} {length - w * 0.4} "
            f"C{w * 0.1} {length - w * 0.1} {w * 0.42} {length - w} {w * 0.42} {length - 2 * w} "
            f"L{w * 0.42} {w * 1.3}Z"
        ),
        p.deep,
        0.42,
        name + " shade",
    )
    if p.detail >= 2:
        step = width * (0.62 if p.detail == 3 else 0.86)
        turns = int((length - width * 0.8) / step)
        ridges = []
        for i in range(turns):
            y = width * 0.62 + (length - width * 1.1) * (i + 0.5) / turns
            ridges.extend(
                local(
                    f"M{-w * 0.86} {y + width * 0.2} "
                    f"C{-w * 0.3} {y + width * 0.24} {w * 0.3} {y - width * 0.02} {w * 0.88} {y - width * 0.22}"
                )
            )
        p.stroke(ridges, shade(color, 0.55), 1.05, name + " turns", 0.75)
    p.shine(local(f"M{-w * 0.5} {w * 1.1} L{-w * 0.5} {length - w * 2.2}"), 1.7, 0.75)


def lipid_bilayer(p):
    # The front edge is a cut. Rows of heads behind it form the outer surface.
    def wave(x):
        return 4.6 * math.sin((x - 20) / 31)

    count = 13

    def head(i, row):
        k = 0.925**row
        x = 13.5 + 173 * i / (count - 1)
        return (
            100 + (x - 100) * k + row * 2.4,
            84 + wave(x) - 42 * (1 - k) / 0.32,
            6.6 * k,
        )

    def lipid(x, y, r, way, index):
        """Two tails, one with a cis kink. Way is 1 for the outer leaflet."""
        bend = 3.4 if index % 2 else -3.4
        chains = transform(
            f"M-2.5 5 C-4 11 -1.4 15 -2.9 20 C-3.8 24 -2.2 30 -2.8 34.5 "
            f"M2.5 5 C1.4 10 4 13 3.2 17 C{2.8 + bend * 0.2} 21 {3.2 + bend * 0.5} 28 {2.6 + bend * 0.55} 33",
            x,
            y,
            0 if way > 0 else 180,
        )
        p.tube(chains, tint(GOLD, 0.24), 2.3, "Fatty acid tails", 0.8)

    if p.style != "ink":
        p.solid(
            [(x, 88 + wave(x)) for x in range(9, 193, 6)]
            + [(x, 152 + wave(x)) for x in range(189, 8, -6)],
            tint(GOLD, 0.84),
            "Hydrophobic core",
        )
    # Back rows first. The surface pales with distance.
    rows = 3 if p.detail == 1 else 5
    for row in range(rows, 0, -1):
        heads, glints = [], []
        for i in range(count):
            x, y, r = head(i, row)
            heads.extend(oval(x, y, r, r * 0.9))
            glints.extend(oval(x - r * 0.28, y - r * 0.34, r * 0.38, r * 0.24, -0.4))
        p.shape(heads, tint(p.base, 0.2 + 0.11 * row), "Outer surface heads", 1.15)
        if p.detail >= 2 and p.modelled:
            p.a.draw(glints, "FFFEF8", opacity=0.5, name="Head light")
        if row == 3 and p.detail >= 2:
            # A glycolipid carries a short sugar chain, on the outside only.
            x, y, _ = head(9, 3)
            chain = [
                (x, y - 6),
                (x + 1, y - 15),
                (x - 1, y - 24),
                (x - 9, y - 31),
                (x + 8, y - 32),
            ]
            p.stroke(
                [chain[0], chain[1], chain[2], chain[3]], p.ink, 1.6, "Glycan bond"
            )
            p.stroke([chain[2], chain[4]], p.ink, 1.6, "Glycan bond")
            for j, (u, v) in enumerate(chain):
                p.shape(
                    [
                        (
                            u + 4.7 * math.cos(b * math.tau / 6),
                            v + 4.7 * math.sin(b * math.tau / 6),
                        )
                        for b in range(6)
                    ],
                    (tint(TEAL, 0.35), tint(TEAL, 0.35), GOLD, CORAL, CORAL)[j],
                    "Sugar residue",
                    1.05,
                )
    protein = (3, 4, 5)
    for i in range(count):
        if i in protein:
            continue
        x, y, r = head(i, 0)
        lipid(x, y + 72, r, -1, i + 1)
        lipid(x, y, r, 1, i)
    # Cholesterol sits between the tails, its hydroxyl group beside the heads.
    if p.detail >= 2:
        for x, top in ((134.5, 1), (163.3, 0)):
            y = 84 + wave(x) + (12 if top else 60)
            way = 0 if top else 180

            def local(d, x=x, y=y, way=way):
                return transform(d, x, y, way)

            p.shape(
                local(
                    "M-3.6 1 C-3.4 -1.6 3.4 -1.6 3.6 1 L3.8 14 C3.6 17.6 1.4 18.4 0 18.4 "
                    "C-1.4 18.4 -3.6 17.6 -3.8 14Z"
                ),
                tint(CORAL, 0.18),
                "Cholesterol",
                1.05,
            )
            p.stroke(
                local("M-3.4 5 L3.4 5 M-3.5 10 L3.5 10"), p.ink, 0.8, "Sterol rings"
            )
            p.stroke(local("M0 18 C1.4 21 -1 23 0.6 26"), p.ink, 1.4, "Sterol tail")
    for y0, name in ((72, "Inner leaflet head"), (0, "Outer leaflet head")):
        for i in range(count):
            if i in protein:
                continue
            x, y, r = head(i, 0)
            p.bead(x, y + y0, r, p.base, name, 1.3)
    # An integral protein crosses the whole bilayer.
    p.body(
        "M50 72 C43 56 55 41 69 44 C76 45 79 51 85 50 C96 48 104 58 101 70 C99 79 96 86 97 98 "
        "C98 113 97 128 101 142 C105 157 97 171 84 172 C76 173 73 167 66 169 "
        "C54 172 45 163 49 149 C54 133 55 118 54 104 C53 91 54 81 50 72Z",
        tint(PLUM, 0.16),
        "Integral protein",
        1.9,
    )
    p.accent(
        "M97 58 C103 68 95 80 97 98 C98 113 97 128 101 142 C105 157 97 171 84 172 "
        "C76 173 73 167 66 169 C54 172 47 163 49 153 C56 163 66 159 74 160 C84 162 90 152 88 139 "
        "C85 121 85 106 87 92 C88 79 97 70 97 58Z",
        shade(PLUM, 0.6),
        0.45,
        "Protein shade",
    )
    p.hatch(
        [(71, 169), (82, 176), (107, 166), (100, 138)],
        [(72, 162), (82, 164), (97, 157), (94, 137)],
        24,
        opacity=0.55,
    )
    p.shine("M54 66 Q51 52 64 49 M59 88 Q60 108 58 126", 2.7)
    p.grain(74, 104, 17, 46, 30, "FFFEF8")
    if p.detail >= 2:
        p.stroke(
            "M75 47 C72 60 80 68 77 82 C75 96 79 108 76 124 C74 140 78 152 73 166",
            shade(PLUM, 0.6),
            1.5,
            "Domain groove",
            0.8,
        )
    if p.detail == 3:
        p.stroke(
            "M60 74 C66 76 70 72 72 66 M83 66 C88 70 93 68 95 64 M61 144 C66 142 70 146 71 152 "
            "M83 146 C87 144 92 148 93 154 M63 98 L71 95 M63 106 L71 103 M63 114 L71 111 "
            "M82 98 L90 95 M82 106 L90 103 M82 114 L90 111",
            shade(PLUM, 0.6),
            0.95,
            "Protein folds",
            0.75,
        )


def receptor(p):
    # A receptor tyrosine kinase. Two copies meet when each has bound a ligand.
    _membrane(p, 107, 142, (81, 119))
    right = tint(p.base, 0.34)

    def both(d, side):
        return d if side < 0 else reflect(d, x=100)

    for side, tone in ((1, right), (-1, p.base)):
        # Cytoplasmic side: linker, kinase with two lobes, phosphorylated tail.
        p.tube(
            both("M66 186 C54 194 44 188 41 176 C39 168 32 168 28 172", side),
            tone,
            3,
            "C-terminal tail",
            1,
        )
        for x, y in ((52, 189), (41, 177), (28, 172)):
            x = x if side < 0 else 200 - x
            p.bead(x, y, 4.4, CORAL, "Phosphate", 1.1)
        p.tube(
            both("M95 142 C95 149 91 151 86 154", side),
            tone,
            4.4,
            "Juxtamembrane segment",
            1,
        )
        p.body(
            both(
                "M61 170 C67 163 84 163 91 170 C98 178 94 191 81 192 C68 193 57 188 56 180 C56 176 58 173 61 170Z",
                side,
            ),
            tone,
            "Kinase C-lobe",
            1.6,
        )
        p.body(
            both(
                "M66 153 C72 147 88 148 93 154 C98 161 93 168 84 169 C76 170 66 170 63 164 C62 159 63 156 66 153Z",
                side,
            ),
            tint(tone, 0.2),
            "Kinase N-lobe",
            1.6,
        )
        if p.detail >= 2:
            p.shape(
                both(oval(79, 169.5, 5.4, 2.7, 0.1), side),
                GOLD,
                "ATP in the active site",
                1,
            )
        # Extracellular domains I to IV, with the ligand held between I and III.
        p.body(
            both(
                "M75 82 C82 77 93 80 96 89 C99 97 97 107 90 109 C82 111 73 107 71 99 C69 92 70 86 75 82Z",
                side,
            ),
            shade(tone, 0.08),
            "Domain IV",
            1.7,
        )
        p.body(
            both(
                "M45 61 C54 54 71 56 77 64 C83 73 79 87 69 90 C58 94 44 88 41 78 C39 71 40 65 45 61Z",
                side,
            ),
            tone,
            "Domain III",
            1.8,
        )
        p.body(
            both(
                "M72 35 C80 30 93 33 97 43 C100 51 99 63 91 67 C83 71 72 67 69 58 C67 49 66 39 72 35Z",
                side,
            ),
            shade(tone, 0.08),
            "Domain II",
            1.7,
        )
        p.body(
            both(
                "M22 46 C25 38 35 37 41 41 C46 44 54 44 57 50 C59 57 54 62 47 62 C42 62 38 66 31 64 "
                "C22 62 19 54 22 46Z",
                side,
            ),
            GOLD,
            "Ligand",
            1.6,
        )
        p.accent(
            both(
                "M21 52 C27 59 38 55 45 57 C50 58 55 56 57 51 C59 57 54 62 47 62 C42 62 38 66 31 64 C24 62 20 57 21 52Z",
                side,
            ),
            shade(GOLD, 0.6),
            0.5,
            "Ligand shade",
        )
        p.body(
            both(
                "M38 19 C46 9 66 8 75 18 C83 27 80 42 69 46 C58 51 42 49 36 39 C33 32 33 25 38 19Z",
                side,
            ),
            tone,
            "Domain I",
            1.8,
        )
        for d in (
            "M38 34 C48 45 66 42 78 28 C81 38 74 45 66 47 C54 51 42 48 38 41Z",
            "M44 78 C54 88 70 84 79 70 C82 80 76 88 68 90 C57 94 46 88 43 82Z",
            "M71 56 C80 64 92 60 98 48 C100 58 96 65 90 67 C82 70 73 66 71 60Z",
            "M58 180 C66 187 84 186 94 176 C96 185 90 191 81 192 C69 192 60 189 58 183Z",
        ):
            p.accent(both(d, side), shade(tone, 0.66), 0.44, "Domain shade")
        # Light keeps its side, so it is not mirrored with the domain.
        p.shine(
            "M25 48 Q28 42 34 42" if side < 0 else "M165 41.6 Q170 40.4 174 43", 1.7
        )
        dx = 0 if side < 0 else 86
        p.shine(f"M{41 + dx} 30 Q{44 + dx} 17 {57 + dx} 15", 2.4)
        dx = 0 if side < 0 else 80
        p.shine(f"M{46 + dx} 72 Q{49 + dx} 63 {58 + dx} 61", 2.2)
        if p.detail == 3:
            p.stroke(
                both(
                    "M50 24 C58 20 60 30 68 26 M46 34 C54 32 58 40 66 36 M52 70 C60 66 64 76 72 70 "
                    "M50 82 C58 78 62 86 70 82 M78 44 C84 42 86 50 92 48 M77 55 C83 53 86 60 92 57 "
                    "M78 92 C84 90 86 96 92 94 M78 101 C83 99 87 104 92 101 M70 159 C76 155 82 163 88 158 "
                    "M64 178 C72 174 78 184 88 178",
                    side,
                ),
                shade(tone, 0.6),
                0.95,
                "Protein folds",
                0.78,
            )
        x = 91 if side < 0 else 109
        _helix(
            p, (x, 104), (x + (3.4 if side < 0 else -3.4), 146), 10.4, tint(tone, 0.12)
        )
    p.hatch(
        [(41, 42), (51, 53), (70, 50), (78, 35)],
        [(43, 40), (53, 46), (67, 43), (76, 33)],
        22,
    )
    p.hatch(
        [(45, 85), (55, 95), (74, 93), (80, 74)],
        [(47, 83), (57, 88), (70, 85), (78, 73)],
        20,
    )


def gpcr(p):
    # Viewed from the side of helices 5, 6, 7 and 1. Helices 2, 3 and 4 are
    # behind them. The chain starts outside and ends in the cytoplasm.
    loop, back = tint(p.base, 0.3), shade(p.base, 0.3)
    p.tube(
        "M127 57 C127 36 98 34 98 55", shade(loop, 0.22), 4, "Extracellular loop 1", 1.1
    )
    p.tube(
        "M95 134 C95 158 63 156 63 132",
        shade(loop, 0.22),
        4,
        "Intracellular loop 2",
        1.1,
    )
    _membrane(p, 78, 122, (41, 153))
    for top, bottom in (
        ((73, 55), (64, 134)),
        ((98, 53), (96, 136)),
        ((127, 55), (131, 134)),
    ):
        _helix(p, top, bottom, 15, back)
    p.tube(
        "M73 52 C73 30 52 22 42 33 C34 43 56 46 55 60",
        loop,
        4,
        "Extracellular loop 2",
        1.1,
    )
    # The ligand sits in a pocket that opens to the outside.
    p.stroke("M99 80 L96 69 L103 59", p.ink, 3, "Ligand bond")
    for x, y, r in ((99, 80, 6.4), (95, 68, 6.8), (103, 58.5, 5.6)):
        p.bead(x, y, r, CORAL, "Ligand", 1.3)
    p.tube("M147 139 C148 156 131 155 131 137", loop, 4, "Intracellular loop 1", 1.1)
    for top, bottom in (
        ((55, 60), (47, 142)),
        ((82, 63), (79, 146)),
        ((115, 61), (114, 141)),
        ((143, 57), (147, 139)),
    ):
        _helix(p, top, bottom, 16.4, p.base)
    p.tube("M47 144 C44 178 81 186 79 149", loop, 4, "Intracellular loop 3", 1.1)
    p.tube("M82 60 C82 40 115 38 115 58", loop, 4, "Extracellular loop 3", 1.1)
    p.tube(
        "M143 54 C143 36 160 40 161 28 C162 16 173 12 183 17",
        loop,
        4,
        "N-terminus",
        1.1,
    )
    p.tube("M114 143 C114 153 118 157 124 158", loop, 4, "Cytoplasmic link", 1.1)
    _helix(p, (124, 158), (153, 154), 10, tint(p.base, 0.16), "Helix 8")
    p.tube(
        "M155 154 C166 156 160 172 170 177 C176 180 181 184 184 189",
        loop,
        4,
        "C-terminus",
        1.1,
    )
    if p.detail >= 2:
        for x, y in ((158, 36), (165, 18)):
            p.stroke(
                [(x, y), (x + 10, y + (5 if y > 30 else -9))], p.ink, 1.4, "Glycan bond"
            )
            u, v = x + 11, y + (6 if y > 30 else -9)
            p.shape(
                [
                    (
                        u + 4.4 * math.cos(b * math.tau / 6),
                        v + 4.4 * math.sin(b * math.tau / 6),
                    )
                    for b in range(6)
                ],
                tint(GOLD, 0.2),
                "Glycan",
                1.05,
            )
        for x, y in ((163, 166), (172, 178)):
            p.bead(x, y, 3.7, GOLD, "Phosphorylation site", 1.05)
    if p.detail == 3:
        # A conserved disulfide holds loop 2 against the top of helix 3.
        p.stroke("M73 44 L84 45 L93 51", GOLD, 2.1, "Disulfide bond")
        p.dots([(73, 44, 1.9), (93, 51, 1.9)], shade(GOLD, 0.4), "Cysteine")


def ion_channel(p):
    # A tetramer cut through the pore: the front subunit has been removed.
    _membrane(p, 74, 126, (39, 161))
    p.body(
        "M58 34 C70 26 130 26 142 34 C147 60 143 86 141 108 C139 132 144 152 137 172 "
        "C126 180 74 180 63 172 C56 152 61 132 59 108 C57 86 53 60 58 34Z",
        shade(p.base, 0.52),
        "Rear subunit",
        1.5,
    )
    if p.detail >= 2:
        p.stroke(
            "M88 100 C82 112 84 130 92 146 M112 100 C118 112 116 130 108 146 M100 104 L100 142 "
            "M93 40 Q100 54 107 40",
            shade(p.base, 0.72),
            1.5,
            "Inner pore wall",
            0.8,
        )
    left = (
        "M27 42 C28 27 47 19 62 24 C73 28 74 40 79 49 C83 57 92 59 92 68 L92 95 "
        "C91 100 83 103 78 110 C72 119 74 130 80 138 C86 145 92 148 91 154 C90 162 80 166 74 174 "
        "C67 185 48 185 40 175 C33 165 43 156 45 146 C48 134 43 124 43 110 C43 93 47 81 43 67 "
        "C40 57 26 54 27 42Z"
    )
    for side in (-1, 1):

        def both(d, side=side):
            return d if side < 0 else reflect(d, x=100)

        p.body(
            both(left),
            tint(p.base, 0.3) if side < 0 else tint(p.base, 0.2),
            "Subunit in section",
            2.05,
        )
        p.accent(
            both(
                "M30 46 C38 58 52 53 60 60 C68 67 62 84 62 98 C62 116 60 130 64 146 C67 158 58 168 45 168 "
                "C49 178 66 180 74 172 C67 185 48 185 40 175 C33 165 43 156 45 146 C48 134 43 124 43 110 "
                "C43 93 47 81 43 67 C40 57 29 55 30 46Z"
            ),
            p.base,
            0.55,
            "Section shade",
        )
        outer, inner, pore = (
            ((53, 62), (55, 152)),
            ((71, 98), (81, 157)),
            ((64, 66), (80, 91)),
        )
        for a, b, w, name in (
            (*outer, 12.6, "Outer helix"),
            (*inner, 11, "Inner helix"),
            (*pore, 9.4, "Pore helix"),
        ):
            if side > 0:
                a, b = (200 - a[0], a[1]), (200 - b[0], b[1])
            _helix(p, a, b, w, p.base, name)
        if p.detail >= 2:
            p.tube(
                both("M53 60 C52 44 64 42 66 63"),
                tint(p.base, 0.55),
                2.8,
                "Turret loop",
                0.9,
            )
            # Backbone carbonyls of the selectivity filter point into the pore.
            for y in (69, 76.5, 84, 91.5):
                p.stroke(both(f"M87.5 {y} L91.6 {y}"), p.ink, 1.5, "Filter carbonyl")
                x = 92.4 if side < 0 else 107.6
                p.dots([(x, y, 2)], CORAL, "Filter oxygen")
        if p.detail == 3:
            p.stroke(
                both(
                    "M34 34 C42 27 54 30 58 37 M36 43 C44 38 50 46 58 46 M46 174 C54 170 62 176 68 171"
                ),
                p.deep,
                0.95,
                "Protein folds",
                0.75,
            )
    p.shine("M31 38 Q36 26 52 26 M132 32 Q137 25 149 25", 2.4)
    p.hatch(
        [(41, 172), (50, 188), (68, 184), (78, 169)],
        [(44, 170), (52, 179), (66, 176), (76, 167)],
        18,
    )
    p.hatch(
        [(122, 169), (132, 184), (150, 188), (159, 172)],
        [(124, 167), (134, 176), (148, 179), (156, 170)],
        18,
    )
    # Ions lose their water in the filter, then regain it in the wide cavity.
    for x, y in ((112, 17), (98, 38), (100, 72.8), (100, 87.8), (100, 121), (104, 187)):
        if y in (17, 38, 121) and p.detail >= 2:
            for a in range(8 if p.detail == 3 else 5):
                b = a * math.tau / (8 if p.detail == 3 else 5) + 0.3
                p.dots(
                    [(x + 9.6 * math.cos(b), y + 9.6 * math.sin(b), 1.75)],
                    tint(p.base, 0.72) if y == 121 else tint(p.base, 0.2),
                    "Water",
                    0.95,
                )
        p.bead(x, y, 5.7, GOLD, "Ion", 1.3)
