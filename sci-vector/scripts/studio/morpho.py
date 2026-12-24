"""An original dorsal study of a male Morpho, illustrative rather than measured."""

from __future__ import annotations

from math import hypot, sin, sqrt
from random import Random

from harness.graph import Command
from harness.scene import Box, Layer, Scene, ellipse_ops, mix, read_path

from .morpho_wings import _ribbon, _sample, wing
from .plate import PAPER


def _mount(layer: Layer, side: int = 1, height: float = 1.0) -> None:
    """Mount a drawing made relative to the midline, with slight left/right variation."""
    for mark in layer.marks:
        mark.ops = [
            (op[0], *((710 + side * x, 500 + height * (y - 500)) for x, y in op[1:]))
            for op in mark.ops
        ]
        b = mark.box
        mark.box = Box(
            710 + (b.x if side > 0 else -b.right),
            500 + height * (b.y - 500),
            b.w,
            height * b.h,
        )
    layer.frame = layer.bounds


def _hair(
    ops: list[Command], x: float, y: float, dx: float, dy: float, w: float, bend: float
) -> None:
    """One curved, tapering brush hair in a compound path."""
    size = hypot(dx, dy)
    u, v = -dy / size, dx / size

    def at(t: float, d: float):
        return x + t * dx + d * u, y + t * dy + d * v

    ops.extend(
        [
            ("M", at(0, -0.5 * w)),
            ("C", at(0.33, bend - 0.66 * w), at(0.68, bend - 0.27 * w), at(1, 0)),
            ("C", at(0.73, bend + 0.42 * w), at(0.35, bend + 0.61 * w), at(0, 0.5 * w)),
            ("Z",),
        ]
    )


def _antenna(layer: Layer, side: int) -> None:
    # Allow a little natural variation in the sweep, length and pitch of the clubs.
    x, y = 138 + side * 4, 215 + side * 6
    curve = (9, 437, 24, 357, 78 + side * 9, 253 + side * 5, x, y)
    layer.path("Flagellum", _ribbon(curve, 3.5, 1.85), "191517")
    layer.path("Outer ridge", _ribbon(curve, 0.79, 0.32, -0.48), "67544B")
    band, joints = [], []
    shaft: list[Command] = [("M", (9, 437)), ("C", (24, 357), curve[4:6], (x, y))]
    for _, t, xx, yy, dx, dy in _sample(shaft, 6.7):
        r = 1.8 - 0.81 * t
        band.extend(
            [("M", (xx - r * dy, yy + r * dx)), ("L", (xx + r * dy, yy - r * dx))]
        )
        joints.extend(
            [
                ("M", (xx - r * dy + dx, yy + r * dx + dy)),
                ("L", (xx + r * dy + dx, yy - r * dx + dy)),
            ]
        )
    layer.path("Flagellomere bands", band, stroke="A6835F", width=0.69)
    layer.path("Flagellomere joints", joints, stroke="110E13", width=0.86)
    length = hypot(x - curve[4], y - curve[5])
    u, v = (x - curve[4]) / length, (y - curve[5]) / length

    def tip(t: float, d: float):
        return x + u * t - v * d, y + v * t + u * d

    club = [
        ("M", tip(-4, -0.8)),
        ("C", tip(5, -1.2), tip(10, -4.7), tip(22, -3.5)),
        ("C", tip(31, -2.6), tip(30, 0.3), tip(24, 1.6)),
        ("C", tip(13, 4.2), tip(7, 2.3), tip(-4, 0.8)),
        ("Z",),
    ]
    layer.path("Club", club, "221B1A", "120F13", 0.75)
    layer.path(
        "Club highlight",
        [
            ("M", tip(1, -0.27)),
            ("C", tip(13, -3.3), tip(15, -3.6), tip(26, -1.9)),
            ("C", tip(17, -2.3), tip(10, -0.5), tip(1, -0.27)),
            ("Z",),
        ],
        "6F5744",
    )
    rings = []
    for i, w in enumerate((1.1, 1.5, 2.3, 2.8, 3, 3.2, 3.3, 3.1, 2.7, 2.15)):
        t = i * 2.44 + 2.5
        rings.extend(
            [
                ("M", tip(t, -w - 0.38)),
                (
                    "C",
                    tip(t + 1, -w * 0.6),
                    tip(t + 0.4, w * 0.8),
                    tip(t - 0.33, w - 0.8),
                ),
            ]
        )
    layer.path("Club rings", rings, stroke="BA996E", width=0.47, opacity=0.72)
    layer.line(
        [tip(24.5, -2.6), tip(27, -1.7), tip(27.9, -0.8)],
        "E0BD7D",
        0.8,
        smooth=1,
        name="Club tip",
    )
    layer.oval(10, 434, 3.3, 6.8, "292022", "120D13", 1.05, a=0.31, name="Scape")
    layer.oval(9.6, 432, 1.32, 3.4, "A98152", a=0.32, name="Scape glint")


