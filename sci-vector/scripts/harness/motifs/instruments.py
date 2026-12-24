"""Instruments, without settings, instructions or simulated measurements."""

from __future__ import annotations

import math

from ._brush import (
    BLUE,
    CORAL,
    GOLD,
    STEEL,
    TEAL,
    WHITE,
    arc,
    oval,
    shade,
    tint,
    transform,
)


def balance(p):
    p.shape(
        "M29 151 L166 151 L166 177 L146 177 L145 167 L52 167 L51 177 L30 177Z",
        p.deep,
        "Levelling feet",
        1.61,
    )
    p.body(
        "M23 116 L40 96 L160 96 L177 116 L184 151 Q186 168 173 169 "
        "L27 169 Q14 168 16 151Z",
        p.base,
        "Instrument housing",
        2.14,
    )
    p.shape(
        "M23 117 L177 117 L182 148 Q185 156 173 157 L27 157 Q15 156 18 148Z",
        tint(STEEL, 0.75),
        "Control panel",
        1.6,
    )
    p.body("M34 35 L166 35 L166 116 L34 116Z", tint(BLUE, 0.84), "Draft shield", 1.86)
    p.shape("M34 35 L52 24 L148 24 L166 35Z", tint(STEEL, 0.64), "Shield top", 1.4)
    p.shape(
        "M34 35 L52 40 L52 105 L34 116Z", tint(BLUE, 0.59), "Left shield pane", 1.26
    )
    p.shape(
        "M166 35 L148 40 L148 105 L166 116Z",
        tint(BLUE, 0.59),
        "Right shield pane",
        1.26,
    )
    p.shape(
        "M34 116 L52 103 L148 103 L166 116Z",
        tint(STEEL, 0.47),
        "Weighing chamber floor",
        1.36,
    )
    p.shape("M90 87 L110 87 L109 108 L91 108Z", STEEL, "Pan support", 1.42)
    p.body("M51 80 L149 80 L149 87 C149 103 51 103 51 87Z", p.deep, "Pan rim", 1.61)
    p.body(oval(100, 80, 49, 11.5), tint(STEEL, 0.55), "Weighing pan", 1.79)
    p.glaze(oval(100, 80, 48.5, 10.7), oval(89, 76, 28, 4.5), WHITE, "Pan light", 0.72)
    p.shine(arc(100, 80, 43, 8, 180, 306), 2.43)
    if p.detail == 3:
        p.stroke(oval(100, 80, 45, 9), shade(STEEL), 0.89, "Pan bevel", 0.93)
        p.stroke(
            "M55 86 Q61 95 100 95 Q138 95 145 86 M93 99 L107 99 "
            "M92 102 L108 102 M91 105 L109 105",
            p.pale,
            0.96,
            "Support rings",
            0.91,
        )
        p.stroke(
            "M45 40 L45 104 M155 40 L155 104 M54 99 L88 99 M112 99 L146 99 "
            "M40 112 L161 112 M62 40 L62 70 M138 40 L138 70",
            p.deep,
            0.89,
            "Draft shield tracks",
            0.81,
        )
    p.accent(
        "M60 39 L78 39 L54 104 L43 107Z M90 39 L97 39 L71 112 L63 112Z "
        "M138 39 L149 39 L119 113 L107 112Z",
        WHITE,
        0.55,
        "Glass reflection",
    )
    p.tube("M34 74 L34 91 M166 74 L166 91", STEEL, 4.6, "Shield handle", 1.13)
    p.shape("M29 125 L103 125 L105 151 L26 151Z", p.deep, "Display bezel", 1.4)
    p.shape("M33 129 L99 129 L100 147 L31 147Z", tint(TEAL, 0.52), "Readout", 1.11)
    p.shine("M35 132 L75 132 M24 161 L136 161 M117 121 L161 121", 2.04)
    for j, c in enumerate((p.base, GOLD, CORAL)):
        p.bead(120 + 21 * j, 139, 7, c, "Control key", 1.18)
    if p.detail >= 2:
        p.stroke(
            "M52 39 L148 39 M39 42 L39 71 M161 42 L161 71 "
            "M61 105 L77 105 M123 105 L139 105",
            p.deep,
            1.37,
            "Shield rail",
            0.84,
        )
        p.stroke(
            "M40 138 L45 138 M51 138 L56 138 M62 138 L67 138 M73 138 L78 138",
            p.deep,
            1.91,
            "Display segments",
        )
    if p.detail == 3:
        p.stroke(
            "M51 166 L149 166 M61 26 L139 26 M118 140 L122 140 M139 140 L143 140",
            p.deep,
            1.15,
            "Housing trim",
        )
        for x in (34, 166):
            p.stroke([(x - 1, 77), (x - 1, 88)], p.pale, 0.95, "Handle bevel")
        p.stroke(
            "M178 142 L175 125 M108 151 L167 151 M43 172 L49 172 M151 172 L157 172 "
            "M87 137 L94 137 M87 140 L94 140 M87 143 L94 143",
            p.deep,
            1.03,
            "Housing and display edges",
            0.79,
        )


