"""Distal bronchiole, shortened alveolar duct and a partly opened alveolar cluster.
Cell sizes, septal thickness, number of sacs and vascular mesh are schematic.
"""

from __future__ import annotations

import numpy as np
from scipy.spatial import SphericalVoronoi, cKDTree
from scipy.spatial.transform import Rotation

from .. import Cloud, Part, ball, box, cloud, egg, lattice, length, smax, smin, wave

# Work in the plane of the cluster. The first two air spaces face the viewer.
SACS = [
    ((0.28, -0.68, 1.28), 2.15),
    ((2.63, 1.36, 0.73), 1.32),
    ((-2.28, -0.62, 0.12), 1.49),
    ((-1.5, -2.34, -0.32), 1.33),
    ((0.87, -2.67, -0.28), 1.18),
    ((2.88, -1.43, 0.12), 1.53),
    ((3.84, 0.35, -0.36), 1.09),
    ((0.38, 1.88, -0.15), 1.5),
    ((-1.26, 1.12, -0.55), 1.19),
]
TILT = (43, 0, 0)


def clear_space(p, i):
    # Keep adjacent lobes on the far side of each open septum.
    d = np.full(len(p), -20, np.float32)
    for k, (c, r) in enumerate(SACS[:2]):
        if i != k:
            d = np.maximum(d, r - 0.058 - length(p - np.array(c, np.float32)))
    return d


def sac(i):
    center, r = SACS[i]
    c = np.array(center, np.float32)

    def face(p):
        x, y, z = p.T
        return z - 0.32 + 0.19 * x - 0.12 * y

    def skin(p):
        return length(p) - r + 0.04 * np.sin(p[:, 0] * 3) * np.cos(p[:, 1] * 4)

    def body(p):
        d = skin(p)
        if i < 2:
            d = smax(d, -d - 0.175, 0.032)
            d = np.maximum(d, face(p))
        if i == 0:
            d = np.maximum(d, -channel(p))
        return np.maximum(d, clear_space(p + c, i))

    seeds = lattice(38 if i == 0 else 19)
    tree = cKDTree(seeds * r)

    def color(p, cut):
        if i >= 2:
            return np.zeros(len(p), np.uint8)
        dist, _j = tree.query(p, k=2)
        cells = np.where(dist[:, 1] - dist[:, 0] < 0.041, 3, 1)
        cells[dist[:, 0] < 0.224] = 4
        return np.where(
            face(p) > -0.012, 2, np.where(skin(p) < -0.08, cells, 0)
        ).astype(np.uint8)

    b = r + 0.09
    return Part(
        f"sac-{i}",
        "Alveolar wall",
        "stroma",
        body,
        ((-b,) * 3, (b,) * 3),
        at=c,
        tones=12,
        grain=0.025,
        least=15,
        tint=color,
        inks=(
            ("Type I pneumocytes", "pearl"),
            ("Septal section", "cream"),
            ("Type I cell margins", "brush"),
            ("Type I nuclei", "steel"),
        ),
        lift=(0, 0.08, 0, 0.1, 0.17),
    )


def airway():
    axis = np.array([-0.76, 0.46, 0.46], np.float32)
    axis /= np.linalg.norm(axis)

    def section(p):
        t = p @ axis
        q = p - t[:, None] * axis
        a = np.arctan2(q[:, 2], q[:, 1] + 0.49 * q[:, 2])
        return t, length(q), a

    def wall(p):
        t, r, a = section(p)
        outside = (
            r
            - 0.64
            - 0.055 * t
            - 0.032 * np.sin(8 * t + 2 * a)
            - 0.018 * np.cos(12 * a)
        )
        inside = 0.42 + 0.038 * t + 0.065 * np.cos(10 * a) - r
        return np.maximum(
            clear_space(p, -1),
            smax(np.maximum(inside, outside), np.maximum(1 - t, t - 6.2), 0.052),
        )

    def tint(p, cut):
        t, r, a = section(p)
        return np.where(
            t > 6.18,
            np.where(r > 0.844, 2, 3),
            np.where(
                r < 0.56 + 0.036 * t, 1, np.where(np.sin(t * 8 + 2 * a) > 0.74, 4, 0)
            ),
        ).astype(np.uint8)

    return Part(
        "airway",
        "Respiratory bronchiole and alveolar duct",
        "shell",
        wall,
        ((-5.9, -0.6, -0.6), (0.4, 4, 4)),
        tint=tint,
        inks=(
            ("Bronchiolar lining", "teal"),
            ("Cut wall", "cream"),
            ("Cut mucosa", "honey"),
            ("Spiral smooth muscle", "brush"),
        ),
        tones=13,
        grain=0.023,
        relax=0.55,
    )


