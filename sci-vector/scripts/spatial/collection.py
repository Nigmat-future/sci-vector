"""Schematic sections in arbitrary units. Geometry is illustrative, never measured."""

from math import cos, sin, tau

from .model import Camera, Cut, Ellipsoid, Extrusion, Light, Recipe, Tube


def oval(key, label, center, axes, color, **kwargs):
    return Ellipsoid(
        kind="ellipsoid",
        id=key,
        label=label,
        center=center,
        radii=axes,
        color=color,
        **kwargs,
    )


def rod(key, label, points, radius, color, **kwargs):
    return Tube(
        kind="tube",
        id=key,
        label=label,
        points=points,
        radius=radius,
        color=color,
        **kwargs,
    )


def disk(key, label, center, radius, thickness, color, **kwargs):
    profile = [
        (radius * cos(tau * i / 40), radius * sin(tau * i / 40)) for i in range(40)
    ]
    return Extrusion(
        kind="extrusion",
        id=key,
        label=label,
        center=center,
        profile=profile,
        thickness=thickness,
        color=color,
        **kwargs,
    )


def chloroplast():
    items = [
        oval(
            "envelope",
            "Outer envelope",
            (0, 0, 0),
            (5.5, 3.4, 2.45),
            "197E70",
            section="D7D979",
            wall=0.18,
        ),
        oval(
            "inner",
            "Inner envelope",
            (0, 0, 0),
            (5.22, 3.12, 2.17),
            "82B954",
            section="EDE7A0",
            wall=0.16,
        ),
    ]
    for i, (x, y, n) in enumerate(
        [(-3.1, 0.25, 5), (-0.9, 1.33, 5), (0.05, -1.17, 6), (2.7, 0.53, 5)]
    ):
        for j in range(n):
            items.append(
                oval(
                    f"granum-{i}-{j}",
                    f"Granum {i + 1}, disc {j + 1}",
                    (x, y, (j - (n - 1) / 2) * 0.38 + 0.13),
                    (1.07, 0.85, 0.23),
                    ["10786B", "4DA65D", "95C75D"][j % 3],
                    cut=False,
                )
            )
    for i, (p, q) in enumerate(
        [
            ((-3.1, 0.25, 0.19), (-0.9, 1.33, 0.19)),
            ((-0.9, 1.33, -0.2), (0.05, -1.17, -0.2)),
            ((0.05, -1.17, 0.3), (2.7, 0.53, 0.3)),
        ]
    ):
        items.append(
            rod(
                f"bridge-{i}",
                "Stroma lamella, simplified",
                [p, q],
                0.12,
                "B5CE72",
                cut=False,
            )
        )
    for i, (x, y) in enumerate([(-1.96, -1.3), (2.29, -1.43), (1.25, 1.78)]):
        items.append(
            oval(
                f"starch-{i}",
                "Starch grain",
                (x, y, 0.04),
                (0.52, 0.4, 0.48),
                "F3BB55",
                cut=False,
            )
        )
    return Recipe(
        title="Chloroplast and stacked thylakoids",
        items=items,
        camera=Camera(azimuth=-12, elevation=42, span=9.9),
        cuts=[Cut(azimuth=0, elevation=64, offset=0.28)],
        paper="F3F6EB",
    )


def mitochondrion():
    items = [
        oval(
            "outer",
            "Outer membrane",
            (0, 0, 0),
            (5.65, 2.7, 2.8),
            "BC4B42",
            wall=0.20,
            section="F3AD63",
        ),
        oval(
            "inner",
            "Inner membrane",
            (0, 0, 0),
            (5.31, 2.36, 2.46),
            "E98443",
            wall=0.19,
            section="FFDC91",
        ),
    ]
    for i in range(9):
        x = (i - 4) * 0.975
        extent = (1 - (x / 5.13) ** 2) ** 0.5
        sign = (-1) ** i
        path = [
            (
                x + 0.34 * cos(tau * j / 36),
                -0.16,
                sign * extent * (2.22 - 3.55 * sin(tau * j / 36)),
            )
            for j in range(19)
        ]
        items.append(
            rod(
                f"fold-{i}",
                "Crista, stylized contour",
                path,
                0.185,
                "FFB761",
                cut=False,
            )
        )
    for i in range(6):
        x = (i - 2.5) * 1.25
        items.append(
            oval(
                f"bead-{i}",
                "Matrix granule",
                (x, -0.65, (-1) ** i * 0.66),
                (0.16,) * 3,
                "804567",
                cut=False,
            )
        )
    return Recipe(
        title="Mitochondrion and cristae",
        items=items,
        camera=Camera(azimuth=14, elevation=21, span=10.1),
        cuts=[Cut(azimuth=-8, elevation=16, offset=0.53)],
        paper="FFF4E9",
    )


