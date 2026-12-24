"""One ideal orbit, two equal intervals of time. No external art or data."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sci-vector/scripts"))

from harness.scene import Box, Scene, line_ops, mix
from motion import Caption, Keyframe, Timeline, animate

W, H = 1440, 850
CX, CY = 720.0, 451.0
A, E = 395.0, 0.6
B = A * math.sqrt(1 - E**2)
SUN = (CX - A * E, CY)
NEAR, FAR = "FFAC79", "66DFD2"
INK, PALE = "F4F6F3", "A4BFCC"
N = 20


def orbit(m):
    """Solve M = u - e sin(u). Increasing M is uniform in time."""
    u = m
    for _ in range(8):
        u -= (u - E * math.sin(u) - m) / (1 - E * math.cos(u))
    return CX - A * math.cos(u), CY - B * math.sin(u)


def moment(index):
    return round(1.2 + 0.3 * index, 3)


def ground(scene):
    sky = scene.layer("ground", "background", "Sky")
    sky.rect(Box(0, 0, W, H), "091C2D")
    rng = random.Random(520)
    for _ in range(150):
        x, y = rng.uniform(16, W - 16), rng.uniform(115, H - 85)
        if (x < 250 or x > 1190) and 310 < y < 565:
            continue
        r = rng.choice([0.65, 0.9, 1.2, 1.6])
        sky.oval(
            x, y, r, r, "EAF5FA", opacity=rng.uniform(0.17, 0.48), name="Starlight"
        )
    for x, y in [
        (172, 232),
        (1302, 625),
        (939, 603),
        (750, 305),
        (284, 699),
        (1178, 172),
    ]:
        sky.path(
            "Star",
            line_ops(
                [
                    (x - 6, y),
                    (x - 1, y - 1),
                    (x, y - 8),
                    (x + 1, y - 1),
                    (x + 6, y),
                    (x + 1, y + 1),
                    (x, y + 8),
                    (x - 1, y + 1),
                ],
                True,
            ),
            "A9D2DF",
            opacity=0.55,
        )
    orbit_layer = scene.layer("orbit", "guide", "One Keplerian orbit")
    orbit_layer.oval(CX, CY, A, B, None, "7293A4", 2, name="Ellipse")
    for i in range(32):
        x, y = orbit(math.tau * i / 32)
        orbit_layer.oval(x, y, 3.1, 3.1, "CBDADE", name="Equal time mark")


def sun(scene):
    layer = scene.layer("sun", "node", "Sun at one focus")
    x, y = SUN
    for i in range(16):
        r = 101 - i * 4
        layer.oval(x, y, r, r, "FF992F", opacity=0.009 + 0.004 * i, name="Corona")
    for i in range(30):
        angle = i * math.tau / 30
        length = (56 if i % 5 else 67) + 4 * math.sin(7 * angle)
        points = [
            (x + d * math.cos(angle), y + d * math.sin(angle)) for d in (46, length)
        ]
        layer.line(points, "FFD684", 1.7, 0.7, name="Ray")
    for i in range(15):
        radius = 39 - 2.2 * i
        layer.oval(
            x - i * 0.78,
            y - i * 0.94,
            radius,
            radius,
            mix("F89C43", "FFF5AC", (i / 14) ** 0.57),
            name="Photosphere",
        )
    rng = random.Random(438)
    for _ in range(55):
        angle, r = rng.uniform(0, math.tau), 35 * math.sqrt(rng.random())
        layer.oval(
            x + r * math.cos(angle),
            y + r * math.sin(angle),
            rng.uniform(0.6, 2.9),
            rng.uniform(0.4, 1.8),
            rng.choice(["FFF8C2", "D66A18"]),
            opacity=0.34,
            a=angle,
            name="Granule",
        )
    layer.text("Sun", x + 41, y + 93, 26, "FFE199", True)


def planet(scene, key, at, color):
    """Orient the lit hemisphere toward the Sun, then rotate it with the radius."""
    x, y = at
    layer = scene.layer(key, "node", "Planet")
    theta = math.atan2(SUN[1] - y, SUN[0] - x)
    layer.oval(x, y, 29, 29, color, opacity=0.12, name="Halo")
    layer.oval(x, y, 23, 23, "0B2334", color, 2, name="Marker")
    layer.oval(x, y, 16, 16, "28557A", name="Night")
    points = [
        (
            x + 16 * math.cos(theta + i * math.pi / 24),
            y + 16 * math.sin(theta + i * math.pi / 24),
        )
        for i in range(-12, 13)
    ]
    layer.path("Sunlit hemisphere", line_ops(points, True), "C3F4F6")
    layer.oval(x, y, 16, 16, None, "96CBDC", 1.4, name="Atmosphere")


def sweep(scene, tracks, pivots, key, phase, color):
    """Trace equal increments in mean anomaly. The initial radial line stays fixed."""

    def point(index):
        return orbit(phase + (index / N - 0.5) * math.tau / 8)

    first = point(0)
    radius = math.dist(SUN, first)
    bearing = math.atan2(first[1] - SUN[1], first[0] - SUN[0])
    for i in range(N):
        arc = [point(i + j / 4) for j in range(5)]
        layer = scene.layer(
            f"sector-{key}-{i + 1}", "area", f"Swept sector {key.upper()}"
        )
        layer.path("Area", line_ops([SUN, *arc], True), mix("091C2D", color, 0.34))
        layer.line([SUN, arc[0]], color, 1.2, 0.32, name="Time division")
        layer.line(arc, color, 5.2, name="Traversed arc")
        tracks[layer.id] = [
            Keyframe(t=0, opacity=0),
            Keyframe(t=moment(i)),
            Keyframe(t=moment(i + 1), opacity=1),
        ]
    guides = scene.layer(f"reference-{key}", "guide", "Start of interval")
    guides.line([SUN, first], color, 1.8, 0.82, name="Initial radius")
    guides.oval(*first, 6, 6, "091C2D", color, 2.6, name="Starting point")
    ray_id, planet_id = f"radius-{key}", f"planet-{key}"
    ray = scene.layer(ray_id, "edge", "Moving radius")
    ray.line([SUN, first], color, 3.4, name="Sun to planet")
    planet(scene, planet_id, first, color)
    pivots[ray_id], pivots[planet_id] = SUN, first
    tracks[ray_id], tracks[planet_id] = [], []
    for i in range(N + 1):
        x, y = point(i)
        angle = math.atan2(y - SUN[1], x - SUN[0])
        rotation = 0.0 if i == 0 else math.degrees((angle - bearing) % math.tau)
        tracks[ray_id].append(
            Keyframe(
                t=moment(i), rotation=rotation, scale=math.dist(SUN, (x, y)) / radius
            )
        )
        tracks[planet_id].append(
            Keyframe(t=moment(i), x=x - first[0], y=y - first[1], rotation=rotation)
        )


def typography(scene, tracks):
    title = scene.layer("heading", "title", "Kepler’s second law")
    title.text("KEPLER’S SECOND LAW", 60, 42, 18, "8FD9D1", True, align="left")
    title.text("Equal time, equal area", 58, 91, 55, INK, family="serif", align="left")
    title.text("Δt = T / 8", 1382, 55, 36, INK, family="serif", align="right")
    title.text("T = one orbital period", 1382, 98, 20, PALE, align="right")
    for key, x, tag, name, speed, arc, color in [
        ("a", 63, "A", "PERIHELION", "Faster", "Longer arc", NEAR),
        ("b", 1187, "B", "APHELION", "Slower", "Shorter arc", FAR),
    ]:
        label = scene.layer(f"legend-{key}", "legend", name.title())
        label.oval(x + 16, 368, 16, 16, color, name="Key")
        label.text(tag, x + 16, 368, 19, "081C2D", True)
        label.text(name, x + 45, 368, 17, color, True, align="left")
        label.text(speed, x, 431, 49, INK, family="serif", align="left")
        label.text(arc, x, 482, 26, PALE, align="left")
        label.line([(x, 522), (x + 178, 522)], color, 2.1, 0.68, name="Rule")
        center = (387, CY) if key == "a" else (933, CY)
        area = scene.layer(f"area-label-{key}", "label", f"Sector {tag}")
        area.oval(*center, 24, 24, "0C2430", color, 2, name="Sector marker")
        area.text(tag, *center, 29, color, True)
        tracks[area.id] = [
            Keyframe(t=0, scale=0.75, opacity=0),
            Keyframe(t=moment(N)),
            Keyframe(t=moment(N) + 0.55, scale=1, opacity=1, ease="ease-out"),
        ]
    notes = scene.layer("legend", "legend", "Reading the model")
    notes.oval(65, 804, 3.7, 3.7, "CBDADE")
    notes.text("Orbit dots mark equal time steps", 82, 804, 21, PALE, align="left")
    notes.text("Ideal orbit  ·  Bodies enlarged", 1380, 804, 21, PALE, align="right")


def example():
    scene = Scene(W, H, "Two intervals on one orbit")
    tracks, pivots = {}, {}
    ground(scene)
    sweep(scene, tracks, pivots, "a", 0, NEAR)
    sweep(scene, tracks, pivots, "b", math.pi, FAR)
    sun(scene)
    typography(scene, tracks)
    captions = [
        Caption(
            start=0,
            end=2.7,
            text="Both markers show the same planet at different times.",
        ),
        Caption(
            start=2.7,
            end=5.1,
            text="Each interval lasts one eighth of an orbital period.",
        ),
        Caption(
            start=5.1, end=7.2, text="Near the Sun, the shorter radius turns faster."
        ),
        Caption(
            start=7.2,
            end=10.4,
            text="Both sectors cover one eighth of the ellipse, even though the arcs differ in length.",
        ),
    ]
    return scene, Timeline(
        duration=10.4, tracks=tracks, pivots=pivots, captions=captions
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--out", required=True, type=Path)
    parser.add_argument("--formats", nargs="+", default=["html"])
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--fps", type=int, default=24)
    args = parser.parse_args()
    scene, timeline = example()
    print(
        json.dumps(
            animate(
                scene,
                args.out,
                timeline,
                formats=args.formats,
                width=args.width,
                fps=args.fps,
            ),
            indent=2,
        )
    )
