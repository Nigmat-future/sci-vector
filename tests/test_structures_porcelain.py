"""The porcelain look on small synthetic subjects. No network and no coordinates."""

import sys
import unittest
from functools import lru_cache
from itertools import pairwise
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "sci-vector"
sys.path.insert(0, str(BASE / "scripts"))

from harness.scene import Box, Scene
from structures.library import Subject
from structures.porcelain import PAGE, PALETTE, _pigments, porcelain
from structures.surface import SIDE, Part

FINE = 1  # test pixels per style unit


def blob(center, radius, seed, count=None):
    """Evenly filled ball of atoms in style units."""
    rng = np.random.default_rng(seed)
    count = count or round(2600 * max(1, radius / 110) ** 3)
    way = rng.normal(size=(count, 3))
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    return way * (radius * rng.random((count, 1)) ** (1 / 3)) + np.array(center, float)


def rod(a, b, seed, radius=38):
    """A straight rod of atoms, to be crossed with another one."""
    rng = np.random.default_rng(seed)
    along = np.linspace(np.array(a, float), np.array(b, float), 1800)
    return along + blob((0, 0, 0), radius, seed, len(along)) + rng.normal(size=(1, 3))


def subject(*parts, scale=4.0, **options):
    made = [Part(key, f"Part {key}", tone, points, 9.0) for key, tone, points in parts]
    return Subject(made, scale, (made[0].key,), **options)


@lru_cache
def pair():
    return subject(
        ("left", "clay", blob((270, 350, 0), 110, 0)),
        ("right", "ink", blob((440, 370, -40), 110, 1)),
    )


@lru_cache
def woven():
    """Each rod is nearer than the other one at one of two crossings."""
    front = np.vstack(
        [
            rod((180, 280, 60), (540, 280, 60), 1),
            rod((180, 440, -60), (540, 440, -60), 2),
        ]
    )
    back = np.vstack([rod((360, 180, 0), (360, 540, 0), 3)])
    return subject(("bars", "ochre", front), ("post", "ink", back))


def draw(what, box=None, side=SIDE, **options):
    scene = Scene(side, side, "Test")
    porcelain(scene, what, box or Box(0, 0, side, side), **options)
    return scene


@lru_cache
def drawn(what):
    return draw(what())


def named(layer, start):
    return [m for m in layer.marks if m.name.startswith(start)]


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
        else:
            found.append(np.vstack(line))
    return found


def fixed(ring):
    return np.rint(ring * FINE * 16).astype(np.int32)


def filled(marks):
    """Pixels covered by any of the marks, filled even-odd as PowerPoint does."""
    total = np.zeros((SIDE * FINE,) * 2, np.uint8)
    for mark in marks:
        spot = np.zeros_like(total)
        cv2.fillPoly(spot, [fixed(r) for r in rings(mark.ops)], 1, shift=4)
        total |= spot
    return total > 0


def wound(mark):
    """Pixels covered by one mark, filled non-zero as SVG does."""
    turns = np.zeros((SIDE * FINE,) * 2, np.int8)
    for ring in rings(mark.ops):
        low = np.floor(ring.min(0) * FINE).astype(int) - 1
        size = np.ceil(ring.max(0) * FINE).astype(int) + 2 - low
        spot = np.zeros(size[::-1], np.int8)
        points = fixed(ring) - 16 * low.astype(np.int32)
        cv2.fillPoly(spot.view(np.uint8), [points], 1, shift=4)
        x, y = ring.T
        if x @ np.roll(y, -1) < y @ np.roll(x, -1):
            spot = -spot
        x0, y0 = np.maximum(low, 0)
        inner = spot[y0 - low[1] :, x0 - low[0] :]
        home = turns[y0 : y0 + inner.shape[0], x0 : x0 + inner.shape[1]]
        home += inner[: home.shape[0], : home.shape[1]]
    return turns != 0


def light(color):
    r, g, b = (int(color[i : i + 2], 16) for i in (0, 2, 4))
    return 0.299 * r + 0.587 * g + 0.114 * b


def nodes(scene):
    return sum(len(m.ops) for layer in scene.layers for m in layer.marks)


