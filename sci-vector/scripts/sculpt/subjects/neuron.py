"""Opened multipolar neuron with spiny dendrites and a myelinated axon.
Organelle sizes, spine density, internode lengths and wrap counts are schematic.
The axon continues beyond the right edge. A window exposes the compact layers.
"""

from __future__ import annotations

import numpy as np

from .. import (
    Cloud,
    Part,
    cloud,
    egg,
    golgi,
    mitochondrion,
    nucleus,
    protein,
    rod,
    smax,
    smin,
    spline,
    vessel,
)

# Each primary process starts under the soma and divides at a shared waypoint.
TREES = [
    [(-2, 1), (-3.7, 2.25), (-5.3, 2.7), (-6.3, 4.1), (-8.2, 4.9)],
    [(-2, -0.3), (-4.2, -0.4), (-5.65, -1.4), (-7.45, -1.1), (-9, -1.75)],
    [(-1, -1.6), (-2.15, -3.35), (-3.8, -4.4), (-4.4, -5.95), (-6, -6.9)],
    [(0.6, -1.9), (1.05, -3.5), (1.0, -4.65), (1.65, -6), (1.46, -7.45)],
    [(-0.55, 1.8), (-1.6, 3.65), (-1.42, 5.1), (-2.6, 6.5), (-2.6, 7.9)],
    [(1.65, 1.1), (3.38, 2.32), (4.52, 3.85), (6.55, 4.78), (7.65, 6.28)],
]
AXIS = np.array([1.0, -0.42, 0])
AXIS /= np.linalg.norm(AXIS)


def xyz(pt):
    return (*pt, -0.42)


def soma(parts):
    """Fuse the hillock and proximal dendrites into the soma before opening it."""

    def outer(p):
        d = egg(p, (3.65, 3.26, 2.18), (0, 0, -0.46))
        for path in TREES:
            d = smin(d, rod(p, xyz(path[0]), xyz(path[1]), (0.9, 0.293)), 0.75)
        return smin(
            d,
            rod(p, (1.8, -0.7, -0.42), 4.65 * AXIS + [0, 0, -0.42], (1.24, 0.305)),
            0.93,
        )

    def opening(p):
        a = np.arctan2(p[:, 1], p[:, 0])
        return (
            egg(p, (3.22, 2.87, 4), (0, 0, 0.1))
            + 0.09 * np.sin(4 * a + 0.5)
            + 0.055 * np.cos(3 * a)
        )

    def surface(p):
        # A recessed floor joins the annular lip around the section.
        lip = smax(-opening(p), p[:, 2] - 0.37, 0.08)
        return np.maximum(outer(p), np.minimum(lip, p[:, 2] + 0.21))

    def tint(p, cut):
        d = opening(p)
        return np.select([d < -0.045, d < 0.02, d < 0.18], [1, 2, 3], 0).astype(
            np.uint8
        )

    parts.append(
        Part(
            "soma",
            "Soma and axon hillock",
            "shell",
            surface,
            ((-5, -5, -2.8), (5, 5, 1.9)),
            tint=tint,
            inks=(
                ("Cytoplasm", "cyto"),
                ("Inner membrane", "skin"),
                ("Cut edge", "cream"),
            ),
            tones=14,
            grain=0.022,
            least=18,
            relax=0.74,
        )
    )
    parts.extend(
        [
            nucleus("nucleus", (-0.55, 0.22, 0.26), 1.41),
            protein(
                "nucleolus",
                "Nucleolus",
                (-0.37, -0.1, 0.38),
                0.49,
                "plum",
                seed=4,
                lobes=14,
            ),
            golgi("golgi", (1.65, 0.52, 0.23), (-26, 0, 23), 0.76),
        ]
    )
    for i, (x, y, a) in enumerate(
        [(-1.4, -1.77, -30), (1.38, -1.67, 28), (0.68, 2.05, -10)]
    ):
        parts.append(
            mitochondrion(f"mito-{i}", (x, y, -0.05), (12, 0, a), 0.65, seed=i + 2)
        )


