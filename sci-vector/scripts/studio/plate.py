"""An original vesicle study. The illustration is schematic, not to scale."""

from __future__ import annotations

from math import cos, dist, pi, sin, sqrt, tau
from random import Random
from typing import Final

from harness.scene import Box, Layer, Scene, ellipse_ops, line_ops, mix, read_path

Point = tuple[float, float]
INK: Final = "123359"
PAPER: Final = "FCFCF8"
TILT: Final = -0.54


def _place(x: float, y: float) -> Point:
    return 705 + x * cos(TILT) - y * sin(TILT), 575 + x * sin(TILT) + y * cos(TILT)


def _shell(layer: Layer, pen: Random) -> None:
    """Project the back of a tilted spherical cap onto the page."""
    layer.oval(705, 575, 430, 430, "14375B", INK, 1.8)
    for i in range(44):
        q = i / 44
        layer.oval(
            705 - 95 * q,
            575 - 182 * q,
            429 - 221 * q,
            429 - 221 * q,
            mix("11375A", "4DA7BF", q),
            name="Shell wash",
        )
    pools: list[list[tuple[str, *tuple[Point, ...]]]] = [[] for _ in range(9)]
    trim, lights = [], []
    for j in range(60):
        theta = (j + 0.5) / 60 * pi / 2
        r = 428 * sin(theta)
        for i in range(n := max(6, round(r * tau / 11.45))):
            a = tau * (i + (j % 2) / 2 + pen.uniform(-0.05, 0.05)) / n + 0.012 * j
            x, y = 705 + cos(a) * r, 575 + sin(a) * r
            u = (x - 705) * cos(TILT) + (y - 575) * sin(TILT) - 115
            v = (y - 575) * cos(TILT) - (x - 705) * sin(TILT)
            if (u / 316) ** 2 + (v / 372) ** 2 < 0.991:
                continue
            z = cos(theta)
            light = 0.44 + 0.34 * z - 0.56 * (y - 575) / 430 - 0.24 * (x - 705) / 430
            key = max(0, min(8, round(7 * light + pen.uniform(-1.15, 1.15))))
            rx = max(1.32, 5.4 * z) * pen.uniform(0.92, 1.12)
            ops = ellipse_ops(x, y, rx, 5.32, a)
            pools[key].extend(ops)
            trim.extend(ops)
            if z > 0.35 and pen.random() < 0.86:
                lights.extend(ellipse_ops(x - 1.38, y - 2.22, 0.42 + 1.02 * z, 1.46, a))
    for j, ops in enumerate(pools):
        if ops:
            shade = mix("1C4C71", "A6E7DC", j / 8)
            layer.path("Outer leaflet", ops, shade)
    layer.path("Head contours", trim, stroke="0E264E", width=0.66, opacity=0.83)
    layer.path("Specular marks", lights, "F3FFF7", opacity=0.79)


def _rim(layer: Layer, pen: Random) -> None:
    cx, cy = _place(115, 0)
    layer.oval(cx, cy, 316, 372, "1E4E6B", INK, 2, a=TILT, name="Section")
    layer.oval(cx, cy, 300, 356, "2D748E", a=TILT, name="Hydrophobic tails")
    for direction, count, radius in ((-1, 154, 264), (1, 188, 313)):
        tails, heads, glints = [], [], []
        for k in range(count):
            a = (k + pen.uniform(-0.06, 0.06)) * tau / count

            def pos(
                d: float,
                t: float,
                angle: float = a,
                r: int = radius,
                side: int = direction,
            ) -> Point:
                return _place(
                    115 + (r - side * d) * cos(angle) - t * sin(angle),
                    (r + 56 - side * d) * sin(angle) + t * cos(angle),
                )

            for s in (-1, 1):
                pts = [
                    pos(1, s * 2),
                    pos(11, s * 2 + 1.1),
                    pos(14, s * 2 - 0.65),
                    pos(pen.uniform(20, 26), s * 2 + 0.55),
                ]
                tails.extend(line_ops(pts, smooth=0.27))
            x, y = pos(0, 0)
            heads.extend(ellipse_ops(x, y, 5.86, 5.62, a + TILT))
            glints.extend(ellipse_ops(x - 1.7, y - 2, 2.5, 1.65, -0.66))
        layer.path("Lipid chain ink", tails, stroke="102F4D", width=3.78)
        layer.path("Lipid chains", tails, stroke="79C6C7", width=1.88)
        layer.path(
            "Headgroups", heads, "6DBBC5" if direction == 1 else "90D3D2", INK, 1.6
        )
        layer.path("Headgroup wash", glints, "E4F9E8")


