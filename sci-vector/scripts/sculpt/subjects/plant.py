"""Plant tissue cut across a photosynthetic cell and its neighbours.
Cell depth, wall spacing, organelle sizes and numbers are schematic.
Chloroplasts show selected grana and connecting stroma lamellae.
"""

from __future__ import annotations

import numpy as np

from .. import (
    Part,
    cloud,
    egg,
    golgi,
    mitochondrion,
    nucleus,
    protein,
    smax,
    spline,
)


def chloroplast(index, at, angle, size):
    # The sunken stroma and the projecting rim share one lenticular field.
    def lens(p):
        return egg(p, (1.42, 0.74, 0.61))

    def body(p):
        d = lens(p)
        return np.maximum(d, np.minimum(-d - 0.115, p[:, 2] + 0.22))

    def tint(p, cut):
        d = lens(p)
        return np.where(d < -0.119, 1, np.where(cut, 2, 0)).astype(np.uint8)

    pose = {"at": at, "turn": (0, 0, angle), "size": size}
    parts = [
        Part(
            f"plastid-{index}",
            "Chloroplast envelope and stroma",
            "moss",
            body,
            ((-1.45, -0.77, -0.63), (1.45, 0.77, 0.19)),
            carve=lambda p: p[:, 2] - 0.074,
            tint=tint,
            inks=(("Stroma", "sage"), ("Cut envelope", "cream")),
            tones=10,
            grain=0.021,
            least=8,
            **pose,
        )
    ]
    stacks = [
        (-0.87, -0.04, 3 + index % 2),
        (-0.4, 0.19, 5),
        (0.055, -0.17, 4),
        (0.54, 0.23, 4),
        (0.92, -0.095, 3),
    ]

    def thylakoids(p):
        d = np.full(len(p), 9, np.float32)
        for j, (x, y, n) in enumerate(stacks):
            # Round to the nearest disc within each stack.
            z = p[:, 2] + 0.194
            k = np.clip(np.rint(z / 0.123), 0, n - 1)
            radius = 0.166 + 0.012 * np.cos(2 * k + j + index)
            d = np.minimum(
                d,
                np.hypot(
                    np.maximum(np.hypot(p[:, 0] - x, p[:, 1] - y) - radius, 0),
                    z - k * 0.123,
                )
                - 0.049,
            )
        return d

    parts.append(
        Part(
            f"grana-{index}",
            "Grana of stacked thylakoids",
            "365347 47705B 669060 94B474 C5D79B",
            thylakoids,
            ((-1.15, -0.46, -0.26), (1.15, 0.46, 0.36)),
            tint=lambda p, cut: (
                np.abs((p[:, 2] + 0.194) / 0.123 - np.rint((p[:, 2] + 0.194) / 0.123))
                < 0.237
            ).astype(np.uint8),
            inks=(("Thylakoid rims", "47644A 60835C 84A669 ACCA84 D2E3AA"),),
            tones=6,
            least=0.7,
            detail=2.6,
            soften=0.28,
            **pose,
        )
    )
    lines = [spline([(x, y, z) for x, y, _ in stacks], 0.018) for z in (-0.071, 0.052)]
    parts.append(
        cloud(
            f"lamellae-{index}",
            "Stroma lamellae",
            lines,
            0.035,
            "sage",
            tones=4,
            least=1,
            detail=3,
            soften=0.3,
            **pose,
        )
    )
    return parts


BASE = -1.95
W, H = 6.83, 5.88
BOUNDS = ((-W, -H, BASE), (W, H, 0.4))


def edge(p):
    return np.maximum(abs(p[:, 0]) - W, abs(p[:, 1]) - H)


def partition(p):
    # Reflect the section into one quadrant. The only competing cell
    # centres there are the origin, (0, 9.2) and (9.8, 4.6).
    x, y = np.abs(p[:, :2]).T
    a = y - 4.6
    b = (9.8 * x + 4.6 * y - (9.8**2 + 4.6**2) / 2) / np.hypot(9.8, 4.6)
    c = b - 9.2 * a / np.hypot(9.8, 4.6)
    main = smax(a, b, 0.52)
    return main, np.minimum(
        main, np.minimum(smax(-a, c, 0.52), smax(smax(-b, -c, 0.52), -y, 0.34))
    )