def _head(layer: Layer, rng: Random) -> None:
    for s in (-1, 1):
        layer.path(
            "Labial palp",
            _ribbon((3 * s, 440, 6 * s, 433, 4 * s, 425, 7 * s, 416), 5.2, 1.3),
            "171418",
        )
        layer.line(
            [(4 * s, 433), (4.1 * s, 426), (6.2 * s, 419)],
            "BEA97A",
            0.79,
            name="Palp ridge",
        )
    layer.path(
        "Head capsule",
        read_path(
            "M-19 443 Q-16 427 0 428 Q18 428 20 442 L17 459 "
            "Q13 468 0 469 Q-17 467 -18 459 Z"
        ),
        "17171C",
        "0B1017",
        1.8,
    )
    for s in (-1, 1):
        x = s * 17.1
        layer.oval(
            x, 447, 8.6, 13.7, "171416", "0D0D12", 1.3, a=-s * 0.19, name="Compound eye"
        )
        for i in range(7):
            t = i / 7
            layer.oval(
                x - t * 2,
                446 - t * 4,
                7.05 * (1 - 0.74 * t),
                11.3 * (1 - 0.72 * t),
                mix("20181A", "67544A", t),
                a=-s * 0.19,
                name="Eye facets",
            )
        facets = []
        for j in range(-5, 6):
            for i in range(-4, 5):
                u, v = i * 1.64 + 0.86 * (j % 2), j * 1.74
                if u * u / 45 + v * v / 115 < 1:
                    facets.extend(ellipse_ops(x + u, 446 + v, 0.36, 0.46))
        layer.path("Ommatidia", facets, "BCA57A", opacity=0.52)
        layer.oval(x - 2.4, 440.8, 1.85, 3.32, "D6D1AD", a=0.51, name="Catchlight")
        layer.oval(x - 3.1, 441, 0.82, 1.75, "FFFFEE", a=0.51, name="Catchlight")
        layer.oval(x + 1.5, 444, 0.64, 1.15, "E2E6C7", name="Corneal reflection")
        layer.oval(
            8 * s, 437, 3.3, 4.1, "EEE2BE", a=0.33 * s, name="Pale frontal scales"
        )
        layer.oval(13.8 * s, 460, 2.7, 1.9, "EEDBBA", name="Pale cheek scales")
    brows = [[], [], [], []]
    for _ in range(148):
        x = rng.uniform(-10.7, 10.7)
        y = rng.uniform(434, 462)
        k = rng.choice((0, 1, 2, 3) if abs(x) < 6 and y > 447 else (0, 0, 0, 1, 1, 2))
        _hair(
            brows[k],
            x,
            y,
            x * rng.uniform(0.16, 0.39),
            rng.uniform(-8, -3.1),
            rng.uniform(0.54, 1.54),
            rng.uniform(-0.91, 0.91),
        )
    for ops, color in zip(brows, ("0E1119", "243442", "608191", "93D5DC")):
        layer.path("Facial scales", ops, color)


def _thorax(layer: Layer, rng: Random) -> None:
    layer.path(
        "Thoracic shield",
        read_path(
            "M-15 456 C-32 460 -33 475 -32 490 C-42 515 -30 548 -26 559 "
            "C-21 572 -9 582 -1 586 C11 583 23 570 26 553 C30 539 40 512 32 490 "
            "C33 468 26 460 14 457 C6 453 -2 453 -15 456 Z"
        ),
        "13141B",
        "0C1119",
        2.1,
    )
    for s in (-1, 1):
        layer.path(
            "Tegula",
            [
                ("M", (s * 12, 468)),
                ("C", (s * 36, 451), (s * 39, 485), (s * 21, 520)),
                ("C", (s * 22, 499), (s * 17, 480), (s * 12, 468)),
                ("Z",),
            ],
            "25364A",
            "12151B",
            1.3,
        )
        layer.oval(21 * s, 473, 5.3, 11.7, "475A6B", a=-s * 0.44, name="Shoulder sheen")
        layer.oval(21 * s, 467.5, 3.6, 4.45, "DECAA4", a=-s * 0.36, name="Collar spot")
    layer.oval(-1, 510, 19, 48, "172F42", name="Mesonotum")
    layer.oval(-4, 514, 11, 37, "194767", name="Dorsal sheen")
    # Dark guard hairs, iridescent scales and a few warm strays at the shoulders.
    fur = [[], [], [], [], [], [], []]
    for _ in range(990):
        y = rng.uniform(464, 570)
        radius = 30 * sqrt(1 - ((y - 511) / 69) ** 2)
        x = rng.uniform(-radius, radius)
        flank = abs(x) / radius
        length = rng.uniform(4, 14) * (1 + flank * 0.55)
        dx = (x / radius) * length * (1 if y < 529 else 0.5) + rng.uniform(-2, 2)
        dy = length * (1.0 - 0.4 * flank)
        if y < 490 and flank > 0.49:
            dy *= 0.42
        light = 1 - abs(x + 3.8) / 24 + 0.15 * sin(y * 0.135)
        if y > 550:
            light -= 0.31
        k = max(0, min(5, round(3.2 * light + rng.uniform(-1.85, 1.82))))
        if flank > 0.76 and rng.random() < 0.12:
            k = 6
        _hair(fur[k], x, y, dx, dy, rng.uniform(0.42, 1.75), rng.uniform(-2.2, 2.2))
    for ops, color in zip(
        fur, ("0D111B", "142331", "1C3F5A", "155A82", "358FB0", "89CED0", "927B5E")
    ):
        layer.path("Thoracic pile", ops, color)
    collar = []
    for _ in range(68):
        x = rng.uniform(-20, 20)
        y = rng.uniform(461, 470) + abs(x) * 0.17
        _hair(
            collar,
            x,
            y,
            x * 0.25,
            rng.uniform(2.6, 6.4),
            rng.uniform(0.57, 1.28),
            -0.42,
        )
    layer.path("Collar scales", collar, "45657A")


