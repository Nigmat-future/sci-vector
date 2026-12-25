"""Stepped cutaway of a large muscular artery with vasa vasorum.
Layer thicknesses, corrugation, cell sizes and counts are schematic.
"""

from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

from .. import Cloud, Part, cloud, smax, spline

# Front plane, outer radius, ID, label and ink, from the lumen out.
LAYERS = [
    (-5.2, 1.88, "lining", "Endothelium", "shell"),
    (-3.6, 2.04, "internal", "Internal elastic lamina", "honey"),
    (-2.45, 2.94, "media", "Circumferential smooth muscle", "rose"),
    (0.35, 3.1, "external", "External elastic lamina", "honey"),
    (1.45, 3.68, "adventitia", "Adventitia", "stroma"),
]
END = 5.25


def polar(p):
    x, y, z = p.T
    return x, np.arctan2(z, -y), np.hypot(y, z)


def ripple(x, a):
    return 0.068 * np.sin(18 * a + 0.6 * np.sin(2 * x)) + 0.02 * np.cos(9 * a + x)


def boundary(i, x, a):
    if i == -1:
        return 1.73 + 0.35 * ripple(x, a)
    if i == 4:
        return 3.68 + 0.04 * np.sin(9 * a + x) + 0.035 * np.cos(6 * a - 2 * x)
    return LAYERS[i][1] + ripple(x, a) * [1, 1, 0.22, 0.67][i]


def pattern(i):
    # Metric coordinates unroll the vessel. Stretch seeds along flow in the
    # endothelium and around the circumference in the media.
    rng = np.random.default_rng(20 + i)
    scale = (0.44, 1) if i == 0 else (1, 0.16)
    start, r, _key, _, _ = LAYERS[i]
    seeds = []
    for j in range(21 if i == 0 else 11):
        for k in range(4 if i == 0 else 9):
            seeds.append(
                (
                    start
                    + (0.48 + k + 0.4 * (j % 2) + rng.uniform(-0.16, 0.16))
                    * (1.25 if i == 0 else 0.32),
                    2
                    * np.pi
                    * r
                    * (j + rng.uniform(-0.25, 0.25) + 0.4 * (k % 2))
                    / (21 if i == 0 else 11),
                )
            )
    seeds = np.array(seeds)
    tree = cKDTree(
        np.vstack([seeds + [0, j * 2 * np.pi * r] for j in [-1, 0, 1]]) * scale
    )

    def tint(p, cut):
        x, a, rho = polar(p)
        d, _j = tree.query(np.column_stack((x, a * r)) * scale, k=2)
        v = np.where(d[:, 1] - d[:, 0] < 0.041, 1, 0)
        v[d[:, 0] < (0.099 if i == 0 else 0.047)] = 2
        if i == 2:
            depth = rho - boundary(1, x, a)
            rings = np.where(depth % 0.225 < 0.027, 1, 0)
            rings[
                (abs(depth % 0.225 - 0.112) < 0.039)
                & (np.cos(a * 11 + np.floor(depth / 0.225) * 8) > 0.47)
            ] = 2
            v = np.where(x < start + 0.023, rings, v)
        return v.astype(np.uint8)

    return tint


def layer(i):
    start, radius, key, label, ink = LAYERS[i]

    def wall(p):
        x, a, r = polar(p)
        outer = r - boundary(i, x, a)
        if i == 2:
            outer += 0.029 * np.cos(
                19.6 * x + 0.68 * np.sin(5 * a) + 0.24 * np.sin(13 * a)
            )
        inner = boundary(i - 1, x, a) - r
        return smax(np.maximum(inner, outer), np.maximum(start - x, x - END), 0.044)

    b = radius + 0.15
    return Part(
        key,
        label,
        ink,
        wall,
        ((start - 0.02, -b, -b), (END + 0.02, b, b)),
        tint=pattern(i) if i in (0, 2) else None,
        inks=(
            ("Cell junctions", "brush" if i == 0 else "stroma"),
            ("Nuclei", "steel" if i == 0 else "plum"),
        ),
        tones=11,
        grain=0.024,
        relax=0.68,
        least=12,
        base=(0.19, 0.54, 0.31),
    )


