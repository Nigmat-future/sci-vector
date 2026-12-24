"""Offline checks for the engraving look on a small synthetic subject."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "sci-vector" if (ROOT / "sci-vector/scripts/harness").exists() else ROOT
sys.path.insert(0, str(BASE / ".deps"))
sys.path.insert(0, str(BASE / "scripts"))

from harness.scene import Box, Scene
from structures.common import stack
from structures.engraving import HAIR, INK, SPOT, engraving, ribbon
from structures.library import Subject
from structures.surface import EMPTY, Part

BOX = Box(100, 50, 600, 600)


def ball(key, centre, radius, tone="ink", count=700):
    """Atoms spread evenly through a sphere, in style units."""
    k = np.arange(count) + 0.5
    polar, turn = np.arccos(1 - 2 * k / count), np.pi * (1 + 5**0.5) * k
    shell = radius * ((k * 0.754877666) % 1) ** (1 / 3)
    unit = [np.cos(turn) * np.sin(polar), np.sin(turn) * np.sin(polar), np.cos(polar)]
    points = np.stack(unit, 1) * shell[:, None] + centre
    return Part(key, key.title(), tone, points, 13.25)


def subject():
    """Two touching balls, the accented one in front, and one far away."""
    return Subject(
        [
            ball("rear", (270, 330, -60), 120),
            ball("front", (420, 380, 60), 110, "clay"),
            ball("apart", (590, 130, 0), 60, "ochre"),
        ],
        5.0,
        ("front",),
    )


def points(mark):
    return np.array([p for op in mark.ops for p in op[1:]])


def trace(ops):
    """Points along the outline itself. Handles lie outside the curve."""
    t = np.linspace(0, 1, 9)[1:, None]
    path = [np.array([ops[0][1]])]
    for op in ops[1:]:
        if op[0] == "L":
            path.append(np.array([op[1]]))
        elif op[0] == "C":
            a, (b, c, d) = path[-1][-1], map(np.array, op[1:])
            u = 1 - t
            path.append(u**3 * a + 3 * u * u * t * b + 3 * u * t * t * c + t**3 * d)
    return np.vstack(path)


class Engraving(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = Scene(800, 700, "synthetic")
        engraving(cls.scene, subject(), BOX, prefix="fig-")
        cls.layers = {layer.id: layer for layer in cls.scene.layers}

    def test_art_stays_inside_its_box(self):
        drawn = np.vstack([points(m) for la in self.scene.layers for m in la.marks])
        self.assertTrue(np.isfinite(drawn).all())
        low, high = drawn.min(0), drawn.max(0)
        self.assertGreaterEqual(low[0], BOX.x)
        self.assertGreaterEqual(low[1], BOX.y)
        self.assertLessEqual(high[0], BOX.x + BOX.w)
        self.assertLessEqual(high[1], BOX.y + BOX.h)

    def test_only_parts_become_layers(self):
        self.assertEqual(set(self.layers), {"fig-rear", "fig-front", "fig-apart"})
        names = {m.name for la in self.scene.layers for m in la.marks}
        self.assertEqual(names, {"Contour", "Stroke"})
        # Paper belongs to the page, so no mark may cover a part as a ground.
        for layer in self.scene.layers:
            for mark in layer.marks:
                self.assertLess(self.area(mark), 0.03 * BOX.w * BOX.h, mark.name)

    def test_every_stroke_is_its_own_closed_shape(self):
        for layer in self.scene.layers:
            self.assertGreater(sum(m.name == "Stroke" for m in layer.marks), 8)
            for mark in layer.marks:
                verbs = [op[0] for op in mark.ops]
                self.assertEqual((verbs.count("M"), verbs.count("Z")), (1, 1))
                self.assertIsNotNone(mark.fill)
                self.assertIsNone(mark.stroke)

    def test_accent_colour_goes_only_to_accent_parts(self):
        for key, layer in self.layers.items():
            wanted = SPOT if key == "fig-front" else INK
            self.assertEqual({str(m.fill).lstrip("#") for m in layer.marks}, {wanted})

    def test_custom_inks_replace_both_colours(self):
        scene = Scene(800, 700, "inks")
        engraving(scene, subject(), BOX, ink="203040", spot="806010")
        fills = {str(m.fill).lstrip("#") for la in scene.layers for m in la.marks}
        self.assertEqual(fills, {"203040", "806010"})

    def test_a_part_seen_only_through_an_opening_keeps_its_layer(self):
        turn = np.linspace(0, 2 * np.pi, 240, endpoint=False)
        tube = [(0, 0)] + [(r, k * np.pi / 4) for r in (10, 20) for k in range(8)]
        hoop = [
            np.stack(
                [
                    360 + (60 + r * np.cos(q)) * np.cos(turn),
                    360 + (60 + r * np.cos(q)) * np.sin(turn),
                    np.full_like(turn, 60 + r * np.sin(q)),
                ],
                1,
            )
            for r, q in tube
        ]
        ring = Part("ring", "Ring", "clay", np.vstack(hoop), 13.25)
        covered = Subject([ball("rear", (360, 360, -90), 70), ring], 5.0, (), least=60)
        _, owner, front = stack(covered.parts, covered.scale)
        shown = int(((owner == 0) & (front > EMPTY / 2)).sum())
        self.assertTrue(covered.least < shown < 400, shown)
        scene = Scene(800, 700, "covered")
        engraving(scene, covered, BOX)
        marks = {layer.id: [m.name for m in layer.marks] for layer in scene.layers}
        self.assertEqual(set(marks), {"rear", "ring"})
        self.assertIn("Contour", marks["rear"])

    def test_same_subject_gives_the_same_drawing(self):
        again = Scene(800, 700, "again")
        engraving(again, subject(), BOX, prefix="fig-")
        first = [m.ops for la in self.scene.layers for m in la.marks]
        self.assertEqual(first, [m.ops for la in again.layers for m in la.marks])

    def test_shadow_is_darker_than_light_and_never_solid(self):
        zoom = 6
        canvas = np.zeros((700 * zoom, 800 * zoom), np.uint8)
        for mark in self.layers["fig-apart"].marks:
            outline = np.round(trace(mark.ops) * zoom).astype(np.int32)
            cv2.fillPoly(canvas, [outline], 1)
        ys, xs = np.nonzero(canvas)
        middle = np.array([(xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2])
        half, shares = 14 * zoom, []
        for side in (-1, 1):
            x, y = (middle + side * zoom * np.array([22, 24])).astype(int)
            shares.append(canvas[y - half : y + half, x - half : x + half].mean())
        self.assertGreater(shares[1], shares[0] + 0.1)
        self.assertLess(shares[1], 0.72)

    def test_ribbon_keeps_its_width(self):
        line = np.stack([np.linspace(0, 40, 80), np.zeros(80)], 1)
        ends = np.minimum(np.linspace(0, 8, 80), np.linspace(8, 0, 80))
        shape = trace(ribbon(line, np.clip(ends, HAIR, 2.0)))
        self.assertAlmostEqual(np.ptp(shape[:, 1]), 2.0, delta=0.2)
        self.assertAlmostEqual(np.ptp(shape[:, 0]), 40.0, delta=0.2)

    @staticmethod
    def area(mark):
        outline = np.array(
            [mark.ops[0][1], *(op[-1] for op in mark.ops if len(op) > 1)]
        )
        x, y = outline.T
        return abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1))) / 2


if __name__ == "__main__":
    unittest.main()