def _lumen(layer: Layer, pen: Random) -> None:
    cx, cy = _place(115, 0)
    for j in range(40):
        u = (j + 1) / 40
        layer.oval(
            cx + 32 * u,
            cy + 58 * u,
            260 - 160 * u,
            316 - 160 * u,
            mix("72AEB7", "EDF2DC", 1 - (1 - u) ** 4),
            a=TILT,
            name="Lumen wash",
        )
    for shade in ("1F4D7D", "55898B", "FFF9DE"):
        dots = []
        for _ in range(610):
            t, r = pen.uniform(0, tau), sqrt(pen.random())
            x, y = _place(115 + 248 * r * cos(t), 304 * r * sin(t))
            s = pen.uniform(0.47, 2.2)
            dots.extend(ellipse_ops(x, y, s, s * 0.9))
        layer.path("Stipple", dots, shade, opacity=0.42)


def _protein(layer: Layer, pen: Random, angle: float, tint: str) -> None:
    """Invented receptor silhouette. Nested washes and fine curved hatch follow each fold."""

    def pos(p: float, q: float) -> Point:
        r = 430 + q
        return 705 + r * cos(angle) - p * sin(angle), 575 + r * sin(angle) + p * cos(
            angle
        )

    # Both chains pass through the rim. The narrow bands turn over one another
    # but remain editable contours, even in the enlarged cutaway.
    for side in (-1, 1):

        def link(t: float, offset: float, side: int = side) -> Point:
            width = 10.1 + 1.3 * cos(t * 11)
            split = 10.5 + 2.7 * sin(8 * t) + 17 * t**4
            return pos(side * split + width * offset, -73 + t * 159)

        for i in range(15):
            edge = 1 - i * 0.064
            hue = (
                mix("361F38", tint, i / 6)
                if i <= 6
                else mix(tint, "FFF7C5", ((i - 6) / 9) ** 1.8 * 0.89)
            )
            line = [link(j / 24, -0.15 * i / 14) for j in range(25)]
            layer.line(
                line,
                hue,
                edge * 22,
                smooth=0.88,
                name="Transmembrane chain" if i else "Stem",
            )
        for i in range(22):
            t = 0.06 + 0.04 * i
            seam = [
                link(t + 0.03 * (j / 14) ** 2, -0.92 + 1.84 * j / 14) for j in range(15)
            ]
            layer.line(seam, "581F36", 0.58, 0.64, 0.9, name="Helical crease")
            layer.line(
                [(x - 0.45, y - 0.45) for x, y in seam],
                "FFE9B5",
                0.42,
                0.74,
                0.9,
                name="Turn of the helix",
            )

    def lobe(x: float, y: float, w: float, h: float, main: str) -> None:
        phase = pen.uniform(0, tau)
        theta = pen.uniform(0, tau)
        dark = mix("1B1631", main, 0.21)
        shade = mix("482038", main, 0.35)
        light = mix(main, "FFF2BB", 0.66)

        def point(a: float, r: float, level: float = 0) -> Point:
            # Irregular edges and off-centre contours convey curvature under upper-left light.
            wave = (
                0.096 * sin(3 * a + phase)
                + 0.064 * sin(5 * a + theta)
                + 0.055 * sin(8 * a - theta)
                + 0.041 * cos(13 * a + phase)
            )
            radius = r * (
                1
                + wave * (1 - 0.43 * level)
                + level * 0.135 * sin(6 * a + theta + level * 5)
            )
            xx, yy = pos(x + cos(a) * w * radius, y + sin(a) * h * radius)
            return xx - w * 0.41 * level, yy - h * 0.46 * level

        boundary = line_ops([point(tau * j / 68, 1) for j in range(68)], True, 0.95)
        layer.path("Domain contour", boundary, shade, dark, 1.35)
        for j in range(1, 16):
            v = j / 16
            pts = [point(tau * k / 56, 1 - v**1.19 * 0.94, v) for k in range(56)]
            if j <= 6:
                hue = mix(shade, main, j / 6)
            else:
                hue = mix(main, light, (j - 6) / 9)
            layer.path("Domain wash", line_ops(pts, True, 0.96), hue)

        # Small, asymmetrical swellings nested within each larger fold.
        for step in range(5):
            a = theta + step * tau / 5
            cx, cy = point(a, pen.uniform(0.39, 0.53))
            size = w * pen.uniform(0.23, 0.33)
            sx, sy = pos(x, y)
            d = min(1, max(0, 0.58 - (cx - sx) / (2 * w) - (cy - sy) / (2 * h)))
            base = mix(shade, main, min(1, d * 1.9))
            color = mix(base, "FFF4C9", 0.25 + d * 0.51)
            for j in range(6):
                t = j / 6
                contour = []
                for k in range(22):
                    u = tau * k / 22
                    r = (
                        size
                        * (1 - t * 0.79)
                        * (1 + 0.18 * cos(u * 3 + a) + 0.075 * sin(5 * u + theta))
                    )
                    contour.append(
                        (
                            cx + r * cos(u) - t * size * 0.43,
                            cy + 0.84 * r * sin(u) - t * size * 0.48,
                        )
                    )
                layer.path(
                    "Fold wash",
                    line_ops(contour, True, 0.89),
                    mix(base, color, t),
                    opacity=0.56,
                )
        curves = [[], []]
        for i in range(114):
            a = tau * (i + pen.uniform(-0.1, 0.1)) / 114
            X, Y = point(a, 1)
            sx, sy = pos(x, y)
            dot = ((X - sx) / w + (Y - sy) / h) * 0.67
            pale = dot < -0.35
            if pen.random() > 0.73 + 0.21 * dot:
                continue
            length = pen.uniform(0.09, 0.25) * (1 + dot * 0.55)
            t0 = pen.uniform(0.004, 0.064)
            pts = []
            for j in range(7):
                u = j / 6
                q = t0 + length * u
                pts.append(point(a + q * 0.44 + 0.025 * sin(u * pi), 1 - q, q * 0.5))
            curves[int(pale)].extend(line_ops(pts, smooth=0.87))
        layer.path("Engraved shadow", curves[0], stroke=dark, width=0.27, opacity=0.58)
        layer.path("Rim lights", curves[1], stroke="FFE8C2", width=0.28, opacity=0.86)
        dots = [[], []]
        for _ in range(125):
            a = pen.uniform(0, tau)
            x1, y1 = point(a, 0.93 * sqrt(pen.random()))
            rad = pen.uniform(0.08, 0.47) ** 1.08
            dots[int(pen.random() > 0.55)].extend(
                ellipse_ops(x1, y1, rad, rad * 0.76, a)
            )
        layer.path("Engraved stipple", dots[0], dark, opacity=0.46)
        layer.path("Paper showing through", dots[1], "FFEFCD", opacity=0.79)
        layer.path("Edge ink", boundary, stroke=dark, width=0.8)

    for p, q, w, h in [
        (-10, -59, 17, 27),
        (14, -52, 14, 28),
        (-6, 20, 25, 26),
        (-26, 55, 22, 33),
        (22, 61, 24, 36),
        (-31, 90, 22, 23),
        (29, 95, 19, 21),
    ]:
        lobe(p, q, w, h, mix(tint, "CE353E", pen.uniform(0, 0.32)))