def centrifuge(p):
    p.shape(
        "M38 155 L162 155 L162 182 L142 182 L142 173 L58 173 L58 182 L38 182Z",
        p.deep,
        "Feet",
        1.62,
    )
    p.body(
        "M39 81 L42 32 Q43 15 62 16 L139 16 Q155 17 158 32 L161 81Z",
        tint(STEEL, 0.76),
        "Open lid",
        2.14,
    )
    p.body(oval(100, 50, 49, 25), p.light, "Lid liner", 1.56)
    p.shape(oval(100, 50, 41, 19), tint(STEEL, 0.74), "Lid recess", 1.44)
    p.shine(arc(100, 50, 36, 15, 185, 300), 2.45)
    p.shape("M83 15 L117 15 L115 23 L85 23Z", p.base, "Lid latch", 1.31)
    if p.detail == 3:
        p.stroke(
            "M52 55 Q59 75 96 71 M148 55 Q142 68 117 69 "
            "M63 37 Q73 25 97 24 M101 24 Q131 24 138 37",
            p.deep,
            0.93,
            "Lid seals",
            0.87,
        )
    p.body(
        "M22 105 L178 105 L179 153 Q178 175 151 176 L49 176 Q22 175 21 153Z",
        p.base,
        "Centrifuge housing",
        2.23,
    )
    p.accent(
        "M26 124 L35 133 Q58 149 145 145 L174 128 L175 157 "
        "Q169 172 147 173 L52 173 Q25 174 24 151Z",
        p.deep,
        0.48,
        "Lower housing",
    )
    p.body(
        "M22 105 Q24 62 49 62 L151 62 Q174 62 178 105 "
        "Q182 134 152 139 L48 139 Q18 136 22 105Z",
        tint(STEEL, 0.8),
        "Upper deck",
        1.94,
    )
    p.shape(oval(100, 100, 69, 33.54), p.deep, "Rotor chamber", 1.63)
    p.body(oval(100, 100, 60, 28.55), tint(p.base, 0.25), "Rotor", 1.55)
    p.glaze(oval(100, 100, 58, 28), oval(87, 88, 37, 12), p.pale, "Rotor light", 0.58)
    if p.detail == 3:
        p.stroke(oval(100, 100, 64, 31), p.light, 0.92, "Rotor seat", 0.82)
        p.stroke(oval(100, 100, 57, 26.4), p.deep, 0.94, "Rotor edge", 0.93)
        for i in range(8):
            a = (i + 0.5) * math.tau / 8
            p.stroke(
                [
                    (100 + 21 * math.cos(a), 100 + 12 * math.sin(a)),
                    (100 + 54 * math.cos(a), 100 + 24 * math.sin(a)),
                ],
                p.deep,
                1.13,
                "Rotor web",
                0.84,
            )
    for i in range(8):
        a = i * math.tau / 8
        x, y = 100 + 45 * math.cos(a), 100 + 19 * math.sin(a)
        p.shape(oval(x, y, 10, 6.25), shade(p.base, 0.69), "Rotor opening", 1.27)
        if p.detail >= 2:
            p.shine(arc(x, y, 8.22, 4.45, 160, 281), 1.61)
        if p.detail == 3:
            p.stroke(
                arc(x, y, 8.3, 4.65, 22, 147),
                tint(STEEL, 0.41),
                1.03,
                "Rotor opening bevel",
                0.83,
            )
    p.body(oval(100, 100, 18, 10.6), tint(STEEL, 0.64), "Rotor hub", 1.53)
    p.shape(oval(100, 97.5, 8.5, 5.2), STEEL, "Spindle", 1.21)
    p.shine("M28 103 Q28 82 43 71 M158 70 Q172 79 172 101 M28 137 L30 157", 2.8)
    p.shape(
        "M55 142 L145 142 L140 170 L60 170Z", shade(p.base, 0.56), "Control panel", 1.25
    )
    p.shape("M63 147 L103 147 L103 163 L65 163Z", tint(TEAL, 0.67), "Display", 1.06)
    for x, c in ((116, GOLD), (132, TEAL)):
        p.bead(x, 155, 5.45, c, "Control key", 1.08)
    if p.detail >= 2:
        p.stroke("M45 63 L64 63 M137 63 L155 63", p.deep, 4.45, "Lid hinges")
    if p.detail == 3:
        p.stroke(
            "M34 147 L47 147 M35 151 L48 151 M37 155 L50 155 "
            "M153 147 L166 147 M152 151 L165 151 M151 155 L163 155",
            p.pale,
            1.18,
            "Housing vents",
        )
        p.stroke(
            "M29 162 Q39 172 55 171 M145 171 Q166 171 172 158",
            p.deep,
            0.93,
            "Housing seals",
            0.87,
        )
        p.stroke(oval(100, 98, 4.5, 2.4), p.deep, 1.04, "Spindle seat")


