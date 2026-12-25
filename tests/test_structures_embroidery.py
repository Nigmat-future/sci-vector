"""The embroidery look on small synthetic subjects. No network and no coordinates."""

import sys
import unittest
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import pyclipper

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "sci-vector"
sys.path.insert(0, str(BASE / "scripts"))

from harness.scene import Box, Scene
from structures.embroidery import (
    INSET,
    PALETTE,
    PAPER,
    WIDTH,
    Patch,
    Silk,
    embroidery,
)
from structures.library import Subject
from structures.shapes import stage
from structures.surface import SIDE, Part


def blob(center, radius, seed, count=1500):
    """Evenly filled ball of atoms in style units."""
    rng = np.random.default_rng(seed)
    way = rng.normal(size=(count, 3))
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    return way * (radius * rng.random((count, 1)) ** (1 / 3)) + np.array(center, float)


def subject(*blobs, scale=4.0):
    parts = [
        Part(key, f"Part {key}", tone, blob(center, radius, k), 9.0)
        for k, (key, tone, center, radius) in enumerate(blobs)
    ]
    return Subject(parts, scale, (parts[0].key,))


def draw(what, box=None, side=SIDE, **options):
    scene = Scene(side, side, "Test")
    embroidery(scene, what, box or Box(0, 0, side, side), **options)
    return scene


def pair():
    return subject(
        ("left", "clay", (290, 350, 0), 85), ("right", "clay", (420, 370, -40), 85)
    )


@lru_cache
def drawn_pair():
    return draw(pair())


SMALL = Box(90, 150, 360, 360)


@lru_cache
def placed_pair():
    """The same pair as a scene would ask for it: small, renamed, recoloured."""
    return draw(pair(), SMALL, prefix="far-", tones={"clay": "2040C0"})


def threads(layer):
    """Every stitch of a layer as start and end, without cord and sheen."""
    ops = [
        op for m in layer.marks if m.name.startswith(("Row", "Filling")) for op in m.ops
    ]
    return np.array([[a[1], b[1]] for a, b in zip(ops[::2], ops[1::2])], float)


def rings(mark):
    found = []
    for op in mark.ops:
        if op[0] == "M":
            found.append([op[1]])
        elif op[0] == "L":
            found[-1].append(op[1])
    return [np.array(r, float) for r in found]


def cloth(layer, scale=4):
    """The solid underlay as a pixel mask."""
    mask = np.zeros((SIDE * scale, SIDE * scale), np.uint8)
    paths = [np.round(r * scale - 0.5).astype(np.int32) for r in rings(layer.marks[0])]
    cv2.fillPoly(mask, paths, 1)
    return mask


def filled(paths, rule):
    fixed = [[(round(x * 1000), round(y * 1000)) for x, y in p] for p in paths]
    return sum(pyclipper.Area(p) for p in pyclipper.SimplifyPolygons(fixed, rule)) / 1e6


def light(color):
    return sum(
        k * int(color[i : i + 2], 16) for k, i in ((0.3, 0), (0.59, 2), (0.11, 4))
    )


