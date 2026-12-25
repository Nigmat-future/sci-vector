"""The poster look, the spotlight switch and the shapes that the looks share."""

import sys
import unittest
from itertools import combinations
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector" / "scripts"))

from harness.scene import Box, Scene
from structures import shapes, spotlight
from structures.cif import StructureError
from structures.library import Subject
from structures.looks import GROUNDED, LIMITS, LOOKS, draw, page_of, tones_of
from structures.poster import PLATES, SHADES, ink
from structures.surface import SIDE, Part

TONES = ("ink", "steel", "clay", "ochre", "sage", "blush", "stone")


def ball(key, tone, centre, seed=0, radius=95):
    rng = np.random.default_rng(seed)
    way = rng.normal(size=(900, 3))
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    points = np.array(centre) + way * radius * rng.random((900, 1)) ** (1 / 3)
    part = Part(key, f"Ball, chain {key.upper()}", tone, points, 13.25)
    part.guide = points[::15]
    part.element = np.array(["C", "N", "O"] * 300)
    return part


def pair(**values):
    parts = [ball("a", "clay", (270, 360, 0)), ball("b", "ink", (450, 360, 40), 1)]
    return Subject(parts, 6.0, ("b",), **values)


def drawing(subject, look, **options):
    scene = Scene(SIDE, SIDE, "Test")
    draw(scene, subject, look, **options)
    return scene


def colours(layer):
    return {c for m in layer.marks for c in (m.fill, m.stroke) if c}


def spread(color):
    return np.ptp([int(color[i : i + 2], 16) for i in (0, 2, 4)])


def light(color):
    return sum(
        k * int(color[i : i + 2], 16) for k, i in ((0.3, 0), (0.59, 2), (0.11, 4))
    )


class PosterTest(unittest.TestCase):
    def test_no_ink_repeats_the_page(self):
        for page, suit, bold in PLATES.values():
            self.assertEqual(set(suit), set(TONES))
            self.assertNotIn(page, suit.values())
            self.assertIn(bold, suit.values())
            for color in suit.values():
                self.assertIn(color, SHADES)

    def test_the_page_is_a_separate_layer(self):
        for name, (page, suit, _) in PLATES.items():
            ground, *parts = drawing(pair(page=name), "poster").layers
            self.assertEqual((ground.role, ground.marks[0].fill), ("extra", page))
            self.assertEqual([v.role for v in parts], ["node", "node"])
            found = {v.id: v.marks[0].fill for v in parts}
            self.assertEqual(found["a"], ink(suit["clay"])[0])
            self.assertEqual(found["b"], ink(suit["ink"])[0])

    def test_the_ground_can_be_left_to_the_caller(self):
        layers = drawing(pair(), "poster", ground=False).layers
        self.assertEqual({v.role for v in layers}, {"node"})

    def test_a_custom_pigment_gets_three_steps(self):
        dark, body, bright = ink("3366AA")
        self.assertEqual(body, "3366AA")
        self.assertLess(light(dark), light(body))
        self.assertLess(light(body), light(bright))


class SpotlightTest(unittest.TestCase):
    def test_names_keys_and_parts_of_names_are_accepted(self):
        subject = pair()
        self.assertEqual(spotlight.chosen(subject), ("b",))
        self.assertEqual(spotlight.chosen(subject, ["a"]), ("a",))
        self.assertEqual(spotlight.chosen(subject, ["ball, CHAIN a"]), ("a",))
        self.assertEqual(spotlight.chosen(subject, ["ball"]), ("a", "b"))

    def test_an_unknown_name_lists_the_choices(self):
        subject = pair()
        for names in (["heme"], [" "]):
            with self.assertRaisesRegex(StructureError, "Ball, chain A; Ball, chain B"):
                spotlight.chosen(subject, names)
        subject.accent = ()
        with self.assertRaisesRegex(StructureError, "Name the parts"):
            spotlight.chosen(subject)

    def test_every_look_keeps_its_shapes_and_changes_only_colour(self):
        for look in LOOKS:
            if look == "ribbon":  # needs backbones, covered by its own tests
                continue
            with self.subTest(look=look):
                plain = drawing(pair(), look).layers
                lit = drawing(pair(), look, focus=("b",)).layers
                self.assertEqual([v.id for v in plain], [v.id for v in lit])
                self.assertEqual(
                    [[m.ops for m in v.marks] for v in plain],
                    [[m.ops for m in v.marks] for v in lit],
                )

    def test_the_rest_turns_grey_and_the_focus_stands_out(self):
        for look in LOOKS:
            if look in ("ribbon", "darkfield", "poster"):
                continue
            with self.subTest(look=look):
                layers = {v.id: v for v in drawing(pair(), look, focus=("a",)).layers}
                self.assertLess(max(spread(c) for c in colours(layers["b"])), 30)
                self.assertGreater(max(spread(c) for c in colours(layers["a"])), 120)

    def test_focus_reaches_darkfield_sections(self):
        layers = drawing(pair(), "darkfield", focus=("a",)).layers
        hot = [v for v in layers if v.id.endswith("-accent")]
        self.assertTrue(hot)
        self.assertTrue(all("chain" not in v.id for v in hot))
        self.assertTrue(
            set()
            .union(*map(colours, hot))
            .isdisjoint(
                set().union(*(colours(v) for v in layers if v.id.endswith("-body")))
            )
        )

    def test_a_poster_focus_contrasts_with_every_page(self):
        for name, (page, _, bold) in PLATES.items():
            layers = {
                v.id: v for v in drawing(pair(page=name), "poster", focus=("b",)).layers
            }
            self.assertEqual(
                [m.fill for m in layers["b"].marks],
                list(ink(bold))[: len(layers["b"].marks)],
            )
            for color in colours(layers["a"]):
                self.assertNotEqual(color, page)

    def test_shadows_on_the_page_are_neutral_also_in_focus(self):
        for look in ("layered", "porcelain"):
            layers = drawing(pair(), look, focus=("a", "b")).layers
            cast = [m for v in layers for m in v.marks if m.name.startswith("Shadow")]
            self.assertTrue(cast)
            self.assertLess(max(spread(m.fill) for m in cast), 30)


