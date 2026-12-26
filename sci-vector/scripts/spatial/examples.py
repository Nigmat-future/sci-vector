"""Original diagram recipes in arbitrary units. Anatomy and counts are illustrative."""

from __future__ import annotations

import numpy as np

from .collection import COLLECTION
from .model import Camera, Cut, Ellipsoid, Extrusion, Light, Mesh, Recipe, Tube


def oval(key, label, center, radii, color, **options):
    return Ellipsoid(
        id=key,
        label=label,
        center=center,
        radii=radii,
        color=color,
        kind="ellipsoid",
        **options,
    )


def tube(key, label, points, radius, color, **options):
    return Tube(
        id=key,
        label=label,
        points=points,
        radius=radius,
        color=color,
        kind="tube",
        **options,
    )


def vesicle():
    from .geometry import frame

    cut = Cut(azimuth=-16, elevation=39, offset=1.1)
    axes = frame(cut)
    items = [
        oval(
            "membrane",
            "Vesicle membrane",
            (0, 0, 0),
            (4, 4, 4),
            "398A91",
            wall=0.58,
            section="F0B86E",
            heads=44,
        )
    ]
    for i, p in enumerate(
        [(-1, -1, 0.6), (0.8, 0.5, -1.1), (1.6, 0.2, 1.2), (-1.2, 1.3, -1.4)]
    ):
        items.append(
            oval(
                f"cargo-{i}",
                "Luminal cargo",
                p,
                (0.62, 0.49, 0.72),
                "CD593D",
                rotation=(13, 40 * i, 0),
                cut=False,
            )
        )
    for i, a in enumerate([0.85, 2.43, 3.82, 5.65]):
        p = np.array([np.cos(a), np.sin(a), 0]) @ axes
        p = p / np.linalg.norm(p)
        base = 3.8 * p
        items.append(
            tube(
                f"channel-{i}",
                "Membrane channel",
                [-0.7 * p, 0.43 * p, 0.67 * p],
                0.28,
                "835787",
                center=base,
                parent="membrane",
            )
        )
        items.append(
            oval(
                f"tip-{i}",
                "Channel head",
                0.64 * p,
                (0.42, 0.42, 0.46),
                "BA7892",
                parent=f"channel-{i}",
            )
        )
    return Recipe(
        title="Vesicle in oblique section",
        camera=Camera(azimuth=15, elevation=18, span=10.4),
        light=Light(elevation=68, ground=-4.12),
        cuts=(cut,),
        items=items,
    )


