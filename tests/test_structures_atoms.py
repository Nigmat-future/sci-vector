"""The atoms look on small synthetic subjects. No network and no coordinates."""

import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "sci-vector"
sys.path.insert(0, str(BASE / "scripts"))

from harness.scene import Box, Scene
from structures.atoms import MOST, PAPER, RADII, _groups, atoms
from structures.library import Subject
from structures.surface import SIDE, Part

FINE = 2  # pixels per style unit in the checks


def part(key, tone, points, **options):
    return Part(key, f"Part {key}", tone, np.asarray(points, float), 9.0, **options)


def blob(center, radius, count, seed):
    """Evenly filled ball of atoms in style units."""
    rng = np.random.default_rng(seed)
    way = rng.normal(size=(count, 3))
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    points = way * (radius * rng.random((count, 1)) ** (1 / 3))
    return points + np.array(center, float)


def pair():
    left = part("left", "clay", blob((300, 350, 0), 85, 420, 0))
    right = part("right", "ink", blob((410, 370, -40), 85, 420, 1))
    return Subject([left, right], 8.0, ("left",))


def helix(count=60, turn=0.0, radius=70.0, rise=9.0, step=0.5):
    k = np.arange(count)
    x, z = radius * np.cos(step * k + turn), radius * np.sin(step * k + turn)
    return np.stack([360 + x, 90 + rise * k, z], 1)


def braid():
    """Two strands that pass in front of each other several times, never touching."""
    a, b = (helix(180, turn, rise=3.0, step=0.17) for turn in (0, np.pi))
    parts = [
        part("a", "clay", a, element=np.array(["C"] * 180)),
        part("b", "sage", b, element=np.array(["O"] * 180)),
    ]
    return Subject(parts, 9.0, ("a",))


def nearest(what):
    """Part of the nearest sphere surface in every pixel, or -1 on the page."""
    size = SIDE * FINE
    depth, owner = np.full((size, size), -1e4), np.full((size, size), -1)
    for i, one in enumerate(what.parts):
        radius = RADII[one.element[0]] * what.scale
        for x, y, z in one.points:
            u, v = (int((c - radius) * FINE) for c in (x, y))
            crop = np.s_[
                v : v + int(2 * radius * FINE) + 3, u : u + int(2 * radius * FINE) + 3
            ]
            row, column = np.indices(depth[crop].shape)
            away = ((column + u + 0.5) / FINE - x) ** 2 + (
                (row + v + 0.5) / FINE - y
            ) ** 2
            top = z + np.sqrt(np.maximum(radius**2 - away, 0))
            wins = (away < radius**2) & (top > depth[crop])
            depth[crop][wins], owner[crop][wins] = top[wins], i
    return owner


def draw(what, box=None, side=SIDE, **options):
    scene = Scene(side, side, "Test")
    atoms(scene, what, box or Box(0, 0, side, side), **options)
    return scene


def rings(ops, steps=12):
    """Flatten the curves of one mark to polylines."""
    t = np.linspace(0, 1, steps + 1)[1:, None]
    found = []
    for op in ops:
        if op[0] == "M":
            found.append(np.array([op[1]], float))
        elif op[0] == "C":
            a, (b, c, d) = found[-1][-1], (np.array(p, float) for p in op[1:])
            curve = (
                (1 - t) ** 3 * a
                + 3 * (1 - t) ** 2 * t * b
                + 3 * (1 - t) * t**2 * c
                + t**3 * d
            )
            found[-1] = np.vstack([found[-1], curve])
    return found


def winding(ops):
    """How often the closed paths of one mark go around every pixel."""
    total = np.zeros((SIDE * FINE, SIDE * FINE), np.int8)
    for ring in rings(ops):
        x, y = ring.T
        ahead = x @ np.roll(y, -1) > y @ np.roll(x, -1)
        one = np.zeros(total.shape, np.int8)
        fixed = np.round((ring * FINE - 0.5) * 64).astype(np.int32)
        cv2.fillPoly(one, [fixed], 1, cv2.LINE_8, 6)
        total += one if ahead else -one
    return total


def mark(layer, name):
    return next(m for m in layer.marks if m.name == name)


def commands(scene):
    return sum(len(m.ops) for a in scene.layers for m in a.marks)


def points(scene):
    return np.vstack(
        [r for a in scene.layers for m in a.marks for r in rings(m.ops, 4)]
    )


def solid(mask):
    """Share of the page in spots wider than the pixel edges of two drawings."""
    return cv2.erode(mask.astype(np.uint8), np.ones((3, 3), np.uint8)).mean()


