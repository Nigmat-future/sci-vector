"""A chemical synapse seen from above: two cut cells, one gap, and a vesicle opening into it.

Shows how to join a hollow to the outside, set proteins through a membrane and let cells run
off the page. Modelled by Codex with this kit, then tidied.
"""

from __future__ import annotations

import numpy as np

from .. import Part, ball, cloud, egg, mitochondrion, rod, smax, smin, spline, wave

SKIN = 0.135  # Thickness of both cell membranes.


def shore(x):
    """The gap follows one shallow curve, so both cells use it and stay parallel."""
    return 0.047 * x * x


def bouton(p):
    """An egg and an axon, flattened toward the gap. The open vesicle is cut from the solid."""
    x, y, _ = p.T
    d = egg(p, (4.25, 2.87, 2.38), (-0.13, 1.95, 0))
    d = smin(d, rod(p, (-0.75, 3, 0), (-3, 8, 0), (1.32, 1.0)), 1.42)
    d = smax(d, shore(x) - y, 0.85)
    # A ball and a neck, joined, then taken away with a fillet. The wall is the shell of what is
    # left, so the vesicle and the cell share one membrane without any seam.
    pore = smin(
        ball(p, (0, 0.69, 0), 0.455), rod(p, (0, 0.55, 0), (0, -0.4, 0), 0.155), 0.17
    )
    return smax(d, -pore, 0.19)


def spine(p):
    x, y, _ = p.T
    return smax(egg(p, (5.62, 2.85, 2.1), (0.23, -3.34, 0)), y + 1.66 - shore(x), 0.78)


def cell(key, name, f, box, ink, fill, least):
    """A cut cell: a wall with a pale band in its section, and cytoplasm that climbs the wall.

    Receptors chop the lower membrane into short pieces. A high `least` would drop their light.
    """

    def wall(p):
        d = f(p)
        return np.maximum(d, -d - SKIN)

    def band(p, cut):
        return np.where(cut & (abs(f(p) + SKIN / 2) < SKIN * 0.18), 2, cut).astype(
            np.uint8
        )

    def pool(p):
        d = f(p) + SKIN
        level = (
            -0.21 + 0.14 * np.exp(np.minimum(d, 0) / 0.16) + 0.038 * wave(p, 1.65, 4)
        )
        return smax(d, p[:, 2] - level, 0.055)

    return [
        Part(
            key,
            name,
            ink,
            wall,
            box,
            carve=lambda p: p[:, 2] - 0.04,
            tint=band,
            inks=(("Leaflets", "cream"), ("Core", ink)),
            tones=14,
            least=least,
            grain=0.006,
            base=(0.24, 0.56, 0.32),
            detail=3.6,
            relax=0.65,
        ),
        Part(
            f"{key}-cytoplasm",
            f"{name} · cytoplasm",
            fill,
            pool,
            box,
            tones=11,
            grain=0.013,
            least=900,
            base=(0.18, 0.5, 0.34),
            relax=0.63,
        ),
    ]


def sac(i, x, y, r):
    """A vesicle cut a little above its middle, with a floor inside."""

    def f(p):
        d = ball(p, (0, 0, 0), r)
        return np.maximum(d, -np.maximum(d + 0.084, -p[:, 2] - 0.165))

    return Part(
        f"vesicle-{i}",
        f"Synaptic vesicle {i + 1}",
        "steel",
        f,
        ((-r,) * 3, (r,) * 3),
        at=(x, y, 0.025),
        carve=lambda p: p[:, 2] - 0.12,
        cut_ink="cream",
        tones=9,
        grain=0.022,
        detail=3,
        least=4,
    )


def receptor(i, x):
    """Two mirrored halves. The feet pass through the membrane, the heads stand in the gap."""

    def f(p):
        q = p.copy()
        q[:, 0] = abs(q[:, 0])
        d = rod(q, (0.102, -0.32, 0), (0.088, 0.22, 0), (0.067, 0.098))
        d = smin(d, egg(q, (0.143, 0.196, 0.177), (0.146, 0.295, 0)), 0.082)
        d = smin(d, egg(q, (0.118, 0.142, 0.144), (0.175, 0.477, -0.022)), 0.07)
        return smin(d, ball(q, (0.135, -0.319, 0), 0.095), 0.065)

    return Part(
        f"receptor-{i}",
        f"Receptor {i + 1}",
        "violet",
        f,
        ((-0.4, -0.5, -0.3), (0.4, 0.7, 0.3)),
        at=(x, -1.73 + shore(x), 0.067),
        turn=(0, 0, np.degrees(np.arctan(0.094 * x))),
        grain=0.036,
        detail=3,
        least=2,
        soften=0.38,
    )


def threads(key, label, lines, r, ink):
    return cloud(
        key,
        label,
        lines,
        r,
        ink,
        detail=3.1,
        soften=0.36,
        least=1.5,
        tones=4,
        casts=False,
        base=(0.24, 0.5, 0.33),
    )


