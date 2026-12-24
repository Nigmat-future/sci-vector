"""Paper layouts keep long names, branch labels and native connector semantics."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector/scripts"))

from harness.gate import check_text, geometry
from harness.graph import Graph
from harness.scene import typeface
from harness.spec import FigureSpec
from narratives import variations


def manuscript(pairs, mixed=False):
    names = [
        "Regional temperature observations",
        "Atmospheric pressure differences",
        "Daily solar radiation anomalies",
        "Seasonal variability in lake levels",
        "Combined runoff estimates",
        "Flood risk indicators",
        "Multi-year reservoir capacity",
        "Water infrastructure reliability",
    ]
    labels = [
        "may increase under dry conditions",
        "decreases during the wet season",
        "is positively associated with",
        "increases after adjustment",
        "could partially account for",
        "inhibits the seasonal rise in",
        "may be inversely related to",
    ]
    if mixed:
        names[1] = "海平面气压观测数据（SLP）"
        names[3] = "Lake 水位季节性波动"
        names[5] = "30 年一遇的洪水风险指标"
        labels[3] = "在实验条件下可能抑制"
    glyphs = (
        "microscope",
        "document",
        "none",
        "none",
        "document",
        "none",
        "none",
        "document",
    )
    return FigureSpec.model_validate(
        {
            "title": "Seasonal observations and hydrological variation",
            "title_ref": "idea",
            "kicker": "MANUSCRIPT DRAFT FOR REVIEW",
            "footer": "Schematic. Check each relation against the cited text.",
            "reading_direction": "left-to-right",
            "aspect_ratio": 16 / 9,
            "components": [
                {"id": f"node-{i}", "label": name, "glyph": glyphs[i], "ref": "idea"}
                for i, name in enumerate(names)
            ],
            "relations": [
                {
                    "source": f"node-{a}",
                    "target": f"node-{b}",
                    "label": label,
                    "ref": "idea",
                }
                for (a, b), label in zip(pairs, labels)
            ],
        }
    )


class PaperLayout(unittest.TestCase):
    def render(self, spec):
        original = spec.model_dump_json()
        views = variations(spec)
        self.assertEqual(spec.model_dump_json(), original)
        positions = set()
        for key, scene in views.items():
            errors = []
            metrics = geometry(scene, spec, errors, [])
            copy = {g.id: "".join(m.text for m in g.marks) for g in scene.layers}
            check_text(spec, copy, errors, key)
            self.assertFalse(errors, (key, errors))
            self.assertEqual(metrics["crossings"], 0, key)
            self.assertGreaterEqual(metrics["smallest_font_pt"], 6.5)
            positions.add(tuple(scene.get(c.id).frame.center for c in spec.components))
            Graph.model_validate(scene)
            for i, r in enumerate(spec.relations, 1):
                edge = scene.get(f"edge-{i}")
                self.assertEqual(
                    (edge.source, edge.target, edge.label),
                    (r.source, r.target, r.label),
                )
                self.assertTrue(all(m.owner == edge.id for m in edge.marks if m.text))
        self.assertEqual(len(positions), 4)
        return views

    def test_seven_inputs_have_separate_tips_and_live_relation_text(self):
        spec = manuscript([(i, 7) for i in range(7)])
        for scene in self.render(spec).values():
            edges = [g for g in scene.layers if g.role == "edge"]
            self.assertEqual(len({g.marks[1].ops[0][1] for g in edges}), 7)
            self.assertGreater(sum(op[0] == "M" for op in edges[0].marks[0].ops), 1)
            self.assertTrue(any(m.name == "Source terminal" for m in edges[2].marks))
            self.assertIsNone(edges[5].marks[1].fill)

    def test_late_input_and_bilingual_fork(self):
        try:
            typeface("cjk")
        except ValueError:
            self.skipTest("CJK font unavailable")
        spec = manuscript(
            [(0, 2), (1, 3), (2, 4), (3, 4), (5, 4), (4, 6), (4, 7)], mixed=True
        )
        for scene in self.render(spec).values():
            self.assertTrue(
                any(
                    sum(bool(m.text) for m in g.marks) > 1
                    for g in scene.layers
                    if g.role == "edge"
                )
            )
            self.assertFalse(
                any(
                    m.text.startswith("）") or m.text.endswith("（")
                    for g in scene.layers
                    for m in g.marks
                )
            )
            self.assertLess(scene.get("node-5").frame.cx, scene.get("node-4").frame.cx)

    def test_scrambled_pairs_follow_their_own_lanes(self):
        spec = manuscript([(1, 6), (0, 7), (2, 5), (3, 4)])
        self.render(spec)