def _strand(layer: Layer) -> None:
    ops = read_path(
        "M624 578 C590 421 716 396 740 330 C756 284 699 300 692 371 "
        "C683 445 759 435 814 376 C925 262 955 392 860 457 "
        "C785 514 646 543 690 631 C746 738 825 461 966 453 "
        "C1056 447 1009 344 929 450 C801 618 973 524 945 620 "
        "C916 711 788 671 785 740 C784 812 880 740 849 707 C808 661 777 798 676 716"
    )
    bases: list[list[tuple[str, *tuple[Point, ...]]]] = [[], [], [], []]
    last = ops[0][1]
    start = last
    for step in ops[1:]:
        a, b, end = step[1:]
        for i in range(1, 101):
            u = i / 100
            w = (1 - u) ** 3, 3 * u * (1 - u) ** 2, 3 * u * u * (1 - u), u**3
            x, y = (
                sum(k * n for k, n in zip(w, axis)) for axis in zip(start, a, b, end)
            )
            length = dist(last, (x, y))
            if length < 10:
                continue
            dx, dy = (x - last[0]) / length, (y - last[1]) / length
            size = 19 + 3 * sin(0.04 * x)
            bases[int(x * y) % 4].extend(
                line_ops([(x, y), (x - size * dy + 3 * dx, y + size * dx + 3 * dy)])
            )
            last = x, y
        start = end
    for marks, color in zip(bases, ("FAB130", "F27931", "FFD057", "D77335")):
        layer.path("Base outline", marks, stroke="643824", width=8)
        layer.path("Base wash", marks, stroke=color, width=5.2)
    for color, weight, offset in [
        ("27475E", 19, 4),
        ("663519", 17, 0),
        ("EC8519", 13, 0),
        ("FFC445", 8, -1),
        ("FFF3A1", 2.8, -3),
    ]:
        moved = [
            (op[0], *((x + offset * 0.6, y + offset) for x, y in op[1:])) for op in ops
        ]
        layer.path(
            "RNA backbone",
            moved,
            stroke=color,
            width=weight,
            opacity=0.28 if offset == 4 else 1,
        )


def specimen() -> Scene:
    """Return a stable, original editor sample with individually selectable receptors."""
    scene = Scene(1420, 1140, "Vesicle in section")
    rng = Random(2718)
    scene.layer("paper", "ground", "Paper").rect(Box(0, 0, 1420, 1140), PAPER)
    _shell(scene.layer("shell", "node", "Outer membrane"), rng)
    _rim(scene.layer("rim", "node", "Lipid bilayer"), rng)
    _lumen(scene.layer("lumen", "node", "Lumen"), rng)
    _strand(scene.layer("rna", "node", "RNA strand"))
    for i, angle in enumerate((-2.38, -1.02, 0.16, 1.33, 2.86)):
        _protein(
            scene.layer(f"receptor-{i + 1}", "node", f"Receptor {i + 1}"),
            rng,
            angle,
            "EB633D",
        )
    for layer in scene.layers:
        layer.frame = layer.bounds
    return scene
