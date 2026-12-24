"""Wing outlines, colour fields and venation for the Morpho plate."""

from __future__ import annotations

from collections.abc import Iterator
from math import cos, dist, hypot, sin, tau
from random import Random

from harness.graph import Command
from harness.scene import Layer, line_ops, mix, read_path

Point = tuple[float, float]
_FORE_COBALT = "1057D4"
_HIND_COBALT = "124AC8"

# The costa, the scalloped termen and the trailing edge are continuous cubics.
# Coordinates start at the animal's axis and run outwards on either side.
_FORE = (
    "M16 477 C42 421 128 355 203 307 C318 234 428 183 522 165 "
    "C561 157 607 154 611 184 C615 202 603 229 594 246 "
    "C584 266 576 289 578 303 C567 322 562 347 565 365 "
    "C553 383 553 413 553 428 C541 445 539 472 531 489 "
    "C517 499 511 530 496 544 C480 551 468 575 450 580 "
    "C434 580 417 596 400 596 C388 602 367 601 350 598 "
    "C248 581 175 556 104 541 C69 534 35 531 17 515 C13 505 13 488 16 477 Z"
)
_HIND = (
    "M18 523 C139 463 312 450 417 519 C468 553 487 598 484 637 "
    "C491 666 472 686 475 705 C468 731 444 748 446 769 "
    "C431 795 405 803 402 826 C380 845 348 856 341 878 "
    "C318 894 279 899 270 920 C241 931 205 926 188 945 "
    "C155 943 129 960 106 951 C81 943 73 939 64 918 "
    "C42 878 49 844 39 800 C28 754 13 695 15 650 "
    "C17 599 12 555 18 523 Z"
)
_FORE_BLUE = (
    "M22 479 C82 407 141 368 227 311 C287 272 389 222 443 224 "
    "C467 226 473 242 478 252 C481 269 504 267 509 293 "
    "C509 311 526 322 528 342 C519 362 533 395 523 410 "
    "C510 426 517 455 501 473 C484 480 482 519 462 526 "
    "C447 530 438 553 420 559 C394 558 384 584 350 584 "
    "C252 572 147 543 95 533 C63 527 41 521 23 511 C19 501 18 491 22 479 Z"
)
_HIND_BLUE = (
    "M26 531 C131 478 309 470 401 529 C451 558 462 594 458 631 "
    "C461 656 445 678 443 692 C420 714 422 733 410 746 "
    "C383 759 385 786 365 799 C340 803 323 836 306 846 "
    "C274 846 261 880 236 886 C210 876 181 910 159 911 "
    "C134 901 105 924 89 910 C57 870 63 754 27 678 "
    "C26 630 20 561 26 531 Z"
)


def _wash(layer: Layer, fore: bool, side: int) -> None:
    field = read_path(_FORE_BLUE if fore else _HIND_BLUE)
    if fore:
        cx, cy = 198 + 11 * side, 426 + 10 * side
        colors = (
            "13204B",
            "19338F",
            "183FC0",
            _FORE_COBALT,
            "086CE2",
            "077FE8",
            "0694EF",
            "14A1F0",
            "27B3F4",
        )
    else:
        cx, cy = 228 - 14 * side, 691 - 9 * side
        colors = (
            "121B44",
            "182883",
            "1C37AC",
            _HIND_COBALT,
            "045ADC",
            "076EDC",
            "0985E9",
            "1694EC",
            "21A1EC",
        )

    def pool(x: float, y: float, t: float) -> Point:
        u, v = x - cx, y - cy
        if fore:
            return x - t * 0.86 * u, y - t * (0.91 * v + 0.055 * u)
        return x - t * 0.89 * u, y - t * (0.90 * v - 0.04 * u)

    for i in range(64):
        t = (i / 64) ** 1.34
        ops = [(op[0], *(pool(x, y, t) for x, y in op[1:])) for op in field]
        j, k = divmod(i, 8)
        layer.path("Structural blue", ops, mix(colors[j], colors[j + 1], k / 8))

    if fore:
        light = (
            "M46 482 C111 415 240 320 389 269 C439 243 506 284 487 340 "
            "C417 412 382 493 291 505 C244 521 75 523 46 482 Z"
        )
        center = (254 - 26 * side, 405 + 10 * side)
    else:
        light = (
            "M67 570 C170 579 336 592 431 647 C451 698 380 768 304 821 "
            "C245 856 134 841 104 767 C76 705 55 628 67 570 Z"
        )
        center = (203 + 17 * side, 739 + 14 * side)
    _glaze(layer, light, center, "59F2EF", 0.052 if side < 0 else 0.038)
    if fore:
        _glaze(
            layer,
            "M115 428 C157 394 314 261 428 262 C474 273 403 336 334 367 "
            "C262 410 176 471 115 428 Z",
            (319 + 34 * side, 334 - 12 * side),
            "94FFFB",
            0.032,
        )
    else:
        _glaze(
            layer,
            "M115 650 C198 611 403 666 409 712 C375 757 216 809 132 813 "
            "C111 769 96 687 115 650 Z",
            (266 - 28 * side, 716 + 2 * side),
            "61D3FA",
            0.029,
        )