def planet():
    items = []
    for key, name, r, color, face, wall in [
        ("crust", "Crust", 4.46, "275A85", "71C5CC", 0.27),
        ("mantle", "Mantle", 4.19, "AD4345", "CA4950", 1.54),
        ("outer-core", "Outer core", 2.65, "E87D32", "F3983E", 1.22),
        ("inner-core", "Inner core", 1.43, "FFCD58", "FFEB90", 0),
    ]:
        items.append(
            oval(key, name, (0, 0, 0), (r,) * 3, color, section=face, wall=wall)
        )
    # Two intersecting planes expose a wedge without changing the camera.
    return Recipe(
        title="Layers of a rocky planet",
        items=items,
        camera=Camera(azimuth=24, elevation=23, span=11.7),
        cuts=[Cut(azimuth=-39, elevation=8), Cut(azimuth=63, elevation=14)],
        light=Light(azimuth=-12, elevation=69, ground=-4.5),
        paper="F7F3EB",
    )


def cable():
    items = []
    for key, label, x, r, length, c, s in [
        ("jacket", "Outer jacket", -1.55, 2.42, 7.5, "244879", "6693A7"),
        ("screen", "Screen", -1, 2.16, 6.3, "E69D47", "FFCF6D"),
        ("filler", "Insulating filler", -0.55, 1.97, 7.8, "88A9B9", "ACCFD2"),
    ]:
        items.append(
            disk(
                key,
                label,
                (x, 0, 0),
                r,
                length,
                c,
                section=s,
                rotation=(0, 90, 0),
                cut=key == "jacket",
            )
        )
    for i in range(7):
        a = i * tau / 6
        y, z = (1.23 * cos(a), 1.23 * sin(a)) if i < 6 else (0, 0)
        color = ["138D86", "C44238", "37518A", "DB7050", "287BA6", "D6AC4A", "784979"][
            i
        ]
        items.append(
            disk(
                f"coat-{i}",
                "Wire insulation",
                (3.08, y, z),
                0.545,
                3.24,
                color,
                rotation=(0, 90, 0),
                cut=False,
            )
        )
        items.append(
            disk(
                f"core-{i}",
                "Copper conductor",
                (5.24, y, z),
                0.32,
                1.25,
                "DD823D",
                rotation=(0, 90, 0),
                cut=False,
            )
        )
    return Recipe(
        title="Seven-conductor cable",
        items=items,
        camera=Camera(azimuth=59, elevation=19, span=9.4),
        cuts=[Cut(azimuth=90, elevation=7, offset=0.54)],
        paper="F3F2ED",
    )


def spiral():
    items = []
    for i in range(24):
        t = i * 0.43
        r = 0.32 * 1.104**i
        items.append(
            oval(
                f"vault-{i}",
                "Spiral chamber",
                (r * cos(t), 0, r * sin(t)),
                (0.275 * r, 0.43 * r, 0.32 * r),
                "2F8591" if i % 2 else "66B1AA",
                wall=0.075 * r,
                rotation=(0, -t * 360 / tau, 0),
                section="F4CA86",
            )
        )
    return Recipe(
        title="Logarithmic chamber spiral",
        items=items,
        camera=Camera(azimuth=-17, elevation=21, span=6.8, target=(-0.83, 0, 0.02)),
        cuts=[Cut(azimuth=0, elevation=0, offset=0.04)],
        paper="FFF7E6",
    )


def weave():
    items = []
    for d in [0, 1]:
        for i in range(9):
            coords = []
            for j in range(28):
                u, v = (j - 13.5) / 3, i - 4
                z = 0.325 * cos(u * tau / 2) * (-1) ** (i + d)
                coords.append((u, v, z) if d else (v, u, z))
            items.append(
                rod(
                    f"thread-{d}-{i}",
                    "Weft" if d else "Warp",
                    coords,
                    0.289,
                    ("E37344" if i % 3 else "F5B453")
                    if d
                    else ("23518D" if i % 3 else "218991"),
                    section="F5DBA4",
                )
            )
    return Recipe(
        title="Plain weave and yarn paths",
        items=items,
        camera=Camera(azimuth=29, elevation=39, span=11),
        cuts=[Cut(azimuth=0, elevation=0, offset=4.22)],
        light=Light(azimuth=-22, elevation=57, ground=-0.73),
        paper="F6F0E5",
    )


COLLECTION = {
    "chloroplast": chloroplast,
    "mitochondrion": mitochondrion,
    "planet": planet,
    "cable": cable,
    "spiral": spiral,
    "weave": weave,
}
