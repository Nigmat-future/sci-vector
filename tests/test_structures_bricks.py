"""The building-brick look on small synthetic subjects. No network."""

import sys
import unittest
from pathlib import Path

import numpy as np
import pyclipper

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "sci-vector"
sys.path.insert(0, str(BASE / "scripts"))

from harness.scene import Box, Scene
from structures import bricks as look
from structures.bricks import bricks
from structures.library import Subject
from structures.shapes import area, both, offset
from structures.surface import SIDE, Part

FULL = Box(0, 0, SIDE, SIDE)


def blob(center, radius, seed, scale=4.0):
    """Evenly filled ball with the atom density of a protein."""
    rng = np.random.default_rng(seed)
    count = max(3, round(0.05 * 4.19 * (radius / scale) ** 3))
    way = rng.normal(size=(count, 3))
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    return way * (radius * rng.random((count, 1)) ** (1 / 3)) + np.array(center, float)


def ball(key, tone, center, radius, seed=0):
    return Part(key, f"Part {key}", tone, blob(center, radius, seed), 9.0)


def pair(tones=("clay", "ink")):
    return Subject(
        [
            ball("left", tones[0], (270, 350, 0), 110, 1),
            ball("right", tones[1], (440, 370, -40), 110, 2),
        ],
        4.0,
        ("left",),
    )