def microfluidic_chip(p):
    def local(d):
        return transform(d, 99, 96, -21)

    p.body(local("M-77 -52 L76 -52 L76 60 L-77 60Z"), p.base, "Chip substrate", 2.04)
    p.body(
        local("M-80 -59 L72 -59 L79 -51 L79 54 L-80 54Z"),
        tint(p.base, 0.76),
        "Cover glass",
        2,
    )
    p.accent(
        local("M-75 48 L-51 -54 L-29 -54 L-54 48Z M-46 48 L-21 -54 L-12 -54 L-37 48Z"),
        WHITE,
        0.82,
        "Glass reflection",
    )
    p.stroke(
        local("M-74 -53 L68 -53 L73 -48 L73 48 L-74 48Z"),
        shade(p.base, 0.24),
        1.28,
        "Seal",
    )
    channel = local(
        "M-57 -32 L-41 -32 Q-32 -32 -32 -23 L-32 -7 "
        "M-57 27 L-41 27 Q-32 27 -32 18 L-32 -7 L-19 -7 "
        "Q-13 -7 -13 1 L-13 24 C-13 37 6 37 6 24 "
        "L6 -29 C6 -41 25 -41 25 -29 L25 24 C25 37 44 37 44 24 "
        "L44 -2 Q44 -8 52 -8 L60 -8"
    )
    p.tube(channel, tint(p.base, 0.2), 6.9, "Serpentine channel", 1.48)
    p.shine(channel, 1.4, 0.56)
    if p.detail == 3:
        p.stroke(
            local(
                "M-46 -29 Q-35 -29 -35 -21 L-35 -12 M-46 24 Q-35 24 -35 16 L-35 -2 "
                "M-17 0 L-17 24 Q-17 37 -5 37 M2 -26 Q3 -40 15 -40 "
                "M29 -27 L29 22 Q29 28 35 28"
            ),
            p.deep,
            0.94,
            "Channel sidewalls",
            0.72,
        )
    for x, y, c in ((-57, -32, BLUE), (-57, 27, GOLD), (60, -8, p.base)):
        p.body(local(oval(x, y, 12, 12)), tint(c, 0.47), "Fluid port", 1.45)
        p.shape(local(oval(x, y, 7.49, 7.49)), c, "Port opening", 1.14)
        p.shine(local(arc(x, y, 5.65, 5.65, 178, 261)), 1.8)
        if p.detail == 3:
            p.stroke(
                local(arc(x, y, 9.5, 9.5, 15, 150)), p.deep, 0.9, "Port bevel", 0.84
            )
    if p.detail >= 2:
        p.stroke(
            local("M-69 -47 L-69 -42 M-72 -45 L-66 -45 M65 39 L65 44 M62 41 L68 41"),
            p.deep,
            1.37,
            "Alignment marks",
        )
        p.stroke(
            local("M-16 -14 L-10 -14 M-16 -20 L-10 -20 M-16 -26 L-10 -26"),
            p.deep,
            1.42,
            "Channel fiducials",
        )
        p.shine(local("M-68 -56 L49 -56 M-72 57 L28 57"), 1.65)
    if p.detail == 3:
        p.stroke(
            local("M8 41 L39 41 M-62 42 L-54 42 M42 -45 L60 -45 M-66 0 L-54 0"),
            p.deep,
            0.94,
            "Etched guides",
            0.8,
        )