def cell():
    from .geometry import frame

    items = [
        oval(
            "membrane",
            "Cell membrane",
            (0, 0, 0),
            (5.2, 4.2, 3.9),
            "31898B",
            wall=0.18,
            section="E7AA58",
        ),
        oval(
            "cytoplasm",
            "Cytoplasm",
            (0, 0, 0),
            (5.02, 4.02, 3.72),
            "6EAFAC",
            section="A5D4CA",
        ),
        oval(
            "nucleus",
            "Nucleus",
            (-0.86, 0, 0.4),
            (2.05, 1.86, 1.88),
            "746497",
            section="A496BF",
            cut=False,
        ),
        oval(
            "nucleolus",
            "Nucleolus",
            (-0.34, -1.46, 0.78),
            (0.78, 0.72, 0.71),
            "56396B",
            parent="nucleus",
            cut=False,
        ),
    ]
    for i, (x, y, z, tilt) in enumerate(
        [(2.46, -1.25, 0.46, -34), (-2.68, -1.42, -1.05, 22), (1.25, -2.16, -1.7, 14)]
    ):
        items.append(
            oval(
                f"mitochondrion-{i}",
                "Mitochondrion",
                (x, y, z),
                (1.20, 0.56, 0.57),
                "CB5A37",
                rotation=(0, tilt, 0),
                cut=False,
            )
        )
        path = [
            (
                -0.82 + 1.64 * j / 10,
                -0.57 + 0.14 * (abs(j - 5) / 5) ** 2,
                0.14 + 0.16 * (-1) ** j,
            )
            for j in range(11)
        ]
        items.append(
            tube(
                f"folds-{i}",
                "Cristae, schematic",
                path,
                0.055,
                "FFD389",
                parent=f"mitochondrion-{i}",
                cut=False,
            )
        )
    for i in range(4):
        path = [
            (t, 0.2 * np.sin(3 * t), 0.15 * np.cos(2.4 * t))
            for t in np.linspace(-1, 1, 13)
        ]
        items.append(
            tube(
                f"cisterna-{i}",
                "Golgi cisterna",
                path,
                0.105,
                "D89A44",
                center=(1.28, -1.40, 1.90 + 0.26 * i),
                rotation=(0, 20, 0),
                cut=False,
            )
        )
    cut = Cut(azimuth=-13, elevation=35, offset=0.35)
    basis = frame(cut)
    # Coordinates in the actual cut face. Each row places one granule per
    # quadrant, clear of the organelle silhouettes in all three starter views.
    # Keep these fixed so rotating the camera never redistributes particles.
    slots = (
        (3.70, 1.90, 0.14),
        (-0.37, 3.13, 0.13),
        (-0.04, -3.38, 0.18),
        (2.79, -1.38, 0.12),
        (4.33, 0.14, 0.12),
        (-4.53, 0.28, 0.14),
        (-2.82, -2.84, 0.17),
        (4.28, -1.03, 0.13),
        (1.84, 3.18, 0.17),
        (-2.68, 2.57, 0.15),
        (-1.05, -1.89, 0.13),
        (3.76, -1.83, 0.18),
        (2.59, 1.21, 0.13),
        (-3.81, 1.48, 0.16),
        (-3.14, -0.93, 0.13),
        (1.53, -3.22, 0.16),
        (1.73, 2.15, 0.17),
        (-1.78, 3.09, 0.15),
        (-1.41, -3.26, 0.17),
        (1.80, -1.55, 0.17),
        (4.34, 1.02, 0.14),
        (-3.37, 2.09, 0.12),
        (-4.62, -0.62, 0.13),
        (4.04, -0.40, 0.17),
        (3.00, 2.71, 0.15),
        (-4.31, 1.09, 0.15),
        (-0.60, -2.72, 0.16),
        (3.33, -1.06, 0.12),
    )
    for i, (u, v, r) in enumerate(slots):
        p = np.array((u, v, cut.offset + 0.6 * r)) @ basis
        items.append(
            oval(
                f"granule-{i}",
                "Granule",
                p,
                (r,) * 3,
                "E9B55B" if i % 3 else "467488",
                cut=False,
            )
        )
    return Recipe(
        title="A cell in section",
        items=items,
        camera=Camera(azimuth=16, elevation=23, span=10.4),
        light=Light(azimuth=-15, elevation=68, ground=-3.95),
        cuts=(cut,),
    )


def tissue():
    items = []

    def wave(x):
        return 0.25 * np.sin(1.3 * x) + 0.13 * np.cos(2.4 * x)

    for i, (z, h, color, section, name) in enumerate(
        [
            (-2.50, 1.00, "CE8248", "EBC27F", "Deep layer"),
            (-1.50, 1.67, "AF5260", "D88578", "Connective tissue"),
            (0.17, 0.19, "437977", "77B09F", "Basement membrane"),
        ]
    ):
        xs = np.linspace(-5, 5, 32)
        profile = [(x, z + h + wave(x)) for x in xs] + [
            (x, z + (wave(x) if i else 0)) for x in xs[::-1]
        ]
        items.append(
            Extrusion(
                id=f"stratum-{i}",
                label=name,
                profile=profile,
                kind="extrusion",
                thickness=5,
                color=color,
                section=section,
                rotation=(90, 0, 0),
            )
        )
    for j in range(3):
        for i, x in enumerate(np.arange(-4.5, 5, 1)):
            h = 1.28 + 0.12 * np.cos(1.7 * i + j)
            p = (x, j * 1.10 - 0.36, 0.29 + wave(x) + h)
            items.append(
                oval(
                    f"epithelium-{j}-{i}",
                    "Epithelial cell",
                    p,
                    (0.58, 0.64, h),
                    ("55999E", "67ACAA", "4E9298")[(i + 2 * j) % 3],
                    section="99D4BE",
                )
            )
            if j == 0:
                items.append(
                    oval(
                        f"nucleus-{i}",
                        "Nucleus",
                        (x, -0.64, p[2] - 0.37),
                        (0.29, 0.32, 0.46),
                        "524575",
                        cut=False,
                    )
                )
    for i in range(2):
        path = [
            (x, 0.12 * np.sin(x), 0.2 * np.sin(1.42 * x + i))
            for x in np.linspace(-4.7, 4.7, 33)
        ]
        items.append(
            tube(
                f"vessel-{i}",
                "Small vessel",
                path,
                0.14,
                ("A93942", "365C88")[i],
                center=(0, -0.68, -0.38 - 0.50 * i),
                cut=False,
            )
        )
    return Recipe(
        title="Epithelial tissue block",
        items=items,
        camera=Camera(azimuth=25, elevation=23, span=10),
        light=Light(azimuth=-10, elevation=68, ground=-2.57),
        cuts=(Cut(azimuth=0, elevation=0, offset=0.55),),
    )