def _glaze(
    layer: Layer,
    path: str,
    center: Point,
    color: str,
    strength: float,
    basal: bool = False,
) -> None:
    """Overlapping, translucent printer's washes leave the blue optically active."""
    contour = read_path(path)
    cx, cy = center
    count = 29 if basal else 11
    for i in range(count):
        t = (i + 0.4) / (count + 1)
        field = [
            (op[0], *((x + t * (cx - x), y + t * (cy - y)) for x, y in op[1:]))
            for op in contour
        ]
        alpha = strength * (0.04 + 0.84 * t) if basal else strength * (1.4 - 0.52 * t)
        layer.path(
            "Basal wash" if basal else "Iridescent glaze", field, color, opacity=alpha
        )


def _shade(layer: Layer, fore: bool) -> None:
    """Deep scales at the wing bases and below the overlapping forewings."""
    if fore:
        hinge = (
            "M20 481 C76 430 155 365 224 333 C302 300 324 353 268 400 "
            "C215 444 250 487 229 548 C176 542 82 528 23 508 C18 495 19 487 20 481 Z"
        )
        origin = (23, 485)
    else:
        hinge = (
            "M20 533 C118 542 396 579 418 626 C357 648 267 656 207 646 "
            "C132 641 117 695 84 833 C48 819 43 756 26 684 C21 602 17 556 20 533 Z"
        )
        origin = (22, 549)
        # Converge the lower limit of the shadow towards the costal margin.
        contour = read_path(
            "M33 526 C145 491 353 505 407 544 C439 558 464 602 469 637 "
            "C430 691 349 678 275 666 C188 650 102 642 43 599 C28 557 25 544 33 526 Z"
        )
        for i in range(14):
            t = i / 14
            shadow = [
                (op[0], *((x, y - (y - 510 - 0.155 * x) * t) for x, y in op[1:]))
                for op in contour
            ]
            layer.path("Costal shadow", shadow, "111331", opacity=0.015 + 0.102 * t)
    _glaze(layer, hinge, origin, "0A1437", 0.152, basal=True)


