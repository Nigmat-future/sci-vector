"""Longitudinal cut through a Gram-negative rod with a polar flagellum.
Envelope spacing, filament diameters, chromosome folding and particle counts
are schematic. Each DNA centreline represents a duplex, not one strand.
"""

from __future__ import annotations

import numpy as np
from scipy.interpolate import CubicSpline

from .. import Part, cloud, rod, smax, spline

FINE = {"least": 1, "detail": 2.8, "soften": 0.3, "base": (0.24, 0.54, 0.30)}


def chromosome():
    # Walk around an oval backbone. Each excursion returns to the next
    # anchor, so the apparent branches belong to one continuous circle.
    rng = np.random.default_rng(16)
    knots = []
    for i in range(22):
        a = 2 * np.pi * i / 22
        center = np.array(
            [1.93 * np.cos(a) - 0.21, 0.29 * np.sin(a), -0.02 + 0.09 * np.sin(5 * a)]
        )
        outward = np.array([0.86 * np.cos(a), 0.80 * np.sin(a), 0]) * rng.uniform(
            0.73, 1.31
        )
        side = np.array([-np.sin(a), np.cos(a), 0])
        twist = rng.uniform(-0.34, 0.34)
        for u, v, h in [
            (-0.45, -0.12, -0.1),
            (0.5, -0.22, 0.24),
            (1, -0.22, 0.12),
            (1.12, 0.01, 0),
            (0.92, 0.23, -0.14),
            (0.32, 0.11, -0.21),
        ]:
            knots.append(
                center
                + u * outward
                + (v + twist * u) * side
                + [0, 0, h * 0.81 * (-1) ** i]
            )
    knots.append(knots[0])
    path = CubicSpline(np.arange(len(knots)), knots, bc_type="periodic")
    return cloud(
        "nucleoid",
        "Folded chromosome in the nucleoid",
        path(np.linspace(0, len(knots) - 1, 3400)),
        0.066,
        "violet",
        tones=7,
        **FINE,
    )


R = 2.32
HALF = 3.10
BOX = ((-5.5, -2.4, -2.38), (5.5, 2.4, 0.52))


def capsule(p):
    return rod(p, (-HALF, 0, 0), (HALF, 0, 0), R)


def envelope():
    parts = []
    # Separate terraces expose both membranes and the thinner sacculus.
    for name, label, ink, depth, width, top, section in [
        ("outer", "Outer membrane", "shell", 0, 0.15, 0.46, "cream"),
        ("space", "Periplasm", "sand", 0.15, 0.33, 0.29, "sand"),
        ("wall", "Peptidoglycan", "honey", 0.25, 0.108, 0.42, "honey"),
        ("inner", "Inner membrane", "teal", 0.48, 0.14, 0.265, "pearl"),
    ]:

        def layer(p, depth=depth, width=width, shallow=name == "space"):
            d = capsule(p) + depth
            return (
                np.maximum.reduce([d, -d - width, -0.16 - p[:, 2]], axis=0)
                if shallow
                else np.maximum(d, -d - width)
            )

        parts.append(
            Part(
                name,
                label,
                ink,
                layer,
                BOX,
                carve=lambda p, h=top: p[:, 2] - h,
                tint=lambda p, cut: cut.astype(np.uint8),
                inks=((label + " in section", section),),
                tones=13,
                least=15,
                grain=0.022,
                base=(0.18, 0.56, 0.30),
            )
        )

    def cytoplasm(p):
        d = capsule(p) + 0.62
        return smax(d, p[:, 2] + 0.28 - 0.18 * np.exp(np.minimum(d, 0) / 0.21), 0.08)

    parts.append(
        Part("cytoplasm", "Cytoplasm", "cyto", cytoplasm, BOX, grain=0.024, least=18)
    )
    return parts


def appendages():
    rng = np.random.default_rng(9)
    hairs = []
    perimeter = 4 * HALF + 2 * np.pi * R
    for distance in np.linspace(0, perimeter, 46, endpoint=False):
        # Unroll the perimeter to avoid crowding the poles with pili.
        side = 1 if distance < perimeter / 2 else -1
        along = distance % (perimeter / 2)
        pole = side * (min(along, 2 * HALF) - HALF)
        angle = max(along - 2 * HALF, 0) / R
        dx, dy = side * np.sin(angle), side * np.cos(angle)
        if dx < -0.94:
            continue  # Leave the flagellar base clear.
        z = rng.uniform(-0.69, 0.07)
        n = np.array([dx, dy, z])
        n /= np.linalg.norm(n)
        root = np.array([pole, 0, 0]) + n * (R - 0.055)
        bend = np.array([-dy, dx, 0.6]) * rng.uniform(-0.32, 0.32)
        u = np.linspace(0, 1, 44)[:, None]
        hairs.append(root + u * n * rng.uniform(0.54, 1.08) + u * u * bend)
    tail = spline(
        [
            (-5.18, 0, -0.42),
            (-5.9, -0.15, -0.52),
            (-6.7, -0.86, -0.74),
            (-6.86, -1.9, -0.94),
            (-6.12, -2.77, -1.13),
            (-4.6, -3.05, -1.45),
            (-3.24, -3.38, -1.12),
            (-2.20, -4.74, -1.45),
            (-1.01, -5.31, -1.36),
            (0.25, -4.93, -1.07),
            (1.53, -4.51, -1.19),
            (2.73, -5.03, -1.72),
        ],
        0.018,
    )
    return [
        cloud(
            "pili", "Surface pili", hairs, 0.038, "shell", tones=4, casts=False, **FINE
        ),
        cloud("flagellum", "Polar flagellum", tail, 0.093, "steel", tones=8, **FINE),
    ]


def inclusions():
    t = np.linspace(0, 2 * np.pi, 480)
    ring = np.column_stack(
        [
            3.78 + 0.47 * np.cos(t + 0.12),
            0.03 + 0.64 * np.sin(t) + 0.057 * np.sin(2 * t + 0.9),
            -0.144 + 0.119 * np.sin(2 * t),
        ]
    )
    rng = np.random.default_rng(83)
    sites = []
    for x, y in rng.uniform((-4.55, -1.55), (4.55, 1.55), (600, 2)):
        if np.hypot(max(abs(x) - HALF, 0), y) > 1.56 or np.hypot(x - 3.78, y) < 0.82:
            continue
        if np.hypot((x + 0.21) / 3.18, y / 1.29) < 1:
            continue
        if all(np.hypot(x - u, y - v) > 0.27 for u, v, _ in sites):
            sites.append((x, y, -0.244))
        if len(sites) == 59:
            break
    return [
        cloud("plasmid", "Circular plasmid DNA", ring, 0.062, "coral", tones=7, **FINE),
        cloud(
            "ribosomes",
            "Cytoplasmic ribosomes",
            np.array(sites),
            rng.uniform(0.077, 0.106, len(sites)),
            "plum",
            tones=5,
            **FINE,
        ),
    ]


def build():
    return {
        "title": "Gram-negative rod in longitudinal section",
        "parts": envelope() + [chromosome()] + inclusions() + appendages(),
        "azimuth": -24,
        "w": 1080,
        "h": 810,
        "elevation": 45,
        "floor": -R,
    }
