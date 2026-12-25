"""Ready objects in their own frames, about one unit across. Z is up, -Y faces the viewer."""

from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

from .field import Cloud, ball, lattice, length, rod, smax, smin, tube, wave
from .march import Part


def mitochondrion(
    id, at, turn=(0, 0, 0), size=1.0, bend=0.12, folds=7, opened=True, seed=0, **more
):
    """A bent capsule with its top sliced off. Folds stand up from a sunken matrix."""
    L, R, skin, gap = 0.74, 0.46, 0.055, 0.045
    rng = np.random.default_rng(seed)
    xs = np.linspace(-L - 0.10, L + 0.10, folds)
    side = np.where(np.arange(folds) % 2, 1, -1)
    reach = rng.uniform(0.12, 0.26, folds)
    lean = rng.uniform(-0.05, 0.05, folds)

    def shape(p):
        q = p.copy()
        q[:, 1] = q[:, 1] - bend * (q[:, 0] ** 2 - 0.3)
        body = rod(q, (-L, 0, 0), (L, 0, 0), R)
        return q, body + 0.018 * wave(p, 0.9, seed)

    def walls(q, body):
        """Inner membrane with its folds, as a sheet of even thickness."""
        room = body + skin + gap
        fold = np.full(len(q), 9.0, np.float32)
        for x, s, r, k in zip(xs, side, reach, lean):
            u = q[:, 0] - x - k * q[:, 1] * s
            v = q[:, 1] * s  # The fold comes in from +v and stops near -r.
            end = np.maximum(-r - v, 0)
            fold = np.minimum(fold, np.hypot(u, end) - 0.052)
        # Matrix is the room without the folds. The membrane is its skin.
        matrix = smax(room + 0.045, -fold, 0.05)
        return room, matrix

    def f(p):
        q, body = shape(p)
        if not opened:
            return body
        room, matrix = walls(q, body)
        top = p[:, 2] - 0.10
        low = p[:, 2] + 0.10
        # Between the two membranes and inside the matrix the cut is deeper.
        hole = np.minimum(
            np.maximum(matrix, -low),
            np.maximum(np.maximum(-(body + skin), room), -(low - 0.12)),
        )
        return np.maximum(np.maximum(body, top), -hole)

    def tint(p, cut):
        q, body = shape(p)
        if not opened:
            return np.zeros(len(p), np.uint8)
        room, matrix = walls(q, body)
        inside = body < -0.012
        out = np.zeros(len(p), np.uint8)
        out[inside & (p[:, 2] < 0.13)] = 2
        out[inside & (matrix < 0.012) & (p[:, 2] < -0.06)] = 1
        return out

    more = (
        dict(ink="coral", tones=8, detail=4.2, least=3, soften=0.45, relax=0.7) | more
    )
    return Part(
        id,
        "Mitochondrion",
        f=f,
        box=((-1.3, -0.62, -0.55), (1.3, 0.72, 0.55)),
        at=at,
        turn=turn,
        size=size,
        tint=tint,
        inks=(("Matrix", "honey"), ("Section · membrane", "peach")),
        **more,
    )


def golgi(id, at, turn=(0, 0, 0), size=1.0, stack=6, **more):
    """Curved sacs with swollen rims. The stack opens upward like a hand of cards."""
    levels = (np.arange(stack) - (stack - 1) / 2) * 0.215
    long = 1.18 - 0.10 * np.abs(np.arange(stack) - stack * 0.55) ** 1.2

    def f(p):
        x, y, z = p.T
        z = z - 0.40 * x * x - 0.10 * y * y + 0.05 * np.sin(2.3 * x + 1)
        out = np.full(len(p), 9.0, np.float32)
        a = np.arctan2(1.9 * y, x)
        r = np.hypot(x, 1.9 * y)
        for i, (h, s) in enumerate(zip(levels, long)):
            s = s * (1 + 0.05 * np.sin(3 * a + 1.7 * i) + 0.03 * np.sin(7 * a - i))
            swell = 0.036 + 0.046 * np.clip((r - s + 0.40) / 0.40, 0, 1) ** 2
            tilt = h + 0.03 * np.sin(2.1 * x + 2 * i)
            out = np.minimum(
                out, np.hypot(np.maximum(r - s, 0) / 1.35, z - tilt) - swell
            )
        return out * 0.8

    more = (
        dict(ink="honey", tones=8, detail=4.2, least=3, soften=0.45, relax=0.62) | more
    )
    return Part(
        id,
        "Golgi apparatus",
        f=f,
        box=((-1.35, -0.8, -0.75), (1.35, 0.8, 1.35)),
        at=at,
        turn=turn,
        size=size,
        **more,
    )


