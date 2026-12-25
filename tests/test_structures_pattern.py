"""The pattern look on small synthetic subjects. No network and no coordinates."""

import sys
import unittest
from functools import cache
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "sci-vector"
sys.path.insert(0, str(BASE / "scripts"))

from harness.exports import render_png, svg_text
from harness.scene import Box, Scene
from structures.library import Subject
from structures.pattern import (
    CLOTH,
    EDGE,
    PALETTE,
    PAPER,
    VARIANTS,
    _dye,
    _light,
    pattern,
)
from structures.spotlight import loud, quiet
from structures.surface import SIDE, Part


def blob(center, radius, seed, count=None):
    """Evenly filled ball of atoms in style units."""
    rng = np.random.default_rng(seed)
    count = count or round(2600 * max(0.2, radius / 110) ** 3)
    way = rng.normal(size=(count, 3))
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    points = way * (radius * rng.random((count, 1)) ** (1 / 3))
    return points + np.array(center, float)


def subject(*blobs, scale=4.0):
    parts = [
        Part(key, f"Part {key}", tone, blob(center, radius, k), 9.0)
        for k, (key, tone, center, radius) in enumerate(blobs)
    ]
    return Subject(parts, scale, (parts[0].key,))


def pair(first="clay", second="ink"):
    return subject(
        ("left", first, (270, 350, 0), 110), ("right", second, (440, 370, -40), 110)
    )


def draw(what, box=None, **options):
    scene = Scene(SIDE, SIDE, "Test")
    pattern(scene, what, box or Box(0, 0, SIDE, SIDE), **options)
    return scene


@cache
def plain():
    return draw(pair())


