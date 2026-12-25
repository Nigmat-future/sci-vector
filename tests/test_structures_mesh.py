"""The mesh look on small synthetic subjects. No network and no coordinates."""

import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "sci-vector"
sys.path.insert(0, str(BASE / "scripts"))

from harness.exports import render_png, svg_text
from harness.scene import Box, Scene, mix
from structures.library import Subject
from structures.mesh import PAGE, PALETTE, _net, _sheet, mesh
from structures.shapes import resample
from structures.surface import SIDE, Part

NET = ("Net, back", "Net", "Net, front")


def coil(center, radius, count=70, turns=5.0):
    """A guide that winds down inside a ball, about 3.8 Angstrom per step."""
    t = np.linspace(-0.8, 0.8, count)
    wide = 0.6 * radius * np.sqrt(1 - t**2)
    angle = turns * 2 * np.pi * t
    path = [wide * np.cos(angle), radius * t, wide * np.sin(angle)]
    return np.stack(path, 1) + np.array(center, float)


def blob(center, radius, seed):
    """Evenly filled ball of atoms in style units."""
    rng = np.random.default_rng(seed)
    count = round(1500 * max(1, radius / 110) ** 3)
    way = rng.normal(size=(count, 3))
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    return way * (radius * rng.random((count, 1)) ** (1 / 3)) + np.array(center, float)


def ball(key, tone, center, radius, seed=0, **options):
    options.setdefault("guide", coil(center, radius))
    points = blob(center, radius, seed)
    return Part(key, f"Part {key}", tone, points, 9.0, **options)


def subject(*parts, scale=8.0):
    return Subject(list(parts), scale, (parts[0].key,))


def pair(**options):
    return subject(
        ball("left", "clay", (270, 350, 0), 110, 1),
        ball("right", "ink", (440, 370, -40), 110, 2),
        **options,
    )


def ligand(center, count=9, bond=11.0):
    """A zigzag of atoms joined by bonds of about 1.4 Angstrom."""
    k = np.arange(count) - count / 2
    flat = np.stack([k * bond * 0.85, (k % 2) * bond * 0.5, 0 * k], 1)
    return flat + np.array(center, float)


def draw(what, box=None, side=SIDE, **options):
    scene = Scene(side, side, "Test")
    mesh(scene, what, box or Box(0, 0, side, side), **options)
    return scene


def marks(layer, *names):
    return [m for m in layer.marks if m.name in names]


def spine(layer):
    return [m for m in layer.marks if m.name.startswith("Backbone")]


def ends(ops):
    """The points that a path passes through."""
    return np.array([op[-1] for op in ops if op[0] != "Z"], float)


def fill(ops):
    """Pixels covered by a closed mark, by the even-odd rule."""
    paths, line = [], []
    for op in ops:
        if op[0] == "M":
            line = [op[1]]
        elif op[0] == "Z":
            paths.append(np.round(np.array(line) * 16).astype(np.int32))
        else:
            line.append(op[-1])
    canvas = np.zeros((SIDE, SIDE), np.uint8)
    cv2.fillPoly(canvas, paths, 1, shift=4)
    return canvas > 0


def picture(scene, rule="nonzero"):
    text = svg_text(scene).replace("<svg ", f'<svg fill-rule="{rule}" ', 1)
    data = np.frombuffer(bytes(render_png(text, 540)), np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_UNCHANGED).astype(int)


class MeshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = draw(pair())

    def test_one_layer_per_part_holds_fill_net_backbone_and_contour(self):
        self.assertEqual([a.id for a in self.scene.layers], ["right", "left"])
        self.assertEqual(
            [a.label for a in self.scene.layers], ["Part right", "Part left"]
        )
        for layer in self.scene.layers:
            names = [m.name for m in layer.marks]
            self.assertEqual(layer.role, "node")
            self.assertEqual(names[0], "Fill")
            self.assertEqual(names[-1], "Contour")
            self.assertTrue(marks(layer, *NET))
            self.assertTrue(spine(layer))
            self.assertLessEqual(len(names), 10)

    def test_marks_are_solid_and_the_page_stays_clear(self):
        for layer in self.scene.layers:
            for mark in layer.marks:
                self.assertNotEqual(bool(mark.fill), bool(mark.stroke))
                self.assertEqual(mark.opacity, 1)
                self.assertNotEqual((mark.fill or mark.stroke).lstrip("#"), PAGE)
        self.assertEqual(picture(self.scene)[5, 5, 3], 0)

    def test_net_and_far_backbone_lie_below_the_near_backbone(self):
        for layer in self.scene.layers:
            names = [m.name for m in layer.marks]
            net = names.index("Net")
            self.assertLess(names.index("Backbone, far"), net)
            self.assertLess(net, names.index("Halo"))
            self.assertLess(names.index("Halo"), names.index("Backbone, front"))

    def test_wires_are_short_and_stay_inside_their_part(self):
        for layer in self.scene.layers:
            fine = np.ones((5, 5), np.uint8)
            inside = fill(marks(layer, "Fill")[0].ops).astype(np.uint8)
            inside = cv2.dilate(inside, fine) > 0
            sizes = []
            for mark in marks(layer, *NET):
                at = None
                for op in mark.ops:
                    spot = np.array(op[-1])
                    self.assertTrue(inside[int(spot[1]), int(spot[0])])
                    if op[0] == "C":
                        sizes.append(np.linalg.norm(spot - at))
                        x, y = ((spot + at) / 2).astype(int)
                        self.assertTrue(inside[y, x])
                    at = spot
            self.assertGreater(len(sizes), 500)
            self.assertLess(max(sizes), 22)
            # Even spacing: hardly any wire is much shorter than the usual one.
            self.assertGreater(np.percentile(sizes, 10), 0.4 * np.median(sizes))

    def test_a_narrow_strip_is_crossed_by_wires(self):
        # Too narrow for a vertex inside, so all wires run from edge to edge.
        depth, mask = np.zeros((SIDE, SIDE)), np.zeros((SIDE, SIDE), bool)
        mask[353:366, 200:400] = True
        shape = [
            resample(np.array([[200, 353], [400, 353], [400, 366], [200, 366]]), 4)
        ]
        sheet = _sheet(depth, mask, shape, (-1, 1))
        spots = np.vstack([ends(ops) for *_, ops in _net(sheet, shape, 10) if ops])
        for x in range(215, 400, 20):
            near = spots[np.abs(spots[:, 0] - x) < 10, 1]
            self.assertGreater(np.ptp(near), 10)

    def test_threads_are_chained(self):
        for layer in self.scene.layers:
            ops = [op for m in marks(layer, *NET) for op in m.ops]
            starts = sum(op[0] == "M" for op in ops)
            self.assertLess(starts, 0.55 * (len(ops) - starts))

    def test_backbone_never_shows_on_a_nearer_part(self):
        scene = draw(
            subject(
                ball("back", "sage", (360, 360, -120), 140, 1),
                ball("front", "clay", (380, 360, 120), 75, 2),
            )
        )
        back, front = scene.layers
        self.assertEqual((back.id, front.id), ("back", "front"))
        cover = fill(marks(front, "Fill")[0].ops)
        self.assertGreater(cover.sum(), 10000)
        for mark in [m for m in back.marks if m.fill]:
            self.assertLess((fill(mark.ops) & cover).sum(), 20)

    def test_interlocking_parts_hide_each_other_where_they_are_behind(self):
        # Each bar passes over the other one once, so no order alone is right.
        def bar(key, tone, y, tilt, seed):
            t = np.linspace(-1, 1, 40)[:, None]
            axis = np.array([360, y, 0]) + t * np.array([130, 0, tilt])
            rng = np.random.default_rng(seed)
            points = np.repeat(axis, 30, 0) + rng.normal(size=(1200, 3)) * 16
            return Part(key, key, tone, points, 9.0, guide=axis)

        a = bar("a", "clay", 350, 120, 1)
        b = bar("b", "ink", 372, -120, 2)
        layers = {v.id: v for v in draw(subject(a, b)).layers}
        cover = {k: fill(marks(v, "Fill")[0].ops) for k, v in layers.items()}
        self.assertLess((cover["a"] & cover["b"]).sum(), 30)
        for one, other in (("a", "b"), ("b", "a")):
            for mark in spine(layers[one]):
                self.assertLess((fill(mark.ops) & cover[other]).sum(), 20)

    def test_a_gap_in_the_guide_stays_open(self):
        t = np.linspace(200, 520, 40)
        guide = np.stack([t, 0 * t + 360, 0 * t], 1)
        guide = guide[(t < 300) | (t > 420)]
        points = blob((360, 360, 0), 200, 1) * (1, 0.5, 0.5) + (0, 180, 0)
        part = Part("one", "One", "clay", points, 9.0, guide=guide)
        layer = draw(subject(part)).layers[0]
        spots = np.vstack([ends(m.ops) for m in spine(layer)])
        self.assertTrue((spots[:, 0] < 306).any() and (spots[:, 0] > 414).any())
        self.assertFalse(((spots[:, 0] > 306) & (spots[:, 0] < 414)).any())
        # A chain without relief is drawn at full strength, before the net.
        self.assertEqual([m.name for m in spine(layer)], ["Backbone, front"])

    def test_tones_set_every_colour(self):
        what = subject(ball("one", "clay", (360, 360, 0), 60))
        plain = draw(what).layers[0]
        other = draw(what, tones={"clay": "0A7A0A"}).layers[0]
        front = marks(other, "Backbone, front")[0]
        self.assertEqual(front.fill.lstrip("#"), "0A7A0A")
        self.assertEqual(
            marks(plain, "Backbone, front")[0].fill.lstrip("#"), PALETTE["clay"]
        )
        self.assertEqual(
            marks(other, "Fill")[0].fill.lstrip("#"), mix("0A7A0A", PAGE, 0.9)
        )
        for a, b in zip(plain.marks, other.marks, strict=True):
            self.assertEqual(a.ops, b.ops)
            self.assertNotEqual((a.fill, a.stroke), (b.fill, b.stroke))

    def test_paper_tints_the_fill(self):
        small = ball("one", "clay", (360, 360, 0), 50)
        layer = draw(subject(small), paper="FFFFFF").layers[0]
        self.assertEqual(
            layer.marks[0].fill.lstrip("#"), mix(PALETTE["clay"], "FFFFFF", 0.9)
        )

    def test_box_and_prefix_place_the_art(self):
        box = Box(90, 150, 380, 380)
        what = subject(ball("one", "clay", (70, 650, 0), 60))
        scene = draw(what, box, side=600, prefix="far-1-")
        self.assertEqual([a.id for a in scene.layers], ["far-1-one"])
        for layer in scene.layers:
            for mark in layer.marks:
                self.assertGreaterEqual(mark.box.x, box.x)
                self.assertGreaterEqual(mark.box.y, box.y)
                self.assertLessEqual(mark.box.right, box.right)
                self.assertLessEqual(mark.box.bottom, box.bottom)

    def test_neighbours_of_one_tone_keep_a_seam(self):
        scene = draw(
            subject(
                ball("one", "clay", (320, 350, 0), 60, 1),
                ball("two", "clay", (415, 365, 0), 60, 2),
            )
        )
        a, b = (ends(marks(v, "Contour")[0].ops) for v in scene.layers)
        near = np.linalg.norm(a[:, None] - b[None], axis=2).min()
        self.assertGreater(near, 1.4)
        self.assertLess(near, 5)

    def test_both_fill_rules_give_one_picture(self):
        one, other = picture(self.scene), picture(self.scene, "evenodd")
        self.assertLess((np.abs(one - other).max(-1) > 24).mean(), 1e-4)

    def test_drawing_is_repeatable(self):
        one, other = (
            draw(subject(ball("one", "clay", (360, 360, 0), 60))).layers[0]
            for _ in range(2)
        )
        self.assertEqual([m.ops for m in one.marks], [m.ops for m in other.marks])

    def test_budget(self):
        ops = sum(len(m.ops) for a in self.scene.layers for m in a.marks)
        self.assertLess(ops, 12000)

    def test_ligand_gets_sticks(self):
        atoms = ligand((300, 350, 95))
        empty = np.empty((0, 3))
        heme = Part("heme", "Heme", "ink", atoms, 9.0, guide=empty)
        host = ball("host", "clay", (300, 350, 0), 80, 1)
        scene = draw(subject(host, heme))
        layer = next(v for v in scene.layers if v.id == "heme")
        self.assertFalse(spine(layer))
        sticks = fill(marks(layer, "Sticks")[0].ops)
        # The middle of a bond is covered, a point beside the zigzag is not.
        middle = atoms[4:6, :2].mean(0).astype(int)
        self.assertTrue(sticks[middle[1], middle[0]])
        self.assertFalse(sticks[middle[1] + 12, middle[0]])

    def test_points_too_dense_for_bonds_get_no_sticks(self):
        crowd = blob((360, 360, 0), 40, 3)[:400]
        layer = draw(subject(Part("one", "One", "clay", crowd, 9.0))).layers[0]
        self.assertFalse(marks(layer, "Sticks"))

    def test_large_part_without_guide_has_a_net_only(self):
        layer = draw(subject(ball("one", "clay", (360, 360, 0), 80, guide=None)))
        layer = layer.layers[0]
        self.assertFalse(spine(layer) or marks(layer, "Sticks"))
        self.assertTrue(marks(layer, *NET))

    def test_one_point_per_residue(self):
        k = np.arange(60)
        turn = [36 * np.cos(0.6 * k), 36 * np.sin(0.6 * k), 10.4 * k - 300]
        points = np.stack(turn, 1)[:, [0, 2, 1]] + (360, 360, 0)
        part = Part("rod", "Rod", "clay", points, 9.0, weight=8.0, guide=points)
        layer = draw(subject(part, scale=4.0)).layers[0]
        self.assertTrue(spine(layer))
        coarse = Part("few", "Few", "clay", points[:20], 9.0, weight=8.0)
        layer = draw(subject(coarse, scale=4.0)).layers[0]
        self.assertTrue(marks(layer, "Sticks"))

    def test_tiny_hidden_and_short_parts(self):
        host = ball("host", "clay", (360, 360, 0), 80, 1)
        hidden = ball("hidden", "sage", (360, 360, -20), 30, 2)
        dot = Part("dot", "Dot", "ink", np.array([[360.0, 360, 110]]), 9.0)
        two = np.array([[120.0, 120, 0], [128.0, 126, 0]])
        short = Part("short", "Short", "steel", two, 9.0, guide=two)
        scene = draw(subject(host, hidden, dot, short))
        self.assertEqual({a.id for a in scene.layers}, {"host", "dot", "short"})
        for layer in scene.layers:
            self.assertTrue(all(m.ops for m in layer.marks))

    def test_crowded_chain_keeps_only_its_nearest_stretches(self):
        guide = coil((360, 360, 0), 70, count=1400, turns=60)
        crowded = ball("one", "clay", (360, 360, 0), 70, guide=guide)
        layer = draw(subject(crowded, scale=3.0)).layers[0]
        ground = fill(marks(layer, "Fill")[0].ops)
        bold = np.logical_or.reduce([fill(m.ops) for m in spine(layer)])
        self.assertGreater(bold.sum(), 0.05 * ground.sum())
        self.assertLess(bold.sum(), 0.5 * ground.sum())


if __name__ == "__main__":
    unittest.main()
