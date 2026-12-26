"""Original vector teaching diagrams. Each named part is a separate editable group."""

from __future__ import annotations

from math import cos, pi, sin

from harness.scene import Box, Scene, ellipse_ops, line_ops

DARK, PAPER, RED, TEAL = "253450", "F8F6EC", "B5443A", "277B7D"
PURPLE, LIGHT, GOLD = "674D82", "D7E6DA", "D6A253"


def oval(layer, x, y, rx, ry, fill, edge=None, width=1, angle=0):
    layer.path("Contour", ellipse_ops(x, y, rx, ry, angle), fill, edge, width)


def tube(layer, points, edge, mid, light, width):
    layer.line(points, edge, width, smooth=1)
    layer.line(points, mid, width * 0.82, smooth=1)
    layer.line(
        [(x - width * 0.12, y - width * 0.12) for x, y in points],
        light,
        width * 0.18,
        0.8,
        smooth=1,
    )
    for x, y in (points[0], points[-1]):
        oval(layer, x, y, width * 0.47, width * 0.47, mid)


def muscle(scene: Scene):
    sar = scene.layer("membrane", "node", "Sarcolemma")
    sar.path(
        "Fibre",
        line_ops([(198, 285), (765, 285), (765, 749), (198, 749)], True),
        "E6A293",
    )
    oval(sar, 198, 517, 104, 232, "D98D84")
    for i, c in enumerate(["B66668", "C77572", "D7897B", "E7A38C", "F3BBA0", "F9CEB3"]):
        top = 748 - 38 * (i + 1)
        arc = [
            (198 - 104 * max(0, 1 - ((y - 517) / 232) ** 2) ** 0.5, y)
            for y in range(top, top + 39)
        ]
        sar.path(
            "Longitudinal wash", line_ops([*arc, (766, top + 38), (766, top)], True), c
        )
    for n in range(18):
        x = 222 + 30 * n
        sar.line(
            [(x, 286), (x - 25, 347), (x - 37, 503), (x - 17, 682), (x, 748)],
            "943C49",
            4,
            0.26,
            smooth=1,
        )
    oval(sar, 765, 517, 138, 232, "EBC0A4", "AC4F47", 5)
    oval(sar, 765, 517, 129, 220, "F6D4B0", "FFF2D1", 4)
    nucleus = scene.layer("nuclei", "node", "Peripheral myonuclei")
    for x, y in [(253, 324), (525, 698), (584, 331), (200, 639)]:
        oval(nucleus, x, y, 49, 17, PURPLE, "F4C3AA", 3)
        oval(nucleus, x - 8, y - 4, 29, 9, "937997")
        oval(nucleus, x + 17, y, 7, 6, "523D66")
    fibres = scene.layer("myofibrils", "node", "Myofibrils")
    for i in range(-3, 4):
        for j in range(-4, 5):
            x, y = 765 + i * 34, 517 + j * 44 + (i % 2) * 22
            if (x - 765) ** 2 / 108**2 + (y - 517) ** 2 / 197**2 > 1:
                continue
            oval(fibres, x, y, 14, 20, "B4534D", "FFF1D4", 2)
            oval(fibres, x + 2, y - 1, 10, 15, "DC7C60")
            for k in range(5):
                a = 2 * pi * k / 5
                oval(fibres, x + 6 * cos(a), y + 10 * sin(a), 2.4, 3.2, "F1AC7D")
    bands = scene.layer("bands", "node", "Cross-striations")
    for i in (0, 1):
        y = 463 + i * 88
        bands.rect(Box(311, y - 34, 522 - i * 68, 68), "CE6350")
        for x in range(313, 813 - i * 68, 50):
            bands.rect(Box(x, y - 34, 23, 68), "E9A187")
            bands.line([(x + 12, y - 33), (x + 12, y + 33)], "8F3641", 3)
        for offset, colour, width in (
            (-24, "F7C99F", 7),
            (19, "A83C39", 13),
            (29, "863436", 7),
        ):
            bands.line(
                [(311, y + offset), (834 - i * 68, y + offset)], colour, width, 0.65
            )
        oval(bands, 833 - i * 68, y, 23, 34, "CF6451", "8E3435", 3)
        for k in range(9):
            a = k * 2 * pi / 9
            oval(bands, 833 - i * 68 + 13 * cos(a), y + 22 * sin(a), 3.1, 5, "F3AE84")
    return [
        ("nuclei", "Peripheral nuclei", "周边细胞核", 584, 331, 280),
        ("bands", "Cross-striations", "横纹", 620, 442, 410),
        ("myofibrils", "Myofibrils", "肌原纤维", 867, 540, 555),
        ("membrane", "Sarcolemma", "肌膜", 815, 732, 714),
    ]