def tissue():
    def wall(p):
        _, d = partition(p)
        return np.maximum.reduce([edge(p), -d - 0.196, p[:, 2] - 0.32, BASE - p[:, 2]])

    def seam(p, cut):
        d = partition(p)[1]
        return np.where(d > -0.037, 1, np.where(p[:, 2] > 0.3, 2, 0)).astype(np.uint8)

    def membrane(p):
        d = partition(p)[1]
        return np.maximum.reduce(
            [edge(p), abs(d + 0.246) - 0.05, p[:, 2] - 0.205, BASE - p[:, 2]]
        )

    def floor(p):
        main, d = partition(p)
        level = np.where(main <= 0, -0.38, -0.19) + 0.22 * np.exp(
            np.minimum(0, d + 0.296) / 0.23
        )
        return np.maximum(
            np.maximum(edge(p), BASE - p[:, 2]), smax(d + 0.296, p[:, 2] - level, 0.06)
        )

    def section(p, cut):
        main, d = partition(p)
        return np.where(
            main <= 0, 0, np.where(d < -0.94, 2, np.where(d < -0.855, 3, 1))
        ).astype(np.uint8)

    return [
        Part(
            "wall",
            "Shared primary cell walls",
            "sage",
            wall,
            BOUNDS,
            tint=seam,
            inks=(("Middle lamella", "moss"), ("Cut wall", "cream")),
            grain=0.024,
            tones=10,
            least=12,
        ),
        Part(
            "membrane",
            "Plasma membranes",
            "teal",
            membrane,
            BOUNDS,
            tones=8,
            grain=0.026,
            least=8,
        ),
        Part(
            "cytoplasm",
            "Cytoplasm and cut neighbours",
            "cream",
            floor,
            BOUNDS,
            tint=section,
            inks=(
                ("Neighbouring cytoplasm", "sage"),
                ("Neighbouring vacuoles", "cyto"),
                ("Neighbouring tonoplast", "shell"),
            ),
            grain=0.009,
            least=260,
            tones=10,
            base=(0.24, 0.52, 0.30),
        ),
    ]


def vacuole():
    def outline(p):
        x, y, _ = p.T
        # A shallow indentation accommodates the nucleus and its ER.
        x = x - 0.71 - 0.37 * np.exp(-(((y - 0.37) / 1.05) ** 2))
        return (
            (abs(x / 3.18) ** 2.65 + abs(y / 2.54) ** 2.65) ** (1 / 2.65) - 1
        ) * 2.54 + 0.09 * np.cos(2 * x + y)

    def bag(p):
        d = outline(p)
        return np.maximum.reduce(
            [
                d,
                p[:, 2] - 0.16,
                -1.82 - p[:, 2],
                np.minimum(
                    -d - 0.113,
                    p[:, 2] + 0.153 - 0.20 * np.exp(np.minimum(0, d + 0.11) / 0.24),
                ),
            ]
        )

    return Part(
        "vacuole",
        "Central vacuole with tonoplast",
        "shell",
        bag,
        ((-2.8, -2.8, -1.85), (4.69, 2.8, 0.24)),
        tint=lambda p, cut: np.where(
            outline(p) < -0.117, 1, np.where(p[:, 2] > 0.14, 2, 0)
        ).astype(np.uint8),
        inks=(
            ("Cell sap", "7397A1 90B5BD A6CCD1 C0DEDE D5EAE5 E5F2E9"),
            ("Cut tonoplast", "pearl"),
        ),
        tones=12,
        grain=0.015,
        least=750,
    )


def er_profile(t, i, start, end):
    radius = 1.25 + 0.197 * i + 0.049 * np.sin(7 * t + i)
    height = (
        0.23
        - 0.087 * i
        + 0.054 * np.sin(5 * t + i)
        - 0.59 * ((2 * t - start - end) / (end - start)) ** 8
    )
    return radius, height


