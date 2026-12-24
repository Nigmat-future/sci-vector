"""The cutout look on small synthetic subjects. No network and no coordinates."""

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "sci-vector"
sys.path.insert(0, str(BASE / "scripts"))

from harness.scene import Box, Scene
from structures.common import PAPER
from structures.cutout import cutout
from structures.library import Subject
from structures.surface import SIDE, Part


def blob(center, radius, seed):
    """Evenly filled ball of atoms in style units."""
    rng = np.random.default_rng(seed)
    count = round(2600 * max(1, radius / 110) ** 3)
    way = rng.normal(size=(count, 3))
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    points = way * (radius * rng.random((count, 1)) ** (1 / 3))
    return points + np.array(center, float)


def subject(*blobs, scale=4.0, **options):
    parts = [
        Part(key, f"Part {key}", tone, blob(center, radius, k), 9.0)
        for k, (key, tone, center, radius) in enumerate(blobs)
    ]
    return Subject(parts, scale, (parts[0].key,), **options)


def pair():
    return subject(
        ("left", "clay", (270, 350, 0), 110), ("right", "ink", (440, 370, -40), 110)
    )


def draw(what, box=None, side=600, **options):
    scene = Scene(side, side, "Test")
    cutout(scene, what, box or Box(0, 0, side, side), **options)
    return scene


def rings(ops, steps=8):
    """Flatten the curves of one mark to closed polylines."""
    t = np.linspace(0, 1, steps + 1)[1:, None]
    found, line = [], []
    for op in ops:
        if op[0] == "M":
            line = [np.array([op[1]], float)]
        elif op[0] == "C":
            a, (b, c, d) = line[-1][-1], (np.array(p, float) for p in op[1:])
            line.append(
                (1 - t) ** 3 * a
                + 3 * (1 - t) ** 2 * t * b
                + 3 * (1 - t) * t**2 * c
                + t**3 * d
            )
        elif op[0] == "Z":
            found.append(np.vstack(line))
    return found


def area(ring):
    x, y = ring.T
    return float(x @ np.roll(y, -1) - y @ np.roll(x, -1)) / 2


def outline(layer):
    return np.vstack(rings(next(m for m in layer.marks if m.name == "Shade").ops))


class CutoutTests(unittest.TestCase):
    def test_every_part_is_its_own_layer_with_three_flat_tones(self):
        scene = draw(pair())
        self.assertEqual({a.id for a in scene.layers}, {"left", "right"})
        self.assertEqual({a.label for a in scene.layers}, {"Part left", "Part right"})
        for layer in scene.layers:
            self.assertEqual([m.name for m in layer.marks], ["Shade", "Body", "Light"])
            self.assertEqual(len({m.fill for m in layer.marks}), 3)
            for mark in layer.marks:
                self.assertIsNone(mark.stroke)
                self.assertEqual(mark.opacity, 1)

    def test_no_ground_layer_is_added(self):
        scene = draw(pair())
        self.assertNotIn("ground", {a.id for a in scene.layers})
        for layer in scene.layers:
            for mark in layer.marks:
                self.assertNotEqual(str(mark.fill).lstrip("#"), PAPER["cutout"])

    def test_art_stays_inside_its_box(self):
        box = Box(90, 150, 380, 380)
        scene = draw(pair(), box)
        self.assertTrue(scene.layers)
        for layer in scene.layers:
            points = np.vstack([r for m in layer.marks for r in rings(m.ops)])
            self.assertTrue((points >= [box.x, box.y]).all())
            self.assertTrue((points <= [box.right, box.bottom]).all())

    def test_paper_gap_separates_neighbours(self):
        for gap in (5, 11):
            scene = draw(pair(), side=SIDE, gap=gap)
            a, b = (outline(layer) for layer in scene.layers)
            near = np.linalg.norm(a[:, None] - b[None], axis=2).min()
            self.assertGreater(near, 0.7 * gap)
            self.assertLess(near, 1.5 * gap)

    def test_nearest_part_comes_last(self):
        self.assertEqual([a.id for a in draw(pair()).layers], ["right", "left"])

    def test_tones_follow_the_shared_silhouette(self):
        for layer in draw(pair(), side=SIDE).layers:
            low, high = outline(layer).min(0), outline(layer).max(0)
            for mark in layer.marks[1:]:
                points = np.vstack(rings(mark.ops))
                self.assertTrue((points >= low - 0.6).all())
                self.assertTrue((points <= high + 0.6).all())

    def test_holes_wind_against_their_outline(self):
        # PowerPoint fills even-odd and SVG non-zero. Both agree only this way.
        front = subject(
            ("back", "sage", (360, 360, -120), 190),
            ("front", "clay", (360, 360, 150), 60),
        )
        layer = next(a for a in draw(front, side=SIDE).layers if a.id == "back")
        shade = next(m for m in layer.marks if m.name == "Shade")
        areas = sorted((area(r) for r in rings(shade.ops)), key=abs)
        self.assertEqual(len(areas), 2)
        self.assertLess(areas[0] * areas[1], 0)

    def test_crumb_joins_a_neighbour_of_the_same_colour(self):
        behind = ("behind", "clay", (437, 350, -60), 40)
        big = ("big", "clay", (350, 350, 0), 120)
        self.assertEqual([a.id for a in draw(subject(big, behind)).layers], ["big"])

    def test_small_part_of_another_colour_stays_selectable(self):
        scene = draw(
            subject(
                ("big", "clay", (350, 350, 0), 120),
                ("small", "sage", (350, 350, 130), 20),
            )
        )
        self.assertEqual({a.id for a in scene.layers}, {"big", "small"})

    def test_options_used_by_scenes(self):
        plain, scene = (
            draw(pair()),
            draw(
                pair(),
                prefix="far-1-",
                paper="102030",
                haze=0.5,
                backing=True,
                tones={"clay": "00AA00"},
            ),
        )
        self.assertEqual(
            [a.id for a in scene.layers], ["far-1-ground", "far-1-right", "far-1-left"]
        )
        self.assertEqual([m.name for m in scene.layers[0].marks], ["Backing"])
        self.assertEqual(scene.layers[0].marks[0].fill.lstrip("#"), "102030")
        self.assertNotEqual(
            plain.layers[1].marks[1].fill, scene.layers[2].marks[1].fill
        )

    def test_crease_splits_a_part_only_when_asked(self):
        points = np.vstack(
            [blob((290, 360, -130), 110, 1), blob((430, 360, 130), 110, 2)]
        )
        for folds, count in ((True, 2), (False, 1)):
            part = Part("one", "One", "ink", points, 9.0)
            scene = draw(Subject([part], 4.0, ("one",), folds=folds), side=SIDE)
            self.assertEqual([a.id for a in scene.layers], ["one"])
            shade = scene.layers[0].marks[0]
            self.assertEqual(len(list(rings(shade.ops))), count)

    def test_drawing_is_repeatable(self):
        first, second = draw(pair()), draw(pair())
        self.assertEqual(
            [m.ops for a in first.layers for m in a.marks],
            [m.ops for a in second.layers for m in a.marks],
        )


if __name__ == "__main__":
    unittest.main()
