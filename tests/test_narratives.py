"""Local narrative contract. No network or desktop application."""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector/scripts"))

from harness.exports import svg_text
from harness.gate import check_text, geometry
from harness.glyphs import palette
from harness.graph import Graph
from harness.routing import hit
from harness.scene import Box, Scene, typeface
from harness.sources import evidence, extract
from harness.spec import FigureSpec, load_spec
from narratives import audit, compose, outline, variations
from studio.transform import reconnect

SAMPLE = ROOT / "examples/narratives"
LAYOUTS = ("flow", "focus", "panels", "landscape")


def plan(*, label="activates", left="A", right="B", ref="idea", **options):
    args = {
        "title": "Illustration",
        "title_ref": ref,
        "reading_direction": "left-to-right",
        "aspect_ratio": 1.8,
        "components": [
            {"id": "node-a", "label": left, "glyph": "cell", "ref": ref},
            {"id": "node-b", "label": right, "glyph": "protein", "ref": ref},
        ],
        "relations": [
            {"source": "node-a", "target": "node-b", "ref": ref, "label": label},
        ],
    }
    return FigureSpec.model_validate({**args, **options})


def codes(report, key):
    return {issue["code"] for issue in report["objects"][key]["issues"]}


def paper(*passages):
    return {
        "format": "sci-vector.source/1",
        "kind": "paper",
        "file": "Study.txt",
        "entries": {
            f"s{i:04d}": {"location": f"line {i}", "text": value}
            for i, value in enumerate(passages, 1)
        },
    }