class EmbroideryTests(unittest.TestCase):
    def test_every_visible_part_is_one_layer(self):
        scene = drawn_pair()
        self.assertEqual([a.id for a in scene.layers], ["right", "left"])
        self.assertEqual([a.label for a in scene.layers], ["Part right", "Part left"])
        for layer in scene.layers:
            self.assertEqual(layer.role, "node")
            self.assertEqual(layer.marks[0].name, "Underlay")
            self.assertGreater(len(threads(layer)), 300)

    def test_page_stays_transparent(self):
        for layer in drawn_pair().layers:
            for mark in layer.marks:
                self.assertNotIn(PAPER, (mark.fill, mark.stroke))
                self.assertEqual(mark.opacity, 1)

    def test_only_the_underlay_is_filled_and_both_fill_rules_agree(self):
        front = subject(
            ("back", "sage", (360, 360, -120), 150),
            ("front", "clay", (360, 360, 150), 55),
        )
        for layer in draw(front).layers:
            self.assertEqual([m.name for m in layer.marks if m.fill], ["Underlay"])
            paths = rings(layer.marks[0])
            even = filled(paths, pyclipper.PFT_EVENODD)
            self.assertAlmostEqual(even, filled(paths, pyclipper.PFT_NONZERO), delta=2)

    def test_art_and_line_width_follow_the_box(self):
        box = SMALL
        for layer, big in zip(placed_pair().layers, drawn_pair().layers, strict=True):
            for mark, whole in zip(layer.marks, big.marks, strict=True):
                pad = mark.width / 2 if mark.stroke else 0
                self.assertTrue(box.contains((mark.box.x, mark.box.y), -pad))
                self.assertTrue(box.contains((mark.box.right, mark.box.bottom), -pad))
                if mark.stroke:
                    self.assertAlmostEqual(mark.width, whole.width / 2)

    def test_no_thread_sticks_out_of_the_outline(self):
        for layer in drawn_pair().layers:
            away = cv2.distanceTransform(1 - cloth(layer), cv2.DIST_L2, 5) / 4
            for a, b in threads(layer):
                way = (b - a) / np.linalg.norm(b - a) * WIDTH / 2
                for tip in (a - way, b + way):
                    x, y = (tip * 4).astype(int)
                    self.assertLess(away[y, x], INSET + 0.5)

    def test_no_bare_spot_is_left(self):
        for layer in drawn_pair().layers:
            left = cloth(layer)
            for a, b in np.round(threads(layer) * 4).astype(int):
                cv2.line(left, tuple(map(int, a)), tuple(map(int, b)), 0, 8)
            # Radius of the largest gap that still shows underlay.
            self.assertLess(cv2.distanceTransform(left, cv2.DIST_L2, 5).max() / 4, 2.6)

    def test_only_the_nearer_of_two_neighbours_carries_the_cord(self):
        far, near = ([m.name for m in a.marks] for a in drawn_pair().layers)
        self.assertNotIn("Cord", far)
        self.assertEqual(near.count("Cord"), 1)

    def test_a_part_gets_darker_where_a_nearer_one_begins(self):
        def tone(layer, low):
            found = []
            for mark in layer.marks:
                if mark.name.startswith("Row"):
                    ends = np.array([op[1] for op in mark.ops])
                    x, y = ends.T
                    band = (x > low) & (x < low + 12) & (abs(y - 360) < 40)
                    found += [light(mark.stroke)] * int(band.sum())
            return np.mean(found)

        far = drawn_pair().layers[0]
        alone = draw(Subject(pair().parts[1:], 4.0, ("right",))).layers[0]
        edge = min(x for x, y in threads(far)[:, 0] if abs(y - 360) < 40)
        self.assertLess(tone(far, edge), tone(alone, edge) - 15)

    def test_interlocking_parts_do_not_cover_each_other(self):
        def bar(xs, z):
            return np.vstack(
                [blob((x, 360, z(x)), 38, k, 400) for k, x in enumerate(xs)]
            )

        across = bar(range(200, 521, 40), lambda x: 60 if x < 360 else -60)
        down = bar(range(200, 521, 40), lambda y: 0)[:, [1, 0, 2]]
        other = down + [70, 0, 0]
        parts = [
            Part("across", "Across", "ink", across, 9.0),
            Part("one", "One", "clay", down - [90, 0, 0], 9.0),
            Part("two", "Two", "ochre", other, 9.0),
        ]
        what = Subject(parts, 4.0, ("across",))
        view, scene = stage(what), draw(what)
        self.assertEqual({a.id for a in scene.layers}, {"across", "one", "two"})
        for layer in scene.layers:
            i = [p.key for p in parts].index(layer.id)
            x, y = threads(layer).mean(1).astype(int).T
            self.assertGreater((view.owner[y, x] == i).mean(), 0.97)

    def test_small_part_gets_parallel_threads_from_edge_to_edge(self):
        big = subject(("big", "clay", (350, 350, 0), 100)).parts
        ligand = np.array([[340 + 5.0 * k, 350, 120] for k in range(6)])
        small = Part("small", "Small", "ink", ligand, 9.0)
        layers = draw(Subject([*big, small], 4.0, ("big",))).layers
        small = threads(next(a for a in layers if a.id == "small"))
        way = small[:, 1] - small[:, 0]
        turn = 2 * np.arctan2(way[:, 1], way[:, 0])
        self.assertGreater(abs(np.exp(1j * turn).mean()), 0.99)
        height = np.ptp(small.reshape(-1, 2), axis=0).min()
        self.assertGreater(np.linalg.norm(way, axis=1).max(), 0.8 * height)

    def test_tones_give_the_colour(self):
        first = placed_pair().layers[0]
        for mark in first.marks:
            color = mark.fill or mark.stroke
            self.assertGreater(int(color[4:], 16), int(color[:2], 16))
        self.assertNotEqual(first.marks[0].fill, drawn_pair().layers[0].marks[0].fill)

    def test_underlay_is_darker_than_every_thread_of_any_pigment(self):
        for pigment in ("000000", "FFFFFF", "0000FF", "FFFF00", *PALETTE.values()):
            silk = Silk(pigment)
            steps = [light(silk.tone(t)) for t in np.linspace(0, 1, 9)]
            self.assertEqual(steps, sorted(steps))
            self.assertGreater(steps[-1] - steps[0], 60)
            self.assertLess(light(silk.deep), 0.8 * steps[0])

    def test_drawing_is_repeatable(self):
        again = draw(pair())
        self.assertEqual(
            [(m.name, m.stroke, m.ops) for a in again.layers for m in a.marks],
            [(m.name, m.stroke, m.ops) for a in drawn_pair().layers for m in a.marks],
        )

    def test_a_large_part_is_sampled_in_batches(self):
        # OpenCV fails on 32,768 points or more in one call.
        y, x = np.mgrid[0:60, 0:80].astype(np.float32)
        field = np.dstack([x, 2 * y - x])
        nothing = np.zeros(1)
        patch = Patch([], np.array([100, 200]), *[nothing] * 5)
        points = np.random.default_rng(3).uniform((101, 201), (179, 259), (40, 1000, 2))
        found = patch.at(field, points)
        self.assertEqual(found.shape, (40, 1000, 2))
        spot = points - (100.5, 200.5)
        wanted = np.stack([spot[..., 0], 2 * spot[..., 1] - spot[..., 0]], -1)
        np.testing.assert_allclose(found, wanted, atol=0.1)

    def test_prefix_for_scenes(self):
        self.assertEqual(placed_pair().layers[0].id, "far-right")

    def test_trace_only_chain_and_broken_chain(self):
        turn = np.arange(60) * 0.6
        helix = np.stack(
            [360 + 40 * np.cos(turn), 200 + turn * 9, 40 * np.sin(turn)], 1
        )
        whole = Part("ca", "Trace", "sage", helix, 13.0, weight=8.0, guide=helix)
        halves = np.vstack([helix[:25] - [150, 0, 0], helix[35:] + [150, 0, 0]])
        broken = Part("cut", "Cut", "sage", halves, 13.0, weight=8.0, guide=halves)
        self.assertGreater(len(threads(draw(Subject([whole], 9.0, ())).layers[0])), 100)
        found = threads(draw(Subject([broken], 9.0, ())).layers[0])[:, 0, 0]
        self.assertTrue((found < 300).any() and (found > 420).any())
        self.assertFalse(((found > 330) & (found < 390)).any())

    def test_hidden_part_has_no_layer_and_ligand_has_one(self):
        ligand = Part("ion", "Ion", "ochre", np.array([[360.0, 250, 170]]), 9.0)
        big = subject(
            ("big", "clay", (360, 360, 0), 100), ("inside", "ink", (360, 360, 0), 20)
        )
        what = Subject([*big.parts, ligand], 4.0, ("big",))
        self.assertEqual({a.id for a in draw(what).layers}, {"big", "ion"})

    def test_many_parts_stay_within_the_budget(self):
        parts = []
        for k in range(10):
            at = (160 + 100 * (k % 5), 310 + 100 * (k // 5), k % 3)
            parts.append(Part(f"p-{k}", f"P {k}", "sage", blob(at, 48, k, 200), 9.0))
        scene = draw(Subject(parts, 3.0, ("p-0",)))
        self.assertEqual(len(scene.layers), 10)
        marks = [m for a in scene.layers for m in a.marks]
        self.assertLess(len(marks), 3000 * 10 / 60)
        self.assertLess(sum(len(m.ops) for m in marks), 40000)


if __name__ == "__main__":
    unittest.main()
