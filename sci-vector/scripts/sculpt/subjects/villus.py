"""Small intestinal mucosa with a longitudinally opened villus and two crypts.
The section tracks the epithelial surface from crypt base to villus tip.
Cell numbers, vessel paths, microvillus spacing and relative scales are schematic.
"""

from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

from .. import Part, cloud, smax, smin, vessel

W, D = 5.4, 4.15
BASE = -3.22


def core(p):
    x, y, z = p.T
    d = np.maximum.reduce([abs(x) - W, y - D, -y + 0.12, -2.65 - z])
    a = np.hypot(np.hypot(x, y), np.maximum(z - 4.18, 0)) - 1.36
    b = np.hypot(np.hypot(abs(x) - 2.36, y), np.maximum(-1.62 - z, 0)) - 0.84
    return np.maximum(d, smax(smin(z, a, 0.14), -b, 0.14))


def contour():
    # Sample the basement membrane in the section plane. Mirror one side around the tip.
    a = np.linspace(0, np.pi / 2, 70)
    b = np.linspace(0, np.pi, 92)
    side = np.vstack(
        [
            np.c_[1.36 * np.sin(a), 4.18 + 1.36 * np.cos(a)],
            [1.36, 0.1],
            [1.52, -0.45],
            np.c_[2.36 - 0.84 * np.cos(b), -1.62 - 0.84 * np.sin(b)],
            [3.20, -0.38],
            [3.23, -0.13],
            [3.34, 0],
            [W, 0],
        ]
    )
    return np.vstack([side[:0:-1] * [-1, 1], side])


def lining(parts):
    """Build one cut row of cells with basal nuclei and apical specializations."""
    path = contour()
    length = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]

    def at(t):
        return np.stack([np.interp(t, length, x) for x in path.T], -1)

    step = length[-1] / 81
    t = np.arange(81) * step + step / 2
    seeds = at(t)
    u = at(t + 0.16) - at(t - 0.16)
    u /= np.linalg.norm(u, axis=1)[:, None]
    normals = np.c_[-u[:, 1], u[:, 0]]
    hairs = []
    nuc = []
    mucin = []
    granules = []
    rng = np.random.default_rng(24)
    for i, (xz, normal, tangent) in enumerate(zip(seeds, normals, u)):
        x, z = xz
        bottom = z < -2.02
        goblet = i in (3, 22, 29, 37, 46, 55, 60, 77)
        paneth = bottom and i % 2 == 0
        label, ink = (
            ("Paneth cell", "peach")
            if paneth
            else ("Crypt stem cell", "sage")
            if bottom
            else ("Goblet cell", "goblet")
            if goblet
            else ("Enterocyte", "skin")
            if z >= 0
            else ("Crypt epithelium", "shell")
        )
        h = 0.53 if z < 0 else 0.68
        normal = np.array([normal[0], 0, normal[1]], np.float32)
        tangent = np.array([tangent[0], 0, tangent[1]], np.float32)
        origin = np.array([x, 0, z], np.float32)
        # Adjacent cells share the bisector planes of their local basal and apical edges.
        planes = []
        if i in (0, 80):
            planes.append((tangent * np.sign(x), W - abs(x)))
        for j in (i - 1, i + 1):
            if 0 <= j < len(t):
                mid = at((t[i] + t[j]) / 2)
                v = u[i] + u[j]
                v = v / np.linalg.norm(v) * np.sign(j - i)
                planes.append(
                    (np.array([v[0], 0, v[1]], np.float32), float((mid - xz) @ v))
                )

        section_cell(
            parts,
            i,
            origin,
            normal,
            tangent,
            h,
            planes,
            label,
            ink,
            goblet,
            paneth,
            bottom,
            z,
        )
        center = origin + normal * (0.145 + rng.uniform(-0.02, 0.015))
        nuc.append(np.linspace(center - 0.045 * normal, center + 0.045 * normal, 9))
        if goblet or paneth:
            for k in range(10):
                dest = mucin if goblet else granules
                dest.append(
                    origin
                    + normal * (h - 0.17 + rng.uniform(-0.064, 0.065))
                    + tangent * rng.uniform(-0.074, 0.074)
                    + [0, rng.uniform(-0.04, 0.01), 0]
                )
        elif z >= 0:
            for offset in np.arange(-0.15, 0.17, 0.061):
                root = origin + normal * (h - 0.06) + tangent * offset + [0, 0.015, 0]
                hairs.append(np.linspace(root, root + normal * 0.175, 10))
    for key, name, lines, r, ink in [
        ("nuclei", "Basal nuclei", nuc, 0.081, "violet"),
        ("brush", "Brush border microvilli", hairs, 0.021, "teal"),
        ("mucin", "Goblet cell mucin", np.array(mucin), 0.047, "honey"),
        ("granules", "Paneth cell granules", np.array(granules), 0.037, "artery"),
    ]:
        parts.append(
            cloud(
                key,
                name,
                lines,
                r,
                ink,
                tones=4,
                least=1,
                detail=2.6,
                soften=0.29,
                casts=False,
            )
        )


