"""The darkfield look, drawn from small synthetic subjects without any download."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "sci-vector" if (ROOT / "sci-vector/scripts/harness").exists() else ROOT
sys.path.insert(0, str(BASE / ".deps"))
sys.path.insert(0, str(BASE / "scripts"))

from harness.scene import Box, Scene
from structures import darkfield as look
from structures.common import PAPER
from structures.library import Part, Subject
from structures.looks import draw

GROUND = PAPER["darkfield"]


def part(key, centre, *, label="Subunit", tone="steel", radius=90, nucleic=False):
    """A filled ball. The point spacing gives the density of a real protein."""
    axis = np.arange(-radius, radius + 1, 12.7)
    grid = np.stack(np.meshgrid(axis, axis, axis), -1).reshape(-1, 3)
    ball = grid[np.linalg.norm(grid, axis=1) <= radius]
    points = (ball + centre).astype(np.float32)
    return Part(key, f"{label}, chain {key}", tone, points, 13.25, nucleic)


def subject(*parts, accent=()):
    return Subject(list(parts), 5.0, tuple(accent))


def pair():
    """A cool ball at the back and a warm one in front, side by side."""
    return subject(
        part("A", (270, 360, -60), label="Back"),
        part("B", (450, 360, 60), label="Front", tone="clay"),
        accent=("B",),
    )


def render(what, box=None, side=720, **options):
    scene = Scene(side, side, "Test")
    draw(scene, what, "darkfield", box, **options)
    return scene


def sections(scene):
    return [x for x in scene.layers if "section-" in x.id]


def numbers(scene):
    return [int(x.id.split("section-")[1].split("-")[0]) for x in sections(scene)]


def coordinates(mark):
    return np.array([p for op in mark.ops for p in op[1:]], float).reshape(-1, 2)


def light(color):
    return sum(int(color[i : i + 2], 16) for i in (0, 2, 4))


class Ground(unittest.TestCase):
    def test_ground_is_a_separate_first_layer(self):
        scene = render(pair())
        first = scene.layers[0]
        self.assertEqual((first.id, first.role), ("ground", "extra"))
        self.assertEqual([mark.fill for mark in first.marks], [GROUND])
        for layer in sections(scene):
            self.assertEqual(layer.role, "node")
            self.assertNotIn(GROUND, [mark.fill for mark in layer.marks])

    def test_ground_can_be_left_out(self):
        full, bare = render(pair()), render(pair(), ground=False)
        self.assertNotIn("ground", [layer.id for layer in bare.layers])
        self.assertEqual(
            [layer.id for layer in full.layers[1:]], [layer.id for layer in bare.layers]
        )


class Sections(unittest.TestCase):
    def test_sections_run_from_back_to_front(self):
        scene = render(pair())
        order = numbers(scene)
        self.assertGreater(len(set(order)), 8)
        self.assertEqual(order, sorted(order))
        self.assertIn("Back", sections(scene)[0].label)
        self.assertIn("Front", sections(scene)[-1].label)

    def test_lines_get_brighter_and_heavier_towards_the_viewer(self):
        scene = render(subject(part("A", (360, 360, 0))))
        lines = [m for s in sections(scene) for m in s.marks if m.stroke]
        for read in (lambda m: light(m.stroke), lambda m: m.width, lambda m: m.opacity):
            values = [read(mark) for mark in lines]
            self.assertEqual(values, sorted(values))
            self.assertGreater(values[-1], values[0])

    def test_fill_and_stroke_are_separate_marks_on_the_same_path(self):
        for layer in sections(render(pair())):
            self.assertEqual(len(layer.marks) % 2, 0)
            for veil, contour in zip(layer.marks[::2], layer.marks[1::2]):
                self.assertTrue(veil.name.startswith("Veil, "))
                self.assertTrue(contour.name.startswith("Contour, "))
                self.assertTrue(veil.fill and not veil.stroke)
                self.assertTrue(contour.stroke and not contour.fill)
                self.assertEqual(veil.ops, contour.ops)
                self.assertLess(veil.opacity, 0.5)

    def test_accent_parts_are_warm_and_the_rest_is_cool(self):
        for layer in sections(render(pair())):
            for mark in layer.marks:
                color = mark.stroke or mark.fill
                red, blue = int(color[:2], 16), int(color[4:], 16)
                self.assertEqual(red > blue, layer.id.endswith("-accent"), color)

    def test_line_density_can_be_raised(self):
        few, many = (render(pair(), lines=n) for n in (0.06, 0.12))
        self.assertGreater(len(set(numbers(many))), 1.5 * len(set(numbers(few))))

    def test_same_subject_gives_the_same_art(self):
        one, two = (
            [m for x in render(pair()).layers for m in x.marks] for _ in range(2)
        )
        self.assertEqual(one, two)


class Placement(unittest.TestCase):
    def test_art_stays_inside_its_box(self):
        box = Box(100, 40, 360, 360)
        # The second ball reaches past the edge of the style canvas.
        crowded = subject(part("A", (360, 360, 0)), part("B", (700, 360, 0)))
        for what in (pair(), crowded):
            scene = render(what, box, side=800, prefix="cell-")
            self.assertTrue(all(x.id.startswith("cell-") for x in scene.layers))
            points = np.concatenate(
                [coordinates(m) for x in sections(scene) for m in x.marks]
            )
            low, high = points.min(0), points.max(0)
            self.assertGreaterEqual(low[0], box.x - 0.5)
            self.assertGreaterEqual(low[1], box.y - 0.5)
            self.assertLessEqual(high[0], box.x + box.w + 0.5)
            self.assertLessEqual(high[1], box.y + box.h + 0.5)

    def test_widths_follow_the_box(self):
        width = lambda side: max(
            m.width for x in sections(render(pair(), side=side)) for m in x.marks
        )
        self.assertAlmostEqual(width(1440), 2 * width(720), places=5)

    def test_empty_subject_draws_nothing(self):
        self.assertEqual(sections(render(subject())), [])


class Bodies(unittest.TestCase):
    def test_touching_subunits_keep_a_seam(self):
        a, b = part("A", (290, 360, 0)), part("B", (430, 360, 0), tone="sage")
        members = look.bodies(subject(a, b))
        self.assertEqual(len(members), 2)
        found = dict(look._regions(members, 0.0))
        spans = []
        for ops in found.values():
            x = np.array([p for op in ops for p in op[1:]], float).reshape(-1, 2)[:, 0]
            spans.append((x.min(), x.max()))
        (_, left), (right, _) = sorted(spans)
        self.assertGreater(right, left)
        self.assertLess(right - left, 20)

    def test_duplex_strands_and_shell_copies_are_joined(self):
        strands = [
            part(key, (360, 360, 0), label="DNA", radius=40, nucleic=True)
            for key in "IJ"
        ]
        self.assertEqual(len(look.bodies(subject(*strands))), 1)
        copies = [
            part(f"C{i}", (360 + 4 * i, 360, 0), label="Capsid", radius=30)
            for i in range(look.SHELL)
        ]
        self.assertEqual(len(look.bodies(subject(*copies))), 1)
        self.assertEqual(len(look.bodies(subject(*copies[1:]))), look.SHELL - 1)

    def test_spacing_stays_within_its_limits(self):
        flat = np.zeros((look.SIDE, look.SIDE), np.float32)
        self.assertEqual(look.spacing(flat), look.NEAREST)
        self.assertEqual(look.spacing(np.full_like(flat, look.EMPTY)), look.WIDEST)
        slope = np.tile(np.arange(look.SIDE, dtype=np.float32), (look.SIDE, 1))
        self.assertAlmostEqual(look.spacing(slope, 0.1), 10, delta=0.2)


if __name__ == "__main__":
    unittest.main()
