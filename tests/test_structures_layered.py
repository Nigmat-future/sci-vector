"""The layered paper look on small synthetic subjects. No network."""

import sys
import unittest
from functools import lru_cache
from itertools import pairwise
from pathlib import Path

import numpy as np
import pyclipper

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "sci-vector"
sys.path.insert(0, str(BASE / "scripts"))

from harness.scene import Box, Scene
from scipy.spatial import cKDTree
from structures.cutout import _flat
from structures.layered import PALETTE, _light, _ramp, layered
from structures.library import Subject
from structures.shapes import UNIT, area, both, without
from structures.surface import SIDE, Part


def blob(center, radius, seed):
    """Evenly filled ball of atoms in style units."""
    rng = np.random.default_rng(seed)
    count = round(2600 * max(0.05, radius / 110) ** 3)
    way = rng.normal(size=(count, 3))
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    return way * (radius * rng.random((count, 1)) ** (1 / 3)) + np.array(center, float)


def beam(start, end, radius, seed):
    """Atoms along a thick straight rod."""
    rng = np.random.default_rng(seed)
    along = np.linspace(start, end, 2200)
    return along + rng.uniform(-radius, radius, (2200, 3))


def subject(*parts, scale=4.0, **options):
    made = [Part(key, f"Part {key}", tone, points, 9.0) for key, tone, points in parts]
    return Subject(made, scale, (made[0].key,), **options)


def pair():
    return subject(
        ("left", "clay", blob((270, 350, 0), 110, 0)),
        ("right", "ink", blob((440, 370, -40), 110, 1)),
    )


def draw(what, box=None, side=SIDE, **options):
    scene = Scene(side, side, "Test")
    layered(scene, what, box or Box(0, 0, side, side), **options)
    return scene


@lru_cache
def drawn():
    return draw(pair())


def shape(mark):
    return [np.array(path) / UNIT for path in _flat(mark.ops)]


def sheets(layer):
    return [m for m in layer.marks if m.name.startswith("Sheet")]


def shadows(layer):
    return [m for m in layer.marks if m.name == "Shadow"]


def filled(mark, rule):
    """Area that one fill rule covers."""
    paths = [[(int(x), int(y)) for x, y in path] for path in _flat(mark.ops)]
    solid = pyclipper.SimplifyPolygons(paths, rule)
    return abs(sum(map(pyclipper.Area, solid))) / UNIT**2