def intact(parts):
    # The outer surface is a union of fingers and a sheet. Nearest surface
    # seeds provide shared polygonal borders, including over the domed tips.
    fingers = [
        (-3.7, 1.8, 3.38, 1.37, -0.26),
        (-1.85, 3.08, 4.92, 1.02, -0.08),
        (1.29, 3.03, 3.72, 1.08, 0.29),
        (3.75, 1.87, 4.81, 1.36, 0.2),
        (0, 0, 4.18, 1.99, 0),
    ]
    rng = np.random.default_rng(21)

    def surface(p):
        x, y, z = p.T
        d = z - 0.64
        for cx, cy, h, r, b in fingers:
            d = smin(
                d,
                np.hypot(
                    np.hypot(x - cx - b * np.clip(z / h, 0, 1), y - cy),
                    np.maximum(z - h, 0),
                )
                - r,
                0.28,
            )
        return smax(
            d,
            0.34 - np.hypot(np.hypot(abs(x) - 2.36, y), np.maximum(-1.62 - z, 0)),
            0.12,
        )

    tree, gold = apical_pattern(fingers, surface, rng)

    def relief(p):
        d = surface(p)
        near = abs(d) < 0.2
        if near.any():
            dist, _ = tree.query(p[near], k=2)
            d[near] += np.minimum(0.09, 0.42 * dist[:, 0] ** 2) + 0.042 * np.exp(
                -(dist[:, 1] - dist[:, 0]) / 0.056
            )
        x, y, z = p.T
        return np.maximum.reduce([d, abs(x) - W, y - D, 0.35 - y, -2.36 - z])

    def tint(p, c):
        dist, j = tree.query(p, k=2)
        return np.where(
            dist[:, 1] - dist[:, 0] < 0.031, 1, np.where(gold[j[:, 0]], 2, 0)
        ).astype(np.uint8)

    parts.append(
        Part(
            "villi",
            "Intact villi and crypt lining",
            "brush",
            relief,
            ((-W, 0.34, -2.4), (W, D, 6.35)),
            tint=tint,
            inks=(("Cell borders", "skin"), ("Goblet cells", "goblet")),
            tones=10,
            least=4,
            grain=0.021,
            relax=0.65,
        )
    )