def mri(p):
    p.body(
        "M24 56 Q36 20 75 17 L117 17 C160 18 178 53 176 103 "
        "L169 143 Q167 155 152 156 L64 156 Q42 156 26 146 "
        "Q14 104 24 56Z",
        tint(p.base, 0.43),
        "Magnet housing",
        2.14,
    )
    p.accent(
        "M25 53 Q42 26 81 22 L95 27 Q56 70 61 153 Q39 153 28 145 Q14 103 25 53Z",
        p.base,
        0.68,
        "Side panel",
    )
    p.body(
        "M49 78 C50 40 72 18 111 18 C153 16 177 48 176 94 "
        "L171 138 Q169 155 156 157 L67 157 Q49 155 48 139Z",
        tint(STEEL, 0.83),
        "Gantry",
        2.05,
    )
    p.body(oval(111, 86, 55, 59), tint(p.base, 0.52), "Gantry ring", 1.74)
    p.glaze(
        oval(111, 86, 54, 58),
        oval(103, 78, 43, 46),
        tint(STEEL, 0.91),
        "Gantry light",
        0.83,
    )
    p.body(oval(111, 86, 44, 48), p.deep, "Bore", 1.76)
    p.shape(oval(101, 86, 30, 38), shade(p.base, 0.86), "Inner bore", 1.28)
    p.accent(
        "M106 40 Q145 34 154 81 L152 105 Q145 76 126 63Z",
        p.base,
        0.7,
        "Bore reflection",
    )
    if p.detail == 3:
        p.stroke(arc(111, 86, 47.4, 51.5, 14, 353), p.deep, 1.13, "Bore rim", 0.82)
        p.stroke(
            arc(104, 85, 37.5, 43, 222, 388),
            tint(STEEL, 0.64),
            1.51,
            "Bore lining",
            0.79,
        )
        p.stroke(
            "M40 53 Q30 79 37 119 M31 47 Q53 20 91 20 "
            "M53 134 Q56 152 72 152 M160 128 Q166 130 168 121",
            p.deep,
            1.07,
            "Gantry moulding",
            0.72,
        )
        p.stroke(
            "M25 62 L25 110 M28 64 L28 111 M31 66 L31 112",
            p.pale,
            0.9,
            "Side panel ribs",
            0.8,
        )
    p.shine(arc(111, 86, 50, 54, 190, 280), 3.11)
    p.shine("M32 54 Q26 90 32 110", 2.7)
    p.shape(
        "M103 133 L159 134 L162 174 L109 176Z", tint(STEEL, 0.4), "Table pedestal", 1.68
    )
    p.shape("M104 138 L125 145 L128 177 L108 174Z", p.base, "Pedestal side", 1.33)
    p.body(
        "M75 98 L119 98 L188 146 L187 157 Q185 163 173 163 "
        "L136 163 Q129 163 124 159 L75 111Z",
        tint(STEEL, 0.6),
        "Patient table",
        1.86,
    )
    p.body(
        "M75 98 L120 98 L187 146 Q190 151 179 152 L137 152 Q128 152 124 148Z",
        tint(TEAL, 0.48),
        "Table pad",
        1.57,
    )
    p.shine("M87 101 L115 101 L172 143", 2.82)
    if p.detail >= 2:
        p.shape("M53 107 L69 107 L69 129 L53 129Z", p.base, "Control panel", 1.22)
        for i in range(2):
            p.bead(61, 113 + 9 * i, 2.57, (GOLD, TEAL)[i], "Panel key", 0.94)
        p.stroke("M96 34 Q110 30 125 34 M81 149 L104 149", p.deep, 1.52, "Gantry seam")
        p.stroke("M112 169 L121 170 M134 172 L154 172", p.deep, 1.4, "Base trim")
    if p.detail == 3:
        p.stroke(
            "M29 120 L41 125 M30 126 L42 131 M31 132 L43 137",
            p.deep,
            1.31,
            "Side vents",
        )
        p.stroke(
            "M86 113 L121 148 M132 157 L181 157 M109 151 L118 161 L120 172",
            p.deep,
            1.19,
            "Table guide",
        )
        p.stroke(
            "M82 101 L129 145 M119 102 L178 145 M126 143 Q126 147 138 147 L175 147",
            shade(TEAL),
            1.11,
            "Table cushion seams",
            0.74,
        )