class RegistryTest(unittest.TestCase):
    def test_every_look_has_a_page_and_all_seven_tones(self):
        for look in LOOKS:
            subject = pair()
            self.assertRegex(page_of(look, subject), "^[0-9A-F]{6}$")
            self.assertLessEqual(set(TONES), set(tones_of(look, subject)))
        self.assertLessEqual(set(LIMITS) | set(GROUNDED), set(LOOKS))

    def test_too_many_parts_are_refused_with_a_way_out(self):
        crowd = Subject([ball("a", "clay", (360, 360, 0))] * 121, 1.0, ())
        for look in LIMITS:
            with self.assertRaisesRegex(StructureError, f"for {look}. Choose cutout"):
                draw(Scene(SIDE, SIDE, ""), crowd, look)


class ShapesTest(unittest.TestCase):
    def setUp(self):
        self.square = [np.array([(0, 0), (10, 0), (10, 10), (0, 10)], float)]

    def test_boolean_shapes_have_the_expected_area(self):
        moved = shapes.shift(self.square, 5, 0)
        self.assertAlmostEqual(shapes.area(shapes.both(self.square, moved)), 50, 1)
        self.assertAlmostEqual(shapes.area(shapes.without(self.square, moved)), 50, 1)
        self.assertAlmostEqual(shapes.area(shapes.union(self.square + moved)), 150, 1)
        ring = shapes.without(shapes.offset(self.square, 2, sharp=True), self.square)
        self.assertAlmostEqual(shapes.area(ring), 14**2 - 100, 1)
        self.assertEqual(len(ring), 2)

    def test_empty_shapes_stay_empty(self):
        for call in (shapes.both, shapes.without):
            self.assertEqual(call([], self.square), [])
        self.assertEqual(shapes.union([]), [])
        self.assertEqual(shapes.offset([], 3), [])

    def test_visible_regions_do_not_overlap(self):
        view = shapes.stage(pair())
        found = shapes.regions(view, gap=3)
        for a, b in combinations(found, 2):
            self.assertLess(shapes.area(shapes.both(a, b)), 1)
        self.assertEqual(view.order(), [0, 1])

    def test_light_is_the_same_as_on_the_whole_canvas(self):
        from structures.surface import EMPTY, normals

        view = shapes.stage(pair())
        whole = np.zeros((SIDE, SIDE), np.float32)
        for i, depth in enumerate(view.depths):
            mask = view.mask(i)
            whole[mask] = (normals(depth, depth > EMPTY / 2, 4.2) @ shapes.LIGHT)[mask]
        from structures.common import occlusion

        dark = occlusion(view.front, view.seen, 13, 48)
        whole = np.clip(0.12 + 0.85 * whole - 0.5 * dark, 0, 1)
        np.testing.assert_allclose(view.shade[view.seen], whole[view.seen], atol=1e-4)

    def test_strokes_have_round_ends_and_their_width(self):
        stroke = shapes.capsule((0, 0), (30, 0), 4, 40)
        self.assertAlmostEqual(shapes.area([stroke]), 240 + np.pi * 16, 0)
        line = shapes.band(np.array([(0, 0), (10, 0), (20, 0)], float), 6)
        self.assertAlmostEqual(shapes.area([line]), 120, 1)


class PlacingTest(unittest.TestCase):
    def test_a_poster_brings_its_page_into_the_box_only(self):
        scene = Scene(400, 300, "Figure")
        box = Box(20, 30, 200, 200)
        subject = pair()
        draw(scene, subject, "poster", box, ground=False, prefix="x-")
        self.assertTrue(all(v.id.startswith("x-") for v in scene.layers))
        for layer in scene.layers:
            for mark in layer.marks:
                self.assertTrue(box.contains(mark.box.center))


if __name__ == "__main__":
    unittest.main()