def nuclear_region():
    core = np.array([-3.53, 0.04, 0.09])
    parts = [
        nucleus("nucleus", tuple(core), 1.17, open_to=(0.55, -1, 0)),
        protein(
            "nucleolus",
            "Nucleolus",
            tuple(core + (0.14, -0.31, 0.16)),
            0.35,
            "plum",
            seed=6,
            lobes=13,
        ),
    ]
    # Each cisterna stands vertically, dipping into the cytoplasm at both ends.
    dots = []
    rng = np.random.default_rng(49)
    for i in range(4):
        a = np.linspace(0.72 + 0.21 * i, 4.59 - 0.25 * i, 201)
        r, z = er_profile(a, i, a[0], a[-1])
        crest = np.column_stack((core[0] + r * np.cos(a), core[1] + r * np.sin(a), z))

        def sheet(p, i=i, start=a[0], end=a[-1]):
            x, y, z = p.T
            t = np.arctan2(y, x) % (2 * np.pi)
            limit = np.clip(t, start, end)
            bend, h = er_profile(limit, i, start, end)
            distance = np.hypot(x - bend * np.cos(limit), y - bend * np.sin(limit))
            return np.hypot(distance, np.maximum(z - h, 0)) - 0.062

        parts.append(
            Part(
                f"er-{i + 1}",
                "Rough endoplasmic reticulum",
                "steel",
                sheet,
                ((-2, -2, -0.68), (1.2, 2, 0.39)),
                at=(core[0], core[1], 0),
                tones=7,
                least=3,
                detail=3.4,
                soften=0.38,
                relax=0.43,
            )
        )
        dots.extend(crest[::8] + rng.normal(0, 0.024, crest[::8].shape) + [0, 0, 0.052])
    parts.append(
        cloud(
            "ribosomes",
            "Bound ribosomes",
            np.array(dots),
            0.045,
            "coral",
            tones=3,
            least=1,
            detail=2.6,
            soften=0.3,
        )
    )
    return parts


def build():
    parts = tissue() + [vacuole()] + nuclear_region()
    for i, (x, y, angle, size) in enumerate(
        [
            (-2.01, 3.34, 8, 0.99),
            (1.65, 3.35, -7, 1.01),
            (4.76, -0.54, 72, 0.80),
            (0.49, -3.35, -6, 1.08),
            (-3.38, -2.48, -39, 0.81),
        ],
        1,
    ):
        parts.extend(chloroplast(i, (x, y, -0.12), angle, size))
    parts.append(golgi("golgi", (-1.92, -2.97, 0.01), (-19, 0, -18), 0.65))
    for i, (x, y, a, s) in enumerate(
        [
            (-0.19, 3.49, 78, 0.49),
            (3.08, -2.81, 34, 0.71),
            (3.87, 2.08, -53, 0.54),
            (-3.62, 2.63, 49, 0.46),
        ],
        1,
    ):
        parts.append(
            mitochondrion(
                f"mitochondrion-{i}", (x, y, -0.22), (13, 0, a), s, seed=i, folds=5
            )
        )
    buds = np.array(
        [
            (-2.31, -3.57, -0.28),
            (-1.96, -3.81, -0.31),
            (-1.49, -3.63, -0.29),
            (-1.1, -3.46, -0.30),
            (-1.28, -3.84, -0.32),
            (-2.63, -3.34, -0.31),
        ]
    )
    parts.append(
        cloud(
            "buds",
            "Golgi transport vesicles",
            buds,
            np.array([0.127, 0.093, 0.115, 0.097, 0.076, 0.085]),
            "honey",
            tones=5,
            least=1,
            detail=2.7,
            soften=0.3,
        )
    )
    return {
        "title": "Photosynthetic plant cell in section",
        "parts": parts,
        "azimuth": 16,
        "elevation": 46,
        "w": 1104,
        "h": 828,
        "floor": BASE,
    }
