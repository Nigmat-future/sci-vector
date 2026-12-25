"""A block of lining tissue: columnar cells on their matrix, with cut vessels and muscle."""

from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

from ..field import Cloud, egg, length, smax, spline, wave
from ..forms import cloud
from ..march import Part

W, D, BASE = 5.0, 2.5, -3.15
FRONT = -D


def hill(x, y):
    return 0.30 * np.sin(0.95 * x + 0.5) + 0.16 * np.cos(1.1 * y + 0.4 * x)


def under(x, y):
    """Border between matrix and muscle."""
    return -2.02 + 0.13 * np.sin(0.8 * x + 1.9) + 0.08 * np.sin(1.6 * y)


def block(p):
    q = np.abs(p[:, :2]) - np.array([W, D], np.float32)
    return np.maximum(q[:, 0], q[:, 1])


def build():
    rng = np.random.default_rng(8)
    parts = []

    # Muscle: spindles that run front to back, seen end-on at the front and lengthwise at the side.
    row = []
    for j, z in enumerate(np.arange(BASE + 0.04, -1.8, 0.235)):
        for x in np.arange(-W + 0.14 * (j % 2), W + 0.3, 0.30):
            row.append((x + rng.uniform(-0.07, 0.07), z + rng.uniform(-0.05, 0.05)))
    row = np.array(row)
    fibres = cKDTree(row)
    ends = rng.uniform(0, 1, len(row))

    def muscle(p):
        return np.maximum(
            np.maximum(block(p), p[:, 2] - under(p[:, 0], p[:, 1])), BASE - p[:, 2]
        )

    def fascicle(p, cut):
        d, i = fibres.query(p[:, [0, 2]], k=2)
        out = np.zeros(len(p), np.uint8)
        front = p[:, 1] < FRONT + 0.03
        out[front & (d[:, 1] - d[:, 0] < 0.030)] = 1
        out[front & (d[:, 0] < 0.042) & (ends[i[:, 0]] < 0.45)] = 2
        z = p[:, 2] - 0.3 * under(p[:, 0], p[:, 1]) + 0.02 * np.sin(3 * p[:, 1])
        k = (z % 0.13) / 0.13
        out[
            (p[:, 0] > W - 0.03)
            & (k < 0.13)
            & (np.sin(2.2 * p[:, 1] + 40 * np.floor(z / 0.13)) > -0.75)
        ] = 1
        return out

    parts.append(
        Part(
            "muscle",
            "Smooth muscle",
            "muscle",
            muscle,
            ((-W, -D, BASE), (W, D, -1.7)),
            tint=fascicle,
            inks=(("Section · sheath", "rose"), ("Muscle nuclei", "plum")),
            relax=0.85,
            tones=10,
            detail=4,
            least=5,
            soften=0.4,
            grain=0.03,
            lift=(0, 0.14, 0),
        )
    )

    # Vessels, sliced lengthwise by the front face.
    ways = {
        "arteriole": (
            spline(
                [
                    (-6, FRONT + 0.06, -1.02),
                    (-3.4, FRONT + 0.03, -0.98),
                    (-1.4, FRONT + 0.03, -1.20),
                    (-0.2, FRONT + 0.10, -1.22),
                    (0.7, FRONT + 0.75, -1.15),
                    (1.0, FRONT + 2.4, -1.1),
                ],
                0.03,
            ),
            0.30,
            0.10,
        ),
        "venule": (
            spline(
                [
                    (4.4, FRONT + 2.4, -1.35),
                    (4.3, FRONT + 0.75, -1.40),
                    (3.5, FRONT + 0.06, -1.42),
                    (2.6, FRONT + 0.03, -1.36),
                    (1.75, FRONT + 0.10, -1.30),
                    (1.1, FRONT + 0.8, -1.35),
                    (0.9, FRONT + 2.4, -1.4),
                ],
                0.03,
            ),
            0.30,
            0.055,
        ),
    }
    tubes = {k: Cloud(q, r) for k, (q, r, t) in ways.items()}

    def matrix(p):
        x, y = p[:, 0], p[:, 1]
        d = np.maximum(
            np.maximum(block(p), p[:, 2] - hill(x, y)), under(x, y) - p[:, 2]
        )
        for c in tubes.values():
            d = np.maximum(d, -(c(p)))
        return d

    parts.append(
        Part(
            "matrix",
            "Connective tissue",
            "stroma",
            matrix,
            ((-W, -D, -2.4), (W, D, 0.6)),
            relax=0.75,
            tones=10,
            grain=0.045,
            base=(0.18, 0.52, 0.32),
        )
    )
    for k, (q, r, t) in ways.items():
        c = tubes[k]

        def wall(p, c=c, t=t):
            d = c(p)
            return np.maximum(np.maximum(d - 0.004, -(d + t)), block(p))

        def tint(p, cut, c=c, t=t):
            d = c(p)
            return np.where(
                (block(p) > -0.02) & (d < -0.01), 2, np.where(d < -t + 0.02, 1, 0)
            ).astype(np.uint8)

        red = k == "arteriole"
        parts.append(
            Part(
                k,
                "Arteriole" if red else "Venule",
                "artery" if red else "vein",
                wall,
                c.box,
                tint=tint,
                relax=0.85,
                tones=8,
                detail=4,
                least=2.5,
                soften=0.42,
                inks=(
                    ("Lumen", "artery" if red else "vein"),
                    ("Section · wall", "rose" if red else "steel"),
                ),
                lift=(0, 0.10, 0.1),
            )
        )
        # Red cells tumble along the open lumen.
        inside = q[(np.abs(q[:, 0]) < W - 0.25) & (q[:, 1] < FRONT + 0.32)]
        n = 13 if red else 7
        at = (
            inside[np.linspace(6, len(inside) - 7, n).astype(int)]
            + rng.normal(0, 0.035, (n, 3))
            + (0, 0.02, 0)
        )
        axes = rng.normal(size=(n, 3)) + (0, -0.9, 0.3)
        axes = (axes / length(axes)[:, None]).astype(np.float32)

        def cells(p, at=at.astype(np.float32), axes=axes, s=r - t):
            d = np.full(len(p), 9.0, np.float32)
            for a, n in zip(at, axes):
                v = p - a
                h = v @ n
                o = np.sqrt(np.maximum(length(v) ** 2 - h * h, 0))
                R = 0.80 * s
                thick = 0.042 + 0.030 * np.clip(o / R, 0, 1) ** 2
                d = np.minimum(d, np.hypot(np.maximum(o - R * 0.86, 0), h) - thick)
            return d

        parts.append(
            Part(
                f"{k}-cells",
                "Red blood cells",
                "cells" if red else "plum",
                cells,
                (at.min(0) - 0.3, at.max(0) + 0.3),
                tones=6,
                detail=2.8,
                least=1.2,
                soften=0.35,
                relax=0.8,
                base=(0.22, 0.56, 0.32),
            )
        )

    # Collagen waves through the matrix. It shows on the two cut faces.
    lines = []
    for z0 in np.linspace(-1.75, 0.0, 9):
        x = np.linspace(-W + 0.05, W - 0.05, 420)
        for shift in (0, 0.07):
            z = (
                z0
                + shift
                + 0.55 * hill(x, FRONT)
                + 0.05 * np.sin(5.5 * x + 7 * z0)
                + 0.03 * np.sin(11 * x + z0)
            )
            q = np.stack([x, np.full_like(x, FRONT + 0.004), z], 1)
            gate = np.sin(1.9 * x + 9 * z0 + shift * 14) > -0.35
            ok = gate & (z < hill(x, FRONT) - 0.14) & (z > under(x, FRONT) + 0.08)
            for c, (_, r, t) in zip(tubes.values(), ways.values()):
                ok &= c(q) > 0.05
            lines.append(q[ok])
        y = np.linspace(-D + 0.05, D - 0.05, 260)
        z = z0 + 0.55 * hill(W, y) + 0.05 * np.sin(5.5 * y + 5 * z0)
        q = np.stack([np.full_like(y, W - 0.004), y, z], 1)
        ok = (
            (np.sin(2.3 * y + 8 * z0) > -0.3)
            & (z < hill(W, y) - 0.14)
            & (z > under(W, y) + 0.08)
        )
        lines.append(q[ok])
    parts.append(
        cloud(
            "collagen",
            "Collagen fibres",
            lines,
            0.019,
            "cream",
            tones=2,
            detail=5.5,
            least=1,
            soften=0.32,
            base=(0.42, 0.45, 0.3),
            casts=False,
        )
    )

    # Fibroblasts: flat, stretched cells between the fibres.
    for i, (x, z, a) in enumerate(
        [
            (-3.7, -0.50, 8),
            (-1.9, -0.62, -12),
            (0.75, -0.42, 8),
            (3.1, -0.72, 6),
            (-3.7, -1.62, -4),
            (4.25, -0.55, -8),
            (0.9, -1.72, 6),
        ]
    ):

        def spindle(p):
            t = np.clip(np.abs(p[:, 0]) / 0.62, 0, 1)
            half = 0.11 * (1 - t) ** 1.3 + 0.012
            return (
                np.hypot(
                    np.maximum(np.abs(p[:, 0]) - 0.62, 0),
                    np.hypot(p[:, 1], p[:, 2] - 0.05 * np.sin(5 * p[:, 0])),
                )
                - half
            ) * 0.8

        parts.append(
            Part(
                f"fibroblast-{i + 1}",
                "Fibroblast",
                "moss",
                spindle,
                ((-0.66, -0.14, -0.18), (0.66, 0.14, 0.18)),
                at=(x, FRONT, z),
                turn=(0, a, 0),
                tones=5,
                detail=3,
                least=1.5,
                soften=0.35,
                relax=0.8,
            )
        )

    def basement(p):
        d = p[:, 2] - hill(p[:, 0], p[:, 1])
        return np.maximum(np.abs(d - 0.035) - 0.045, block(p) - 0.012) * 0.8

    parts.append(
        Part(
            "basement",
            "Basement membrane",
            "honey",
            basement,
            ((-W - 0.02, -D - 0.02, -0.6), (W + 0.02, D + 0.02, 0.7)),
            relax=0.75,
            tones=5,
            detail=5,
            least=2,
            soften=0.4,
        )
    )

    # Columnar cells, packed like honeycomb. Each is one part.
    gap = 0.80
    seeds = []
    for j, y in enumerate(np.arange(-D + 0.02, D + 0.3, gap * 0.87)):
        for x in np.arange(-W + 0.38 + (gap / 2) * (j % 2), W - 0.15, gap):
            seeds.append(
                (
                    x + rng.uniform(-0.06, 0.06),
                    y + (rng.uniform(-0.05, 0.05) if j else 0),
                )
            )
    seeds = np.array(seeds)
    tree = cKDTree(seeds)
    goblet = set()
    for i in rng.permutation(len(seeds)):  # Scattered, never side by side.
        if len(goblet) < 9 and all(length(seeds[i] - seeds[j]) > 2.0 for j in goblet):
            goblet.add(int(i))
    heights = 1.62 + rng.uniform(-0.06, 0.07, len(seeds))
    for i, s in enumerate(seeds):
        near = [j for j in tree.query_ball_point(s, gap * 1.75) if j != i]
        planes = [
            ((seeds[j] - s) / length(seeds[j] - s), length(seeds[j] - s) / 2)
            for j in near
        ]
        foot = hill(*s)
        tall = heights[i]

        def f(p, planes=planes, s=s, tall=tall):
            q = (p[:, :2] - s).astype(np.float32)
            side = np.full(len(p), -9.0, np.float32)
            for n, h in planes:
                side = smax(side, q @ n.astype(np.float32) - h + 0.014, 0.10)
            up = p[:, 2] - hill(p[:, 0], p[:, 1])
            dome = up - tall + 0.55 * (q * q).sum(1)
            return smax(smax(side, dome, 0.22), 0.09 - up, 0.08)

        first = s[1] < -D + 0.35
        mug = i in goblet
        nucleus_at = np.array([s[0], FRONT if first else s[1], foot + 0.50], np.float32)

        def body(p, f=f):
            return np.maximum(f(p), block(p))

        def tint(p, cut, f=f, s=s, tall=tall, first=first, mug=mug):
            up = p[:, 2] - hill(p[:, 0], p[:, 1])
            out = np.zeros(len(p), np.uint8)
            face = (p[:, 1] < FRONT + 0.012) | (p[:, 0] > W - 0.012)
            inner = f(p) < -0.055
            out[~face & (up > tall - 0.24)] = 3
            out[face & (up > tall - 0.24)] = 3
            out[face & inner & (up <= tall - 0.16)] = 1
            return out

        lo, hi = np.r_[s - 0.72, foot - 0.3], np.r_[s + 0.72, foot + tall + 0.32]
        lo[:2], hi[:2] = np.maximum(lo[:2], (-W, -D)), np.minimum(hi[:2], (W, D))
        if np.any(hi - lo < 0.05):
            continue
        label = "Goblet cell" if mug else "Columnar cell"
        parts.append(
            Part(
                f"cell-{i + 1}",
                label,
                "goblet" if mug else "skin",
                body,
                (tuple(lo), tuple(hi)),
                tint=tint,
                relax=0.8,
                tones=8,
                detail=4.6,
                least=3,
                soften=0.45,
                grain=0.03,
                inks=(
                    ("Section · cytoplasm", "pearl"),
                    ("Section", "skin"),
                    ("Brush border", "goblet" if mug else "brush"),
                ),
                base=(0.14, 0.56, 0.32),
            )
        )
        side = s[0] > W - 0.45 and not first
        if first or side:
            r = np.array([0.20, 0.07, 0.29])

            def chromatin(p, cut, seed=i, r=r):
                q = p / r
                rim = length(q)
                out = np.where(rim < 0.90, 1, 0)
                out = np.where(
                    (rim < 0.90) & (wave(p, 0.16, seed) + 0.9 * rim > 1.05), 2, out
                )
                spot = np.array([0.05 * np.cos(seed), 0.09 * np.sin(2 * seed)])
                return np.where(
                    np.hypot(p[:, 0] - spot[0], p[:, 2] - spot[1]) < 0.055, 3, out
                ).astype(np.uint8)

            parts.append(
                Part(
                    f"nucleus-{i + 1}",
                    "Nucleus",
                    "violet",
                    lambda p, r=r: np.maximum(egg(p, r), -p[:, 1] - 0.035),
                    (tuple(-r), tuple(r)),
                    at=np.array([W, s[1], foot + 0.50])
                    if side
                    else nucleus_at + (0, 0.0, 0.03 * (i % 3)),
                    turn=(0, 0, 90) if side else (0, 0, 0),
                    tint=chromatin,
                    inks=(
                        ("Section · nucleoplasm", "lilac"),
                        ("Section · chromatin", "violet"),
                        ("Nucleolus", "plum"),
                    ),
                    tones=7,
                    detail=2.8,
                    least=1.2,
                    soften=0.35,
                    base=(0.18, 0.56, 0.32),
                )
            )
            if mug and first:
                g = rng.normal(size=(46, 3)) * (0.13, 0.05, 0.17)
                g = g[(np.abs(g[:, 0]) < 0.22) & (np.abs(g[:, 2]) < 0.34)]
                g = g + (s[0], FRONT, foot + 1.16)
                parts.append(
                    cloud(
                        f"mucin-{i + 1}",
                        "Mucin granules",
                        [g],
                        rng.uniform(0.055, 0.085, len(g)),
                        "honey",
                        tones=5,
                        detail=2.8,
                        least=1.2,
                        soften=0.35,
                        base=(0.25, 0.55, 0.32),
                    )
                )
    # Microvilli along the cut row.
    hairs = []
    for x in np.arange(-W + 0.05, W - 0.03, 0.055):
        j = tree.query([x, FRONT])[1]
        y = FRONT + 0.03
        q2 = (x - seeds[j][0]) ** 2 + (y - seeds[j][1]) ** 2
        top = hill(x, y) + heights[j] - 0.55 * q2 - 0.03
        edge = np.sort(length(seeds - (x, y)))[:2]
        if edge[1] - edge[0] < 0.07 or j in goblet:
            continue
        hairs.append(
            np.stack(
                [
                    np.full(12, x),
                    np.full(12, y),
                    np.linspace(top - 0.08, top + 0.10, 12),
                ],
                1,
            )
        )
    parts.append(
        cloud(
            "microvilli",
            "Microvilli",
            hairs,
            0.023,
            "skin",
            tones=3,
            detail=2.6,
            least=0.8,
            soften=0.28,
            base=(0.45, 0.45, 0.35),
            casts=False,
        )
    )
    return dict(
        title="Lining tissue",
        parts=parts,
        azimuth=28,
        elevation=30,
        span=10.4,
        target=(0, 0, -0.55),
        floor=BASE,
    )
