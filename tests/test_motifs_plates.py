"""Editorial plates must retain the named paths and live English labelling."""

from __future__ import annotations

import sys
import unittest
from collections import Counter
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "sci-vector" if (ROOT / "sci-vector/scripts/harness").exists() else ROOT
sys.path.insert(0, str(BASE / ".deps"))
sys.path.insert(0, str(BASE / "scripts"))

from fontTools.pens.pointInsidePen import PointInsidePen
from fontTools.svgLib.path import parse_path
from harness.motifs import STYLES, catalog, preview
from harness.routing import hit, segments
from harness.scene import CJK, Box, d_path


class MotifPlates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.atlas = preview.atlas()
        cls.styles = preview.styles()
        cls.detail = preview.detail()

    def test_plates_use_live_english_text_and_fit_the_page(self):
        for scene in (self.atlas, self.styles, self.detail):
            with self.subTest(plate=scene.title):
                page = Box(0, 0, scene.w, scene.h)
                self.assertNotRegex(scene.title, CJK)
                self.assertEqual(
                    len(scene.layers), len({layer.id for layer in scene.layers})
                )
                text = []
                for layer in scene.layers:
                    self.assertNotRegex(layer.label, CJK)
                    for mark in layer.marks:
                        self.assertNotRegex(mark.name, CJK)
                        extent = mark.box.grow(mark.width / 2 if mark.stroke else 0)
                        self.assertFalse(extent.outside(page), (layer.id, mark.name))
                        if mark.text:
                            self.assertNotRegex(mark.text, CJK)
                            self.assertNotEqual(mark.family, "cjk")
                            text.append(mark)
                self.assertIn(scene.title, [m.text for m in text])
                for left, right in combinations(text, 2):
                    self.assertFalse(
                        left.box.overlap(right.box), (left.text, right.text)
                    )

    def test_atlas_matches_catalogue_order_and_labels(self):
        self.assertTrue(self.atlas.poster)
        subjects = [layer for layer in self.atlas.layers if layer.role == "node"]
        self.assertEqual(
            [layer.id for layer in subjects],
            ["node-" + item["id"] for item in catalog()],
        )
        for layer, item in zip(subjects, catalog()):
            labels = [m for m in layer.marks if m.text]
            self.assertEqual([m.text for m in labels], [item["label"]])
            for mark in layer.marks:
                if mark.ops:
                    self.assertLess(mark.box.bottom, labels[0].box.y, layer.id)

    def test_style_columns_compare_the_same_four_subjects(self):
        self.assertEqual(
            [m.text.lower() for m in self.styles.get("styles").marks], list(STYLES)
        )
        self.assertEqual(
            [layer.id for layer in self.styles.layers if layer.role == "node"],
            [
                f"node-{key}-{style}"
                for key in ("mitochondrion", "neutrophil", "heart", "flask")
                for style in STYLES
            ],
        )

    def test_two_published_pages_cover_the_full_poster(self):
        pages = (preview.atlas(1), preview.atlas(2))
        self.assertEqual(
            [node.id for page in pages for node in page.layers if node.role == "node"],
            ["node-" + item["id"] for item in catalog()],
        )

    def test_heart_leaders_end_inside_the_named_structures(self):
        self.assertEqual(5 * self.detail.w, 4 * self.detail.h)
        names = {
            "Superior vena cava": "Superior vena cava",
            "Right atrium": "Right atrium",
            "Right ventricle": "Right ventricle",
            "Aortic arch": "Aortic arch",
            "Pulmonary artery": "Pulmonary trunk and left pulmonary artery",
            "Left ventricle": "Left ventricle and apex",
        }
        heart = {m.name: m for m in self.detail.get("node-heart").marks}
        notes = self.detail.get("annotations").marks
        self.assertCountEqual([m.text for m in notes if m.text], list(names))
        for label, structure in names.items():
            with self.subTest(label=label):
                leader = next(m for m in notes if m.name == label + " leader")
                point = leader.ops[-1][-1]
                dot = next(m for m in notes if m.name == label + " landmark")
                self.assertEqual(dot.box.center, point)
                pen = PointInsidePen(None, point)
                parse_path(d_path(heart[structure].ops), pen)
                self.assertTrue(pen.getResult())
                for start, end in segments([op[-1] for op in leader.ops]):
                    for mark in notes:
                        if mark.text:
                            self.assertFalse(
                                hit(start, end, mark.box.grow(6)), mark.text
                            )

    def test_structural_counts_in_the_collection(self):
        expected = {
            "centriole": {
                "Cartwheel spoke": 9,
                "Triplet microtubule": 27,
                "Triplet rim": 27,
                "Microtubule lumen": 27,
            },
            "axoneme": {
                "Radial spoke": 9,
                "Outer doublet": 18,
                "Central microtubule": 2,
            },
            "well-plate": {"Well": 24},
            "gpcr": {"Transmembrane helix": 7, "Helix 8": 1},
            "ion-channel": {"Rear subunit": 1, "Pore helix": 2, "Inner helix": 2},
            "exosome": {"Tetraspanin helix": 20, "Messenger RNA": 1},
            "mrna": {"Cap phosphate": 3, "Poly(A) tail": 1},
        }
        for key, parts in expected.items():
            counts = Counter(m.name for m in self.atlas.get("node-" + key).marks)
            for part, count in parts.items():
                self.assertEqual(counts[part], count, (key, part))


if __name__ == "__main__":
    unittest.main()