def web(i):
    c, r = SACS[i]
    rng = np.random.default_rng(i + 9)
    seeds = lattice(int(16 * r * r)) + rng.normal(0, 0.126, (int(16 * r * r), 3))
    mesh = SphericalVoronoi(seeds / length(seeds)[:, None])
    mesh.sort_vertices_of_regions()
    edges = set()
    for region in mesh.regions:
        edges.update(
            tuple(sorted(pair)) for pair in zip(region, region[1:] + region[:1])
        )
    paths = []
    for a, b in sorted(edges):
        ends = mesh.vertices[a], mesh.vertices[b]
        # Points closer than a third of the radius, or the vessel shows its beads.
        q = np.linspace(*ends, max(24, int(r * length(ends[1] - ends[0]) / 0.016)))
        q = q / length(q)[:, None]
        q = q * (r + 0.012)
        q += 0.053 * np.sin(q * 4 + q[:, [1, 2, 0]] * 2)
        q *= (r + 0.012) / length(q)[:, None]
        q *= 1 - 0.04 * np.sin(q[:, 0:1] * 3) * np.cos(q[:, 1:2] * 4) / r
        paths.append(q)
    net = Cloud(paths, 0.054, reach=0.26)

    def vessel(p):
        d = abs(length(p) - r) - 0.11
        near = d < 0.12
        d[near] = net(p[near])
        return np.maximum(d, clear_space(p + np.array(c, np.float32), i) + 0.025)

    return Part(
        f"web-{i}",
        "Pulmonary capillary network",
        "blood",
        vessel,
        net.box,
        at=c,
        tones=6,
        detail=3.4,
        least=2,
        soften=0.38,
        base=(0.24, 0.56, 0.31),
    )


def pneumocytes():
    for j, (i, x, y) in enumerate(
        [
            (0, -1.28, 0.85),
            (0, 1.33, 0.72),
            (0, -1.25, -0.41),
            (1, 0.44, 0.73),
            (1, -0.37, -0.5),
        ]
    ):
        c, r = SACS[i]
        z = -np.sqrt((r - 0.19) ** 2 - x * x - y * y)
        pos = np.array(c) + [x, y, z]

        def cell(p):
            return box(p, (0.245, 0.23, 0.235), 0.116)

        yield Part(
            f"type-II-{j}",
            "Cuboidal type II pneumocyte",
            "honey",
            cell,
            ((-0.27,) * 3, (0.27,) * 3),
            at=pos,
            turn=(0, 0, j * 35 + 21),
            tones=8,
            least=3,
        )
        yield Part(
            f"nucleus-{j}",
            "Type II cell nucleus",
            "violet",
            lambda p: egg(p, (0.119, 0.106, 0.079)),
            ((-0.13,) * 3, (0.13,) * 3),
            at=pos + [0, 0.014, 0.217],
            tones=6,
            least=2,
        )


def macrophage():
    def shape(p):
        d = egg(p, (0.58, 0.49, 0.37)) + 0.074 * wave(p, 0.41, 8)
        for a in [0, 1.35, 2.1, 2.83, 3.41, 4.7, 5.3]:
            d = smin(
                d,
                ball(
                    p,
                    (0.62 * np.cos(a), 0.54 * np.sin(a), 0.084),
                    0.164 + 0.04 * np.sin(4 * a),
                ),
                0.14,
            )
        return d

    return Part(
        "macrophage",
        "Alveolar macrophage",
        "violet",
        shape,
        ((-0.91,) * 3, (0.91,) * 3),
        at=(0.07, -0.47, -0.43),
        base=(0.32, 0.56, 0.32),
        relax=0.5,
        tones=10,
        least=3,
    )