def vessels(parts):
    """Route the paired blood vessels around the blind-ended lacteal."""

    def line(key, label, ink, points, r):
        trunk = key in ("lacteal", "artery", "vein")
        parts.append(
            vessel(
                key,
                label,
                [(x, y, z) for x, z, y in points],
                r,
                ink,
                tones=8,
                least=3,
                detail=3.2,
                grain=0.023,
                carve=(lambda p: BASE - p[:, 2]) if trunk else None,
            )
        )

    line(
        "lacteal",
        "Central lacteal",
        "moss",
        [
            (0.1, -3.55, 0.07),
            (0.08, -1.92, 0.09),
            (-0.12, -0.6, 0.09),
            (0.04, 0.85, 0.08),
            (-0.04, 2.34, 0.09),
            (0.075, 3.71, 0.07),
            (0.0, 4.57, 0.08),
        ],
        [0.19, 0.21, 0.25, 0.21, 0.26, 0.23, 0.16],
    )
    for sign, ink, key, label in [
        (-1, "artery", "artery", "Arteriole"),
        (1, "vein", "vein", "Venule"),
    ]:
        points = [
            (sign * x, z, y)
            for x, z, y in [
                (1.19, -3.55, 0.069),
                (0.72, -2.06, 0.092),
                (0.62, -0.86, 0.09),
                (0.48, 0.38, 0.076),
                (0.69, 1.76, 0.08),
                (0.57, 3.07, 0.08),
                (0.69, 4.15, 0.074),
                (0.43, 4.89, 0.071),
                (0, 5.07, 0.07),
            ]
        ]
        line(
            key,
            label,
            ink,
            points,
            [0.168, 0.163, 0.144, 0.119, 0.1, 0.086, 0.075, 0.058, 0.054],
        )
        nodes = [
            (sign * x, z, 0.096)
            for x, z in [
                (0.62, -0.86),
                (1.04, -0.27),
                (0.94, 0.49),
                (1.17, 1.39),
                (0.98, 2.3),
                (1.12, 3.2),
                (1.03, 4.24),
                (0.71, 4.77),
                (0, 5.07),
            ]
        ]
        line(
            key + "-arc",
            label + " peripheral arcade",
            ink,
            nodes,
            [0.087, 0.078, 0.062, 0.06, 0.058, 0.055, 0.054, 0.05, 0.048],
        )
        for j, (a, b) in enumerate([(3, 2), (4, 3), (5, 4), (5, 5), (6, 6)]):
            p, q = points[a], nodes[b]
            line(
                f"{key}-{j}",
                "Subepithelial capillary",
                ink,
                [
                    p,
                    (
                        (p[0] + q[0]) / 2,
                        (p[1] + q[1]) / 2 + 0.13 * np.sin(j * 7 + sign),
                        0.092,
                    ),
                    q,
                ],
                0.049,
            )
    for j, (z1, z2) in enumerate(
        [(4.15, 4.15), (3.07, 1.76), (1.76, 1.76), (0.38, 0.38)]
    ):
        x = [0.69, 0.57, 0.69, 0.48][j]
        line(
            f"net-{j}",
            "Capillary anastomosis",
            "coral",
            [
                (-x, z1, 0.056),
                (-0.29, z1 + [0.26, 0.24, -0.37, 0.26][j], -0.09),
                (0.06, (z1 + z2) / 2 + [0.41, 0.13, -0.31, 0.39][j], -0.17),
                (0.35, z2 + [0.21, 0.24, -0.29, 0.1][j], -0.09),
                (0.69 if j == 1 else x, z2, 0.056),
            ],
            0.052,
        )


def stroma(parts):
    rng = np.random.default_rng(112)
    threads = []
    cells = []
    for sign in (-1, 1):
        for j in range(9):
            x = np.linspace(3.27, 5.37, 164)
            z = (
                -0.19
                - 0.284 * j
                + 0.07 * np.sin(4 * x + 2 * j)
                + 0.034 * np.cos(8 * x + j)
            )
            for shift in [0, 0.054]:
                q = np.c_[sign * x, np.full_like(x, 0.12), z + shift]
                threads.append(q[np.sin(4 * x + j * 6.7 + shift * 19) < 0.51])
        for x, z in [(4.48, -0.46), (3.85, -1.14), (4.83, -1.55), (4.13, -2.01)]:
            t = np.linspace(-1, 1, 65)
            cells.append(
                np.c_[
                    sign * (x + 0.38 * t),
                    np.full_like(t, 0.112),
                    z + 0.1 * t + 0.04 * np.sin(t * 4 + sign * x),
                ]
            )
        for i in range(6):
            x = rng.uniform(3.47, 5.13)
            z = rng.uniform(-2.4, -0.19)
            cells.append(np.array([[sign * x, 0.105, z]]))
    parts.append(
        cloud(
            "fibres",
            "Collagen fibres",
            threads,
            0.019,
            "cream",
            casts=False,
            tones=2,
            least=1,
            detail=4,
            soften=0.33,
        )
    )
    parts.append(
        cloud(
            "stromal",
            "Stromal cells",
            cells,
            [
                0.064 * (1 - np.linspace(-1, 1, len(q)) ** 2) + 0.014
                if len(q) > 1
                else 0.065
                for q in cells
            ],
            "moss",
            tones=5,
            least=1,
            detail=3,
        )
    )