@cache
def siblings():
    """Two touching chains of every tone."""
    spots = [
        (
            f"{tone}-{k}",
            tone,
            (130 + 150 * (n % 4) + 75 * k, 130 + 230 * (n // 4), 0),
            50,
        )
        for n, tone in enumerate(CLOTH)
        for k in (0, 1)
    ]
    return draw(subject(*spots))


def points(mark):
    return np.array([p for op in mark.ops for p in op[1:]], float)


def named(layer, name):
    return next(m for m in layer.marks if m.name == name)


def raster(scene, rule="nonzero"):
    svg = svg_text(scene).replace("<svg ", f'<svg fill-rule="{rule}" ', 1)
    data = np.frombuffer(bytes(render_png(svg, 540)), np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_UNCHANGED).astype(int)


class PatternTests(unittest.TestCase):
    def test_every_part_is_one_layer_with_its_own_key_and_label(self):
        scene = draw(pair(), prefix="a-")
        self.assertEqual([a.id for a in scene.layers], ["a-right", "a-left"])
        self.assertEqual([a.label for a in scene.layers], ["Part right", "Part left"])
        self.assertEqual({a.role for a in scene.layers}, {"node"})
        for layer in scene.layers:
            names = [m.name for m in layer.marks]
            self.assertEqual(names, ["Cloth", "Shade", "Accent", "Print", "Edge"])
            self.assertEqual({m.opacity for m in layer.marks}, {1})

    def test_art_stays_inside_its_box(self):
        box = Box(90, 150, 380, 380)
        for layer in draw(pair(), box).layers:
            spots = np.vstack([points(m) for m in layer.marks])
            self.assertTrue((spots >= [box.x, box.y]).all())
            self.assertTrue((spots <= [box.right, box.bottom]).all())

    def test_prints_stay_on_their_cloth(self):
        for layer in plain().layers:
            cloth = points(named(layer, "Cloth"))
            for name in ("Shade", "Accent", "Print"):
                spots = points(named(layer, name))
                self.assertTrue((spots >= cloth.min(0) - EDGE / 2).all())
                self.assertTrue((spots <= cloth.max(0) + EDGE / 2).all())

    def test_page_stays_transparent(self):
        alpha = raster(plain())[..., 3]
        self.assertEqual(alpha[:40].max(), 0)
        self.assertEqual(alpha[270, 200], 255)

    def test_fill_rules_agree_for_every_motif(self):
        scene = siblings()
        apart = np.abs(raster(scene) - raster(scene, "evenodd")).max(-1) > 24
        self.assertLess(apart.mean(), 2e-4)

    def test_every_tone_has_its_own_motif(self):
        self.assertEqual(set(CLOTH), set(PALETTE))
        self.assertEqual(len({cloth[0] for cloth in CLOTH.values()}), len(CLOTH))

    def test_siblings_differ_in_print_and_lightness(self):
        layers = {a.id: a for a in siblings().layers}
        for tone in CLOTH:
            a, b = layers[f"{tone}-0"], layers[f"{tone}-1"]
            self.assertNotEqual(len(named(a, "Print").ops), len(named(b, "Print").ops))
            ground = [_light(named(v, "Cloth").fill) for v in (a, b)]
            self.assertGreater(abs(ground[0] - ground[1]), 0.12, tone)

    def test_prints_can_be_read_without_colour(self):
        extremes = ("000000", "FFFFFF", "808080", "00AA00", "FFFF00")
        # The spotlight keeps only lightness, and less of it.
        looks = ((lambda c: c, 0.22), (loud, 0.1), (lambda c: quiet(c, PAPER), 0.1))
        for pigment in (*PALETTE.values(), *extremes):
            for inverted in (0, 1):
                ground, shade, print_, _, _ = _dye(pigment, inverted)
                for look, least in looks:
                    for cloth in (ground, shade):
                        gap = abs(_light(look(cloth)) - _light(look(print_)))
                        self.assertGreater(gap, least, (pigment, inverted))

    def test_tones_can_be_replaced(self):
        before, green = plain(), draw(pair(), tones={"clay": "00AA00"})
        fills = [[m.fill for m in s.layers[1].marks[:4]] for s in (before, green)]
        self.assertFalse(set(fills[0]) & set(fills[1]))
        r, g, b = (int(fills[1][0][i : i + 2], 16) for i in (0, 2, 4))
        self.assertGreater(g, 2 * max(r, b))
        self.assertEqual(
            [m.fill for m in before.layers[0].marks],
            [m.fill for m in green.layers[0].marks],
        )

    def test_touching_siblings_never_share_a_colourway(self):
        ring = [
            (
                f"p{k}",
                "sage",
                (360 + 150 * np.cos(a), 360 + 150 * np.sin(a), 0),
                85,
            )
            for k, a in enumerate(np.arange(6) * np.pi / 3)
        ]
        layers = {a.id: a for a in draw(subject(*ring)).layers}
        self.assertEqual(len(layers), 6)
        for k in range(6):
            a, b = (layers[f"p{j % 6}"] for j in (k, k + 1))
            fills = [
                (named(v, "Cloth").fill, len(named(v, "Print").ops)) for v in (a, b)
            ]
            self.assertNotEqual(*fills)
        self.assertLessEqual(len(VARIANTS), 6)

    def test_interlocked_parts_leave_the_nearer_one_visible(self):
        # Each part is in front of the other on one side.
        near_left = np.vstack(
            [blob((250, 360, 80), 80, 1), blob((460, 360, -80), 80, 2)]
        )
        near_right = np.vstack(
            [blob((260, 420, -80), 80, 3), blob((470, 420, 80), 80, 4)]
        )
        parts = [
            Part("a", "A", "clay", near_left, 9.0),
            Part("b", "B", "ink", near_right, 9.0),
        ]
        scene = draw(Subject(parts, 4.0, ()))
        image = raster(scene)[..., 2::-1]
        for (x, y), warm in (((250, 390), True), ((470, 390), False)):
            r, _, b = image[
                y * 3 // 4 - 9 : y * 3 // 4 + 9, x * 3 // 4 - 9 : x * 3 // 4 + 9
            ].mean((0, 1))
            self.assertEqual(r > b + 20, warm)

    def test_a_scrap_is_plain_cloth(self):
        what = subject(
            ("big", "clay", (350, 350, 0), 120), ("scrap", "sage", (468, 350, -60), 22)
        )
        scrap = next(a for a in draw(what).layers if a.id == "scrap")
        self.assertNotIn("Print", [m.name for m in scrap.marks])

    def test_hidden_part_gets_no_layer(self):
        scene = draw(
            subject(
                ("front", "clay", (360, 360, 200), 150),
                ("hidden", "sage", (360, 360, -200), 40),
            )
        )
        self.assertEqual([a.id for a in scene.layers], ["front"])

    def test_trace_of_alpha_carbons_is_enough(self):
        turn = np.linspace(0, 6 * np.pi, 60)
        line = np.stack(
            [360 + 70 * np.cos(turn), np.linspace(150, 570, 60), 70 * np.sin(turn)], 1
        )
        part = Part("one", "One", "stone", line, 24.0, weight=8.0)
        scene = draw(Subject([part], 7.0, ()))
        self.assertEqual([a.id for a in scene.layers], ["one"])
        self.assertIn("Print", [m.name for m in scene.layers[0].marks])

    def test_many_parts_stay_within_budget(self):
        tones = list(CLOTH)
        grid = [
            (
                f"p{k}",
                tones[k % 3],
                (110 + 50 * (k % 11), 110 + 50 * (k // 11), 0),
                32,
            )
            for k in range(33)
        ]
        scene = draw(subject(*grid))
        self.assertEqual(len(scene.layers), 33)
        marks = [m for a in scene.layers for m in a.marks]
        self.assertLessEqual(len(marks), 165)
        self.assertLess(sum(len(m.ops) for m in marks), 15_000)

    def test_drawing_is_repeatable(self):
        first, second = plain(), draw(pair())
        self.assertEqual(
            [(m.fill, m.ops) for a in first.layers for m in a.marks],
            [(m.fill, m.ops) for a in second.layers for m in a.marks],
        )


if __name__ == "__main__":
    unittest.main()
