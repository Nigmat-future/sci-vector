"""Two ways to package RNA. Membrane proteins and cargo are schematic."""

import math

from ._brush import BLUE, CORAL, GOLD, PLUM, TEAL, arc, oval, shade, tint, transform
from ._forms import along, crescent, leaflet, rim_hatch, ring


def exosome(p):
    # Membrane proteins keep the outside-out topology of the parent cell.
    p.body(oval(100, 100, 74, 74), tint(GOLD, 0.8), "Hydrophobic core", 0.8)
    p.accent(
        crescent(100, 100, 73, 73, 0, 170, 15), shade(GOLD, 0.35), 0.5, "Core shade"
    )
    p.body(oval(100, 100, 49, 49), tint(p.base, 0.82), "Lumen", 1)
    p.accent(
        crescent(100, 100, 49, 49, 190, 350, 13),
        shade(p.base, 0.3),
        0.24,
        "Lumen depth",
    )
    leaflet(p, ring(100, 100, 72, 48), p.base, r=4.55, length=8)
    inner = [(x, y, a + 180) for x, y, a in ring(100, 100, 51, 34, 3)]
    leaflet(p, inner, tint(p.base, 0.3), r=4.4, length=7)

    # Tetraspanins such as CD63: four helices, a small and a large outer loop.
    for angle in (24, 96, 171, 243, 312):

        def local(d, angle=angle):
            return transform(transform(d, 61, 0), 100, 100, angle)

        p.body(
            local("M15 -7 C20 -13 29 -11 31 -4 C33 2 30 8 25 8 C19 9 15 4 14 0Z"),
            tint(TEAL, 0.28),
            "Large outer loop",
            1.4,
        )
        p.accent(
            local("M31 -4 C33 2 30 8 25 8 C19 9 15 4 14 0 C20 5 29 5 31 -4Z"),
            shade(TEAL, 0.5),
            0.42,
            "Loop shade",
        )
        p.tube(local("M15 6 C21 7 21 12 15 11"), TEAL, 2.4, "Small outer loop", 0.95)
        for k in (-10.5, -3.6, 3.6, 10.5):
            p.tube(local(f"M-13.5 {k} L14 {k}"), TEAL, 4.2, "Tetraspanin helix", 1.05)
            p.stroke(
                local(f"M-11 {k - 0.9} L11 {k - 0.9}"),
                tint(TEAL, 0.5),
                0.95,
                "Helix light",
                0.8,
            )
        p.shine(local("M20 -8 Q24 -9 27 -5"), 1.5)
    # Integrin pairs share the same membrane.
    for angle in (61, 134, 208, 279, 347):

        def local(d, angle=angle):
            return transform(transform(d, 61, 0), 100, 100, angle)

        for side, c in ((-1, PLUM), (1, tint(PLUM, 0.35))):
            p.tube(
                local(f"M-15 {2.6 * side} L20 {3.2 * side}"),
                c,
                3.2,
                "Integrin chain",
                1,
            )
            p.shape(
                local(oval(26, 4.2 * side, 6.4, 4.4, 0.16 * side)),
                c,
                "Integrin head",
                1.25,
            )
    # Cargo: short RNA, a messenger RNA fragment and cytosolic proteins.
    p.tube(
        "M66 92 C73 78 81 98 90 85 C98 74 103 92 113 82 C120 75 126 82 131 77",
        CORAL,
        3.6,
        "Messenger RNA",
        1.05,
    )
    if p.detail >= 2:
        p.stroke(
            "M72 85 L69 78 M79 90 L76 97 M87 89 L89 96 M94 80 L91 73 M101 84 L104 77 M109 86 L112 93 "
            "M118 78 L115 71 M125 80 L128 87",
            shade(CORAL, 0.35),
            1.9,
            "RNA bases",
        )
    for x, y, angle in ((78, 117, -24), (109, 126, 16), (128, 104, 64)):

        def local(d, x=x, y=y, angle=angle):
            return transform(d, x, y, angle)

        p.stroke(
            local("M-7 -3 L-7 3 M-2.5 -3 L-2.5 3 M2 -3 L2 3 M6.5 -3 L6.5 3"),
            p.ink,
            1.3,
            "Base pair",
        )
        p.tube(
            local("M-10 -3.4 L8 -3.4 C14 -4 14 4 8 3.4 L-10 3.4"),
            GOLD,
            2.5,
            "MicroRNA",
            0.95,
        )
    for x, y, r, c in (
        (98, 107, 7.4, TEAL), (91, 137, 6.4, PLUM), (68, 105, 5, PLUM), (128, 122, 5.4, TEAL), (106, 67, 5.2, TEAL),
    ):  # fmt: skip
        p.shape(
            transform(
                "M-0.9 -0.4 C-0.7 -1.1 0 -0.8 0.3 -1 C0.9 -1.1 1.1 -0.4 0.9 0 C1.2 0.6 0.6 1 0.2 0.9 "
                "C-0.3 1.2 -0.9 0.9 -0.8 0.4 C-1.1 0.1 -1 -0.2 -0.9 -0.4Z",
                x,
                y,
                x * 7,
                r,
            ),
            tint(c, 0.2),
            "Cargo protein",
            1.25,
        )
        p.shine(arc(x, y, r * 0.55, r * 0.5, 190, 270), 1.4)
    if p.detail == 3:
        rim = shade(p.base, 0.6)
        p.stroke(arc(100, 100, 44, 44, 196, 330), rim, 0.8, "Lumen contour", 0.5)
        p.dots(
            [
                (84, 104, 1),
                (118, 95, 1.1),
                (88, 126, 0.9),
                (118, 115, 1),
                (76, 128, 1),
                (96, 96, 0.9),
                (121, 134, 1),
            ],
            rim,
            "Small solutes",
            0.7,
        )