SACS = [
    (-3.24, 1.92, 0.465),
    (-2.38, 1.16, 0.49),
    (-1.22, 0.82, 0.47),
    (-0.55, 1.78, 0.43),
    (0.55, 2.31, 0.49),
    (1.17, 0.75, 0.48),
    (1.58, 1.92, 0.44),
    (2.44, 1.12, 0.48),
    (2.92, 2.21, 0.52),
    (1.45, 3.2, 0.475),
    (0.12, 3.46, 0.43),
]
# Out of the open vesicle, through its neck, and thinning along the gap.
RELEASED = [
    (-0.18, 0.75, 0),
    (0.034, 0.87, 0.05),
    (0.19, 0.62, 0),
    (-0.034, 0.51, 0),
    (0.04, 0.24, 0),
    (-0.028, -0.02, 0.04),
    (0.15, -0.33, 0),
    (-0.38, -0.33, 0.11),
    (0.61, -0.77, 0.085),
    (-0.91, -0.8, 0.13),
    (0.07, -0.93, 0.18),
    (-0.49, -1.025, 0.03),
    (1.27, -0.87, 0.16),
    (-1.38, -0.93, 0.075),
    (0.82, -1.09, 0.1),
    (-1.97, -0.69, 0.1),
    (2.13, -0.64, 0.13),
]


def build():
    parts = cell(
        "bouton",
        "Presynaptic terminal",
        bouton,
        ((-4.6, -0.3, -2.6), (4.22, 7, 0.1)),
        "shell",
        "cyto",
        least=1200,
    )
    parts += cell(
        "spine",
        "Postsynaptic cell",
        spine,
        ((-5.6, -6.4, -2.3), (6, -0.37, 0.1)),
        "steel",
        "pearl",
        least=20,
    )
    parts.append(
        mitochondrion(
            "mito", (-1.83, 3.1, 0.045), (-2, 0, -22), 1.12, bend=0.22, seed=4
        )
    )
    parts += [sac(i, *s) for i, s in enumerate(SACS)]

    rng = np.random.default_rng(9)
    beads = []
    for i, (x, y, r) in enumerate(SACS):
        n = 3 + i * 5 % 4  # No two neighbours carry the same load.
        spots = np.arange(n) * 2 * np.pi / n + rng.uniform(0, 3)
        for a in spots + rng.uniform(-0.16, 0.16, n):
            u, v = rng.uniform(0.42, 0.55, 2) * r
            beads.append(
                (x + u * np.cos(a), y + v * np.sin(a), rng.uniform(-0.104, 0.036))
            )
        beads.append((x, y, 0.04))
    beads = np.array(beads + RELEASED)
    parts.append(
        cloud(
            "transmitter",
            "Neurotransmitter",
            beads,
            rng.uniform(0.079, 0.107, len(beads)),
            "artery",
            tones=5,
            least=1,
            soften=0.3,
            detail=2.5,
            floats=True,
            base=(0.22, 0.54, 0.31),
        )
    )
    parts += [
        receptor(i, x) for i, x in enumerate((-2.85, -1.48, -0.57, 0.72, 1.73, 3.15))
    ]

    tracks = []
    for a in np.arange(5) * 0.226:
        tracks.append(
            spline(
                [
                    (-2.95 + a, 6.8, -0.15),
                    (-2.15 + a, 4.86, -0.15),
                    (-1.63 + 1.45 * a, 4.08, -0.16),
                    (-1.15 + 1.59 * a, 3.6, -0.32),
                ],
                0.02,
            )
        )
    parts.append(threads("tracks", "Microtubules", tracks, 0.052, "steel"))
    density = []
    for j in range(3):
        x = np.linspace(-3.34 + j * 0.12, 3.53 - j * 0.21, 530)
        y = -1.91 - 0.087 * j + shore(x)
        y += 0.021 * np.sin(4 * x + j) + 0.013 * np.cos(8 * x - 2 * j)
        density.append(np.stack([x, y, -0.12 + 0.02 * np.sin(9 * x + j)], 1))
    parts.append(threads("density", "Postsynaptic density", density, 0.065, "shell"))
    actin = []
    rng = np.random.default_rng(81)
    for x in (-3, -2.55, -1.65, -0.88, -0.51, 0.35, 0.72, 1.2, 1.87, 2.52, 3.2):
        b = rng.uniform(-0.72, 0.72)
        actin.append(
            spline(
                [
                    (x, -2.05 + shore(x), -0.13),
                    (x + b, -2.52 + 0.044 * x * x, -0.16),
                    (0.75 * x + b, -3.1, -0.14),
                    (0.48 * x + 0.65, -5.65, -0.16),
                ],
                0.016,
            )
        )
    parts.append(threads("actin", "Actin", actin, 0.038, "brush"))
    return dict(
        title="Chemical synapse",
        parts=parts,
        azimuth=-7,
        elevation=62,
        span=8.3,
        target=(0, 0.75, 0),
        bleed=("right", "top", "bottom"),
    )
