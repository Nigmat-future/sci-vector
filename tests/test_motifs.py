"""Offline checks for the bilingual motif inventory and native scene adapters."""

from __future__ import annotations

import random
import re
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "sci-vector" if (ROOT / "sci-vector/scripts/harness").exists() else ROOT
sys.path.insert(0, str(BASE / ".deps"))
sys.path.insert(0, str(BASE / "scripts"))

from harness.design import Design
from harness.exports import DML, PPT, SVG, write_set
from harness.gate import inspect
from harness.glyphs import (
    _LEGACY_GLYPHS,
    GLYPHS,
    Artist,
    auto_glyph,
    illustrate,
    palette,
)
from harness.layout import draw as layout
from harness.motifs import STYLES, catalog, draw
from harness.scene import Box, Layer
from harness.spec import Component, FigureSpec

FRAME = Box(0, 0, 200, 200)


def render(key, box=FRAME, owner="node-a", **options):
    layer = Layer(owner, "node", key, box)
    draw(layer, key, box, **options)
    return layer


class Motifs(unittest.TestCase):
    def test_catalog_is_bilingual_and_returns_independent_records(self):
        entries = catalog()
        self.assertEqual(len(entries), 80)
        self.assertEqual(len({item["id"] for item in entries}), len(entries))
        self.assertEqual(len({item["category"] for item in entries}), 16)
        self.assertTrue(set(_LEGACY_GLYPHS).isdisjoint(item["id"] for item in entries))
        self.assertEqual(len(set(GLYPHS)), len(GLYPHS))
        for item in entries:
            for field in ("id", "label", "zh", "category"):
                self.assertIsInstance(item[field], str)
                self.assertTrue(item[field])
            self.assertRegex(item["id"], r"^[a-z][a-z0-9-]+$")
            self.assertRegex(item["zh"], r"[\u3400-\u9fff]")
            self.assertIn(item["id"], GLYPHS)
        entries[0]["label"] = "mutated"
        self.assertNotEqual(catalog()[0]["label"], "mutated")

    def test_every_style_and_detail_stays_in_the_centered_square(self):
        frame = Box(13.3, -7, 210, 127)
        square = Box(frame.cx - 63.5, frame.y, 127, 127)
        colors = re.compile("[0-9A-F]{6}")
        geometry = set()
        for item in catalog():
            key = item["id"]
            for style in STYLES:
                previous = None
                for detail in (1, 2, 3):
                    with self.subTest(key=key, style=style, detail=detail):
                        layer = render(key, frame, style=style, detail=detail, seed=31)
                        self.assertGreater(len(layer.marks), 1)
                        self.assertNotEqual(layer.marks, previous)
                        previous = layer.marks
                        pigments = set()
                        for mark in layer.marks:
                            self.assertFalse(mark.text)
                            self.assertTrue(mark.name and mark.ops)
                            self.assertEqual(mark.ops[0][0], "M")
                            self.assertTrue(
                                all(op[0] in {"M", "L", "C", "Z"} for op in mark.ops)
                            )
                            self.assertTrue(0 < mark.opacity <= 1)
                            if mark.fill:
                                self.assertEqual(mark.ops[-1][0], "Z", mark.name)
                            if mark.stroke:
                                self.assertGreater(mark.width, 0)
                            for color in (mark.fill, mark.stroke):
                                if color:
                                    self.assertIsNotNone(colors.fullmatch(color))
                                    pigments.add(color)
                            box = mark.box.grow(mark.width / 2 if mark.stroke else 0)
                            self.assertFalse(
                                box.outside(square, 1e-6), (mark.name, box)
                            )
                        if style == "ink":
                            self.assertEqual(len(pigments), 2)
                            self.assertIn("FFFFFF", pigments)
                        if style == "atlas" and detail == 1:
                            # Exclude labels, colors and opacity from the identity.
                            geometry.add(tuple(tuple(m.ops) for m in layer.marks))
        self.assertEqual(len(geometry), len(catalog()))

    def test_draw_appends_and_preserves_scale_and_owner(self):
        layer = Layer("node-example", "node", "Existing", FRAME)
        layer.line([(0, 0), (4, 6)], "123456")
        first = layer.marks[0]
        draw(layer, "neuron", Box(5, 10, 100, 240))
        self.assertIs(first, layer.marks[0])
        self.assertEqual(layer.frame, FRAME)
        regular = render("neuron")
        self.assertEqual(len(regular.marks), len(layer.marks) - 1)
        for original, scaled in zip(regular.marks, layer.marks[1:]):
            self.assertAlmostEqual(scaled.width, original.width / 2)
            for op, out in zip(original.ops, scaled.ops):
                for (x, y), (u, v) in zip(op[1:], out[1:]):
                    self.assertAlmostEqual(u, 5 + x / 2)
                    self.assertAlmostEqual(v, 80 + y / 2)

    def test_seed_and_color_are_local_and_repeatable(self):
        before = random.getstate()
        a = render("neutrophil", style="wash", color="B04164", seed=17)
        b = render("neutrophil", owner="node-b", style="wash", color="b04164", seed=17)
        self.assertEqual(a.marks, b.marks)
        self.assertNotEqual(
            a.marks, render("neutrophil", style="wash", color="B04164", seed=18).marks
        )
        self.assertNotEqual(a.marks, render("neutrophil", style="wash", seed=17).marks)
        self.assertEqual(before, random.getstate())
        self.assertIn("B04164", {m.fill for m in render("heart", color="b04164").marks})
        ink = render("heart", style="ink", color="3a4153")
        self.assertEqual(
            {c for m in ink.marks for c in (m.fill, m.stroke) if c},
            {"3A4153", "FFFFFF"},
        )
        self.assertEqual(set(STYLES), {"atlas", "flat", "ink", "wash", "relief"})

    def test_bad_parameters_fail_before_drawing(self):
        layer = Layer("node-trial", "node", "Trial", FRAME)
        for options in (
            {"style": "unknown"},
            {"detail": 0},
            {"detail": 4},
            {"detail": 2.0},
            {"detail": True},
            {"seed": False},
            {"seed": "1"},
            {"angle": -181},
            {"angle": True},
            {"angle": float("nan")},
            {"count": False},
            {"count": 1.5},
            {"count": 0},
            {"count": 13},
            {"color": "#EEF0F1"},
            {"color": "FF0"},
            {"color": "00FFXZ"},
            {"color": 123456},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                draw(layer, "heart", FRAME, **options)
        for box in (Box(0, 0, 0, 2), Box(0, 0, 1, -5), Box(1, float("nan"), 8, 1)):
            with self.assertRaisesRegex(ValueError, "box"):
                draw(layer, "eye", box)
        with self.assertRaisesRegex(ValueError, "Unknown motif"):
            draw(layer, "../_brush", FRAME)
        self.assertEqual(layer.marks, [])

    def test_component_fields_and_design_override(self):
        fields = {
            "id": "node-test",
            "label": "Cell",
            "detail": "A caption",
            "ref": "idea",
        }
        component = Component(
            **fields,
            glyph="neuron",
            glyph_style="wash",
            glyph_color="a56b43",
            glyph_detail=3,
            glyph_seed=19,
            glyph_angle=35,
            glyph_count=3,
        )
        design = Design(nodes={"node-test": {"glyph": "mitochondrion"}})
        subject = design.subject(component)
        layer = Layer(component.id, "node", "Cell", FRAME)
        illustrate(subject, layer, FRAME, palette("marine"))
        expected = render(
            "mitochondrion",
            style="wash",
            color="A56B43",
            detail=3,
            seed=19,
            angle=35,
            count=3,
        )
        self.assertEqual(layer.marks, expected.marks)
        self.assertEqual(subject.detail, "A caption")
        for bad in (
            {"glyph_detail": 4},
            {"glyph_detail": True},
            {"glyph_style": "inked"},
            {"glyph_color": "#a56b43"},
            {"glyph_seed": 1.3},
            {"glyph_angle": 181},
            {"glyph_count": 13},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                Component(**fields, glyph="neuron", **bad)

    def test_existing_glyph_dispatch_is_unchanged(self):
        component = Component(id="node-cell", label="Cell", ref="idea")
        self.assertEqual(auto_glyph(component), "cell")
        for key in ("cell", "dna", "microscope"):
            original = Layer("node-cell", "node", "Cell", FRAME)
            expected = Layer("node-cell", "node", "Cell", FRAME)
            pal = palette("umber")
            subject = component.model_copy(update={"glyph": key, "glyph_style": "ink"})
            illustrate(subject, original, FRAME, pal)
            artist = Artist(expected, FRAME, pal)
            artist.name = key.capitalize()
            getattr(artist, key)()
            self.assertEqual(expected.marks, original.marks)

    def test_clusters_fit_repeat_and_vary_by_seed(self):
        area = Box(10, 20, 350, 120)
        square = Box(125, 20, 120, 120)
        for key, count in (("bacterium", 12), ("syringe", 5), ("t-cell", 3)):
            with self.subTest(key=key):
                options = {"angle": -113, "count": count, "detail": 1}
                marks = render(key, area, seed=3, **options).marks
                self.assertEqual(marks, render(key, area, seed=3, **options).marks)
                self.assertNotEqual(marks, render(key, area, seed=4, **options).marks)
                self.assertEqual(
                    {m.name.rsplit(" ", 1)[1] for m in marks},
                    {f"[{i + 1}]" for i in range(count)},
                )
                for mark in marks:
                    extent = mark.box.grow(mark.width / 2 if mark.stroke else 0)
                    self.assertFalse(extent.outside(square, 1e-6), mark.name)

    def test_turn_keeps_pole_labels_upright(self):
        def north(turn):
            marks = render("magnet", angle=turn).marks
            return next(m for m in marks if m.name == "North designation")

        upright, turned = north(0), north(180)
        self.assertGreater(turned.box.cx, upright.box.cx)
        for mark in (upright, turned):
            first, second = (op[1] for op in mark.ops[:2])
            self.assertAlmostEqual(first[0], second[0])
            self.assertGreater(first[1], second[1])

    def test_arrangement_reaches_narrative_and_regular_layouts(self):
        from narratives.layouts import compose

        spec = FigureSpec(
            title="Instrument",
            reading_direction="left-to-right",
            aspect_ratio=1.5,
            components=[
                Component(
                    id="node-a",
                    label="Syringes",
                    ref="idea",
                    glyph="syringe",
                    glyph_count=2,
                    glyph_angle=44,
                )
            ],
        )
        for scene in (layout(spec, Design()), compose(spec, "flow", style="flat")):
            marks = scene.get("node-a").marks
            for copy in (1, 2):
                needle = next(m for m in marks if m.name == f"Needle [{copy}]")
                self.assertAlmostEqual(needle.ops[1][1][1], needle.ops[2][1][1])

    def test_all_items_round_trip_as_native_groups(self):
        components = []
        nodes = {}
        for i, item in enumerate(catalog()):
            key = "node-" + item["id"]
            components.append(
                {
                    "id": key,
                    "label": item["label"],
                    "ref": "idea",
                    "print_label": False,
                    "glyph": item["id"],
                    "glyph_style": STYLES[i % len(STYLES)],
                    "glyph_detail": 2,
                    "glyph_seed": 7,
                }
            )
            nodes[key] = {
                "at": [(i % 10 + 0.5) / 10, (i // 10 + 0.5) / 8],
                "size": [0.096, 0.12],
            }
        spec = FigureSpec(
            title="Motifs",
            mode="plate",
            print_title=False,
            aspect_ratio=1.25,
            reading_direction="left-to-right",
            components=components,
        )
        scene = layout(spec, Design(nodes=nodes))
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            write_set(scene, folder)
            report = inspect(scene, spec, folder)
            self.assertEqual(report["status"], "pass", report["errors"])
            self.assertEqual(report["metrics"]["selection_groups"], len(components))
            self.assertEqual(report["metrics"]["text_boxes"], 0)
            count = sum(len(layer.marks) for layer in scene.layers)
            svg = ET.parse(folder / "figure.svg")
            self.assertEqual(len(svg.findall(f".//{{{SVG}}}path")), count)
            with ZipFile(folder / "figure.pptx") as deck:
                slide = ET.fromstring(deck.read("ppt/slides/slide1.xml"))
                self.assertEqual(
                    len(slide.findall(f".//{{{PPT}}}grpSp")), len(components)
                )
                self.assertEqual(len(slide.findall(f".//{{{DML}}}custGeom")), count)
                self.assertFalse(
                    any(k.startswith("ppt/media/") for k in deck.namelist())
                )


if __name__ == "__main__":
    unittest.main()