# Each segment starts at a junction. The last pair is the width at either end.
# The lightly drawn discocellulars close the cell without looking like spokes.
_FORE_VEINS = (
    ((24, 465, 152, 343, 307, 257, 453, 185), 5.4, 1.1),
    ((20, 476, 114, 403, 187, 351, 265, 322), 5.6, 3.7),
    ((265, 322, 311, 295, 438, 196, 551, 162), 2.3, 1.1),
    ((265, 322, 285, 315, 305, 309, 332, 305), 3.7, 3.3),
    ((332, 305, 367, 294, 392, 278, 421, 267), 2.9, 2.2),
    ((421, 267, 483, 234, 535, 186, 590, 164), 1.8, 0.85),
    ((421, 267, 446, 259, 468, 255, 493, 247), 2.2, 1.8),
    ((493, 247, 527, 229, 561, 212, 610, 201), 1.5, 0.88),
    ((493, 247, 528, 238, 568, 243, 594, 246), 1.75, 1.28),
    ((332, 305, 393, 313, 489, 283, 578, 303), 2.5, 1.58),
    ((332, 305, 326, 317, 321, 333, 334, 349), 1.55, 1.06),
    ((334, 349, 317, 351, 326, 375, 306, 385), 1.06, 1.5),
    ((334, 349, 410, 344, 492, 350, 565, 365), 2.1, 1.65),
    ((306, 385, 363, 375, 481, 400, 553, 428), 2.66, 1.9),
    ((22, 481, 57, 469, 106, 454, 149, 443), 5.6, 4.5),
    ((149, 443, 185, 433, 225, 417, 249, 407), 4.5, 3.8),
    ((249, 407, 270, 399, 290, 391, 306, 385), 3.8, 2.75),
    ((249, 407, 335, 397, 402, 452, 531, 489), 3.7, 1.7),
    ((149, 443, 247, 448, 356, 494, 496, 544), 3.65, 1.85),
    ((21, 496, 186, 510, 312, 542, 450, 580), 4.8, 1.72),
)
_HIND_VEINS = (
    ((23, 537, 189, 541, 380, 615, 484, 637), 3.9, 1.9),
    ((21, 541, 112, 573, 184, 609, 236, 646), 5.0, 3.2),
    ((236, 646, 298, 674, 389, 670, 475, 705), 3.0, 1.68),
    ((236, 646, 233, 661, 249, 656, 244, 674), 1.2, 1.68),
    ((244, 674, 221, 675, 211, 698, 190, 702), 1.68, 1.44),
    ((244, 674, 278, 708, 385, 726, 446, 769), 2.85, 1.62),
    ((190, 702, 261, 712, 338, 782, 402, 826), 2.7, 1.5),
    ((21, 548, 47, 565, 78, 596, 109, 630), 5.8, 4.32),
    ((109, 630, 121, 644, 138, 661, 154, 674), 4.32, 3.94),
    ((154, 674, 169, 686, 180, 695, 190, 702), 3.94, 3.13),
    ((154, 674, 215, 729, 291, 830, 341, 878), 3.4, 1.89),
    ((109, 630, 168, 711, 226, 860, 270, 920), 3.8, 1.9),
    ((25, 563, 88, 687, 128, 840, 188, 945), 4.4, 1.7),
    ((23, 588, 57, 707, 76, 877, 106, 951), 2.6, 1.31),
)
# Intervein folds carry a diffuse reflection on one side of the crease.
_FORE_FOLDS = (
    (220, 320, 311, 272, 398, 231, 479, 202),
    (330, 310, 426, 278, 487, 252, 531, 251),
    (315, 329, 390, 341, 487, 292, 549, 324),
    (317, 365, 404, 360, 465, 370, 545, 395),
    (302, 397, 374, 395, 457, 432, 523, 456),
    (175, 442, 257, 420, 402, 480, 497, 510),
    (75, 484, 172, 457, 332, 509, 459, 554),
    (46, 506, 179, 520, 280, 551, 403, 582),
)
_HIND_FOLDS = (
    (145, 596, 254, 610, 342, 635, 466, 668),
    (226, 658, 306, 698, 385, 684, 451, 734),
    (217, 689, 279, 713, 362, 756, 413, 788),
    (197, 720, 244, 737, 330, 813, 371, 843),
    (138, 678, 197, 751, 239, 837, 302, 886),
    (91, 649, 149, 726, 167, 854, 227, 912),
    (59, 657, 95, 749, 115, 879, 144, 932),
)


def _ribbon(
    curve: tuple[float, ...],
    width: float,
    tip: float,
    offset: float = 0,
    swell: float = 0,
) -> list[Command]:
    """Two offset cubics describe a tapered pen stroke or a broad, soft fold."""
    points = tuple(zip(curve[::2], curve[1::2]))
    left, right = [], []
    for i, (x, y) in enumerate(points):
        x1, y1 = points[max(i - 1, 0)]
        x2, y2 = points[min(i + 1, 3)]
        length = hypot(x2 - x1, y2 - y1)
        u, v = (y1 - y2) / length, (x2 - x1) / length
        w = (width + (tip - width) * i / 3) / 2
        shift = offset if w or i in {1, 2} else 0
        if i == 1 or i == 2:
            w += swell
        left.append((x + u * (shift + w), y + v * (shift + w)))
        right.append((x + u * (shift - w), y + v * (shift - w)))
    return [
        ("M", left[0]),
        ("C", *left[1:]),
        ("L", right[3]),
        ("C", *right[2::-1]),
        ("Z",),
    ]