class Layouts(unittest.TestCase):
    def test_botanical_study_keeps_live_type_and_clear_reading_paths(self):
        spec = load_spec(SAMPLE / "wild-rose.json")
        source = extract(SAMPLE / "wild-rose.txt")
        report = audit(spec, source)
        self.assertEqual(report["issues"], [])
        self.assertEqual(report["objects"]["edge-3"]["refs"], ["s0006"])
        views = variations(spec)
        headings = []
        for key, scene in views.items():
            with self.subTest(layout=key):
                errors = []
                metrics = geometry(scene, spec, errors, [])
                self.assertEqual(errors, [])
                self.assertEqual(metrics["crossings"], 0)
                self.assertEqual(
                    [(g.source, g.target) for g in scene.layers if g.role == "edge"],
                    [(r.source, r.target) for r in spec.relations],
                )
                marks = [m for g in scene.layers for m in g.marks]
                copy = [m for m in marks if m.text]
                self.assertFalse(
                    any(re.search(r"[\u3400-\u9fff]", m.text) for m in copy)
                )
                title = next(m for m in copy if m.name == "Title")
                self.assertEqual(title.family, "serif")
                headings.append(scene.get("heading").marks)
                for m in marks:
                    if m.name.endswith(" rule") or m.name == "Scenic wash":
                        start, end = [op[1] for op in m.ops[:2]]
                        self.assertFalse(
                            any(hit(start, end, t.box) for t in copy), m.name
                        )
                for c in spec.components:
                    layer = scene.get(c.id)
                    self.assertEqual(
                        len([m for m in layer.marks if m.name == "Custom path"]),
                        len(c.paths),
                    )
                    self.assertTrue(any(m.ops for m in layer.marks))
        self.assertTrue(all(g == headings[0] for g in headings[1:]))
        panel = views["panels"]
        # Both branches start at the shoot and face outward, in contrast to
        # a pair of inputs converging on the shared atlas or review.
        self.assertLess(
            panel.get("node-shoot").frame.bottom, panel.get("group-flower").frame.y
        )
        self.assertLess(
            panel.get("node-stamens").frame.cx, panel.get("node-flower").frame.cx
        )
        self.assertLess(
            panel.get("node-leaf").frame.cx, panel.get("node-margin").frame.cx
        )

    def test_english_panel_keeps_both_optional_steps_and_their_citations(self):
        spec = load_spec(SAMPLE / "lighting.json")
        report = audit(spec, extract(SAMPLE / "lighting.txt"))
        self.assertEqual(report["summary"], {"high": 0, "review": 0, "info": 2})
        scene = compose(spec, "panels")
        self.assertLess(
            scene.get("group-control").frame.bottom, scene.get("node-review").frame.y
        )
        for key, ref in (("edge-3", "s0007"), ("edge-4", "s0008")):
            with self.subTest(edge=key):
                self.assertEqual(report["objects"][key]["refs"], [ref])
                self.assertEqual(codes(report, key), {"uncertainty"})
                edge = scene.get(key)
                self.assertEqual(edge.target, "node-review")
                self.assertGreater(sum(op[0] == "M" for op in edge.marks[0].ops), 2)
                label = next(m for m in edge.marks if m.text)
                self.assertEqual(label.text, "if needed")
                self.assertLess(scene.get(edge.source).frame.bottom, label.box.y)
                self.assertLess(label.box.bottom, scene.get(edge.target).frame.y)

    def test_same_evidence_distinct_geometry_and_live_owners(self):
        spec = load_spec(SAMPLE / "atlas.json")
        original = spec.model_dump_json()
        views = variations(spec)
        self.assertEqual(tuple(views), LAYOUTS)
        self.assertEqual(spec.model_dump_json(), original)
        positions = set()
        for key, scene in views.items():
            self.assertIsInstance(scene, Scene)
            self.assertEqual(
                scene.get("ground").marks[0].fill, palette("estuary")["paper"]
            )
            self.assertTrue(
                all(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", g.id) for g in scene.layers)
            )
            self.assertTrue(
                all(m.owner == g.id for g in scene.layers for m in g.marks if m.text)
            )
            self.assertEqual(
                [(g.source, g.target) for g in scene.layers if g.role == "edge"],
                [(e.source, e.target) for e in spec.relations],
            )
            for c in spec.components:
                self.assertEqual(scene.get(c.id).owner, c.group or "")
            errors = []
            geometry(scene, spec, errors, [])
            visible = {g.id: "".join(m.text for m in g.marks) for g in scene.layers}
            check_text(spec, visible, errors, key)
            self.assertEqual(errors, [], key)
            positions.add(tuple(scene.get(c.id).frame.center for c in spec.components))
        self.assertEqual(len(positions), 4)
        self.assertLess(
            views["flow"].get("node-camera").frame.cx,
            views["flow"].get("node-atlas").frame.cx,
        )
        self.assertAlmostEqual(views["focus"].get("node-atlas").frame.cx, 800, delta=12)
        self.assertLess(
            views["panels"].get("group-surface").frame.right,
            views["panels"].get("group-section").frame.x,
        )
        self.assertTrue(
            any(m.name == "Scenic wash" for m in views["landscape"].get("ground").marks)
        )
        views["flow"].get("node-camera").marks[0].fill = "010101"
        self.assertNotEqual(views["focus"].get("node-camera").marks[0].fill, "010101")

    def test_recolor_does_not_recompose(self):
        spec = load_spec(SAMPLE / "atlas.json")
        first = compose(spec, "focus")
        other = compose(spec, "focus", theme="marine")
        self.assertEqual(
            [(g.id, g.frame) for g in first.layers],
            [(g.id, g.frame) for g in other.layers],
        )
        self.assertNotEqual(
            first.get("ground").marks[0].fill, other.get("ground").marks[0].fill
        )
        self.assertEqual(
            svg_text(other), svg_text(compose(spec, "focus", theme="marine"))
        )
        with self.assertRaisesRegex(ValueError, "theme"):
            compose(spec, "flow", theme="unknown")
        with self.assertRaisesRegex(ValueError, "layout"):
            compose(spec, "unknown")

    def test_no_comparison_or_sequence_added(self):
        spec = plan(relations=[])
        views = variations(spec)
        for scene in views.values():
            self.assertFalse([g for g in scene.layers if g.role in ("edge", "group")])
        self.assertIn(
            "No group comparison", views["panels"].get("narrative-note").label
        )
        self.assertIn("Source order", views["flow"].get("narrative-note").label)

    def test_direction_sign_qualifier_and_neutral_endpoints(self):
        spec = plan(label="inhibits", reading_direction="right-to-left")
        scene = compose(spec, "flow")
        self.assertGreater(scene.get("node-a").frame.cx, scene.get("node-b").frame.cx)
        edge = scene.get("edge-1")
        self.assertEqual((edge.source, edge.target), ("node-a", "node-b"))
        self.assertIsNone(next(m for m in edge.marks if m.name == "Arrowhead").fill)
        scene = compose(plan(label="possibly activates"), "flow")
        self.assertGreater(len(scene.get("edge-1").marks[0].ops), 3)
        for label in ("associated with", "does not inhibit", "compared with"):
            edge = compose(plan(label=label), "flow").get("edge-1")
            self.assertIn("Source terminal", [m.name for m in edge.marks])
            self.assertEqual(edge.label, label)

    def test_parallel_panel_captions_stay_with_their_own_arrows(self):
        try:
            typeface("cjk")
        except ValueError:
            self.skipTest("CJK font unavailable")
        spec = load_spec(SAMPLE / "lighting-zh.json")
        scene = compose(spec, "panels", theme="marine")
        a, b = [scene.get(key) for key in ("edge-3", "edge-4")]
        left, right = [next(m.box for m in g.marks if m.text) for g in (a, b)]
        self.assertAlmostEqual(left.cy, right.cy, delta=2)
        self.assertAlmostEqual(left.h, right.h)
        self.assertLess(left.right, a.marks[0].box.x)
        self.assertGreater(right.x, b.marks[0].box.right)
        self.assertGreater(left.y, scene.get("node-camera-a").frame.bottom)
        self.assertLess(left.bottom, scene.get("node-review").frame.y)

    def test_existing_diagrams_posters_and_title_free_plates(self):
        for stem in ("cell-states", "retrieval", "vesicles", "recognition"):
            spec = load_spec(ROOT / f"examples/harness/{stem}.json")
            if spec.mode == "plate":
                spec = spec.model_copy(
                    update={"print_title": False, "kicker": "", "footer": ""}
                )
            for key, scene in variations(spec).items():
                errors = []
                geometry(scene, spec, errors, [])
                self.assertFalse(errors, (stem, key, errors))
                if not spec.print_title:
                    self.assertFalse(any(m.text for g in scene.layers for m in g.marks))

    def test_reconnecting_a_studio_edge_preserves_its_scientific_symbol(self):
        for text in ("inhibits", "possibly inhibits", "associated with"):
            scene = compose(plan(label=text), "flow")
            layers = {layer.id: layer for layer in Graph.model_validate(scene).layers}
            original = layers["edge-1"]
            changed = reconnect(original, layers, Box(0, 0, scene.w, scene.h))
            self.assertIn("Terminal stem", [m.name for m in changed.marks])
            self.assertEqual(
                "Source terminal" in [m.name for m in changed.marks],
                text == "associated with",
            )
            self.assertEqual([m.text for m in changed.marks if m.text], [text])
            self.assertEqual(original.marks[1].fill, changed.marks[1].fill)

    def test_interleaved_cohorts_and_diagonal_captions(self):
        spec = plan(
            components=[
                {
                    "id": f"node-{i}",
                    "label": f"Sample {i}",
                    "glyph": "cell",
                    "ref": "idea",
                    "group": f"group-{i % 2}",
                }
                for i in range(4)
            ],
            groups=[
                {"id": "group-0", "label": "Control group", "ref": "idea"},
                {"id": "group-1", "label": "Treatment group", "ref": "idea"},
            ],
            relations=[],
        )
        for key, scene in variations(spec).items():
            errors = []
            geometry(scene, spec, errors, [])
            self.assertFalse(errors, (key, errors))
        fields = spec.model_dump()
        fields.update(reading_direction="top-to-bottom", aspect_ratio=0.76, groups=[])
        for node in fields["components"]:
            node["group"] = None
        fields["relations"] = [
            {
                "source": f"node-{i}",
                "target": f"node-{i + 1}",
                "label": "could inhibit",
                "ref": "idea",
            }
            for i in range(3)
        ]
        spec = FigureSpec.model_validate(fields)
        errors = []
        geometry(compose(spec, "landscape"), spec, errors, [])
        self.assertFalse(errors)


class Outline(unittest.TestCase):
    def test_leaf_brief_keeps_original_spelling_and_avoids_invented_connections(self):
        for term in ("leaf cross-section", "leaf cross section", "leaf section"):
            with self.subTest(term=term):
                source = extract(
                    idea=f"Draw a {term}, a stoma, a plant cell and a chloroplast."
                )
                spec = outline(source)
                self.assertEqual(spec.title, "Leaf anatomy")
                self.assertIn("REVIEW", spec.kicker)
                self.assertIn("author brief", spec.footer)
                self.assertEqual(spec.subtitle, "")
                self.assertEqual(
                    [c.glyph for c in spec.components],
                    ["leaf-section", "stoma", "plant-cell", "chloroplast"],
                )
                self.assertEqual(
                    [c.verbatim for c in spec.components],
                    [[term], ["stoma"], ["plant cell"], ["chloroplast"]],
                )
                self.assertFalse(spec.relations)
                self.assertFalse(spec.groups)
                self.assertEqual(audit(spec, source)["summary"]["high"], 0)
                evidence(spec, source)
        prose = "The leaf cross-section and the plant cell are shown together."
        spec = outline(extract(idea=prose))
        self.assertEqual(spec.subtitle, prose)
        self.assertEqual(spec.components[0].verbatim, ["leaf cross-section"])
        qualified = outline(extract(idea="The leaf cross section may contain a stoma."))
        self.assertEqual(
            qualified.components[0].label, "The leaf cross section may contain a stoma."
        )
        self.assertFalse(qualified.relations)

    def test_exact_chains_and_qualified_prose(self):
        for text in ("A → B ⊣ C", "甲 → 乙 ⊣ 丙", "A activates B.", "甲抑制乙。"):
            src = extract(idea=text)
            spec = outline(src)
            self.assertTrue(spec.relations)
            self.assertTrue("REVIEW" in spec.kicker or "核对" in spec.kicker)
            self.assertFalse(any(c.plot for c in spec.components))
            self.assertEqual(audit(spec, src)["summary"]["high"], 0, text)
            evidence(spec, src)
        reverse = outline(extract(idea="A ← B")).relations[0]
        self.assertEqual((reverse.source, reverse.target), ("node-2", "node-1"))
        for text in (
            "A may activate B.",
            "A does not inhibit B.",
            "A → B?",
            "A is associated with B.",
            "甲可能抑制乙。",
            "甲与乙相关。",
            "尚未证实甲会激活乙。",
            "甲和乙相比有所下降。",
            "A激活剂",
            "B抑制剂C",
            "细胞激活状态",
        ):
            spec = outline(extract(idea=text))
            self.assertFalse(spec.relations, text)
            self.assertEqual(spec.components[0].label, text)

    def test_short_lists_are_independent_subjects(self):
        for text in ("Tissue, microscope and report", "画出组织、显微镜和报告"):
            spec = outline(extract(idea=text))
            self.assertEqual(
                [c.glyph for c in spec.components], ["tissue", "microscope", "document"]
            )
            self.assertFalse(spec.groups)
            self.assertFalse(spec.relations)

    def test_named_subjects_keep_a_verbatim_context_without_guessed_links(self):
        for text, subjects in (
            (
                "T cells release extracellular vesicles carrying RNA to recipient cells.",
                ["T cells", "extracellular vesicles", "RNA", "recipient cells"],
            ),
            ("图中展示抗体在细胞膜旁的位置。", ["抗体", "细胞膜"]),
        ):
            source = extract(idea=text)
            spec = outline(source)
            self.assertEqual([c.label for c in spec.components], subjects)
            self.assertEqual(spec.subtitle, text)
            self.assertFalse(spec.relations)
            evidence(spec, source)
        no = outline(extract(idea="No vesicles were detected in the cells."))
        self.assertEqual([c.glyph for c in no.components], ["document"])

    def test_excerpt_uses_paper_instead_of_drawing_instructions(self):
        src = paper("A may increase B.", "Control results are inconclusive.")
        src["entries"]["idea"] = {"location": "User brief", "text": "A activates B"}
        spec = outline(src)
        self.assertFalse(spec.relations)
        self.assertEqual([c.ref for c in spec.components], ["s0001", "s0002"])
        self.assertEqual(
            [c.label for c in spec.components],
            ["A may increase B.", "Control results are inconclusive."],
        )
        self.assertFalse(any(c.plot for c in spec.components))
        self.assertTrue(
            all(obj["passages"] for obj in audit(spec, src)["objects"].values())
        )
        long = outline(
            paper("The treatment " + "appeared " * 30 + "to have no effect.")
        )
        self.assertIn("s0001", long.components[0].label)
        self.assertNotIn("treatment", long.components[0].label)
        with self.assertRaises(ValueError):
            outline({})
        with self.assertRaises(ValueError):
            outline(paper())

    def test_cjk_draft_renders_with_no_office(self):
        try:
            typeface("cjk")
        except ValueError:
            self.skipTest("CJK font unavailable")
        spec = outline(extract(idea="组织 → 显微镜 → 报告"))
        for scene in variations(spec).values():
            errors = []
            geometry(scene, spec, errors, [])
            self.assertEqual(errors, [])
            self.assertIn("报告", svg_text(scene))


class Evidence(unittest.TestCase):
    def test_anchors_bilingual_questions_and_partial_bindings(self):
        src = paper("B inhibits A.", "Other paragraph.")
        spec = plan(ref="s0001")
        spec.components[0].ref = "s0001+s0002+s9999"
        report = audit(spec, src)
        self.assertTrue(report["review_required"])
        self.assertNotIn("pass", report)
        self.assertIn("unknown_reference", codes(report, "node-a"))
        self.assertEqual(len(report["objects"]["node-a"]["passages"]), 2)
        edge = report["objects"]["edge-1"]
        self.assertEqual(
            edge["passages"],
            [
                {
                    "id": "s0001",
                    "location": "line 1",
                    "text": "B inhibits A.",
                    "href": "#source-s0001",
                }
            ],
        )
        self.assertEqual((edge["source"], edge["target"]), ("node-a", "node-b"))
        self.assertTrue(all(i["message_zh"] and i["message"] for i in report["issues"]))
        self.assertEqual(json.loads(json.dumps(report, allow_nan=False)), report)
        self.assertIn("missing_source", codes(audit(spec, None), "edge-1"))
        with self.assertRaises(ValueError):
            audit(spec, {"format": "bad"})

    def test_polarity_direction_causality_and_uncertainty(self):
        for text, label, code in (
            ("B inhibits A.", "activates", "direction_reversed"),
            ("B was activated by A.", "inhibits", "polarity_mismatch"),
            ("A did not inhibit B.", "inhibits", "negation_mismatch"),
            ("A may activate B.", "activates", "uncertainty_lost"),
            ("A activates B (hypothesis).", "activates", "uncertainty_lost"),
            ("A激活B的假设尚待证实。", "激活", "uncertainty_lost"),
            ("A is associated with B.", "", "association_as_causation"),
            ("A correlates with B.", "causes", "association_as_causation"),
            ("A inhibits B.", "", "inhibition_omitted"),
            ("A alone. B alone.", "", "endpoints_unverified"),
            ("B可能抑制A。", "激活", "direction_reversed"),
            ("A与B呈正相关。", "引发", "association_as_causation"),
            ("A受B抑制。", "激活", "polarity_mismatch"),
            ("A未能激活B。", "激活", "negation_mismatch"),
            ("A可能激活B。", "激活", "uncertainty_lost"),
        ):
            report = audit(plan(label=label), extract(idea=text))
            self.assertIn(code, codes(report, "edge-1"), (text, label))
        for text, label in (
            ("B was activated by A.", "activates"),
            ("A activates B and inhibits C.", "activates"),
            ("A may activate B.", "may activate"),
            ("B被A抑制。", "抑制"),
            ("A可能抑制B。", "可能抑制"),
            ("A与B有关联。", "相关"),
        ):
            report = audit(plan(label=label), extract(idea=text))
            self.assertEqual(report["summary"]["high"], 0, (text, report["issues"]))

    def test_numbers_units_identifiers_and_exact_quotes(self):
        spec = plan(ref="s0001", left="CD8", relations=[])
        c = spec.components[0]
        for phrase, detail, code in (
            ("CD8 5 mg and 3 μg", "5 μg", "unit_mismatch"),
            ("CD8 1 mM", "1 nM", "unit_mismatch"),
            ("CD8 0.05 mg/kg", "0.05 mg", "unit_mismatch"),
            ("CD8 20%", "21%", "number_mismatch"),
            ("CD8 5 小时", "5 分钟", "unit_mismatch"),
            ("CD4 5 小时", "5 小时", "identifier_mismatch"),
        ):
            c.detail = detail
            self.assertIn(
                code, codes(audit(spec, paper(phrase)), c.id), (phrase, detail)
            )
        c.detail = "5 µg"
        c.verbatim = ["5 µg"]
        issues = codes(audit(spec, paper("CD8 5 μg")), c.id)
        self.assertIn("quote_mismatch", issues)
        self.assertNotIn("unit_mismatch", issues)
        c.verbatim = []
        c.label = "IL-6"
        c.detail = ""
        self.assertFalse(codes(audit(spec, paper("IL-6")), c.id))

    def test_member_and_group_swaps_even_with_shared_passage(self):
        for control, treatment in (
            ("Control group", "Treatment group"),
            ("对照组", "处理组"),
        ):
            src = paper(f"{control} A 3 mg. {treatment} B 8 mg.")
            spec = plan(
                ref="s0001",
                groups=[
                    {"id": "group-c", "label": control, "ref": "s0001"},
                    {"id": "group-t", "label": treatment, "ref": "s0001"},
                ],
                relations=[],
            )
            spec.components[0].group = "group-t"
            spec.components[1].group = "group-c"
            spec.components[0].detail = "8 mg"
            report = audit(spec, src)
            self.assertIn("group_mismatch", codes(report, "node-a"))
            self.assertIn("group_mismatch", codes(report, "node-b"))
            self.assertIn("number_mismatch", codes(report, "node-a"))
            self.assertEqual(report["objects"]["group-c"]["members"], ["node-b"])

    def test_plot_values_must_belong_to_their_quote(self):
        spec = plan(
            ref="s0001",
            components=[
                {
                    "id": "node-estimate",
                    "label": "Estimate",
                    "ref": "s0001",
                    "plot": {
                        "domain": [0, 1],
                        "points": [
                            {
                                "label": "Alpha",
                                "value": "0.61",
                                "ref": "s0001",
                                "quote": "Alpha 0.62",
                            }
                        ],
                    },
                }
            ],
            relations=[],
        )
        report = audit(spec, paper("Estimate. Alpha 0.62. Beta 0.61."))
        key = report["objects"]["node-estimate"]["points"][0]
        self.assertIn("point_value_mismatch", codes(report, key))
        self.assertEqual(report["objects"][key]["owner"], "node-estimate")
        row = spec.components[0].plot.points[0]
        row.label = row.quote = "Sample 1"
        row.value = "1"
        report = audit(spec, paper("Estimate. Sample 1."))
        self.assertIn("point_value_mismatch", codes(report, key))

    def test_subject_scoping_disallows_swapped_group_measurements(self):
        spec = plan(
            left="Outcome",
            right="Other",
            ref="s0001",
            relations=[],
            groups=[{"id": "group-c", "label": "Control", "ref": "s0001"}],
        )
        spec.components[0].group = "group-c"
        spec.components[0].detail = "5 mg"
        report = audit(spec, paper("Outcome 5 mg."))
        self.assertIn("group_unverified", codes(report, "node-a"))
        for source in (
            "In control, Outcome 3 mg. In treatment, Outcome 5 mg.",
            "Control Outcome 3 mg versus Treatment Outcome 5 mg.",
            "对照组 Outcome 3 mg，处理组 Outcome 5 mg。",
        ):
            self.assertIn(
                "number_mismatch", codes(audit(spec, paper(source)), "node-a"), source
            )

    def test_quoted_intervals_and_two_estimates_in_one_sentence(self):
        quote = "Alpha 0.51 [0.42, 0.68] and Beta 0.62 [0.40, 0.77]."
        src = paper("Estimate. " + quote)
        spec = plan(
            ref="s0001",
            components=[
                {
                    "id": "node-estimate",
                    "label": "Estimate",
                    "ref": "s0001",
                    "plot": {
                        "domain": [0, 1],
                        "points": [
                            {
                                "label": label,
                                "value": value,
                                "low": low,
                                "high": high,
                                "ref": "s0001",
                                "quote": quote,
                            }
                            for label, value, low, high in (
                                ("Alpha", "0.51", "0.42", "0.68"),
                                ("Beta", "0.62", "0.40", "0.77"),
                            )
                        ],
                    },
                }
            ],
            relations=[],
        )
        self.assertEqual(audit(spec, src)["summary"]["high"], 0)
        first, second = spec.components[0].plot.points
        first.value, second.value = second.value, first.value
        report = audit(spec, src)
        for key in report["objects"]["node-estimate"]["points"]:
            self.assertIn("point_value_mismatch", codes(report, key))

    def test_no_causal_upgrade_for_a_verbatim_association_or_a_skipped_step(self):
        claim = "A was associated with a decrease in B."
        source = extract(idea=claim)
        report = audit(outline(source), source)
        self.assertEqual(report["summary"]["high"], 0)
        report = audit(plan(label="", right="C"), extract(idea="A → B → C"))
        self.assertIn("indirect_relation", codes(report, "edge-1"))
        layer = compose(plan(label="lower than"), "flow").get("edge-1")
        self.assertTrue(any(m.name == "Source terminal" for m in layer.marks))
        ordinary = compose(plan(label="decreases"), "flow").get("edge-1")
        self.assertFalse(any(m.name == "Terminal stem" for m in ordinary.marks))


if __name__ == "__main__":
    unittest.main()