def blood():
    def disc(p):
        x, y, z = p.T
        r = np.hypot(x, y)
        return np.hypot(np.maximum(r - 0.31, 0), z) - (
            0.064 + 0.094 * np.sin(np.minimum(r / 0.345, 1) * 1.57) ** 2
        )

    cells = [
        (-5.02, -0.54, 0.7, 43, 34),
        (-4.94, 0.73, -0.36, 28, -44),
        (-4.97, -0.68, -0.71, 74, -30),
        (-4.29, 0.31, 0.97, 67, 62),
        (-3.79, -0.21, 0.15, 7, 66),
        (-4.65, 1.1, 0.29, 21, -12),
        (-4.2, 0.18, -1.09, 18, 0),
    ]
    return [
        Part(
            f"rbc-{j}",
            "Red blood cell",
            "cells",
            disc,
            ((-0.49,) * 3, (0.49,) * 3),
            at=(x, y, z),
            turn=(a, b, 0),
            floats=True,
            tones=9,
            least=3,
            base=(0.22, 0.57, 0.31),
        )
        for j, (x, y, z, a, b) in enumerate(cells)
    ]


def on_wall(x, a, depth=0):
    r = boundary(4, x, a) - depth
    return np.column_stack((x, -r * np.cos(a), r * np.sin(a)))


def connective():
    rng = np.random.default_rng(5)
    fibres = []
    for a0 in np.arange(-0.8, 2.29, 0.132):
        x = np.linspace(rng.uniform(1.52, 2.7), rng.uniform(4.1, 5.18), 230)
        a = a0 + 0.036 * np.sin(x * 5 + a0 * 12) + 0.06 * np.cos(x * 2 - a0 * 3)
        for offset in [0, 0.022]:
            fibres.append(on_wall(x, a + offset, 0.004))
    bundles = Cloud(fibres, 0.023, reach=0.21)
    yield Part(
        "collagen",
        "Collagen bundles",
        "cream",
        bundles,
        bundles.box,
        tones=3,
        least=1,
        detail=4,
        casts=False,
    )
    edge = []
    for a0 in np.arange(-1.5, 2.86, 0.41):
        for depth in [0.15, 0.22, 0.39]:
            a = np.linspace(a0, a0 + rng.uniform(0.19, 0.39), 98)
            r = 3.68 - depth + 0.027 * np.sin(31 * a + depth * 31)
            edge.append(
                np.column_stack((np.full_like(a, 1.45), -r * np.cos(a), r * np.sin(a)))
            )
    yield cloud(
        "fibres",
        "Adventitial fibres in section",
        edge,
        0.018,
        "cream",
        tones=3,
        least=1,
        detail=4,
        casts=False,
    )
    yield vasa("arterioles", "Vasa vasorum · arterioles", "artery", 1.16, 1)
    yield vasa("venules", "Vasa vasorum · venules", "vein", 0.16, -1)


def vasa(key, label, ink, angle, side):
    """A small tree that enters at the far edge, lies half sunk and thins out toward the front.

    Each branch repeats the trunk up to its fork, so the shared stretch is one vessel.
    """
    trunk = [(5.25, 0), (4.7, 0.03), (4.1, -0.02), (3.5, 0.04), (2.9, 0), (2.3, 0.05)]
    trunk += [(1.75, 0.02), (1.42, 0.04)]
    twigs = [
        (2, [(3.8, 0.13), (3.45, 0.27), (3.0, 0.36), (2.65, 0.47)]),
        (3, [(3.2, -0.09), (2.85, -0.2), (2.35, -0.25), (2.0, -0.36)]),
        (4, [(2.6, 0.12), (2.25, 0.22), (1.8, 0.27)]),
        (1, [(4.4, -0.13), (4.15, -0.27), (3.7, -0.35), (3.4, -0.47)]),
    ]
    paths, widths = [], []
    for fork, turn in [(len(trunk), []), *twigs]:
        route = [(x, angle + side * a, 0) for x, a in trunk[:fork] + turn]
        x, a = spline(route, 0.014)[:, :2].T
        run = 5.25 - x if not turn else np.linspace(0, 1, len(x)) * 3.9
        width = 0.112 - 0.021 * run
        # The free tip dives into the wall instead of ending on it.
        sink = 0.35 * width + (0.16 * np.linspace(0, 1, len(x)) ** 14 if turn else 0)
        paths.append(on_wall(x, a, sink))
        widths.append(np.maximum(width, 0.026))
    return cloud(key, label, paths, widths, ink, tones=7, least=2, detail=3.2)


def build():
    parts = [layer(i) for i in range(5)] + blood() + list(connective())
    return {
        "title": "Muscular artery",
        "parts": parts,
        "w": 1120,
        "h": 840,
        "azimuth": -42,
        "elevation": 29,
        "floor": -3.8,
    }