def nephron(scene: Scene):
    capsule = scene.layer("capsule", "node", "Glomerular capsule")
    oval(capsule, 259, 307, 124, 127, "F2DCAD", GOLD, 4)
    oval(capsule, 259, 307, 104, 105, "FFF6DD", "C9854F", 3)
    coil = scene.layer("glomerulus", "node", "Glomerular capillaries")
    for points in [
        [(61, 238), (152, 237), (207, 282)],
        [(61, 346), (141, 349), (203, 319)],
    ]:
        tube(coil, points, "A33330", "D86451", "F5B383", 25)
    pts = [
        (255 + 71 * cos(t) + 21 * cos(8 * t), 307 + 66 * sin(t) + 24 * sin(8 * t))
        for t in [2 * pi * k / 120 for k in range(121)]
    ]
    tube(coil, pts, "852C2C", "CC5745", "F7AB7F", 21)
    for i in range(3):
        oval(coil, 231 + 28 * i, 315 - 9 * i, 24, 39, "C74C40", "8E3130", 3, -0.4)
        oval(coil, 225 + 28 * i, 303 - 9 * i, 10, 21, "EC8763", None, 1, -0.4)
    loop = scene.layer("loop", "node", "Loop of Henle")
    tube(
        loop,
        [
            (492, 429),
            (490, 548),
            (489, 741),
            (506, 798),
            (551, 809),
            (586, 787),
            (599, 746),
            (594, 477),
            (595, 350),
        ],
        TEAL,
        "79B7AD",
        "C5E3D4",
        24,
    )
    proximal = scene.layer("proximal", "node", "Proximal tubule")
    tube(
        proximal,
        [
            (372, 331),
            (437, 310),
            (422, 236),
            (494, 208),
            (543, 246),
            (512, 303),
            (450, 357),
            (529, 391),
            (492, 439),
        ],
        "AC642D",
        "DE9545",
        "F7DA86",
        39,
    )
    duct = scene.layer("duct", "node", "Collecting duct")
    tube(
        duct,
        [(854, 204), (854, 417), (854, 624), (854, 826)],
        "354E74",
        "587AA1",
        "ADCBD4",
        47,
    )
    for y in (293, 565, 704):
        tube(
            duct,
            [(925, y - 38), (884, y - 20), (854, y + 13)],
            "354E74",
            "587AA1",
            "ADCBD4",
            25,
        )
    distal = scene.layer("distal", "node", "Distal tubule")
    tube(
        distal,
        [
            (595, 356),
            (570, 303),
            (613, 266),
            (673, 301),
            (645, 377),
            (701, 414),
            (773, 380),
            (759, 311),
            (806, 289),
            (854, 320),
        ],
        "574576",
        "907AAF",
        "DDC4D4",
        34,
    )
    return [
        ("glomerulus", "Glomerulus", "肾小球", 257, 227, 160),
        ("proximal", "Proximal tubule", "近端小管", 537, 246, 249),
        ("distal", "Distal tubule", "远端小管", 751, 394, 399),
        ("duct", "Collecting duct", "集合管", 854, 620, 620),
        ("loop", "Loop of Henle", "髓袢", 551, 808, 805),
    ]