def strand(key="chain", count=60, gap=0.0):
    """A helix of CA atoms only, one point per residue."""
    turn = np.arange(count) * 1.745
    line = np.stack([9.2 * np.cos(turn), np.arange(count) * 6.0, 9.2 * np.sin(turn)], 1)
    line[count // 2 :, 1] += gap
    line += np.array([360.0, 360 - line[:, 1].mean(), 0]) * (1, 1, 0)
    return Part(key, f"Part {key}", "sage", line, 12.0, weight=7.8, guide=line)


def draw(what, box=FULL, **options):
    scene = Scene(SIDE, SIDE, "Test")
    bricks(scene, what, box, **options)
    return scene


def rings(ops, steps=6):
    """Flatten the curves of one mark to closed polylines."""
    t = np.linspace(0, 1, steps + 1)[1:, None]
    found, line = [], []
    for op in ops:
        if op[0] == "M":
            line = [np.array([op[1]], float)]
        elif op[0] == "L":
            line.append(np.array([op[1]], float))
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


def filled(ops, rule):
    tool = pyclipper.Pyclipper()
    paths = [np.round(r * 1024).astype(int).tolist() for r in rings(ops)]
    tool.AddPaths(paths, pyclipper.PT_SUBJECT, True)
    solution = tool.Execute(pyclipper.CT_UNION, rule, rule)
    return sum(pyclipper.Area(p) for p in solution) / 1024**2


def mark(layer, name):
    return next(m for m in layer.marks if m.name == name)


def body(layer):
    return rings(mark(layer, "Joints").ops)


def covers(layer, x, y):
    spot = np.array([(x, y), (x + 1, y), (x + 1, y + 1), (x, y + 1)], float)
    return area(both([spot], body(layer))) > 0.5


def cells(subject):
    lattice = look._lattice(subject)
    return look._fill(subject, lattice), lattice


class BricksTests(unittest.TestCase):
    def test_every_visible_part_is_one_layer(self):
        scene = draw(pair())
        self.assertEqual({a.id for a in scene.layers}, {"left", "right"})
        self.assertEqual({a.label for a in scene.layers}, {"Part left", "Part right"})
        for layer in scene.layers:
            self.assertEqual(layer.role, "node")
            names = [m.name for m in layer.marks]
            self.assertEqual(len(names), len(set(names)))
            self.assertEqual(names[0], "Joints")
            for face in ("Tops", "Right sides", "Left sides", "Stud sides", "Studs"):
                self.assertIn(face, names)

    def test_hidden_part_leaves_no_layer(self):
        subject = Subject(
            [
                ball("front", "clay", (360, 360, 150), 150, 1),
                ball("behind", "ink", (360, 360, -150), 40, 2),
            ],
            4.0,
            ("front",),
        )
        self.assertEqual([a.id for a in draw(subject).layers], ["front"])

    def test_nearest_part_comes_last(self):
        self.assertEqual([a.id for a in draw(pair()).layers], ["right", "left"])

    def test_page_stays_transparent(self):
        scene = draw(pair())
        self.assertNotIn("ground", {a.id for a in scene.layers})
        for item in (m for a in scene.layers for m in a.marks):
            self.assertIsNotNone(item.fill)
            self.assertIsNone(item.stroke)
            self.assertNotEqual(item.fill.lstrip("#"), look.PAPER)

    def test_art_stays_inside_its_box(self):
        box = Box(90, 150, 380, 380)
        wide = Subject([ball("big", "sage", (360, 360, 0), 400)], 9.0, ("big",))
        for subject in (pair(), wide):
            scene = draw(subject, box)
            self.assertTrue(scene.layers)
            for item in (m for a in scene.layers for m in a.marks):
                points = np.vstack(rings(item.ops))
                self.assertTrue((points >= [box.x, box.y]).all())
                self.assertTrue((points <= [box.right, box.bottom]).all())

    def test_drawing_is_repeatable(self):
        first, second = (
            [(m.name, m.fill, m.ops) for a in draw(pair()).layers for m in a.marks]
            for _ in range(2)
        )
        self.assertEqual(first, second)

    def test_colour_follows_the_tone(self):
        plain = {a.id: a for a in draw(pair()).layers}
        other = {a.id: a for a in draw(pair(), tones={"clay": "7A3FB0"}).layers}
        fills = {k: [m.fill for m in plain[k].marks] for k in plain}
        self.assertEqual(fills["right"], [m.fill for m in other["right"].marks])
        for item, old in zip(other["left"].marks, fills["left"]):
            self.assertNotEqual(item.fill, old)
        red, green, blue = (
            int(mark(other["left"], "Left sides").fill[i : i + 2], 16)
            for i in (0, 2, 4)
        )
        self.assertGreater(blue, red)
        self.assertGreater(red, green)

    def test_any_pigment_gives_three_face_tones(self):
        for pigment in ("000000", "FFFFFF", "F7BF2F"):
            left = draw(pair(), tones={"clay": pigment}).get("left")
            tones = [mark(left, n).fill for n in ("Tops", "Left sides", "Right sides")]
            light = [sum(int(t[i : i + 2], 16) for i in (0, 2, 4)) for t in tones]
            self.assertEqual(light, sorted(light, reverse=True))
            self.assertGreater(len(set(tones)), 1)

    def test_neighbours_of_one_tone_differ_and_keep_a_joint(self):
        a, b = draw(pair(("clay", "clay"))).layers
        self.assertNotEqual(mark(a, "Tops").fill, mark(b, "Tops").fill)
        kinds = ("Tops", "Right sides", "Left sides")
        wide = [
            offset(
                [r for m in v.marks if m.name.startswith(kinds) for r in rings(m.ops)],
                0.5,
            )
            for v in (a, b)
        ]
        self.assertGreater(min(map(area, wide)), 1000)
        self.assertEqual(both(*wide), [])

    def test_fill_rules_agree(self):
        for item in (m for a in draw(pair()).layers for m in a.marks):
            odd = filled(item.ops, pyclipper.PFT_EVENODD)
            self.assertAlmostEqual(odd, filled(item.ops, pyclipper.PFT_NONZERO), 2)

    def test_mark_budget(self):
        rng = np.random.default_rng(3)
        way = rng.normal(size=(120, 3))
        way /= np.linalg.norm(way, axis=1, keepdims=True)
        tones = tuple(look.PALETTE)
        shell = Subject(
            [
                ball(f"p{i}", tones[i % 7], (360, 360, 0) + 250 * w, 42, i)
                for i, w in enumerate(way)
            ],
            2.2,
            ("p0",),
        )
        scene = draw(shell)
        marks = [m for a in scene.layers for m in a.marks]
        self.assertGreater(len(scene.layers), 40)
        self.assertLess(len(marks), 3000)
        self.assertLess(sum(len(m.ops) for m in marks), 40_000)


class OcclusionTests(unittest.TestCase):
    def test_nearest_cell_owns_each_line_of_sight(self):
        rng = np.random.default_rng(5)
        owner = np.where(rng.random((7, 6, 5)) < 0.3, rng.integers(0, 3, (7, 6, 5)), -1)
        sight = look._look(owner)
        for q in sight.cell:
            self.assertGreaterEqual(owner[tuple(q)], 0)
        # Follow each ray toward the viewer: it must leave through empty cells.
        spots = sight.corner + look.HALVES[sight.half].mean(1)
        for spot, cell in zip(spots, sight.cell):
            for depth in np.arange(cell.sum() / 3 + 1.4, 9, 0.02):
                at = np.array([*spot, 0.0]) + depth - spot.sum() / 3
                step = np.floor(at).astype(int)
                inside = (step >= 0).all() and (step < owner.shape).all()
                if inside and step.sum() > cell.sum():
                    self.assertEqual(owner[tuple(step)], -1)

    def test_each_triangle_is_drawn_once(self):
        owner, _ = cells(pair())
        sight = look._look(owner)
        spots = np.column_stack([sight.corner, sight.half])
        self.assertEqual(len(np.unique(spots, axis=0)), len(spots))

    def test_layers_do_not_overlap(self):
        a, b = (body(v) for v in draw(pair()).layers)
        # Only the strip that closes the hairline may be shared.
        self.assertLess(area(both(a, b)), 0.01 * min(area(a), area(b)))

    def test_interlocking_parts_each_show_where_they_are_nearer(self):
        def bar(key, tone, tilt, seed):
            points = np.vstack(
                [
                    blob((x, 360, tilt * (x - 360)), 45, seed + k)
                    for k, x in enumerate(range(180, 541, 30))
                ]
            )
            return Part(key, f"Part {key}", tone, points, 9.0)

        subject = Subject(
            [bar("a", "clay", 0.8, 0), bar("b", "ink", -0.8, 50)], 4.0, ()
        )
        layers = {v.id: v for v in draw(subject).layers}
        self.assertTrue(covers(layers["a"], 520, 360))
        self.assertFalse(covers(layers["b"], 520, 360))
        self.assertTrue(covers(layers["b"], 200, 360))
        self.assertFalse(covers(layers["a"], 200, 360))

    def test_view_is_not_turned_or_mirrored(self):
        subject = Subject(
            [
                ball("high", "clay", (200, 180, 0), 70, 1),
                ball("low", "ink", (520, 500, 60), 70, 2),
            ],
            4.0,
            (),
        )
        for layer, centre in zip(draw(subject).layers, ((200, 180), (520, 500))):
            points = np.vstack(body(layer))
            middle = (points.min(0) + points.max(0)) / 2
            self.assertLess(np.abs(middle - centre).max(), 16)
            self.assertLess(np.abs(np.ptp(points, 0) - 140).max(), 50)

    def test_studs_stay_on_their_own_face(self):
        size = 40.0
        lattice = look.Lattice(size, np.zeros(3), (1, 1, 1))
        top = lattice.page([(0, 0), (1, 0), (1, 1), (0, -1)])[[0, 2, 1, 3]]
        x, y = lattice.page((0.5, 0))
        for halves in ((0, 1), (0,), (1,)):
            shapes = look._stud(float(x), float(y), size, halves, 1.0)
            for ops in shapes[:2]:
                stud = rings(ops)
                self.assertAlmostEqual(area(both(stud, [top])), area(stud), 1)
                if len(halves) == 1:
                    side = 1 if halves == (0,) else -1
                    self.assertGreater(((stud[0][:, 0] - x) * side).min(), 0.9)


class LatticeTests(unittest.TestCase):
    def test_blocks_are_boxes_of_one_part(self):
        owner, _ = cells(pair())
        sight = look._look(owner)
        longest = 0
        for i in np.unique(sight.block):
            mine = np.unique(sight.cell[sight.block == i], axis=0)
            self.assertEqual(len({int(owner[tuple(q)]) for q in mine}), 1)
            span = np.ptp(mine, 0) + 1
            self.assertEqual(span[0], 1)
            self.assertLessEqual(span[1] * span[2], 8)
            longest = max(longest, span.max())
        self.assertGreater(longest, 2)
        self.assertLess(sight.block.max(), len(np.unique(sight.cell, axis=0)) * 8)

    def test_solid_part_has_no_holes_and_one_piece(self):
        owner, _ = cells(pair())
        for i in range(2):
            self.assertEqual(look._pieces(owner, i)[0], 1)
        pits = (owner < 0) & (look._near(owner) > 4)
        self.assertFalse(pits.any())

    def test_thin_linker_keeps_a_chain_in_one_piece(self):
        a, b = blob((200, 360, 0), 80, 1), blob((520, 360, 0), 80, 2)
        x = np.linspace(200, 520, 22)
        linker = np.stack([x, np.full(22, 360.0), np.zeros(22)], 1)
        points = np.vstack([a, b, linker])
        for guide, pieces in ((linker, 1), (linker[[0, 1, 20, 21]], 2)):
            part = Part("one", "One", "ink", points, 9.0, guide=guide)
            owner, _ = cells(Subject([part], 4.0, ("one",)))
            self.assertEqual(look._pieces(owner, 0)[0], pieces)

    def test_small_ligand_keeps_a_block(self):
        ligand = Part("lig", "Part lig", "ochre", blob((360, 360, 118), 6, 1), 9.0)
        subject = Subject([ball("big", "clay", (360, 360, 0), 120), ligand], 4.0, ())
        owner, _ = cells(subject)
        self.assertGreaterEqual((owner == 1).sum(), 2)
        self.assertEqual([a.id for a in draw(subject).layers], ["big", "lig"])

    def test_cell_size_follows_the_molecule(self):
        for scale, radius in ((2.5, 260), (6.0, 260), (12.0, 260)):
            subject = Subject([ball("one", "ink", (360, 360, 0), radius)], scale, ())
            subject.parts[0].points = blob((360, 360, 0), radius, 1, scale)
            owner, lattice = cells(subject)
            shown = len(np.unique(look._look(owner).cell, axis=0))
            self.assertGreaterEqual(lattice.size, 2 * scale)
            self.assertTrue(200 < shown < 1000, shown)


class RobustTests(unittest.TestCase):
    def test_chain_of_alpha_carbons_only(self):
        for gap, pieces in ((0, 1), (90, 2)):
            subject = Subject([strand(gap=gap)], 4.0, ("chain",))
            owner, _ = cells(subject)
            self.assertEqual(look._pieces(owner, 0)[0], pieces)
            self.assertEqual([a.id for a in draw(subject).layers], ["chain"])

    def test_tiny_and_doubled_parts(self):
        one = Part("one", "One", "stone", np.array([[360.0, 360, 0]]), 9.0)
        two = Part("two", "Two", "blush", np.array([[360.0, 360, 0], [366, 360, 0]]), 9)
        for parts in ([one], [two], [one, two]):
            scene = draw(Subject(parts, 12.0, ()))
            self.assertTrue(scene.layers)
            self.assertTrue(all(a.marks for a in scene.layers))

    def test_art_beyond_the_canvas_is_left_out(self):
        far = Subject([ball("far", "ink", (-900, 360, 0), 60)], 4.0, ())
        self.assertEqual(draw(far).layers, [])

    def test_prefix_and_paper(self):
        scene = draw(pair(), prefix="x-", paper="102030")
        self.assertEqual([a.id for a in scene.layers], ["x-right", "x-left"])
        back = [mark(v.layers[0], "Tops").fill for v in (scene, draw(pair()))]
        self.assertNotEqual(*back)


if __name__ == "__main__":
    unittest.main()
