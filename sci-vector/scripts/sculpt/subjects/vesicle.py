"""A vesicle with a wedge lifted out: bilayer, membrane proteins and cargo."""

from __future__ import annotations

import numpy as np

from ..field import Cloud, ball, egg, length, merge, rod, smin, wave
from ..forms import cloud, protein
from ..march import Part

R, WALL, LOW = 4.0, 0.66, -0.35
HEAD = 0.125
OUT = np.array([0.30, -1.0, 0.0]) / np.hypot(0.30, 1.0)
SIDE = np.cross(OUT, [0, 0, 1])
OPEN = np.radians(56)  # Half the angle of the wedge.
A = OUT * np.sin(OPEN) + SIDE * np.cos(OPEN)
B = OUT * np.sin(OPEN) - SIDE * np.cos(OPEN)


def missing(p, low=LOW):
    p = np.asarray(p)
    return np.minimum(np.minimum(p @ A, p @ B), p[..., 2] - low)


def lips(r, gap, low=LOW):
    """Points along the cut at radius r, one every `gap`: the floor arc and the two sides."""
    rows = []
    ring = np.sqrt(r * r - low * low)
    a = np.linspace(-OPEN, OPEN, 400)
    floor = np.stack([ring * (np.cos(t) * OUT + np.sin(t) * SIDE) for t in a]) + (
        0,
        0,
        low,
    )
    low = np.arcsin(low / r)
    lines = [floor]
    for s in (-1, 1):
        edge = np.cos(OPEN) * OUT + s * np.sin(OPEN) * SIDE
        t = np.linspace(low, np.pi / 2, 400)[:, None]
        lines.append(r * (np.cos(t) * edge + np.sin(t) * np.array([0, 0, 1.0])))
    for i, q in enumerate(lines):
        along = np.r_[0, np.cumsum(length(np.diff(q, axis=0)))]
        n = round(along[-1] / gap)
        t = np.linspace(0, along[-1], n + 1)[(1 if i else 0) :]
        rows.append(np.stack([np.interp(t, along, q[:, j]) for j in range(3)], 1))
    return np.vstack(rows)


def rooted(direction, r):
    d = np.asarray(direction, float)
    return d / np.linalg.norm(d) * r


def upright(direction):
    """Euler angles that turn Z onto a direction."""
    x, y, z = np.asarray(direction, float) / np.linalg.norm(direction)
    return (0.0, np.degrees(np.arccos(z)), np.degrees(np.arctan2(y, x)))


def pump(id, direction, size=1.0):
    """A rotary pump: a knobbed head on a stalk above its ring."""
    a = np.arange(6) * np.pi / 3
    ring = np.arange(9) * 2 * np.pi / 9

    def pieces(p):
        knobs = [np.full(len(p), 9.0, np.float32), np.full(len(p), 9.0, np.float32)]
        for i, t in enumerate(a):
            c = np.array([0.42 * np.cos(t), 0.42 * np.sin(t), 1.62])
            knobs[i % 2] = np.minimum(
                knobs[i % 2], egg(p, (0.33, 0.33, 0.58 if i % 2 else 0.50), c)
            )
        base = rod(p, (0, 0, 0.1), (0, 0, 1.3), 0.19)
        for t in ring:
            x, y = 0.36 * np.cos(t), 0.36 * np.sin(t)
            base = smin(base, rod(p, (x, y, -0.75), (x, y, 0.20), 0.14), 0.06)
        side = smin(
            rod(p, (0.30, 0.05, 0.22), (0.80, 0.12, 0.50), 0.15),
            rod(p, (0.80, 0.12, 0.50), (0.72, 0.10, 2.0), 0.095),
            0.15,
        )
        return base, *knobs, side

    def f(p):
        return merge(*pieces(p), k=0.08)[0]

    def tint(p, cut):
        return merge(*pieces(p))[1].astype(np.uint8)

    return Part(
        id,
        "Proton pump",
        "honey",
        f,
        ((-0.95, -0.95, -0.95), (0.98, 0.95, 2.3)),
        at=rooted(direction, R),
        turn=upright(direction),
        size=size,
        tint=tint,
        inks=(("Head A", "violet"), ("Head B", "lilac"), ("Side stalk", "moss")),
        tones=8,
        detail=4.0,
        least=2.5,
        soften=0.45,
        base=(0.20, 0.56, 0.32),
    )


def channel(id, direction, size, ink, seed):
    """Helices side by side through the membrane, with a lumpy outer face."""
    a = np.arange(5) * 2 * np.pi / 5
    rng = np.random.default_rng(seed)
    knobs = [
        (0.42 * np.cos(t), 0.42 * np.sin(t), 0.42 + rng.uniform(-0.08, 0.12))
        for t in a + 0.3
    ]

    def f(p):
        d = np.full(len(p), 9.0, np.float32)
        for t, k in zip(a, knobs):
            foot = np.array([0.34 * np.cos(t), 0.34 * np.sin(t), -0.95])
            d = smin(d, rod(p, foot, (foot[0], foot[1], 0.35), 0.20), 0.05)
            d = smin(d, ball(p, k, 0.33), 0.12)
        return np.maximum(d, -(np.hypot(p[:, 0], p[:, 1]) - 0.13))

    return Part(
        id,
        "Membrane channel",
        ink,
        f,
        ((-0.85, -0.85, -1.2), (0.85, 0.85, 0.95)),
        at=rooted(direction, R),
        turn=upright(direction),
        size=size,
        tones=8,
        detail=4.0,
        least=2.5,
        soften=0.45,
    )


