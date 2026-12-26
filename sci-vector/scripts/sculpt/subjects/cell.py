"""An animal cell, opened like a bowl."""

from __future__ import annotations

import numpy as np

from ..field import egg, smax, wave
from ..forms import centriole, cloud, golgi, lysosome, mitochondrion, nucleus, protein
from ..march import Part

RADII = np.array([5.3, 4.8, 3.5])
WALL, RIM, BASE = 0.25, 0.30, -2.55


def shell(p):
    a = np.arctan2(p[:, 1], p[:, 0])
    d = egg(p, RADII) + 0.05 * np.cos(3 * a + 0.6) + 0.03 * np.cos(5 * a)
    return smax(d, BASE - p[:, 2], 1.6)


def level(p):
    return -0.62 + 0.07 * wave(p * np.array((1, 1, 0), np.float32), 2.6, 7)


def build(section=0.0):
    rim = RIM + section
    rng = np.random.default_rng(11)

    def bowl(p):
        d = shell(p)
        return np.maximum(d, -(d + WALL))

    def leaflets(p, cut):
        d = shell(p) / -WALL
        out = np.zeros(len(p), np.uint8)
        out[cut] = 1
        out[cut & (np.abs(d - 0.5) < 0.13)] = 2
        return out

    def pool(p):
        d = shell(p) + WALL
        rise = 0.30 * np.exp(-np.maximum(-d, 0) / 0.25)  # The liquid climbs the wall.
        return smax(d, (p[:, 2] - level(p) - section - rise) * 0.85, 0.10)

    r = tuple(RADII + 0.15)
    box = ((-r[0], -r[1], BASE - 0.05), (r[0], r[1], rim + 0.02))
    parts = [
        Part(
            "membrane",
            "Plasma membrane",
            "shell",
            bowl,
            box,
            carve=lambda p: p[:, 2] - rim,
            tint=leaflets,
            inks=(("Section", "cream"), ("Section · core", "skin")),
            tones=15,
            grain=0.022,
            least=1500,
            relax=0.8,
            base=(0.16, 0.56, 0.30),
        ),
        Part(
            "cytoplasm",
            "Cytoplasm",
            "cyto",
            pool,
            box,
            tones=9,
            grain=0.035,
            relax=0.8,
            base=(0.16, 0.50, 0.34),
        ),
    ]
    core = np.array([-1.30, 0.70, 0.05])
    parts.append(nucleus("nucleus", tuple(core), 1.85))
    parts.append(
        protein(
            "nucleolus",
            "Nucleolus",
            tuple(core + (0.13, -0.42, 0.10)),
            0.56,
            "plum",
            seed=4,
            lobes=16,
            tones=9,
        )
    )

    # Rough ER: ribbons that wrap the far and left side of the nucleus.
    ribbons = [
        (0.34, -0.50, 3.80, 0.02),
        (0.62, -0.30, 3.60, -0.05),
        (0.90, -0.05, 3.40, -0.12),
        (1.18, 0.30, 3.10, -0.20),
        (1.46, 0.75, 2.6, -0.26),
    ]

    def fold(a, i):
        return 0.075 * np.sin(8 * a + 1.3 * i) + 0.05 * np.sin(13 * a + i)

    def crest(a, i):
        gap, a0, a1, top = ribbons[i]
        ends = np.clip(np.minimum(a - a0, a1 - a) / 0.75, 0, 1)
        return (
            top + 0.05 * np.sin(4 * a + 2 * i) - 0.62 * (1 - ends) ** 2
        )  # Sink at both ends.

    def er(p):
        q = p - core.astype(np.float32)
        d = np.hypot(np.hypot(q[:, 0], q[:, 1]), 0.8 * q[:, 2]) - 1.85
        a = np.arctan2(q[:, 1], q[:, 0])
        a = np.where(a < -1.6, a + 2 * np.pi, a)
        out = np.full(len(p), 9.0, np.float32)
        for i, (gap, a0, a1, top) in enumerate(ribbons):
            edge = (np.abs(a - (a0 + a1) / 2) - (a1 - a0) / 2) * 2.2
            high = q[:, 2] - crest(a, i)
            over = np.hypot(np.maximum(edge, 0), np.maximum(high, 0))
            out = np.minimum(out, np.hypot(d - gap - fold(a, i), over) - 0.062)
        return out

    lo, hi = core - (3.6, 3.6, 0.95), core + (3.6, 3.6, 0.16)
    parts.append(
        Part(
            "er",
            "Rough endoplasmic reticulum",
            "steel",
            er,
            (tuple(lo), tuple(hi)),
            relax=0.38,
            tones=8,
            detail=4.4,
            least=3,
            soften=0.45,
            base=(0.20, 0.56, 0.32),
        )
    )
    dots = []
    for i, (gap, a0, a1, top) in enumerate(ribbons):
        a = np.arange(a0 + 0.04, a1, 0.115 / (1 + 0.25 * i))
        a = a + rng.uniform(-0.02, 0.02, len(a))
        z = crest(a, i) + rng.uniform(-0.16, 0.05, len(a))
        d = np.sqrt((1.85 + gap + fold(a, i)) ** 2 - (0.8 * z) ** 2) - 0.062 * np.sign(
            np.sin(a * 40 + i)
        )
        dots.append(core + np.stack([np.cos(a) * d, np.sin(a) * d, z], 1))
    parts.append(
        cloud(
            "ribosomes",
            "Ribosomes",
            dots,
            0.046,
            "coral",
            tones=3,
            detail=2.6,
            least=0.8,
            soften=0.3,
            base=(0.30, 0.55, 0.3),
        )
    )

    parts.append(golgi("golgi", (2.25, 0.75, -0.05), (-20, 0, 14), 1.06))
    for i, (at, turn, size, seed) in enumerate(
        [
            ((1.75, -2.75, -0.38), (12, 0, 12), 0.98, 1),
            ((-2.60, -2.45, -0.38), (14, -4, -30), 0.92, 2),
            ((3.95, -1.05, -0.36), (16, 0, 70), 0.80, 5),
            ((1.75, 3.05, -0.35), (14, 0, -20), 0.86, 8),
        ]
    ):
        parts.append(
            mitochondrion(
                f"mitochondrion-{i + 1}",
                at,
                turn,
                size,
                seed=seed,
                bend=(0.14, -0.12, 0.10, 0.12)[i],
            )
        )

    # Vesicles leave the Golgi for the membrane.
    sacs = [((3.85, 1.70), 0.27), ((4.45, 0.95), 0.22), ((3.62, 2.62), 0.21)]
    parts += [
        lysosome(
            f"vesicle-{i + 1}",
            (*xy, -0.62 + 0.78 * r),
            r,
            seed=7 + i,
            ink="honey",
            label="Secretory vesicle",
            contents="goblet",
        )
        for i, (xy, r) in enumerate(sacs)
    ]
    buds = np.array(
        [
            (3.35, 0.10),
            (3.72, 0.55),
            (4.02, 1.15),
            (4.62, 1.50),
            (3.05, 2.30),
            (3.20, 2.02),
            (4.05, 0.42),
        ]
    )
    size = np.array([0.12, 0.10, 0.11, 0.10, 0.11, 0.08, 0.09])
    parts.append(
        cloud(
            "buds",
            "Transport vesicles",
            np.column_stack([buds, -0.62 + 0.6 * size]),
            size,
            "honey",
            tones=5,
            detail=2.8,
            least=1.2,
            soften=0.35,
            base=(0.22, 0.56, 0.32),
        )
    )
    for i, (at, r) in enumerate(
        [
            ((-0.55, -3.10, -0.40), 0.40),
            ((0.15, -3.75, -0.48), 0.27),
            ((3.10, -2.55, -0.46), 0.32),
            ((-4.05, -0.75, -0.42), 0.34),
        ]
    ):
        parts.append(lysosome(f"lysosome-{i + 1}", at, r, seed=i))
    hub = np.array([0.80, -1.25, -0.34])
    parts.append(centriole("centriole-1", tuple(hub), (68, 20, 0), 0.52))
    parts.append(
        centriole("centriole-2", tuple(hub + (0.40, 0.14, 0.0)), (80, 0, 78), 0.52)
    )
    lines = []
    for a in np.linspace(-2.95, 0.55, 15):
        far = np.array([np.cos(a) * 4.8, np.sin(a) * 4.25])
        d = far - hub[:2]
        side = np.array([-d[1], d[0]]) * rng.uniform(-0.10, 0.10)
        t = np.linspace(0.07, 0.97, 160)[:, None]
        xy = (
            hub[:2]
            + d * t
            + side * np.sin(np.pi * t)
            + 0.012 * np.stack([np.sin(9 * t[:, 0] + a), np.cos(8 * t[:, 0])], 1)
        )
        q = np.column_stack([xy, np.zeros(len(xy))]).astype(np.float32)
        q[:, 2] = level(q) + section + 0.036
        lines.append(q)
    parts.append(
        cloud(
            "microtubules",
            "Microtubules",
            lines,
            0.024,
            "cream",
            tones=2,
            detail=7,
            least=1,
            soften=0.4,
            casts=False,
            base=(0.5, 0.4, 0.3),
        )
    )
    return dict(
        title="Animal cell, opened",
        parts=parts,
        azimuth=0,
        elevation=41,
        span=10.5,
        target=(0.2, 0, -0.95),
        floor=BASE,
    )