def nissl(parts):
    """Place rough ER in three clusters, leaving the hillock clear."""
    rng = np.random.default_rng(40)
    dots = []
    for j, (a0, a1, r) in enumerate(
        [(1.62, 3.63, 1.68), (4.62, 5.21, 1.73), (-0.62, -0.08, 2.46)]
    ):
        for i in range(4 if j == 0 else 3):
            a = np.linspace(a0 + 0.09 * i, a1 - 0.06 * i, 150)
            radius = r + 0.205 * i + 0.038 * np.cos(10 * a + i)
            x = -0.51 + radius * np.cos(a)
            y = 0.19 + radius * np.sin(a)
            z = 0.12 + 0.05 * np.sin(a * 7) - 0.035 * i
            q = np.c_[x, y, z]
            # Stacked cisternae rise from the floor. Ribosomes sit on their crests.
            line = Cloud(q * [1, 1, 0], 0.066)

            def top(p, i=i):
                return (
                    0.12
                    + 0.05 * np.sin(7 * np.arctan2(p[:, 1] - 0.19, p[:, 0] + 0.51))
                    - 0.035 * i
                )

            def wall(p, line=line, top=top):
                v = p.copy()
                v[:, 2] = 0
                return np.maximum.reduce([line(v), p[:, 2] - top(p), -0.25 - p[:, 2]])

            parts.append(
                Part(
                    f"nissl-{j}-{i}",
                    "Nissl substance: rough ER",
                    "steel",
                    wall,
                    (q.min(0) - [0.1, 0.1, 0.36], q.max(0) + 0.1),
                    tones=7,
                    least=2,
                    detail=3,
                )
            )
            dots.extend(
                q[:: 6 if j == 0 else 16]
                + rng.normal(size=q[:: 6 if j == 0 else 16].shape) * 0.024
                + [0, 0, 0.058]
            )
    parts.append(
        cloud(
            "ribosomes",
            "Ribosomes",
            np.array(dots),
            0.044,
            "plum",
            tones=3,
            least=1,
            detail=2.6,
            soften=0.3,
            casts=False,
        )
    )


def arbor(parts):
    """Attach spines to tapered branches with overlapping necks and heads."""
    rng = np.random.default_rng(43)
    forks = [
        [(-6.48, 2.57), (-8, 3.04), (-9, 2.66)],
        [(-6.53, -2.86), (-8, -3.22), (-8.7, -4)],
        [(-5.14, -4.58), (-6, -5.19), (-7.3, -5.26)],
        [(2.2, -4.55), (3.6, -5.34), (4.83, -5.31)],
        [(-0.2, 6.1), (0.21, 7.3), (1.55, 8)],
        [(5.91, 3.56), (7.5, 2.2), (9.4, 2.69)],
    ]
    necks = []
    heads = []
    for i, path in enumerate(TREES):
        branch = [path[2]] + forks[i]
        for j, points in enumerate([path[1:], branch]):
            q = spline([xyz(a) for a in points], 0.021)
            if j == 0:
                # Overlap the soma fillet and taper into the first branch point.
                q = np.vstack(
                    [
                        np.linspace(xyz(path[0]), xyz(path[1]), 108, endpoint=False)[
                            -18:
                        ],
                        q,
                    ]
                )
            t = np.linspace(0, 1, len(q))
            radii = np.interp(
                t,
                [0, 0.32, 0.68, 1],
                [0.373, 0.21, 0.115, 0.042] if j == 0 else [0.174, 0.12, 0.084, 0.034],
            )
            if j == 0 and i != 3:
                distal_branch(parts, q, i)
            parts.append(
                cloud(
                    f"dendrite-{i}-{j}",
                    "Dendritic branch",
                    q,
                    radii,
                    "shell",
                    tones=9,
                    least=3,
                    detail=3.5,
                )
            )
            place_spines(q, radii, necks, heads, rng)
    parts.append(
        cloud(
            "necks",
            "Dendritic spine necks",
            necks,
            0.033,
            "shell",
            tones=4,
            least=1,
            detail=2.6,
        )
    )
    parts.append(
        cloud(
            "heads",
            "Dendritic spine heads",
            np.array(heads),
            rng.uniform(0.061, 0.097, len(heads)),
            "teal",
            tones=5,
            least=1,
            detail=2.7,
        )
    )