class LayeredTests(unittest.TestCase):
    def test_every_visible_part_is_one_layer(self):
        layers = drawn().layers
        self.assertEqual(
            {(a.id, a.label, a.role) for a in layers},
            {("left", "Part left", "node"), ("right", "Part right", "node")},
        )
        for layer in layers:
            for mark in layer.marks:
                self.assertIsNone(mark.stroke)
                self.assertTrue(mark.name == "Shadow" or mark.opacity == 1)

    def test_nearest_part_comes_last(self):
        self.assertEqual([a.id for a in drawn().layers], ["right", "left"])

    def test_page_stays_transparent(self):
        for layer in drawn().layers:
            for mark in layer.marks:
                self.assertLess(area(shape(mark)), 0.3 * SIDE**2)

    def test_marks_stay_inside_the_box(self):
        box = Box(90, 150, 380, 380)
        for layer in draw(pair(), box, side=600).layers:
            for mark in layer.marks:
                points = np.vstack(shape(mark))
                self.assertTrue((points >= [box.x, box.y]).all())
                self.assertTrue((points <= [box.right, box.bottom]).all())

    def test_each_sheet_leaves_a_rim_of_the_one_below(self):
        for layer in drawn().layers:
            stack = [shape(m) for m in sheets(layer)]
            self.assertGreaterEqual(len(stack), 5)
            for below, above in pairwise(stack):
                self.assertLess(area(without(above, below)), 0.01)
                rim, _ = cKDTree(np.vstack(below)).query(np.vstack(above))
                self.assertGreater(rim.min(), 3)

    def test_upper_shadows_stay_on_the_base_sheet(self):
        for layer in drawn().layers:
            base = shape(sheets(layer)[0])
            for mark in shadows(layer)[2:]:
                self.assertLess(area(without(shape(mark), base)), 0.5)

    def test_shadows_fall_to_the_lower_right(self):
        for layer in drawn().layers:
            middle = lambda m: np.vstack(shape(m)).mean(0)
            wide, close = shadows(layer)[-2:]
            top = middle(sheets(layer)[-1])
            self.assertTrue((middle(wide) > middle(close)).all())
            self.assertTrue((middle(close) > top).all())

    def test_number_of_sheets_follows_the_size(self):
        what = subject(
            ("big", "clay", blob((350, 350, 0), 130, 0)),
            ("small", "ink", blob((350, 350, 140), 16, 1)),
        )
        count = {a.id: len(sheets(a)) for a in draw(what).layers}
        self.assertGreaterEqual(count["big"], 5)
        self.assertIn(count["small"], (2, 3))

    def test_top_sheet_follows_the_relief(self):
        # The right end of the rod comes toward the viewer.
        rod = subject(("rod", "clay", beam((200, 360, -150), (520, 360, 150), 45, 0)))
        stack = sheets(draw(rod).layers[0])
        self.assertGreater(np.vstack(shape(stack[-1]))[:, 0].mean(), 380)

    def test_neighbours_keep_a_seam(self):
        a, b = (shape(sheets(layer)[0]) for layer in drawn().layers)
        self.assertEqual(area(both(a, b)), 0)
        near, _ = cKDTree(np.vstack(a)).query(np.vstack(b))
        self.assertGreater(near.min(), 1.8)
        self.assertLess(near.min(), 4)

    def test_shadow_spares_a_neighbour_that_lies_nearer(self):
        # The upper rod is above the lower one on the left and below it on the right.
        what = subject(
            ("upper", "clay", beam((160, 330, 130), (560, 330, -90), 36, 0)),
            ("lower", "ink", beam((160, 395, -60), (560, 395, 60), 36, 1)),
        )
        layers = {a.id: a for a in draw(what).layers}
        self.assertEqual(list(layers), ["lower", "upper"])
        ground = shape(sheets(layers["lower"])[0])
        fallen = both(shape(shadows(layers["upper"])[0]), ground)
        half = lambda x: [np.array([(x, 0), (x + 180, 0), (x + 180, 720), (x, 720)])]
        self.assertGreater(area(both(fallen, half(140))), 60)
        self.assertLess(area(both(fallen, half(420))), 4)

    def test_fill_rules_agree(self):
        ring = subject(
            ("back", "sage", blob((360, 360, -120), 170, 0)),
            ("front", "clay", blob((360, 360, 120), 50, 1)),
        )
        layers = draw(ring).layers
        back = next(a for a in layers if a.id == "back")
        self.assertEqual(len(shape(sheets(back)[0])), 2)
        for layer in layers:
            for mark in layer.marks:
                odd, wound = (
                    filled(mark, rule)
                    for rule in (pyclipper.PFT_EVENODD, pyclipper.PFT_NONZERO)
                )
                self.assertAlmostEqual(odd, wound, delta=0.05)

    def test_interlocking_parts_never_cover_each_other(self):
        what = subject(
            ("a", "clay", beam((180, 220, -110), (540, 500, 110), 40, 0)),
            ("b", "ochre", beam((180, 500, 110), (540, 220, -110), 40, 1)),
            ("c", "ink", beam((360, 160, 60), (360, 560, -60), 34, 2)),
        )
        bases = [shape(sheets(a)[0]) for a in draw(what).layers]
        self.assertEqual(len(bases), 3)
        for i, one in enumerate(bases):
            for other in bases[i + 1 :]:
                self.assertLess(area(both(one, other)), 0.5)

    def test_any_pigment_gives_a_ramp_that_gets_lighter(self):
        for color in (*PALETTE.values(), "000000", "FFFFFF", "00AA00", "FFD84A"):
            inks = _ramp(color, np.linspace(0, 1, 6))
            light = [_light(c) for c in inks]
            self.assertTrue((np.diff(light) > 0.025).all(), (color, inks))
        self.assertEqual(_ramp(PALETTE["clay"], [0.45]), [PALETTE["clay"]])

    def test_tones_replace_the_palette(self):
        plain, changed = drawn(), draw(pair(), tones={"clay": "00AA00"})
        fills = lambda scene, k: [m.fill for m in scene.layers[k].marks]
        self.assertEqual(fills(plain, 0), fills(changed, 0))
        self.assertTrue(set(fills(plain, 1)).isdisjoint(fills(changed, 1)))

    def test_two_parts_of_one_tone_differ(self):
        what = pair()
        what.parts[1].tone = "clay"
        first, second = ({m.fill for m in sheets(a)} for a in draw(what).layers)
        self.assertTrue(first.isdisjoint(second))

    def test_prefix_and_repeatability(self):
        again = draw(pair(), prefix="far-1-")
        self.assertEqual([a.id for a in again.layers], ["far-1-right", "far-1-left"])
        self.assertEqual(
            [m.ops for a in drawn().layers for m in a.marks],
            [m.ops for a in again.layers for m in a.marks],
        )

    def test_hidden_part_has_no_layer(self):
        what = subject(
            ("hidden", "ink", blob((360, 360, -260), 40, 0)),
            ("front", "clay", blob((360, 360, 0), 130, 1)),
        )
        self.assertEqual([a.id for a in draw(what).layers], ["front"])

    def test_sparse_and_tiny_parts(self):
        turn = np.linspace(0, 9, 60)
        trace = np.stack(
            [360 + 130 * np.cos(turn), 200 + 5 * turn**2, 60 * np.sin(turn)], 1
        )
        chain = Part("trace", "Trace", "steel", trace, 20.0, weight=8.0, guide=trace)
        ligand = Part("ion", "Ion", "stone", np.array([[360.0, 560.0, 90.0]]), 9.0)
        layers = draw(Subject([chain, ligand], 8.0, ())).layers
        self.assertIn("trace", {a.id for a in layers})
        self.assertTrue(all(a.marks for a in layers))
        alone = draw(Subject([ligand], 8.0, ())).layers
        self.assertLessEqual({a.id for a in alone}, {"ion"})

    def test_crowd_stays_calm_and_small(self):
        balls = [
            (f"c{k}", "sage", blob((130 + 92 * x, 180 + 90 * y, 30 * (k % 3)), 54, k))
            for k, (y, x) in enumerate(np.ndindex(5, 6))
        ]
        layers = draw(subject(*balls)).layers
        self.assertEqual(len(layers), 30)
        self.assertLessEqual(max(len(sheets(a)) for a in layers), 3)
        marks = [m for a in layers for m in a.marks]
        self.assertLess(len(marks), 600)
        self.assertLess(sum(len(m.ops) for m in marks), 20000)


if __name__ == "__main__":
    unittest.main()