def _veins(layer: Layer, fore: bool, side: int) -> None:
    folds = _FORE_FOLDS if fore else _HIND_FOLDS
    veins = _FORE_VEINS if fore else _HIND_VEINS
    for width, alpha in ((21, 0.075), (6.4, 0.097)):
        shadow, gleam = [], []
        for i, curve in enumerate(folds):
            shift = (0.9 + 0.2 * sin(i * 2.7 + side)) * (1 if fore else -1)
            shadow.extend(_ribbon(curve, 0, 0, 0, width * 0.59))
            gleam.extend(_ribbon(curve, 0, 0, shift * (width / 2 + 2), width * 0.5))
        layer.path("Satin folds", shadow, "092B79", opacity=alpha)
        layer.path("Reflected light", gleam, "8AFBFF", opacity=alpha)
    shadow, raised, light = [], [], []
    for curve, width, tip in veins:
        shadow.extend(_ribbon(curve, width * 1.8, tip * 1.65, 0.62, 1.8))
        raised.extend(_ribbon(curve, width * 0.54, tip * 0.36, -1.64, 0.71))
        if width > 2:
            light.extend(_ribbon(curve, width * 0.19, tip * 0.16, -0.57))
    layer.path("Vein shadows", shadow, "131542", opacity=0.31)
    layer.path("Raised veins", raised, "ADF4E5", opacity=0.22)
    # Separate the main ribs. PowerPoint's even-odd fill would otherwise punch
    # small holes where two branches of the same compound path meet.
    for curve, width, tip in veins:
        layer.path("Vein", _ribbon(curve, width, tip), "121A28")
    layer.path("Vein ridges", light, "425B70")


def _sample(
    path: list[Command], spacing: float
) -> Iterator[tuple[int, float, float, float, float, float]]:
    """Sample the tangent to each Bézier arc, in outline order."""
    if not path or path[0][0] != "M":
        raise ValueError("An outline must start with a move.")
    start = path[0][1]
    for i, op in enumerate(path[1:]):
        if op[0] != "C":
            continue
        a, b, end = op[1:]
        count = max(1, round((dist(start, a) + dist(a, b) + dist(b, end)) / spacing))
        for j in range(count):
            t = (j + 0.5) / count
            s = 1 - t
            x, y = (
                p0 * s**3 + 3 * p1 * s * s * t + 3 * p2 * s * t * t + p3 * t**3
                for p0, p1, p2, p3 in zip(start, a, b, end)
            )
            dx, dy = (
                (p1 - p0) * s * s + 2 * (p2 - p1) * t * s + (p3 - p2) * t * t
                for p0, p1, p2, p3 in zip(start, a, b, end)
            )
            size = hypot(dx, dy)
            yield i, t, x, y, dx / size, dy / size
        start = end


def _direction(x: float, y: float, fore: bool) -> Point:
    # The forewing veins sweep up from the hinge, then run almost horizontally.
    u, v = (
        (x - 11, (y - 468) * (1 - 0.00078 * x) + 0.077 * x)
        if fore
        else (x - 14, y - 530)
    )
    size = hypot(u, v) or 1
    return u / size, v / size