def axon(parts):
    """Align three internodes with the axon and open the middle sheath."""

    def pos(t):
        return AXIS * t + [0, 0, -0.42]

    parts.append(
        vessel(
            "axon",
            "Axon with exposed nodes of Ranvier",
            [pos(t) for t in [4.47, 6, 11, 18]],
            0.31,
            "peach",
            tones=12,
            grain=0.02,
        )
    )
    for i, t in enumerate([6.89, 10.65, 14.41]):

        def sheath(p, i=i):
            x, y, z = p.T
            r = np.hypot(y, z)
            end = abs(x) - 1.39
            d = np.hypot(np.maximum(end, 0), r - 0.51) - 0.224
            if i == 1:
                window = np.minimum.reduce(
                    [z + 0.06, 0.93 - x - 0.15 * z, x + 0.83 + 0.6 * z]
                )
                d = np.maximum(d, window)
            return d

        def tint(p, c, i=i):
            x, y, z = p.T
            r = np.hypot(y, z)
            face = (
                (abs(x) < 1.38) & (z >= -0.075) & ((z < -0.045) | (r < 0.714))
                if i == 1
                else np.zeros(len(x), bool)
            )
            return np.where(
                face, 1 + np.floor((r - 0.28) / 0.066) % 2, np.where(abs(x) > 1.3, 3, 0)
            ).astype(np.uint8)

        parts.append(
            Part(
                f"myelin-{i}",
                "Opened myelin sheath" if i == 1 else "Myelin internode",
                "honey",
                sheath,
                ((-1.7, -0.76, -0.76), (1.7, 0.76, 0.76)),
                at=pos(t),
                turn=(0, 0, np.degrees(np.arctan2(AXIS[1], AXIS[0]))),
                tint=tint,
                inks=(
                    ("Myelin lamella", "cream"),
                    ("Myelin lamella", "ochre"),
                    ("Paranode", "goblet"),
                ),
                tones=12,
                least=4,
                grain=0.022,
            )
        )


def place_spines(q, radii, necks, heads, rng):
    for k in range(15, len(q) - 5, 14):
        if rng.random() < 0.3:
            continue
        a = q[k + 1] - q[k - 1]
        n = np.array([-a[1], a[0], 0])
        n = n / np.linalg.norm(n) * rng.choice([-1, 1])
        n[2] = rng.uniform(0.1, 0.72)
        end = q[k] + n * (radii[k] + rng.uniform(0.13, 0.29))
        necks.append(np.linspace(q[k], end, 24))
        heads.append(end)


def distal_branch(parts, q, i):
    v = q[int(len(q) * 0.62)]
    u = q[int(len(q) * 0.72)] - v
    side = np.array([-u[1], u[0], 0]) * (-1 if i % 2 else 1)
    side /= np.linalg.norm(side)
    fork = [
        v,
        v + u + side * 0.43,
        v + u * 2.2 + side * 0.65,
        v + u * 3 + side * 1.21,
    ]
    parts.append(
        vessel(
            f"twig-{i}",
            "Distal dendrite",
            fork,
            [0.11, 0.082, 0.062, 0.028],
            "shell",
            tones=7,
            least=2,
        )
    )


def build():
    parts = []
    soma(parts)
    nissl(parts)
    arbor(parts)
    axon(parts)
    return {
        "title": "Multipolar neuron",
        "parts": parts,
        "elevation": 56,
        "w": 1170,
        "h": 790,
        "span": 16.3,
        "target": (1.98, 0.15, -0.38),
        "bleed": ("right",),
        "floor": -2.67,
    }