def objective(p):
    def local(d):
        return transform(d, 100, 100, 22)

    p.body(
        local("M-29 -77 L29 -77 L29 -45 L-29 -45Z"),
        tint(STEEL, 0.39),
        "Mounting thread",
        1.77,
    )
    for i in range(4):
        y = -72 + i * 5.7
        p.stroke(
            local(f"M-29 {y} Q0 {y + 9} 29 {y - 3}"),
            shade(STEEL, 0.3),
            1.79,
            "Screw thread",
        )
    p.body(local(oval(0, -77, 29, 7.4)), tint(STEEL, 0.73), "Mounting face", 1.66)
    p.shape(local(oval(0, -77, 20, 4.56)), p.deep, "Rear element", 1.23)
    p.body(
        local("M-39 -53 Q0 -40 39 -53 L39 21 L26 56 Q0 69 -26 56 L-39 21Z"),
        tint(STEEL, 0.66),
        "Objective barrel",
        1.99,
    )
    p.accent(
        local("M14 -46 L37 -51 L37 21 L24 56 L9 59Z"),
        shade(STEEL, 0.42),
        0.68,
        "Barrel shade",
    )
    p.glaze(
        local("M-36 -45 L37 -45 L37 19 L24 54 L-22 54 L-36 20Z"),
        local("M-22 -45 L-12 -45 L-10 19 L-6 54 L-11 54 L-21 20Z"),
        WHITE,
        "Barrel reflection",
        0.79,
    )
    p.glaze(
        local("M-4 -46 L38 -49 L38 20 L25 53 L0 54Z"),
        local("M21 -45 L32 -47 L32 21 L22 53 L16 53Z"),
        shade(STEEL, 0.58),
        "Spun metal",
        0.57,
    )
    p.body(
        local("M-42 -52 Q0 -36 42 -52 L42 -32 Q0 -16 -42 -32Z"),
        p.base,
        "Knurled collar",
        1.77,
    )
    p.body(
        local("M-39 3 Q0 17 39 3 L39 15 Q0 29 -39 15Z"),
        GOLD,
        "Identification band",
        1.6,
    )
    p.shape(
        local("M-30 42 Q0 52 30 42 L26 55 Q0 68 -26 55Z"), p.base, "Lower band", 1.41
    )
    p.body(
        local("M-20 59 Q0 65 20 59 L20 78 Q0 86 -20 78Z"),
        tint(STEEL, 0.33),
        "Lens mount",
        1.45,
    )
    p.shape(local(oval(0, 78, 20, 5.4)), p.deep, "Front aperture", 1.3)
    p.body(
        local("M-13 78 Q0 75 13 78 C13 89 -13 89 -13 78Z"),
        tint(p.base, 0.45),
        "Front lens",
        1.3,
    )
    p.shine(
        local("M-6 81 Q1 85 8 80 M-26 -22 L-26 4 M-25 23 L-20 42 M-10 64 L-10 74"), 3.6
    )
    p.shine(local("M-16 -20 L-16 3 M-14 24 L-12 42"), 1.75)
    if p.detail >= 2:
        for x in range(-37, 39, 5):
            y = -40 - 0.0045 * x * x
            p.stroke(local(f"M{x} {y} l0 13"), p.deep, 1.3, "Knurling")
        p.stroke(
            local("M-11 -12 Q0 -9 18 -13 M-11 -5 Q-2 -4 7 -5"),
            p.deep,
            1.74,
            "Barrel engraving",
        )
    if p.detail == 3:
        p.stroke(
            local("M-31 23 Q0 32 31 23 M-18 69 Q0 75 18 69"),
            p.deep,
            1.21,
            "Barrel seams",
        )
        p.shine(local(arc(0, -77, 15, 2.7, 196, 307)), 1.34)
        p.stroke(
            local(
                "M-37 -28 Q0 -14 37 -28 M-39 1 Q0 14 39 1 "
                "M-19 60 Q0 66 19 60 M-17 65 Q0 70 17 65 "
                "M-17 74 Q0 72 17 74 M31 -18 L31 2 M33 -20 L33 2"
            ),
            p.deep,
            0.98,
            "Turned metal edges",
            0.85,
        )
        p.shine(
            local(
                "M-23 -43 L-23 -31 M-20 -43 L-20 -30 M-19 9 L-19 19 "
                "M-12 10 L-12 20 M-9 45 L-7 55"
            ),
            1.26,
            0.73,
        )