def sugar(id, direction, seed, ink="rose", height=1.0):
    """A glycoprotein: a small body, a stem and branched sugar chains."""
    rng = np.random.default_rng(seed)
    beads, sizes = (
        [np.array([0, 0, z]) for z in np.arange(-0.2, 0.5, 0.04)],
        [0.17] * 18,
    )

    def grow(p, d, n, depth):
        for _ in range(n):
            p = p + d * 0.21
            beads.append(p)
            sizes.append(0.105)
        if depth:
            for s in (-1, 1):
                turn = rng.normal(0, 0.35, 3) + s * np.array([0.75, 0.35 * s, 0])
                e = d + turn
                grow(p, e / np.linalg.norm(e), n - 1, depth - 1)

    grow(np.array([0, 0, 0.45]), np.array([0, 0, 1.0]), 3, 2)
    c = Cloud(np.array(beads) * (1, 1, height), np.array(sizes[: len(beads)]))
    return Part(
        id,
        "Glycoprotein",
        ink,
        c,
        c.box,
        at=rooted(direction, R),
        turn=upright(direction),
        tones=5,
        detail=2.8,
        least=1.5,
        soften=0.35,
    )


def build(section=0.0):
    low = LOW + section
    rng = np.random.default_rng(4)

    def wall(p):
        r = length(p) + 0.03 * wave(p, 2.4, 3)
        return np.maximum(
            np.maximum(r - R, R - WALL - r), missing(p, low).astype(np.float32)
        )

    def tint(p, cut):
        r = length(p)
        out = np.zeros(len(p), np.uint8)
        out[r < R - WALL + 0.06] = 1
        out[(missing(p, low) > -0.02) & (r < R - 0.05) & (r > R - WALL + 0.05)] = 2
        return out

    e = R + 0.08
    parts = [
        Part(
            "membrane",
            "Vesicle membrane",
            "shell",
            wall,
            ((-e,) * 3, (e,) * 3),
            tint=tint,
            relax=0.85,
            tones=15,
            grain=0.022,
            least=420,
            lift=(0, 0.14, 0.06),
            inks=(("Inner leaflet", "lumen"), ("Section", "tail")),
            base=(0.16, 0.56, 0.30),
        )
    ]
    heads, tails = [], []
    for r, sign in ((R - 0.07, -1), (R - WALL + 0.07, 1)):
        q = lips(r, 2.02 * HEAD, low)
        n = q / length(q)[:, None]
        heads.append(q)
        along = np.gradient(q, axis=0)
        along /= np.maximum(1e-6, length(along))[:, None]
        for i in range(len(q)):
            for s in (-0.045, 0.045):
                t = np.linspace(0.10, 0.31, 9)[:, None]
                kink = 0.018 * np.sin(t * 28 + i)
                tails.append(q[i] + sign * n[i] * t + along[i] * (s + kink))
    parts.append(
        cloud(
            "tails",
            "Lipid tails",
            tails,
            0.026,
            "honey",
            tones=3,
            detail=3.2,
            least=1,
            soften=0.3,
            base=(0.25, 0.5, 0.3),
            casts=False,
        )
    )
    parts.append(
        cloud(
            "heads",
            "Lipid heads",
            heads,
            HEAD,
            "head",
            tones=4,
            detail=3.0,
            least=1,
            soften=0.32,
            casts=False,
            base=(0.2, 0.6, 0.32),
        )
    )

    parts.append(pump("pump", (-0.62, -0.30, 0.95), 1.02))
    parts.append(channel("channel-1", (0.95, 0.10, 0.62), 0.92, "plum", 3))
    parts.append(channel("channel-2", (-0.98, -0.55, -0.22), 0.86, "plum", 5))
    parts.append(channel("channel-3", (0.10, -0.86, -0.62), 0.80, "steel", 8))
    parts.append(sugar("glycoprotein-1", (0.35, 0.45, 1.0), 3))
    parts.append(sugar("glycoprotein-2", (1.0, -0.10, -0.42), 6))
    parts.append(sugar("glycoprotein-3", (-1.0, 0.25, 0.25), 9))
    spots = [
        ((0.55, -1.15, -0.95), 0.80),
        ((-1.20, -0.65, -1.15), 0.72),
        ((0.30, 0.65, 0.35), 0.78),
        ((1.55, 0.05, -0.45), 0.66),
        ((-0.95, 0.55, 0.95), 0.62),
        ((-0.25, -1.95, -1.60), 0.60),
    ]
    for i, (at, s) in enumerate(spots):
        parts.append(
            protein(
                f"cargo-{i + 1}",
                "Luminal cargo",
                at,
                s,
                "coral",
                seed=20 + i,
                turn=(40 * i, 25 * i, 0),
                base=(0.30, 0.52, 0.30),
                tones=10,
                floats=True,
            )
        )
    dust = rng.normal(size=(300, 3))
    dust *= (rng.uniform(0.2, 1, 300) ** (1 / 3) * (R - WALL - 0.25) / length(dust))[
        :, None
    ]
    keep = (
        np.min([length(dust - np.array(a)) - 0.95 * s for a, s in spots], axis=0) > 0.12
    )
    dust = dust[keep & (dust[:, 2] < 1.8)]
    apart = []
    for q in dust:
        if all(length(q - o) > 0.62 for o in apart):
            apart.append(q)
    dust = np.array(apart[:46])
    parts.append(
        cloud(
            "solutes",
            "Small molecules",
            [dust],
            0.075,
            "plasma",
            tones=4,
            detail=2.6,
            least=1,
            soften=0.3,
            casts=False,
            floats=True,
        )
    )
    return dict(
        title="Vesicle in section",
        parts=parts,
        azimuth=0,
        elevation=27,
        span=11.6,
        target=(0.25, 0, 0.25),
        floor=-4.0,
    )