def _scales(layer: Layer, outline: list[Command], fore: bool, rng: Random) -> None:
    """Lay fine, broken strokes over the wing, following its local growth direction."""
    dots = [[], [], [], []]
    rim = [(x, y) for _, _, x, y, _, _ in _sample(outline, 7)]
    edges = list(zip(rim, rim[1:] + rim[:1]))
    top = min(p[1] for p in rim)
    y = top + 6
    bottom = max(p[1] for p in rim) - 6
    while y < bottom:
        crossings = sorted(
            x1 + (x2 - x1) * (y - y1) / (y2 - y1)
            for (x1, y1), (x2, y2) in edges
            if (y1 > y) != (y2 > y)
        )
        for start, end in zip(crossings[::2], crossings[1::2]):
            x = start + rng.uniform(5, 15)
            while x < end - 6:
                h = y + rng.uniform(-2.4, 2.4)
                u, v = _direction(x, h, fore)
                # Vary the tilt and the incidence of pale scales together in ripples.
                wave = (
                    sin(x * 0.053 + h * 0.042)
                    + 0.54 * sin(x * 0.094 - h * 0.074)
                    + 0.33 * sin(h * 0.39)
                )
                tilt = wave * 0.089 + rng.uniform(-0.16, 0.16)
                scale = 0.55 + rng.random() ** 2.5 * 4.8
                chosen = rng.random() + wave * 0.075
                k = 0 if chosen < 0.43 else 1 if chosen < 0.79 else 2
                if rng.random() < 0.07:
                    k = 3
                    scale = rng.uniform(6, 17)
                scale = min(scale, x - start - 1, (h - top) * 0.68)
                if scale > 0.4:
                    dots[k].extend(
                        [
                            ("M", (x, h)),
                            (
                                "L",
                                (
                                    x - scale * (u - tilt * v),
                                    h - scale * (v + tilt * u),
                                ),
                            ),
                        ]
                    )
                x += rng.uniform(3.3, 13.2)
        y += rng.uniform(2.9, 5.3)
    for ops, (color, weight, alpha) in zip(
        dots,
        (
            ("0B1126", 0.89, 0.33),
            ("A5E8FA", 1.01, 0.26),
            ("EFFDEE", 0.74, 0.38),
            ("0F234C", 0.51, 0.36),
        ),
    ):
        layer.path("Scale striae", ops, stroke=color, width=weight, opacity=alpha)


def _boundary(layer: Layer, fore: bool, rng: Random) -> None:
    """Scatter indigo scales across the join between the blue field and dark border."""
    grain = [[], [], [], []]
    for _, _, x, y, dx, dy in _sample(
        read_path(_FORE_BLUE if fore else _HIND_BLUE), 1.23
    ):
        u, v = _direction(x, y, fore)
        if u * dy - v * dx < 0:
            u, v = -u, -v
        size = 1 + abs(
            1.8 * sin(0.091 * x + 0.09 * y) + 1.3 * sin(0.11 * x - 0.033 * y)
        )
        length = rng.uniform(0.64, 4.52) * size
        k = rng.choice([0, 0, 1, 2, 2, 3])
        if x < 40:
            continue
        d = (0.27 if k < 2 else 0.65) + rng.uniform(-0.14, 0.22)
        grain[k].extend(
            [
                ("M", (x - u * length * (1 - d), y - v * length * (1 - d))),
                ("L", (x + u * length * d, y + v * length * d)),
            ]
        )
    for ops, (color, weight) in zip(
        grain, (("151B31", 1.23), ("171730", 0.71), ("163071", 1.09), ("25578F", 0.64))
    ):
        layer.path("Indigo dusting", ops, stroke=color, width=weight)


def _etch(layer: Layer, fore: bool, rng: Random) -> None:
    """Short, broken parallel lines model the ridges under grazing light."""
    ink, azure, pale = [], [], []
    for curve, width, tip in _FORE_VEINS if fore else _HIND_VEINS:
        points = tuple(zip(curve[::2], curve[1::2]))
        path: list[Command] = [("M", points[0]), ("C", points[1], points[2], points[3])]
        for _, t, x, y, dx, dy in _sample(path, 2.63):
            if t < 0.055 or t > 0.94:
                continue
            thick = width + (tip - width) * t
            side = rng.choice((-1, 1))
            offset = side * (thick * 0.51 + rng.random() ** 2 * 6.4)
            xx, yy = x - offset * dy, y + offset * dx
            length = min(rng.uniform(1.3, 12.3), dist((x, y), points[-1]) * 0.69)
            drift = rng.uniform(-0.23, 1.26) * side
            bucket = (
                rng.choice((ink, ink, azure))
                if side > 0
                else rng.choice((ink, pale, azure, pale))
            )
            bucket.extend(
                [
                    ("M", (xx, yy)),
                    (
                        "L",
                        (xx + length * dx - drift * dy, yy + length * dy + drift * dx),
                    ),
                ]
            )
    # Carry the field's cobalt midtone into the hatchwork. Studio uses it as
    # the pigment reference when the whole wing is selected for a colour edit.
    cobalt = _FORE_COBALT if fore else _HIND_COBALT
    for marks, color, width, alpha in (
        (ink, "111933", 0.50, 1),
        (azure, cobalt, 0.55, 1),
        (pale, "BAEFEB", 0.66, 0.43),
    ):
        layer.path("Vein hatching", marks, stroke=color, width=width, opacity=alpha)