def muscle(parts):
    def layer(p):
        x, y, z = p.T
        return np.maximum.reduce([abs(x) - W, -y, y - D, z + 2.64, BASE - z])

    def tint(p, c):
        x, y, z = p.T
        t = z + 0.036 * np.sin(2.7 * x + y)
        return np.where(
            (t % 0.175) < 0.027,
            1,
            np.where(
                ((t % 0.175) > 0.065)
                & ((t % 0.175) < 0.115)
                & (np.sin(4 * x + np.floor(t / 0.175) * 7) > 0.53),
                2,
                0,
            ),
        ).astype(np.uint8)

    parts.append(
        Part(
            "muscle",
            "Muscularis mucosae",
            "muscle",
            layer,
            ((-W, 0, BASE), (W, D, -2.63)),
            tint=tint,
            inks=(("Muscle fibres", "rose"), ("Smooth muscle nuclei", "plum")),
            tones=7,
            least=2,
            detail=3,
        )
    )


def section_cell(
    parts, i, origin, normal, tangent, h, planes, label, ink, goblet, paneth, bottom, z
):
    def cell(p, h=h, planes=planes, n=normal, tan=tangent):
        y = p[:, 1]
        up = p @ n
        side = np.maximum(-y, y - 0.42)
        for v, k in planes:
            side = smax(side, p @ v - k + 0.004, 0.024)
        return smax(
            smax(side, -up - 0.025, 0.035),
            up - h + 0.69 * (p @ tan) ** 2 + 0.8 * (y - 0.16) ** 2,
            0.065,
        )

    def tint(p, c, n=normal, h=h, planes=planes):
        up = p @ n
        mask = (p[:, 1] < 0.018) & (up > 0.035) & (up < h - 0.09)
        for v, k in planes:
            mask &= p @ v < k - 0.032
        return np.where(mask, 1, np.where(up > h - 0.085, 2, 0)).astype(np.uint8)

    parts.append(
        Part(
            f"cell-{i}",
            label,
            ink,
            cell,
            ((-0.84, 0, -0.84), (0.84, 0.44, 0.84)),
            at=origin,
            tint=tint,
            inks=(
                (
                    "Cytoplasm",
                    "cream"
                    if goblet
                    else "peach"
                    if paneth
                    else "sage"
                    if bottom
                    else "pearl",
                ),
                ("Apical surface", ink if goblet or z < 0 else "brush"),
            ),
            tones=6,
            least=2,
            detail=3,
            soften=0.35,
            relax=0.72,
        )
    )


def apical_pattern(fingers, surface, rng):
    seeds = []
    for cx, cy, h, r, b in fingers:
        for k, t in enumerate(np.arange(0.6, h + r * 1.56, 0.39)):
            a = max(t - h, 0) / r
            radius = r * np.cos(a)
            z = min(t, h) + r * np.sin(a)
            count = max(1, round(2 * np.pi * radius / 0.46))
            for theta in np.arange(count) * 2 * np.pi / count + k * 2.4:
                seeds.append(
                    (
                        cx + b * min(z / h, 1) + radius * np.cos(theta),
                        cy + radius * np.sin(theta),
                        z,
                    )
                )
    for sign in (-1, 1):
        for z in np.arange(-1.72, 0.62, 0.335):
            for angle in np.linspace(0.1, np.pi - 0.1, 5):
                seeds.append(
                    (sign * 2.36 + 0.34 * np.cos(angle), 0.34 * np.sin(angle), z)
                )
    for x in np.arange(-W, W, 0.43):
        for y in np.arange(0.24, D, 0.41):
            seeds.append((x, y, 0.64))
    seeds = np.array(seeds) + rng.normal(0, 0.043, (len(seeds), 3))
    seeds = seeds[abs(surface(seeds)) < 0.17]
    tree = cKDTree(seeds)
    gold = (rng.random(len(seeds)) < 0.052) & (seeds[:, 2] > 0.84)

    return tree, gold


def build():
    parts = [
        Part(
            "core",
            "Lamina propria",
            "stroma",
            core,
            ((-W, 0, -2.66), (W, D, 5.6)),
            tones=12,
            grain=0.012,
            least=500,
        )
    ]
    lining(parts)
    intact(parts)
    vessels(parts)
    muscle(parts)
    stroma(parts)
    return {
        "title": "Small intestinal mucosa",
        "parts": parts,
        "w": 1040,
        "h": 880,
        "elevation": 21,
        "azimuth": 13,
        "floor": BASE,
    }
