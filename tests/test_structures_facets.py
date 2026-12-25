"""The facets look on small synthetic subjects. No network and no coordinates."""

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector" / "scripts"))

from harness.scene import Box, Scene
from structures import facets as look
from structures.facets import PALETTE, STEPS, facets
from structures.library import Subject
from structures.shapes import area, both, stage, union, without
from structures.surface import SIDE, Part


def blob(center, radius, seed, count=None):
    """Evenly filled ball of atoms in style units."""
    rng = np.random.default_rng(seed)
    count = count or round(2600 * max(1, radius / 110) ** 3)
    way = rng.normal(size=(count, 3))
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    return way * (radius * rng.random((count, 1)) ** (1 / 3)) + np.array(center, float)


def subject(*blobs, scale=4.0):
    parts = [
        Part(key, f"Part {key}", tone, blob(center, radius, k), 9.0)
        for k, (key, tone, center, radius) in enumerate(blobs)
    ]
    return Subject(parts, scale, (parts[0].key,))


def pair(left="clay", right="ink"):
    return subject(
        ("left", left, (270, 350, 0), 110), ("right", right, (440, 370, -40), 110)
    )


def draw(what, box=None, side=SIDE, **options):
    scene = Scene(side, side, "Test")
    facets(scene, what, box or Box(0, 0, side, side), **options)
    return scene


def rings(mark):
    found = []
    for op in mark.ops:
        if op[0] == "M":
            found.append([op[1]])
        elif op[0] == "L":
            found[-1].append(op[1])
    return [np.array(ring, float) for ring in found]


def shape(layer):
    return union([ring for mark in layer.marks[1:] for ring in rings(mark)])


def signed(ring):
    x, y = ring.T
    return float(x @ np.roll(y, -1) - y @ np.roll(x, -1)) / 2


def cut(what, i=0):
    """Mesh and tone steps of one part, as the look computes them."""
    view = stage(what)
    outline, size = look._stones(view, what)[i]
    relief, bend = look._relief(view.depths[i], outline, size)
    points, triangles, near = look._mesh(outline, relief, bend, size, i)
    tone = look._light(points, triangles, near, np.zeros((SIDE, SIDE)))
    return (
        outline,
        size,
        points,
        triangles,
        near,
        look._steps(points, triangles, near, tone, size),
    )


class FacetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pair = draw(pair())
        cls.mesh = cut(pair())

    def test_every_part_is_one_layer_with_its_key_and_label(self):
        layers = self.pair.layers
        self.assertEqual([a.id for a in layers], ["right", "left"])
        self.assertEqual([a.label for a in layers], ["Part right", "Part left"])
        self.assertEqual({a.role for a in layers}, {"node"})

    def test_marks_are_flat_fills_with_one_tone_each(self):
        for layer in self.pair.layers:
            self.assertEqual(layer.marks[0].name, "Body")
            self.assertLessEqual(len(layer.marks), STEPS + 1)
            self.assertGreaterEqual(len(layer.marks), 9)
            tones = [mark.fill for mark in layer.marks[1:]]
            self.assertEqual(len(set(tones)), len(tones))
            for mark in layer.marks:
                self.assertIsNone(mark.stroke)
                self.assertEqual(mark.opacity, 1)
                self.assertNotIn("C", {op[0] for op in mark.ops})

    def test_art_stays_inside_its_box_and_takes_a_prefix(self):
        box = Box(90, 150, 380, 380)
        scene = draw(pair(), box, side=600, prefix="far-", paper="102030")
        self.assertEqual({a.id for a in scene.layers}, {"far-left", "far-right"})
        for layer in scene.layers:
            points = np.vstack([r for m in layer.marks for r in rings(m)])
            self.assertTrue((points >= [box.x, box.y]).all())
            self.assertTrue((points <= [box.right, box.bottom]).all())

    def test_drawing_is_repeatable(self):
        again = draw(pair())
        self.assertEqual(
            [(m.fill, m.ops) for a in self.pair.layers for m in a.marks],
            [(m.fill, m.ops) for a in again.layers for m in a.marks],
        )

    def test_facets_fill_the_stone_without_holes(self):
        outline, _, points, triangles, _, _ = self.mesh
        corners = points[triangles][..., :2]
        self.assertAlmostEqual(area(union(list(corners))) / area(outline), 1, 2)
        spare = sum(abs(signed(c)) for c in corners) / area(outline)
        self.assertAlmostEqual(spare, 1, 2)
        for layer in self.pair.layers:
            body = rings(layer.marks[0])
            self.assertLess(area(without(body, shape(layer))), 1)

    def test_facets_that_share_an_edge_differ_in_tone(self):
        _, size, points, triangles, near, steps = self.mesh
        room = np.array([abs(signed(c)) for c in points[triangles][..., :2]])
        same = [
            min(room[k], room[n]) / size**2
            for k, row in enumerate(near)
            for n in row
            if n >= 0 and steps[n] == steps[k]
        ]
        # Only slivers melt, and each melts into one neighbour.
        self.assertLess(len(same) / 2, 0.12 * len(triangles))
        self.assertLess(np.median(same or [0]), 0.15)

    def test_sparkle_is_rare(self):
        steps = self.mesh[-1]
        self.assertGreater((steps == STEPS - 1).sum(), 0)
        self.assertLess((steps == STEPS - 1).mean(), 0.1)
        self.assertLess((steps == 0).mean(), 0.1)

    def test_light_comes_from_the_upper_left(self):
        _, _, points, triangles, _, steps = self.mesh
        middle = points[triangles][..., :2].mean(1)
        side = (middle - middle.mean(0)) @ [1, 1]
        self.assertGreater(steps[side < -40].mean(), steps[side > 40].mean() + 2)

    def test_seam_between_stones_is_thin_and_open(self):
        gap = 0.4 * pair().gap
        first, second = (shape(layer) for layer in self.pair.layers)
        self.assertLess(area(both(first, second)), 0.01)
        a = np.vstack([look._split(p, 1.0) for p in first])
        b = np.vstack([look._split(p, 1.0) for p in second])
        near = np.linalg.norm(a[:, None] - b[None], axis=2).min(1)
        self.assertGreater(near.min(), 0.6 * gap)
        touching = near[near < 6]
        self.assertGreater(len(touching), 50)
        self.assertAlmostEqual(float(np.median(touching)), gap, delta=0.5)

    def test_tones_are_respected_and_kin_differ(self):
        green = draw(pair("clay", "clay"), tones={"clay": "00AA00"})
        for layer in green.layers:
            r, g, b = bytes.fromhex(layer.marks[0].fill.lstrip("#"))
            self.assertGreater(g, 2 * max(r, b))
        a, b = (layer.marks[0].fill for layer in green.layers)
        self.assertNotEqual(a, b)

    def test_ramp_rises_for_any_pigment(self):
        for pigment in (*PALETTE.values(), "050505", "FAFAFA", "888888", "FFD84A"):
            for turn in range(3):
                luma = [look._luma(c) for c in look._ramp(pigment, turn)]
                self.assertTrue((np.diff(luma) >= 0).all(), pigment)
                self.assertGreater(luma[-1] - luma[0], 0.5)

    def test_shade_is_cool_and_light_is_warm(self):
        ramp = look._ramp(PALETTE["ochre"], 0)
        dark, bright = ([int(c[k : k + 2], 16) for k in (0, 2, 4)] for c in ramp[::11])
        self.assertGreater(dark[2], dark[1])
        self.assertGreater(bright[1], bright[2])

    def test_holes_wind_against_their_outline(self):
        # PowerPoint fills even-odd and SVG non-zero. Both agree only this way.
        scene = draw(
            subject(
                ("back", "sage", (360, 360, -120), 190),
                ("front", "clay", (360, 360, 150), 60),
            )
        )
        back = next(a for a in scene.layers if a.id == "back")
        areas = sorted((signed(r) for r in rings(back.marks[0])), key=abs)
        self.assertEqual(len(areas), 2)
        self.assertLess(areas[0] * areas[1], 0)
        for layer in scene.layers:
            for mark in layer.marks:
                paths = rings(mark)
                filled = abs(sum(signed(r) for r in paths))
                self.assertAlmostEqual(area(union(paths)), filled, delta=0.5)

    def test_interlocking_parts_never_cover_each_other(self):
        # Each part has one end in front of the other.
        a = np.vstack([blob((300, 300, 90), 80, 1), blob((420, 420, -90), 80, 2)])
        b = np.vstack([blob((300, 420, -90), 80, 3), blob((330, 330, -90), 110, 4)])
        b = np.vstack([b, blob((450, 440, 90), 70, 5)])
        parts = [Part("a", "A", "clay", a, 9.0), Part("b", "B", "ochre", b, 9.0)]
        what = Subject(parts, 4.0, ("a",))
        shapes = {layer.id: shape(layer) for layer in draw(what).layers}
        self.assertLess(area(both(shapes["a"], shapes["b"])), 0.01)
        self.assertTrue(look._within(np.array([[300.0, 300.0]]), shapes["a"])[0])
        self.assertTrue(look._within(np.array([[450.0, 440.0]]), shapes["b"])[0])

    def test_small_ligand_keeps_its_facets(self):
        what = subject(
            ("big", "clay", (350, 350, 0), 130), ("small", "ink", (350, 350, 140), 22)
        )
        self.assertGreaterEqual(len(cut(what, 1)[3]), 6)

    def test_small_part_of_the_same_colour_stays_selectable(self):
        what = subject(
            ("big", "clay", (350, 350, 0), 130), ("small", "clay", (350, 350, 140), 18)
        )
        self.assertEqual({a.id for a in draw(what).layers}, {"big", "small"})

    def test_large_stone_gets_larger_facets(self):
        large = cut(subject(("one", "clay", (360, 360, 0), 200)))
        self.assertGreater(large[1], 1.2 * self.mesh[1])
        self.assertLess(len(large[3]), 700)

    def test_hidden_part_gets_no_layer(self):
        scene = draw(
            subject(
                ("front", "clay", (360, 360, 100), 130),
                ("behind", "ink", (360, 360, -140), 40),
            )
        )
        self.assertEqual([a.id for a in scene.layers], ["front"])

    def test_one_point_per_residue(self):
        turn = np.arange(60) * np.deg2rad(100)
        line = np.stack(
            [9 * np.cos(turn), 1.5 * np.arange(60) - 45, 9 * np.sin(turn)], 1
        )
        points = line * 6 + (360, 360, 0)
        part = Part("a", "Chain A", "clay", points, 24.0, weight=8.0, guide=points)
        scene = draw(Subject([part], 6.0, ("a",)))
        self.assertEqual([a.id for a in scene.layers], ["a"])

    def test_crowd_stays_within_budget(self):
        turn = np.arange(60) * 2.399963
        away = 33 * np.sqrt(np.arange(60) + 0.5)
        spots = np.stack([360 + away * np.cos(turn), 360 + away * np.sin(turn)], 1)
        tones = list(PALETTE)
        parts = [
            Part(f"p{k}", f"P {k}", tones[k % 7], blob((*s, 0), 36, k, 200), 9.0)
            for k, s in enumerate(spots)
        ]
        scene = draw(Subject(parts, 4.0, ("p0",)))
        self.assertGreater(len(scene.layers), 55)
        self.assertLess(sum(len(a.marks) for a in scene.layers), 750)
        self.assertTrue(all(a.marks for a in scene.layers))


if __name__ == "__main__":
    unittest.main()