def lipid_nanoparticle(p):
    # Section of a loaded particle: water pockets lined by ionisable lipids
    # hold the RNA. A PEG layer keeps particles apart.
    for i, (x, y, angle) in enumerate(ring(100, 100, 67, 26, 4)):
        reach = 21 + 3 * math.sin(i * 2.4)
        bend = 3.6 if i % 2 else -3.6

        def local(d, x=x, y=y, angle=angle):
            return transform(d, x, y, angle)

        d = f"M0 0 C{reach * 0.25} {bend} {reach * 0.4} {-bend} {reach * 0.6} {bend * 0.5} S{reach * 0.85} {bend} {reach} {-bend * 0.4}"
        p.tube(local(d), tint(TEAL, 0.42), 1.7, "PEG chain", 0.75)
    p.body(oval(100, 100, 66, 66), tint(GOLD, 0.7), "Lipid core", 1.4)
    p.accent(
        crescent(100, 100, 65, 65, 2, 178, 20), shade(GOLD, 0.35), 0.42, "Core shade"
    )
    pockets = [(100, 101, 16.5)] + [
        (100 + 41 * math.cos(math.radians(a)), 100 + 41 * math.sin(math.radians(a)), r)
        for a, r in (
            (-84, 12),
            (-24, 13),
            (34, 12.4),
            (92, 13.2),
            (150, 12.2),
            (210, 13),
        )
    ]
    # Tails fill the space between the pockets.
    tails = []
    for ix in range(-7, 8):
        for iy in range(-7, 8):
            x = 100 + ix * 9.6 + (4.8 if iy % 2 else 0)
            y = 100 + iy * 8.6
            if math.hypot(x - 100, y - 100) > 55 or any(
                math.hypot(x - u, y - v) < r + 6.4 for u, v, r in pockets
            ):
                continue
            near = min(pockets, key=lambda q: math.hypot(x - q[0], y - q[1]) - q[2])
            angle = math.degrees(math.atan2(y - near[1], x - near[0]))
            tails.extend(
                transform(
                    "M-4 -1.5 L-1.4 -0.6 L1.2 -1.8 L4 -0.9 M-4 1.6 L-1.4 2.4 L1.2 1.2 L4 2.1",
                    x,
                    y,
                    angle,
                )
            )
    p.stroke(tails, shade(GOLD, 0.2), 1.1, "Packed lipid tails", 0.85)
    for index, (x, y, r) in enumerate(pockets):
        size = 2.75
        n = round(math.tau * r / (size * 2.1))
        spokes = []
        for u, v, a in ring(x, y, r + 1.4, n, index * 9):
            spokes.extend(
                transform(
                    "M1.5 -1 L4.4 -1.6 L6.6 -0.6 M1.5 1 L4.4 0.8 L6.6 1.8", u, v, a
                )
            )
        p.stroke(spokes, shade(GOLD, 0.2), 0.95, "Ionisable lipid tails", 0.9)
        p.shape(oval(x, y, r - 0.4, r - 0.4), tint(BLUE, 0.78), "Water pocket", 0.7)
        p.accent(
            crescent(x, y, r - 1.6, r - 1.6, 185, 345, r * 0.3),
            shade(BLUE, 0.3),
            0.32,
            "Pocket depth",
        )
        heads = []
        for u, v, _ in ring(x, y, r, n, index * 9):
            heads.extend(oval(u, v, size, size))
        p.shape(heads, p.base, "Ionisable lipid heads", 1)
        k = (r - 4.6) / 10
        d = transform(
            (
                "M-8 -4 C-3 -10 2 2 -2 4 C-7 7 0 11 4 6 C7 2 3 -4 8 -5",
                "M-7 3 C-9 -5 0 -9 3 -4 C5 0 -3 2 -1 6 C2 10 9 6 7 1",
            )[index % 2],
            x,
            y,
            index * 47,
            k,
        )
        if p.detail >= 2:
            teeth = []
            for u, v, a in along(d, spacing=3.6):
                teeth.extend(transform("M0 0 L0 -3.3", u, v, a))
            p.stroke(teeth, shade(CORAL, 0.3), 1.05, "RNA bases")
        p.tube(d, CORAL, 2.5, "Messenger RNA", 0.95)
    # The outer layer mixes phospholipid with cholesterol.
    p.stroke(
        [
            op
            for x, y, a in ring(100, 100, 63.5, 44)
            for op in transform("M0 -1.5 L-4.4 -2 L-8 -1 M0 1.5 L-4.4 1 L-8 2", x, y, a)
        ],
        shade(GOLD, 0.2),
        1.1,
        "Outer lipid tails",
        0.9,
    )
    for kind, name in ((0, "Phospholipid heads"), (1, "Cholesterol")):
        heads, glints = [], []
        for i, (x, y, _) in enumerate(ring(100, 100, 66.5, 44)):
            if (i % 4 == 2) == bool(kind):
                r = 4.35 if not kind else 3.7
                heads.extend(oval(x, y, r, r))
                glints.extend(p.level(oval(x - 1.3, y - 1.5, 1.6, 1.1), x, y))
        p.shape(heads, GOLD if kind else tint(p.base, 0.34), name, 1.2)
        if p.modelled and p.detail >= 2:
            p.a.draw(glints, "FFFEF8", opacity=0.6, name="Head light")
    p.shine(arc(100, 100, 57, 57, 205, 240), 2.4, 0.6)
    rim_hatch(p, 100, 100, 61, 61, 30, 140, 7, 34, opacity=0.4)