def _basal_hairs(layer: Layer, fore: bool, rng: Random) -> None:
    """Fan out fine, tapered scales from the hinges and along the anal margin."""
    hairs = [[], [], [], []]
    for _ in range(236):
        q = rng.random()
        x = rng.uniform(23, 44)
        y = 468 + 40 * q if fore else 541 + 41 * q
        length = rng.uniform(14, 103) * (0.67 + 0.3 * sin(q * 3.1))
        a = -0.61 + 0.91 * q if fore else 0.28 + 1.03 * q
        u, v = cos(a), sin(a)
        bend = rng.uniform(-0.14, 0.12)
        offset = rng.uniform(0, 14)
        x += offset * u
        y += offset * v
        dx, dy = length * u, length * v
        c = (
            x,
            y,
            x + dx * 0.3 - dy * bend,
            y + dy * 0.28 + dx * bend,
            x + dx * 0.71,
            y + dy * 0.72,
            x + dx,
            y + dy,
        )
        k = rng.choice((0, 0, 0, 1, 1, 1, 2, 2, 3))
        hairs[k].extend(_ribbon(c, rng.uniform(0.37, 1.5), 0.07))
    if not fore:
        for _, _, x, y, u, v in _sample(read_path(_HIND), 1.08):
            if x > 58 or y < 658 or y > 900:
                continue
            size = rng.uniform(5, 17)
            drift = rng.uniform(-3, 1.81)
            w = rng.choice((0, 0, 0, 1, 2, 3))
            hairs[w].extend(
                _ribbon(
                    (
                        x - 4 * v,
                        y + 4 * u,
                        x - 3 * v,
                        y + 4,
                        x + drift,
                        y + size * 0.61,
                        x + drift - u * size,
                        y - v * size,
                    ),
                    rng.uniform(0.63, 1.4),
                    0.08,
                )
            )
    for ops, color in zip(hairs, ("0C111C", "122747", "1F3A65", "446782")):
        layer.path("Basal hairs", ops, color)


def _fringe(layer: Layer, outline: list[Command], fore: bool, rng: Random) -> None:
    """Slightly abraded fringe, with short pale intervals between vein ends."""
    bristles = [[], [], [], []]
    seam, contour = [], []
    for i, t, x, y, dx, dy in _sample(outline, 1.22):
        edge = 3 <= i <= 10 if fore else 2 <= i <= 9
        if edge:
            seam.append((x - dy * 4.2, y + dx * 4.2))
            if 0.13 < t < 0.92 and rng.random() < 0.69:
                distance = 6.8 + sin(t * tau * 0.5) * 3.7 + rng.uniform(-1.4, 1.6)
                xx, yy = x - dy * distance, y + dx * distance
                contour.extend(
                    [("M", (xx, yy)), ("L", (xx + 3 * dx + dy, yy + 3 * dy - dx))]
                )
        pale = edge and abs(t - 0.48 - 0.052 * sin(i * 4.5)) < 0.108 + rng.uniform(
            -0.03, 0.03
        )
        length = rng.uniform(1.6, 4.4) * (1.25 if edge else 0.62)
        lean = rng.uniform(-0.27, 0.4)
        k = (
            3
            if pale
            else rng.choice((0, 0, 0, 1, 1, 2) if edge else (0, 0, 1, 0, 1, 0))
        )
        bristles[k].extend(
            [
                ("M", (x - dy * length * 0.75, y + dx * length * 0.75)),
                (
                    "L",
                    (
                        x + (dy + lean * dx) * length * 0.42,
                        y - (dx - lean * dy) * length * 0.42,
                    ),
                ),
            ]
        )
    layer.line(seam[::3], "A48A71", 1.04, 0.55, name="Submarginal seam")
    layer.path("Submarginal scales", contour, stroke="615044", width=0.81)
    for ops, color, width in zip(
        bristles, ("1B161C", "665550", "99836D", "F1E0BA"), (1.2, 0.87, 0.71, 1.32)
    ):
        layer.path("Fringe", ops, stroke=color, width=width)