def retina(scene: Scene):
    ep = scene.layer("epithelium", "node", "Retinal pigment epithelium")
    ep.rect(Box(83, 170, 836, 100), "D5B0A1")
    for i in range(11):
        x = 121 + i * 76
        ep.rect(Box(x - 36, 172, 72, 92), "75504B")
        oval(ep, x, 207, 22, 13, "C38E72")
        for j in range(7):
            ep.line(
                [(x - 31 + 10 * j, 244), (x - 29 + 10 * j, 282 + 5 * sin(i + j))],
                "815046",
                5,
            )
    for k in range(17):
        x = 106 + 49 * k
        cone = k % 4 == 1
        part = scene.layer(
            ("cone-" if cone else "rod-") + str(k), "node", "Cone" if cone else "Rod"
        )
        colour = RED if cone else TEAL
        if cone:
            part.path(
                "Tapered segment",
                line_ops(
                    [(x - 5, 286), (x + 5, 286), (x + 18, 366), (x - 18, 366)], True
                ),
                "DE785F",
                colour,
                2,
            )
        else:
            part.rect(Box(x - 11, 270, 22, 94), "589C8F")
            for j in range(11):
                part.line([(x - 10, 274 + j * 8), (x + 10, 274 + j * 8)], LIGHT, 2)
        part.line([(x, 363), (x, 491)], colour, 7)
        oval(part, x, 388, 15, 25, "E69465" if cone else "9DC5AF", colour, 3)
        oval(part, x, 443, 18, 23, colour)
        oval(part, x - 3, 440, 9, 13, "D6CCAA" if cone else "AFD5C8")
        oval(part, x, 491, 14, 7, colour)
    for i in range(8):
        x = 131 + 98 * i
        cell = scene.layer("bipolar-" + str(i), "node", "Bipolar cell")
        cell.line([(x - 25, 500), (x, 531), (x + 25, 500)], "8A5B26", 5, smooth=0.6)
        if i == 7:
            cell.line(
                [(x + 16, 516), (x + 48, 515), (890, 500)], "8A5B26", 4, smooth=0.6
            )
        cell.line([(x, 526), (x, 658)], "8A5B26", 5)
        oval(cell, x, 575, 22, 31, "DDA34E", "A36931", 3)
        oval(cell, x, 575, 13, 17, "BA6C30")
        cell.line([(x - 23, 667), (x, 649), (x + 23, 667)], "8A5B26", 5, smooth=0.6)
    for i in range(4):
        x = 180 + i * 196
        cell = scene.layer("ganglion-" + str(i), "node", "Ganglion cell")
        cell.line(
            [(x, 702), (x, 793), (x + 32, 810 + i * 9), (934, 810 + i * 9)],
            PURPLE,
            5,
            smooth=0.1,
        )
        for sign in [-1, 1]:
            cell.line(
                [(x, 726), (x + 25 * sign, 699), (x + 78 * sign, 676)],
                PURPLE,
                6,
                smooth=0.6,
            )
            cell.line([(x + 42 * sign, 692), (x + 30 * sign, 672)], PURPLE, 4)
        oval(cell, x, 755, 43, 38, "A68FB2", PURPLE, 4)
        oval(cell, x - 6, 750, 21, 22, PURPLE)
        oval(cell, x - 10, 744, 7, 8, "C4A8BF")
    return [
        ("epithelium", "Pigment epithelium", "色素上皮", 826, 200, 200),
        ("rod-16", "Rod", "视杆细胞", 890, 310, 306),
        ("cone-13", "Cone", "视锥细胞", 743, 384, 387),
        ("bipolar-7", "Bipolar cell", "双极细胞", 817, 576, 577),
        ("ganglion-3", "Ganglion cell", "神经节细胞", 768, 755, 750),
    ]