class PorcelainTests(unittest.TestCase):
    def test_every_part_is_one_layer_with_its_own_key_and_label(self):
        scene = drawn(pair)
        self.assertEqual([a.id for a in scene.layers], ["right", "left"])
        for layer in scene.layers:
            self.assertEqual(layer.label, f"Part {layer.id}")
            self.assertEqual(layer.role, "node")
            self.assertTrue(layer.marks)

    def test_only_solid_fills(self):
        for layer in drawn(pair).layers:
            for mark in layer.marks:
                self.assertIsNone(mark.stroke)
                self.assertRegex(mark.fill, r"^[0-9A-F]{6}$")
                self.assertTrue(0 < mark.opacity <= 1)

    def test_tones_climb_in_small_nested_steps(self):
        for layer in drawn(pair).layers:
            glaze = layer.marks[len(named(layer, "Shadow"))]
            self.assertEqual(glaze.name, "Glaze")
            ground = cv2.dilate(filled([glaze]).astype(np.uint8), np.ones((3, 3)))
            for name, way in (("Light", 1), ("Shade", -1)):
                steps = [glaze, *named(layer, name)]
                self.assertGreater(len(steps), 4)
                for low, high in pairwise(steps):
                    self.assertGreater(way * (light(high.fill) - light(low.fill)), 0)
                    self.assertLess(abs(light(high.fill) - light(low.fill)), 14)
                    self.assertEqual(high.opacity, 1)
                    self.assertFalse((filled([high]) & (ground == 0)).any())

    def test_reflections_lie_on_the_lit_side_of_the_body(self):
        for layer in drawn(pair).layers:
            body = filled(named(layer, "Glaze"))
            shine = filled(named(layer, "Reflection"))
            self.assertGreater(shine.sum(), 100)
            self.assertFalse((shine & ~body).any())
            middle, spot = (np.argwhere(m).mean(0) for m in (body, shine))
            self.assertLess(spot.sum(), middle.sum())
            self.assertEqual(named(layer, "Reflection")[0].fill, "FFFFFF")

    def test_page_stays_transparent(self):
        scene = drawn(pair)
        art = [m for a in scene.layers for m in a.marks]
        self.assertNotIn(PAGE, {m.fill for m in art})
        self.assertLess(filled(art).mean(), 0.45)
        # Whatever falls beside the bodies is a faint shadow.
        body = cv2.dilate(
            filled([m for m in art if m.name == "Glaze"]).astype(np.uint8),
            np.ones((3, 3)),
        )
        for mark in art:
            if not mark.name.startswith("Shadow"):
                self.assertFalse((filled([mark]) & (body == 0)).any(), mark.name)
            else:
                self.assertLess(mark.opacity, 0.08)

    def test_shadow_belongs_to_its_part_and_spares_those_behind(self):
        behind, front = drawn(pair).layers
        for layer in (behind, front):
            self.assertGreater(len(named(layer, "Shadow")), 4)
        far = cv2.erode(
            filled(named(behind, "Glaze")).astype(np.uint8), np.ones((7, 7))
        )
        over = filled(named(front, "Shadow")) & ~filled(named(front, "Glaze"))
        self.assertFalse((over & (far > 0)).any())

    def test_only_the_part_behind_darkens_at_the_contact(self):
        behind, front = drawn(pair).layers
        self.assertGreater(len(named(behind, "Contact")), 3)
        dark = filled(named(behind, "Contact")).sum()
        self.assertLess(filled(named(front, "Contact")).sum(), 0.2 * dark)

    def test_no_page_shows_between_touching_parts(self):
        bodies = [filled(named(a, "Glaze")) for a in drawn(pair).layers]
        both = bodies[0] | bodies[1]
        closed = cv2.morphologyEx(
            both.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)
        )
        middle = np.s_[300 * FINE : 420 * FINE, 320 * FINE : 390 * FINE]
        self.assertFalse(((closed > 0) & ~both)[middle].any())

    def test_interlocking_parts_keep_what_is_nearer(self):
        scene = drawn(woven)
        cover = {a.id: filled(named(a, "Glaze")) for a in scene.layers}
        top = scene.layers[-1].id
        for y, nearer in ((280, "bars"), (440, "post")):
            at = (y * FINE, 360 * FINE)
            seen = top if cover[top][at] else scene.layers[0].id
            self.assertEqual(seen, nearer)
            self.assertTrue(cover[nearer][at])

    def test_fill_rules_agree(self):
        ring = [
            blob((360 + 150 * c, 360 + 150 * s, 0), 46, k, 700)
            for k, (c, s) in enumerate(
                (np.cos(a), np.sin(a)) for a in np.linspace(0, 6.28, 12, False)
            )
        ]
        looped = draw(subject(("ring", "sage", np.vstack(ring))))
        self.assertGreater(len(rings(looped.layers[0].marks[-1].ops)), 0)
        for scene in (drawn(pair), drawn(woven), looped):
            for layer in scene.layers:
                for mark in layer.marks:
                    differ = filled([mark]) != wound(mark)
                    # Outline pixels belong to a hole or not, depending on the call.
                    core = cv2.erode(differ.astype(np.uint8), np.ones((3, 3)))
                    self.assertFalse(core.any(), mark.name)

    def test_art_stays_inside_its_box(self):
        box = Box(90, 150, 380, 380)
        corner = subject(
            ("a", "clay", blob((40, 50, 0), 70, 1)),
            ("b", "ink", blob((690, 670, 0), 70, 2)),
        )
        for what in (pair(), corner):
            scene = draw(what, box, 600)
            self.assertEqual(len(scene.layers), 2)
            for layer in scene.layers:
                for mark in layer.marks:
                    points = np.vstack(rings(mark.ops))
                    self.assertTrue((points >= [box.x - 1e-6, box.y - 1e-6]).all())
                    self.assertTrue(
                        (points <= [box.right + 1e-6, box.bottom + 1e-6]).all()
                    )

    def test_colour_follows_the_tone(self):
        plain = {a.id: named(a, "Glaze")[0].fill for a in drawn(pair).layers}
        self.assertEqual(
            set(PALETTE), {"ink", "steel", "clay", "ochre", "sage", "blush", "stone"}
        )
        for clay, ink in (("00AA00", PALETTE["ink"]), ("0A0A0A", "FFFFFF")):
            scene = draw(pair(), tones={"clay": clay, "ink": ink})
            fills = {a.id: named(a, "Glaze")[0].fill for a in scene.layers}
            self.assertLess(abs(light(fills["left"]) - light(clay)), 30)
            self.assertLess(abs(light(fills["right"]) - light(ink)), 30)
            if ink == PALETTE["ink"]:
                self.assertEqual(fills["right"], plain["right"])

    def test_neighbours_of_one_tone_differ(self):
        twins = subject(
            ("a", "sage", blob((270, 350, 0), 80, 0)),
            ("b", "sage", blob((400, 370, -40), 80, 1)),
        )
        behind, front = draw(twins).layers
        self.assertTrue(named(behind, "Contact"))
        one, other = (light(named(a, "Glaze")[0].fill) for a in (behind, front))
        self.assertGreater(abs(one - other), 8)
        for tone in (PALETTE["sage"], "FFFFFF", "FF0000"):
            pigments = _pigments(twins.parts * 2, {"sage": tone})
            self.assertEqual(len(set(pigments[:3])), 3)

    def test_drawing_is_repeatable(self):
        again = draw(pair())
        self.assertEqual(
            [(m.name, m.fill, m.ops) for a in drawn(pair).layers for m in a.marks],
            [(m.name, m.fill, m.ops) for a in again.layers for m in a.marks],
        )

    def test_hidden_parts_get_no_layer_and_small_ones_stay(self):
        scene = draw(
            subject(
                ("big", "clay", blob((350, 350, 0), 120, 0)),
                ("hidden", "ink", blob((350, 350, 0), 30, 1, 200)),
                ("small", "sage", blob((350, 350, 130), 12, 2, 40)),
            )
        )
        self.assertEqual([a.id for a in scene.layers], ["big", "small"])

    def test_sparse_and_tiny_subjects(self):
        rng = np.random.default_rng(5)
        walk = np.cumsum(rng.normal(size=(60, 3)) * 15, 0)
        walk += np.array([360, 360, 0]) - walk.mean(0)
        trace = Part("ca", "Trace", "steel", walk, 14.0, weight=8.0, guide=walk)
        atoms = Part("ion", "Ion", "blush", blob((200, 200, 0), 4, 4, 3), 9.0)
        scene = draw(Subject([trace, atoms], 4.0, ("ca",)), prefix="far-")
        self.assertEqual({a.id for a in scene.layers}, {"far-ca", "far-ion"})

    def test_budget_of_a_large_assembly(self):
        rng = np.random.default_rng(3)
        tones = list(PALETTE)
        parts = [
            Part(
                f"c{i}",
                f"Chain {i}",
                tones[i % 7],
                blob(
                    (110 + i % 12 * 45, 110 + i // 12 * 55, rng.normal() * 60),
                    30,
                    i,
                    300,
                ),
                9.0,
            )
            for i in range(120)
        ]
        scene = draw(Subject(parts, 4.0, ("c0",)))
        self.assertGreater(len(scene.layers), 110)
        self.assertLess(sum(len(a.marks) for a in scene.layers), 3000)
        self.assertLess(nodes(scene), 42_000)


if __name__ == "__main__":
    unittest.main()