def _abdomen(layer: Layer, rng: Random) -> None:
    layer.path(
        "Abdominal contour",
        read_path(
            "M-17 551 C-27 575 -19 690 -14 724 C-13 744 -10 761 0 767 "
            "C9 764 14 745 14 721 C20 662 27 578 17 552 Z"
        ),
        "14141B",
        "101219",
        1.45,
    )
    joints = (
        (555, 16),
        (582, 21),
        (608, 20.8),
        (634, 19.5),
        (658, 18.5),
        (682, 17.3),
        (704, 15.7),
        (724, 13.9),
        (741, 11.8),
        (755, 8.1),
        (764, 2.3),
    )
    hairs = [[], [], [], []]
    for i in reversed(range(len(joints) - 1)):
        y, w = joints[i]
        end, r = joints[i + 1]
        for j, color in enumerate(("10121A", "232530", "19354D", "214B65", "2A5974")):
            t = j / 5
            left, right = -w + t * (w - 4), w - t * (w + 4)
            a, b = -r + t * (r - 3), r - t * (r + 3)
            yy = end - 2 - t * 4
            arc = [
                ("M", (left, y - 3)),
                ("C", (left - 1, y + 6), (a - 1, yy - 4), (a, yy)),
                ("C", (0.66 * a, yy + 5), (0.7 * b, yy + 6), (b, yy)),
                ("C", (b + 1, yy - 5), (right + 1, y + 5), (right, y - 3)),
                ("C", (right * 0.6, y - 7), (left * 0.8, y - 6), (left, y - 3)),
                ("Z",),
            ]
            layer.path(f"Tergite {i + 1}", arc, color)
        layer.path(
            "Joint",
            [
                ("M", (-r + 1, end - 3)),
                ("C", (-r * 0.61, end + 1), (r * 0.56, end + 1), (r - 1, end - 3)),
            ],
            stroke="8E795B",
            width=0.76,
            opacity=0.8,
        )
        if i < 8:
            for sign in (-1, 1):
                layer.oval(
                    sign * (r - 2.9),
                    end - 5.6,
                    1.1,
                    1.85,
                    "DFC894",
                    a=sign * 0.44,
                    name="Lateral scales",
                )
        for _ in range(round(2.7 * w)):
            x = rng.uniform(-r, r)
            light = 1 - abs(x + 3) / (w + 0.5)
            k = max(0, min(3, round(light * 2 + rng.uniform(-1.11, 0.99))))
            _hair(
                hairs[k],
                x,
                rng.uniform(y, end - 2),
                x * 0.13 + rng.uniform(-1, 1),
                rng.uniform(2.7, 8),
                rng.uniform(0.41, 1.21),
                -0.4,
            )
    for ops, color in zip(hairs, ("16131A", "152730", "2A4966", "5590A8")):
        layer.path("Abdominal setae", ops, color)


def specimen() -> Scene:
    """A text-free study. Each wing retains its full contour when moved on its own."""
    scene = Scene(1420, 1140, "Blue morpho")
    scene.layer("paper", "ground", "Paper").rect(Box(0, 0, 1420, 1140), PAPER)
    for part, heights in (("hindwing", (0.994, 1.003)), ("forewing", (1.012, 0.994))):
        for side, label, height in zip((-1, 1), ("Left", "Right"), heights):
            layer = scene.layer(f"{part}-{label.lower()}", "node", f"{label} {part}")
            wing(layer, part == "forewing", side)
            _mount(layer, side, height)
    for side, label in ((-1, "Left"), (1, "Right")):
        layer = scene.layer(f"antenna-{label.lower()}", "node", f"{label} antenna")
        _antenna(layer, side)
        _mount(layer, side)
    for name, draw, seed in (
        ("Abdomen", _abdomen, 1863),
        ("Thorax", _thorax, 1862),
        ("Head", _head, 1860),
    ):
        layer = scene.layer(name.lower(), "node", name)
        draw(layer, Random(seed))
        _mount(layer)
    return scene
