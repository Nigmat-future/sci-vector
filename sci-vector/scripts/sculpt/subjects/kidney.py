"""Half a kidney, cut face up, with its vessels and collecting system."""

from __future__ import annotations

import numpy as np

from ..field import Cloud, bore, egg, length, rod, smax, smin, spline
from ..march import Part

LEAN = -14  # Degrees the long axis leans on the page.
HILUM = np.array([1.35, 0.0])


def body(p):
    d = egg(p, (3.05, 4.55, 2.05))
    notch = egg(p, (1.75, 1.35, 2.4), (3.55, -0.05, 0.1))
    return smax(d, -notch, 1.5)


def edge(a):
    """Distance from the centre to the outline of the cut face, by angle."""
    t = np.linspace(0, 5, 700, dtype=np.float32)
    c = np.array([-0.15, 0.0], np.float32)
    ray = np.column_stack(
        [c[0] + t * np.cos(a), c[1] + t * np.sin(a), np.zeros_like(t)]
    ).astype(np.float32)
    inside = body(ray) < 0
    return t[np.argmin(inside) - 1]


def build():
    rng = np.random.default_rng(6)
    centre = np.array([-0.15, 0.0])
    turn = (0, 0, LEAN)
    np.radians(LEAN)
    parts = []

    def sinus(p):
        return np.maximum(egg(p, (1.30, 2.10, 0.95), (0.95, 0.0, 0.12)), -9)

    def slab(p):
        return smax(np.maximum(body(p), p[:, 2]), -sinus(p), 0.22)

    def tint(p, cut):
        d = body(p)
        face = p[:, 2] > -0.02
        out = np.zeros(len(p), np.uint8)
        out[face] = 1
        out[face & (d > -0.085)] = 2
        out[(d < -0.3) & (p[:, 2] < -0.03) & (sinus(p) < 0.12)] = 3
        return out

    e = np.array([3.25, 4.75, 2.1])
    parts.append(
        Part(
            "cortex",
            "Renal cortex",
            "blood",
            slab,
            (tuple(-e), (3.25, 4.75, 0.05)),
            turn=turn,
            tint=tint,
            tones=13,
            grain=0.030,
            least=60,
            inks=(
                ("Section · cortex", "cortex"),
                ("Section · capsule", "cream"),
                ("Renal sinus", "fat"),
            ),
            base=(0.14, 0.56, 0.30),
        )
    )

    angles = np.radians([54, 86, 116, 145, 174, 203, 233, 263, 296])
    width = [0.62, 0.70, 0.74, 0.76, 0.76, 0.76, 0.74, 0.68, 0.58]
    tips, bases = [], []
    for i, (a, w) in enumerate(zip(angles, width)):
        d = np.array([np.cos(a), np.sin(a)])
        far = centre + d * (edge(a) - 0.72)
        near = centre + np.array([0.55, 0]) + d * np.array([1.05, 1.95]) * 0.80
        axis = far - near
        tall = np.linalg.norm(axis)
        axis /= tall
        side = np.array([-axis[1], axis[0]])
        tips.append(near)
        bases.append((far, axis, side, w))

        def f(p, near=near, axis=axis, side=side, tall=tall, w=w):
            q = p[:, :2] - near.astype(np.float32)
            u, v = q @ axis.astype(np.float32), q @ side.astype(np.float32)
            t = np.clip(u / tall, 0, 1)
            half = 0.15 + (w - 0.15) * t**0.85
            cap = u - tall + 0.55 * w * (v / w) ** 2  # The base follows the cortex.
            flat = smax(smax(np.abs(v) - half, cap, 0.20), -u - 0.05, 0.16)
            groove = 0.007 * np.cos(v / np.maximum(half, 0.05) * 25)
            return (
                smax(
                    flat, np.abs(p[:, 2] + 0.14) - 0.19 - groove * (flat < -0.08), 0.12
                )
                * 0.85
            )

        def stripe(p, cut, near=near, axis=axis, side=side, tall=tall, w=w):
            q = p[:, :2] - near.astype(np.float32)
            u, v = q @ axis.astype(np.float32), q @ side.astype(np.float32)
            half = 0.15 + (w - 0.15) * np.clip(u / tall, 0, 1) ** 0.85
            k = np.cos(v / np.maximum(half, 0.05) * 25 + 0.5 * np.sin(4 * u))
            return (
                (k > 0.80)
                & (p[:, 2] > 0)
                & (np.abs(v) < half - 0.05)
                & (u < tall - 0.18 - 0.55 * w * (v / w) ** 2)
            ).astype(np.uint8)

        box = (
            np.r_[np.minimum(near, far) - w - 0.1, -0.35],
            np.r_[np.maximum(near, far) + w + 0.1, 0.16],
        )
        parts.append(
            Part(
                f"pyramid-{i + 1}",
                "Renal pyramid",
                "blood",
                f,
                box,
                turn=turn,
                tint=stripe,
                inks=(("Striae", "pyramid"),),
                tones=9,
                detail=4.6,
                least=3,
                soften=0.45,
                grain=0.045,
            )
        )

    # Calyces cup the tips and run together into the pelvis.
    hub = np.array([1.35, -0.10])
    majors = [np.array([0.95, 1.10]), np.array([0.62, 0.0]), np.array([0.95, -1.15])]
    groups = [0, 0, 0, 1, 1, 1, 2, 2, 2]

    out = spline(
        [
            (*hub, 0.0),
            (2.15, -0.62, 0.02),
            (2.75, -1.75, -0.35),
            (2.95, -3.2, -0.95),
            (2.95, -4.4, -1.45),
            (2.75, -5.35, -1.75),
        ],
        0.03,
    )
    pipe = Cloud(out, 0.20 + 0.34 * np.exp(-np.linspace(0, 1, len(out)) * 7.5))

    tip, hollow = bore(out[::-1], 0.20, 0.4)

    def pelvis(p):
        d = egg(p, (0.62, 0.78, 0.40), (*hub, 0.02))
        for m in majors:
            d = smin(d, rod(p, (*m, 0.02), (*hub, 0.02), (0.27, 0.40)), 0.30)
        for t, g in zip(tips, groups):
            m = majors[g]
            d = smin(
                d,
                rod(p, (*(t + (m - t) * 0.10), 0.04), (*m, 0.02), (0.235, 0.20)),
                0.22,
            )
        return np.maximum(smin(d, pipe(p), 0.22), tip(p))

    parts.append(
        Part(
            "pelvis",
            "Renal pelvis and ureter",
            "plasma",
            pelvis,
            ((-1.8, -6.4, -1.95), (3.6, 2.6, 0.6)),
            turn=turn,
            tones=11,
            detail=5,
            least=4,
            tint=lambda p, cut: hollow(p),
            inks=(("Lumen", "honey"), ("Section · wall", "cream")),
            soften=0.5,
            grain=0.03,
            base=(0.20, 0.54, 0.30),
        )
    )

    # Artery and vein divide step by step, pass between the pyramids and arch over their bases.
    gaps = (angles[:-1] + angles[1:]) / 2
    for name, label, lift, start, fork, big, s in (
        (
            "vein",
            "Renal vein",
            0.34,
            [(5.6, -0.10, -0.85), (4.4, 0.10, -0.45), (3.2, 0.22, 0.12)],
            (2.35, 0.22),
            0.34,
            -1,
        ),
        (
            "artery",
            "Renal artery",
            0.56,
            [(5.6, 0.95, -0.65), (4.4, 1.05, -0.25), (3.2, 0.92, 0.30)],
            (2.45, 0.72),
            0.23,
            1,
        ),
    ):
        lines, radii = [], []

        def limb(points, sizes, soft=1.0):
            q = spline(points, 0.02, soft)
            at = np.r_[0, np.cumsum(length(np.diff(np.asarray(points, float), axis=0)))]
            lines.append(q)
            radii.append(np.interp(np.linspace(0, at[-1], len(q)), at, sizes))

        # Every branch is one line from the free end to the cortex. Shared stretches coincide.
        fork = np.array(fork)
        for half, up in ((gaps[:4], 1), (gaps[4:], -1)):
            div = np.array([1.70, 1.12 * up + 0.16 * s])
            for pair in (half[:2], half[2:]):
                mean = pair.mean()
                seg = (
                    centre
                    + np.array([0.52, 0])
                    + np.array([np.cos(mean), np.sin(mean)]) * (0.62, 1.50)
                    + 0.05 * s
                )
                for a in pair:
                    a = a + s * 0.026
                    d = np.array([np.cos(a), np.sin(a)])
                    end = centre + d * (edge(a) - 0.70)
                    mid = centre + np.array([0.42, 0]) + d * (1.05, 1.95) * 0.92
                    limb(
                        [
                            *start,
                            (*fork, lift),
                            (*div, lift - 0.02),
                            (*seg, 0.27),
                            (*mid, 0.16),
                            (*(mid * 0.4 + end * 0.6), 0.08),
                            (*end, 0.06),
                        ],
                        [
                            big,
                            big,
                            big,
                            big * 0.88,
                            big * 0.66,
                            big * 0.48,
                            big * 0.36,
                            0.07,
                            0.052,
                        ],
                        0.8,
                    )
                    for way in (-1, 1):  # Arcuate branches.
                        b = a + way * np.linspace(0, 0.20, 24)
                        r = (
                            np.array([edge(x) for x in b])
                            - 0.70
                            + 0.10 * np.sin(np.linspace(0, np.pi, 24))
                            - 0.03 * s
                        )
                        limb(
                            np.column_stack(
                                [
                                    centre[0] + r * np.cos(b),
                                    centre[1] + r * np.sin(b),
                                    np.full(24, 0.045),
                                ]
                            ),
                            np.linspace(0.050, 0.020, 24),
                            0.6,
                        )
        c = Cloud(lines, radii)
        mouth, hollow_ = bore(lines[0], big)
        parts.append(
            Part(
                name,
                label,
                name,
                lambda p, c=c, mouth=mouth: np.maximum(c(p), mouth(p)),
                c.box,
                turn=turn,
                tint=lambda p, cut, pick=hollow_: pick(p),
                inks=(
                    ("Lumen", "blood" if s > 0 else "steel"),
                    ("Section · wall", "cream"),
                ),
                tones=9,
                detail=4.2,
                least=2,
                soften=0.4,
                relax=0.8,
                grain=0.03,
            )
        )

    # Glomeruli dot the cortex.
    dots = []
    while len(dots) < 120:
        a = rng.uniform(np.radians(38), np.radians(318))
        r = edge(a) - rng.uniform(0.20, 0.58)
        q = centre + r * np.array([np.cos(a), np.sin(a)])
        if all(np.hypot(*(q - o[:2])) > 0.17 for o in dots):
            dots.append(np.array([*q, 0.0]))
    c = Cloud(np.array(dots), rng.uniform(0.030, 0.046, len(dots)))
    parts.append(
        Part(
            "glomeruli",
            "Glomeruli",
            "blood",
            c,
            c.box,
            turn=turn,
            tones=3,
            detail=2.6,
            least=0.8,
            soften=0.3,
            casts=False,
        )
    )
    return dict(
        title="Kidney, opened",
        parts=parts,
        azimuth=0,
        elevation=54,
        span=11.2,
        target=(1.05, -0.55, -0.7),
        floor=-2.05,
    )