# Follow the sloping section plane along the lower edge of the large sac.
def capillary_path(a):
    u, v = np.cos(a), np.sin(a)
    slope = -0.19 * u + 0.12 * v
    r = (2.06**2 - 0.32**2) / (
        np.sqrt(2.06**2 * (1 + slope**2) - 0.32**2) + 0.32 * slope
    )
    return np.column_stack((u * r, v * r, 0.32 + slope * r))


def channel(p):
    x, y, _z = p.T
    a = np.arctan2(y, x)
    return length(p - capillary_path(np.clip(a, -2.57, -0.46))) - 0.235


def cut_vessel():
    def tube(p):
        x, y, z = p.T
        d = channel(p)
        lip = z - 0.32 + 0.19 * x - 0.12 * y - 0.044
        a = np.arctan2(y, x)
        ends = np.maximum(-2.29 - a, a + 0.74)
        return np.maximum(np.maximum(d, -d - 0.067), lip - 4 * np.maximum(ends, 0) ** 2)

    def color(p, cut):
        x, y, z = p.T
        a = np.arctan2(y, x)
        ends = np.maximum(-2.29 - a, a + 0.74)
        return np.where(
            z - 0.32 + 0.19 * x - 0.12 * y - 4 * np.maximum(ends, 0) ** 2 > 0.032,
            1,
            np.where(channel(p) < -0.035, 2, 0),
        ).astype(np.uint8)

    c = np.array(SACS[0][0])
    yield Part(
        "capillary",
        "Opened septal capillary",
        "blood",
        tube,
        ((-2.3, -2.4, -0.8), (2.3, -0.42, 1.1)),
        at=c,
        tint=color,
        inks=(("Cut capillary wall", "rose"), ("Capillary lumen", "pyramid")),
        tones=8,
        least=3,
    )

    def disc(p):
        r = np.hypot(p[:, 0], p[:, 1])
        return np.hypot(np.maximum(r - 0.101, 0), p[:, 2]) - (
            0.023 + 0.037 * np.sin(np.minimum(1, r / 0.11) * 1.57) ** 2
        )

    for j, a in enumerate([-2.31, -2.08, -1.87, -1.65, -1.42, -1.21, -0.99, -0.76]):
        pos = c + capillary_path(np.array([a]))[0]
        yield Part(
            f"red-{j}",
            "Red blood cell",
            "cells",
            disc,
            ((-0.18,) * 3, (0.18,) * 3),
            at=pos,
            turn=(8, (-1) ** j * (32 + 22 * np.sin(j)), np.degrees(a) + 90),
            least=1,
            detail=2.6,
            tones=7,
            base=(0.29, 0.55, 0.31),
            floats=True,
        )


def inclusions():
    # A few phagosomes near the surface of the macrophage.
    points = np.array(
        [
            [-0.23, 0.04, 0.34],
            [-0.16, 0.19, 0.29],
            [0.17, -0.18, 0.33],
            [0.27, -0.065, 0.35],
            [0.35, -0.17, 0.24],
        ]
    )
    return cloud(
        "inclusions",
        "Macrophage phagosomes",
        points,
        np.array([0.078, 0.052, 0.089, 0.051, 0.048]),
        "lilac",
        at=(0.07, -0.47, -0.43),
        tones=5,
        least=1,
        detail=2.8,
    )


def build():
    parts = [airway()] + [sac(i) for i in range(len(SACS))]
    parts += (
        [web(i) for i in range(2, len(SACS))]
        + list(pneumocytes())
        + [macrophage(), inclusions()]
        + list(cut_vessel())
    )
    # Rotate all local origins together so the cut is oblique.
    rotation = Rotation.from_euler("xyz", TILT, degrees=True)
    for part in parts:
        part.at = rotation.apply(part.at)
        part.basis = rotation.as_matrix() @ part.basis
    return {
        "title": "Pulmonary alveoli",
        "parts": parts,
        "w": 960,
        "h": 720,
        "elevation": 34,
        "floor": -3.65,
    }