class AtomsTests(unittest.TestCase):
    def test_every_part_is_its_own_layer_and_the_nearest_comes_last(self):
        scene = draw(pair())
        self.assertEqual([a.id for a in scene.layers], ["right", "left"])
        self.assertEqual([a.label for a in scene.layers], ["Part right", "Part left"])
        self.assertEqual({a.role for a in scene.layers}, {"node"})
        self.assertEqual(draw(pair(), prefix="x-").layers[0].id, "x-right")

    def test_marks_are_flat_fills_or_strokes_and_the_page_stays_open(self):
        for layer in draw(pair()).layers:
            names = [m.name for m in layer.marks]
            self.assertEqual(names[0], "Depth")
            self.assertEqual(names[-1], "Contour")
            for one in layer.marks:
                self.assertNotEqual(one.fill is None, one.stroke is None)
                self.assertEqual(one.opacity, 1)
                self.assertNotEqual(one.fill, PAPER)

    def test_art_stays_inside_its_box(self):
        box = Box(90, 150, 380, 380)
        for layer in draw(pair(), box, side=600).layers:
            for one in layer.marks:
                self.assertFalse(one.box.outside(box))

    def test_large_balls_of_a_tiny_molecule_fit_the_page(self):
        ends = [[60, 360, 0], [360, 60, 0], [660, 660, 0]]
        for one in (
            draw(Subject([part("a", "clay", ends)], 60.0, ("a",))).layers[0].marks
        ):
            self.assertFalse(one.box.outside(Box(0, 0, SIDE, SIDE)))

    def test_drawing_is_repeatable(self):
        first, second = draw(pair()), draw(pair())
        self.assertEqual(
            [(m.ops, m.fill, m.stroke) for a in first.layers for m in a.marks],
            [(m.ops, m.fill, m.stroke) for a in second.layers for m in a.marks],
        )

    def test_tones_colour_their_own_part_only(self):
        plain = draw(pair())
        for tone in ("00AA00", "000000", "FFFFFF"):
            other = draw(pair(), tones={"clay": tone})
            self.assertEqual(
                [m.fill for m in plain.get("right").marks],
                [m.fill for m in other.get("right").marks],
            )
            self.assertNotEqual(
                [m.fill for m in plain.get("left").marks],
                [m.fill for m in other.get("left").marks],
            )

    def test_parts_of_one_tone_differ(self):
        what = pair()
        what.parts[1].tone = "clay"
        a, b = (
            next(m for m in layer.marks if m.name == "Atoms").fill
            for layer in draw(what).layers
        )
        self.assertNotEqual(a, b)

    def test_both_fill_rules_agree(self):
        for what in (pair(), braid()):
            for layer in draw(what).layers:
                for one in layer.marks:
                    if one.fill:
                        around = winding(one.ops)
                        wrong = (around < 0) | (around > 1)
                        self.assertLess(solid(wrong), 1e-5, one.name)

    def test_interlocking_parts_show_what_a_sphere_depth_buffer_shows(self):
        what = braid()
        truth = nearest(what)
        drawn, cover = np.full(truth.shape, -1), np.zeros(truth.shape, int)
        for layer in draw(what).layers:
            inside = winding(mark(layer, "Depth").ops) > 0
            drawn[inside] = "ab".index(layer.id)
            cover += inside
        # Both strands lie in front somewhere, so no order of layers would do.
        for i in (0, 1):
            self.assertGreater((truth == i).sum(), 0.4 * (truth >= 0).sum())
        both = (drawn >= 0) & (truth >= 0)
        self.assertEqual(solid(both & (drawn != truth)), 0)
        self.assertLess(solid(drawn != truth), 1e-3)  # slivers that were left out
        self.assertLess(solid(cover > 1), 1e-4)

    def test_every_edge_is_an_arc_of_an_atom(self):
        what = pair()
        centre = np.vstack([p.points for p in what.parts])[:, :2]
        radius = RADII["C"] * what.scale
        for layer in draw(what).layers:
            found = np.vstack(rings(mark(layer, "Hairlines").ops, steps=3))
            away = np.linalg.norm(found[:, None] - centre[None], axis=2)
            self.assertLess(np.abs(away - radius).min(1).max(), 0.1)

    def test_neighbours_share_their_border(self):
        near, far = (
            {tuple(np.round(op[-1], 2)) for op in mark(a, "Contour").ops if op[1:]}
            for a in reversed(draw(pair()).layers)
        )
        self.assertGreater(len(near & far), 5)

    def test_contour_is_heavier_than_folds_and_hairlines(self):
        for layer in draw(pair()).layers:
            width = [mark(layer, n).width for n in ("Contour", "Folds", "Hairlines")]
            self.assertEqual(width, sorted(width, reverse=True))
            self.assertGreater(width[1], 1.3 * width[2])

    def test_pinholes_are_closed_but_real_openings_stay(self):
        solid = part("a", "clay", blob((360, 360, 0), 90, 420, 3))
        depth = mark(draw(Subject([solid], 8.0, ("a",))).layers[0], "Depth")
        self.assertEqual(len(rings(depth.ops)), 1)
        k = np.linspace(0, 2 * np.pi, 60, endpoint=False)
        loop = np.stack([360 + 150 * np.cos(k), 360 + 150 * np.sin(k), 0 * k], 1)
        depth = mark(
            draw(Subject([part("a", "clay", loop)], 8.0, ("a",))).layers[0], "Depth"
        )
        self.assertEqual(len(rings(depth.ops)), 2)

    def test_elements_have_their_own_tint_and_radius(self):
        row = [[150, 360, 0], [290, 360, 0], [430, 360, 0], [570, 360, 0]]
        names = np.array(["C", "N", "O", "FE"])
        scene = draw(Subject([part("a", "sage", row, element=names)], 20.0, ("a",)))
        fills = [m for m in scene.layers[0].marks if m.fill][1:]
        self.assertEqual(
            [m.name for m in fills], ["Carbon", "Oxygen", "Nitrogen", "Metal"]
        )
        self.assertEqual(len({m.fill for m in fills}), 4)
        for one, radius in zip(fills, (1.7, 1.52, 1.55, 1.7), strict=True):
            self.assertAlmostEqual(
                np.ptp(rings(one.ops)[0][:, 1]), 40 * radius, delta=0.2
            )

    def test_traces_get_one_residue_sized_disc_per_point(self):
        line = helix(radius=60, rise=9)
        guide = {"guide": line, "element": np.array(["C"] * 60)}
        for options in (guide, {"weight": 8.0, "guide": line}, {"weight": 8.0}):
            scene = draw(Subject([part("a", "clay", line, **options)], 6.0, ("a",)))
            fills = {m.name for m in scene.layers[0].marks if m.fill}
            self.assertEqual(fills, {"Depth", "Residues"})
            height = np.ptp(points(scene)[:, 1])
            self.assertAlmostEqual(height, 59 * 9 + 2 * 2 * 1.7 * 6, delta=1)

    def test_odd_parts(self):
        ball = part("ball", "ochre", blob((360, 360, 0), 90, 420, 4))
        inner = part("inner", "ink", blob((360, 360, 0), 15, 20, 5))
        ion = part("ion", "ink", [[360, 360, 150]], element=np.array(["ZN"]))
        empty = part(
            "bare", "sage", [[600, 600, 0], [640, 600, 0]], guide=np.zeros((0, 3))
        )
        scene = draw(Subject([ball, inner, ion, empty], 8.0, ("ball",)))
        self.assertEqual({a.id for a in scene.layers}, {"ball", "ion", "bare"})
        self.assertEqual(
            [a.id for a in draw(Subject([ion], 50.0, ("ion",))).layers], ["ion"]
        )

    def test_runs_of_residues_end_at_chain_breaks(self):
        line = np.stack([np.arange(40) * 3.8, np.zeros(40), np.zeros(40)], 1)
        line[20:, 0] += 30
        atoms_ = (
            line[:, None] + [[-1, 0, 0], [0, 0, 0], [1, 0, 0], [1, 1, 0]]
        ).reshape(-1, 3)
        names = np.array(["N", "C", "C", "O"] * 40)
        one = part("a", "clay", atoms_, guide=line, element=names)
        for level, count in ((0, 160), (1, 40), (2, 40), (3, 14), (4, 6), (5, 2)):
            group, _ = _groups(one, 1.0, level)
            self.assertEqual(group.max() + 1, count)
            self.assertFalse(set(group[:80]) & set(group[80:]))

    def test_large_assemblies_stay_light(self):
        parts = []
        for i in range(120):
            way = i * np.pi * (3 - 5**0.5)
            z = 1 - 2 * (i + 0.5) / 120
            flat = 230 * (1 - z * z) ** 0.5
            at = 360 + flat * np.cos(way), 360 + flat * np.sin(way), 230 * z
            parts.append(part(f"p{i}", ("sage", "clay")[i % 2], blob(at, 45, 500, i)))
        scene = draw(Subject(parts, 3.2, ("p0",)))
        keys = [a.id for a in scene.layers]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertGreater(len(keys), 40)
        self.assertLess(sum(len(a.marks) for a in scene.layers), 3000)
        self.assertLess(commands(scene), 10 * MOST)


if __name__ == "__main__":
    unittest.main()