_APICAL_SPOTS = (
    (459, 211, 15.5, 6.4, -0.51),
    (505, 225, 11, 5.1, -0.64),
    (546, 231, 5.2, 3.4, -0.28),
    (553, 265, 11.7, 7.4, -0.27),
    (548, 328, 7.4, 6.0, -0.02),
    (539, 392, 5.5, 6.0, -0.07),
    (522, 453, 4.0, 4.8, 0.28),
    (492, 507, 3.7, 4.6, 0.42),
    (453, 552, 4.1, 3.1, 0.64),
    (402, 579, 2.7, 2.2, 0.28),
)
_HIND_SPOTS = (
    (465, 668, 3.8, 3.3, 0.34),
    (441, 728, 3.7, 4.5, 0.52),
    (405, 784, 5.3, 3.4, 0.62),
    (357, 837, 5.0, 3.6, 0.8),
    (297, 878, 4.8, 4.1, 0.98),
    (220, 912, 4.1, 3.7, 1.14),
    (142, 930, 3.9, 2.8, 1.32),
)


def _spots(layer: Layer, fore: bool, rng: Random) -> None:
    """Irregular, cream-coloured macules with loose scales at their edges."""
    specks, flecks = [], []
    for i, (x, y, w, h, a) in enumerate(_APICAL_SPOTS if fore else _HIND_SPOTS):
        x += rng.uniform(-1.25, 1.25)
        y += rng.uniform(-1.44, 1.44)
        w *= rng.uniform(0.85, 1.14)
        h *= rng.uniform(0.86, 1.08)
        u, v = cos(a), sin(a)

        def pos(t: float, r: float, center=(x, y), axes=(w, h), unit=(u, v)) -> Point:
            x, y = center
            w, h = axes
            u, v = unit
            p, q = w * r * cos(t), h * r * sin(t)
            return x + u * p - v * q, y + v * p + u * q

        opacity = 1.0 if fore else rng.uniform(0.61, 0.85)
        tone = "FFF3D5" if fore and i <= 3 else "F2E0BB"
        for size, color in (
            (1.58, "101116"),
            (1.15, "917A65"),
            (1, tone),
            (0.67, "FFFBE4"),
        ):
            points = [
                pos(tau * j / 17, size * rng.uniform(0.8, 1.14)) for j in range(17)
            ]
            layer.path(
                "Cream macule", line_ops(points, True, 0.64), color, opacity=opacity
            )
        for _ in range(round(4 * w)):
            xx, yy = pos(rng.random() * tau, rng.uniform(0.72, 1.97))
            length = rng.uniform(0.35, 2.3)
            bucket = specks if rng.random() > 0.37 else flecks
            bucket.extend([("M", (xx, yy)), ("L", (xx + u * length, yy + v * length))])
    for ops, color in ((specks, "F3DEAA"), (flecks, "231916")):
        layer.path(
            "Scattered chalk scales", ops, stroke=color, width=0.84, opacity=0.84
        )


def wing(layer: Layer, fore: bool, side: int) -> None:
    rng = Random((3163 if fore else 1399) + side)
    outline = read_path(_FORE if fore else _HIND)
    layer.path("Velvet margin", outline, "211F25", "18151A", 1.5)
    if fore:
        _glaze(
            layer,
            "M312 274 C409 214 551 148 590 182 C615 201 563 248 566 300 "
            "C540 329 459 337 312 274 Z",
            (533, 231),
            "503C34",
            0.041,
        )
    _wash(layer, fore, side)
    _shade(layer, fore)
    _veins(layer, fore, side)
    _boundary(layer, fore, rng)
    _scales(layer, outline, fore, rng)
    _etch(layer, fore, rng)
    _basal_hairs(layer, fore, rng)
    _spots(layer, fore, rng)
    _fringe(layer, outline, fore, rng)