def lysosome(
    id, at, radius, seed=0, ink="plum", label="Lysosome", contents="rose", **more
):
    """A sac with its cap off, half full of granules."""
    rng = np.random.default_rng(seed)
    grains = rng.normal(size=(60, 3))
    grains *= (
        rng.uniform(0, 1, 60) ** (1 / 3) * 0.74 / np.linalg.norm(grains, axis=1)
    )[:, None]
    grains = grains[grains[:, 2] < 0.12]
    fill = Cloud(grains, rng.uniform(0.13, 0.24, len(grains)))
    tip = np.array([0.10, -0.36, 1.0], np.float32)
    tip /= np.linalg.norm(tip)

    def f(p):
        d = length(p) - 1 + 0.035 * wave(p, 1.3, seed)
        shell = np.maximum(np.maximum(d, -(d + 0.13)), p @ tip - 0.34)
        return np.minimum(
            shell, np.maximum(d + 0.05, smin(fill(p), p @ tip + 0.42, 0.10))
        )

    def tint(p, cut):
        r = length(p)
        out = np.zeros(len(p), np.uint8)
        out[r < 0.935] = 1
        out[(p @ tip > 0.325) & (r > 0.8)] = 2
        return out

    more = dict(ink=ink, tones=7, detail=3.6, least=2, soften=0.4, relax=0.7) | more
    return Part(
        id,
        label,
        f=f,
        box=((-1.06,) * 3, (1.06,) * 3),
        at=at,
        size=radius,
        tint=tint,
        inks=(("Contents", contents), ("Section · membrane", "cream")),
        **more,
    )


def nucleus(id, at, radius=1.9, open_to=(0.35, -1, 0), seed=3, **more):
    """A sphere with one octant lifted out: double envelope, pores, chromatin."""
    wall = 0.13
    pores = lattice(230) * radius
    tree = cKDTree(pores)
    out = np.array(open_to, float)
    out /= np.linalg.norm(out)
    side = np.cross(out, [0, 0, 1])
    a, b = (out + side) / np.sqrt(2), (out - side) / np.sqrt(2)

    def missing(p):
        """Positive inside the wedge that is lifted out."""
        return np.minimum(
            np.minimum(p @ a.astype(np.float32), p @ b.astype(np.float32)), p[:, 2]
        )

    def f(p):
        d = length(p) - radius
        t, _ = tree.query(p, distance_upper_bound=0.4)
        t = np.minimum(t, 0.4).astype(np.float32)
        d = (
            d
            + 0.040 * np.exp(-((t / 0.050) ** 2))
            - 0.020 * np.exp(-(((t - 0.088) / 0.036) ** 2))
        )
        cut = missing(p)
        core = length(p) - (radius - wall)
        shell = np.maximum(np.maximum(d, -core), cut)
        inner = np.maximum(core, cut + 0.07)
        return np.minimum(shell, inner) * 0.9

    def tint(p, cut):
        r = length(p)
        open_ = missing(p) > -0.10
        ink = np.zeros(len(p), np.uint8)
        rim = (missing(p) > -0.015) | (
            r < radius - 0.06
        )  # Not the pores beside the cut.
        ink[open_ & rim & (r < radius - 0.012)] = 2
        core = open_ & (r < radius - wall)
        ink[core] = 1
        clumps = wave(p, 0.75, seed) + 0.7 * np.clip(
            (r - radius * 0.62) / (radius * 0.22), 0, 1
        )
        ink[core & (clumps > 0.62)] = 3
        return ink

    more = dict(ink="violet", tones=11, detail=5.0, least=3, soften=0.5) | more
    r = radius + 0.05
    return Part(
        id,
        "Nucleus",
        f=f,
        box=((-r,) * 3, (r,) * 3),
        at=at,
        tint=tint,
        inks=(
            ("Nucleoplasm", "lilac"),
            ("Section · envelope", "cream"),
            ("Chromatin", "chromatin"),
        ),
        **more,
    )


def cloud(id, label, points, radius, ink, **more):
    """Balls, grains or sampled lines as one object, each point with its own radius."""
    c = Cloud(points, radius)
    return Part(id, label, ink, c, c.box, **more)


def vessel(id, label, points, radius, ink, at=(0, 0, 0), **more):
    """A smooth tube through a few points. A list of radii tapers it."""
    c = tube(points, radius)
    return Part(id, label, ink, c, c.box, at=at, **more)


def centriole(id, at, turn, size=1.0, **more):
    """Nine rods in a ring."""
    a = np.arange(9) * 2 * np.pi / 9
    rods = [
        np.stack(
            [
                np.full(24, np.cos(t)) * 0.3,
                np.full(24, np.sin(t)) * 0.3,
                np.linspace(-0.5, 0.5, 24),
            ],
            1,
        )
        for t in a
    ]
    c = Cloud(rods, 0.10)
    more = dict(ink="honey", tones=5, detail=3.0, least=1.5, soften=0.35) | more
    return Part(id, "Centriole", f=c, box=c.box, at=at, turn=turn, size=size, **more)


def protein(
    id, label, at, size, ink, seed=0, lobes=9, turn=(0, 0, 0), stretch=(1, 1, 1), **more
):
    """A lumpy globule. The seed picks its shape."""
    rng = np.random.default_rng(seed)
    c = lattice(lobes) * 0.52 * rng.uniform(0.75, 1.15, (lobes, 1)) * np.array(stretch)
    c = (c + rng.normal(0, 0.08, c.shape)).astype(np.float32)
    r = rng.uniform(0.36, 0.52, lobes)

    def f(p):
        d = ball(p, (0, 0, 0), 0.45)
        for a, b in zip(c, r):
            d = smin(d, ball(p, a, b), 0.16)
        return d

    e = 0.62 + 0.75 * np.array(stretch)
    more = dict(ink=ink, tones=8, detail=4.0, least=2.5, soften=0.45, relax=0.85) | more
    return Part(
        id, label, f=f, box=(tuple(-e), tuple(e)), at=at, turn=turn, size=size, **more
    )