def kidney():
    # A closed parametric surface with a depression on the medial side.
    n, m = 36, 26
    verts = [(0, 0, -4.45)]
    faces = []
    for j in range(1, m):
        t = np.pi * (j / m - 0.5)
        for i in range(n):
            a = 2 * np.pi * i / n
            x, y, z = np.cos(a) * np.cos(t), np.sin(a) * np.cos(t), np.sin(t)
            dent = 1.48 * np.exp(-9 * z * z) * max(x, 0) ** 2
            verts.append((2.95 * x + 0.60 * z * z - dent, 2.05 * y, 4.45 * z))
            k, l = 1 + (j - 1) * n + i, 1 + (j - 1) * n + (i + 1) % n
            if j == 1:
                faces.append((0, l, k))
            else:
                faces.extend([(k - n, l - n, l), (k - n, l, k)])
            if j == m - 1:
                faces.append((k, l, 1 + (m - 1) * n))
    verts.append((0, 0, 4.45))
    items = [
        Mesh(
            kind="mesh",
            id="cortex",
            label="Renal cortex",
            vertices=verts,
            faces=faces,
            color="A13F44",
            section="DF8571",
        )
    ]
    for i, t in enumerate(np.linspace(0.86, 5.42, 8)):
        x, z = 1.76 * np.cos(t) + 0.35 * np.sin(t) ** 2, 2.94 * np.sin(t)
        a = -np.degrees(np.arctan2(z, x))
        items.append(
            oval(
                f"medulla-{i}",
                "Medullary region",
                (x, -0.12, z),
                (0.98, 0.41, 0.59),
                "9D4141",
                rotation=(0, a, 0),
                cut=False,
            )
        )
        items.append(
            tube(
                f"branch-{i}",
                "Calyx",
                [(0.42 * x, 0, 0.46 * z), (0, 0, 0)],
                0.19,
                "EDB76F",
                center=(0.31 * x, -0.51, 0.29 * z),
                cut=False,
            )
        )
    items.append(
        oval(
            "pelvis",
            "Renal pelvis",
            (0.28, -0.63, 0.06),
            (1.01, 0.42, 1.37),
            "EFC189",
            cut=False,
        )
    )
    items.append(
        tube(
            "ureter",
            "Ureter",
            [
                (0, 0, 0),
                (0.84, 0, -0.28),
                (1.3, 0, -1.10),
                (1.56, 0, -2.65),
                (1.7, 0, -4.14),
            ],
            0.26,
            "F0C783",
            center=(0.84, -0.71, -0.51),
            cut=False,
        )
    )
    for i, c in enumerate(["B73D35", "426F92"]):
        items.append(
            tube(
                f"vessel-{i}",
                ("Renal artery", "Renal vein")[i],
                [(0, 0, 0), (1.33, 0, 0.17), (2.42, 0.28, 0.06), (3.5, 0.45, 0.33)],
                0.29,
                c,
                center=(1.2, -0.22, 0.89 - 0.75 * i),
                cut=False,
            )
        )
    return Recipe(
        title="Kidney section",
        items=items,
        camera=Camera(azimuth=24, elevation=13, span=11.5),
        cuts=(Cut(azimuth=0, elevation=0, offset=0.10),),
    )


EXAMPLES = {"cell": cell, "tissue": tissue, "kidney": kidney, "vesicle": vesicle, **COLLECTION}
