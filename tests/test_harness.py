"""Portable contract and end-to-end regression checks. No network or GUI required."""

# Both the standalone and integrated skills use a local scripts directory.
# ruff: noqa: E402
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "sci-vector" if (ROOT / "sci-vector/scripts/harness").exists() else ROOT
sys.path.insert(0, str(BASE / ".deps"))
sys.path.insert(0, str(BASE / "scripts"))
from harness.design import Design, variant
from harness.exports import write_set
from harness.gate import geometry, inspect
from harness.glyphs import GLYPHS, illustrate, palette
from harness.layout import draw
from harness.pack import build, check, edit, pick_version
from harness.scene import Box, Scene, typeface
from harness.sources import evidence, extract, fingerprint, quantities, read_json
from harness.spec import Component, FigureSpec, load_spec

SAMPLES = ROOT / "examples/harness"


def example(**fields):
    args = {
        "title": "Sample to assessment",
        "reading_direction": "left-to-right",
        "aspect_ratio": 2.1,
        "components": [
            dict(id="node-sample", label="Sample", glyph="cell", ref="idea"),
            dict(id="node-scope", label="Inspect", glyph="microscope", ref="idea"),
            dict(id="node-data", label="Report", glyph="document", ref="idea"),
        ],
        "relations": [
            dict(source="node-sample", target="node-scope", ref="idea"),
            dict(source="node-scope", target="node-data", ref="idea"),
        ],
    }
    args.update(fields)
    return FigureSpec.model_validate(args)


class Contract(unittest.TestCase):
    def test_index_docx_pdf_tex(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            doc = root / "source.docx"
            with ZipFile(doc, "w") as z:
                z.writestr(
                    "word/document.xml",
                    '<w:document xmlns:w="urn:word"><w:body><w:p><w:r><w:t>Keep </w:t></w:r><w:r><w:t>12%</w:t></w:r></w:p></w:body></w:document>',
                )
            src = extract(doc)
            self.assertEqual(src["entries"]["s0001"]["text"], "Keep 12%")
            tex = root / "paper.tex"
            tex.write_text(r"\input{chapter}", encoding="utf8")
            (root / "chapter.tex").write_text(
                "Count 12\\% % hidden\n\nEnd", encoding="utf8"
            )
            self.assertEqual(extract(tex)["entries"]["s0001"]["text"], "Count 12%")
            tex.write_text(r"\input{../other.tex}", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "include"):
                extract(tex)
            from reportlab.pdfgen.canvas import Canvas

            pdf = root / "source.pdf"
            c = Canvas(str(pdf))
            c.drawString(50, 500, "First page")
            c.showPage()
            c.drawString(50, 500, "Second page")
            c.save()
            self.assertEqual(extract(pdf)["entries"]["s0002"]["location"], "page 2")

    def test_measurements_and_missing_refs(self):
        self.assertEqual(
            quantities("1,250 cells at 5mg. Samples 0.50,0.75"),
            {"1250", "5", "0.50", "0.75"},
        )
        self.assertEqual(
            quantities("p53 CD8 H2O RUN_42 \u5171227\u4f8b 3.2%"), {"227", "3.2%"}
        )
        c = example().model_dump()
        c["components"][0].update(detail="12% coverage", verbatim=["12%"])
        spec = FigureSpec(**c)
        self.assertEqual(
            evidence(spec, extract(idea="12% coverage"))["checks"][0]["numbers"],
            ["12%"],
        )
        with self.assertRaisesRegex(ValueError, "unsupported numbers"):
            evidence(spec, extract(idea="13% coverage"))
        c["components"][0]["ref"] = "s0999"
        with self.assertRaisesRegex(ValueError, "unresolved"):
            evidence(FigureSpec(**c), extract(idea="12%"))
        with self.assertRaisesRegex(ValueError, "title_ref"):
            evidence(example(title="12 samples"), extract(idea="12 samples"))

    def test_nonsense_graph_and_unsafe_content(self):
        with self.assertRaisesRegex(ValueError, "not a spec id"):
            example(relations=[dict(source="node-sample", target="node-x", ref="idea")])
        with self.assertRaisesRegex(ValueError, "unique"):
            example(components=[dict(id="node-same", label="A", ref="idea")] * 2)
        with self.assertRaises(ValueError):
            example(title="bad\x01")
        with self.assertRaises(ValueError):
            example(title="$x^2$")
        with self.assertRaises(ValueError):
            example(aspect_ratio=0.105)
        with self.assertRaises(ValueError):
            Design.model_validate({"nodes": {"node-x": {"label": "drift"}}})
        with self.assertRaises(ValueError):
            Design(nodes={"node-missing": {}}).check(example())
        with self.assertRaisesRegex(ValueError, "metadata-only"):
            example(print_title=False)

    def test_conventional_figure_spec(self):
        # Includes the original PaperHarness planning fields.
        spec = example(
            image_prompts=[
                "A method diagram showing a specimen, a microscope and a report in order."
            ],
            sketch="Local sketch",
            sketch_differences=["Two missing labels."],
            groups=[dict(id="group-first", ref="idea", label="Input")],
        )
        plan = Design(group_members={"group-first": ["node-sample"]})
        scene = draw(spec, plan)
        self.assertEqual(scene.get("node-sample").owner, "group-first")
        self.assertEqual(scene.get("edge-1").target, "node-scope")

    def test_validated_observations(self):
        content = {
            "domain": [0, 1],
            "guide": 0.5,
            "points": [
                dict(
                    label="Alpha",
                    value="0.61",
                    low="0.45",
                    high="0.77",
                    ref="idea",
                    quote="Alpha 0.61 (0.45 to 0.77)",
                )
            ],
        }

        def plan():
            return example(
                components=[
                    dict(id="node-plot", label="Estimate", plot=content, ref="idea")
                ],
                relations=[],
            )

        src = extract(idea="Alpha 0.61 (0.45 to 0.77). Other estimate 0.59.")
        spec = plan()
        evidence(spec, src)
        layer = draw(spec, Design()).get("node-plot")
        marks = {m.name: m for m in layer.marks}
        dot = marks["Estimate \u00b7 Alpha"].box
        line = marks["Axis"].box
        self.assertAlmostEqual((dot.cx - line.x) / line.w, 0.61, places=4)
        content["points"][0]["value"] = "0.59"
        with self.assertRaisesRegex(ValueError, "quote"):
            evidence(plan(), src)
        content["points"][0]["low"] = "0.67"
        with self.assertRaisesRegex(ValueError, "enclose"):
            plan()
        content["points"][0]["low"] = "0.40"
        content["domain"] = [0.5, 1]
        with self.assertRaises(ValueError):
            plan()

    def test_graph_layouts(self):
        for direction in (
            "left-to-right",
            "right-to-left",
            "top-to-bottom",
            "bottom-to-top",
            "radial",
        ):
            spec = example(
                reading_direction=direction,
                aspect_ratio=0.8 if direction.startswith(("top", "bottom")) else 1.55,
            )
            scene = draw(spec, Design())
            errors = []
            geometry(scene, spec, errors, [])
            self.assertEqual(errors, [], direction)
            start = scene.get("node-sample").frame
            finish = scene.get("node-data").frame
            if direction == "right-to-left":
                self.assertGreater(start.cx, finish.cx)
            if direction == "bottom-to-top":
                self.assertGreater(start.cy, finish.cy)

    def test_custom_paths(self):
        s = example(
            components=[
                dict(
                    id="node-curve",
                    label="Signal",
                    ref="idea",
                    glyph="custom",
                    paths=[{"d": "M12 120 Q120 10 180 90 Z", "fill": "accent"}],
                )
            ],
            relations=[],
        )
        self.assertIn(
            "C", [x[0] for x in draw(s, Design()).get("node-curve").marks[0].ops]
        )
        with self.assertRaisesRegex(ValueError, "200"):
            draw(s, Design(nodes={"node-curve": {"paths": [{"d": "M-21 13 L12 10"}]}}))
        for name in GLYPHS:
            if name in ("custom", "none", "immunoglobulin", "globule"):
                continue
            layer = Scene(200, 200, "test").layer("node-m", "node", "Trial")
            illustrate(
                Component(id="node-m", glyph=name, label=name, ref="idea"),
                layer,
                Box(0, 0, 200, 200),
                palette("marine"),
            )
            self.assertTrue(layer.marks, name)

    def test_all_example_directions_have_a_valid_layout(self):
        for name in ("cell-states", "retrieval", "vesicles"):
            spec = load_spec(SAMPLES / f"{name}.json")
            for i in range(4):
                errors = []
                geometry(draw(spec, variant(i)), spec, errors, [])
                self.assertEqual(errors, [], (name, i))
        spec = load_spec(SAMPLES / "recognition.json")
        design = Design.model_validate(read_json(SAMPLES / "recognition-design.json"))
        scene = draw(spec, design)
        err = []
        metrics = geometry(scene, spec, err, [])
        self.assertFalse(err)
        self.assertGreater(metrics["depth_overlaps"], 0)
        self.assertGreater(len(scene.get("node-igg").marks), 10)


class Workflow(unittest.TestCase):
    def test_handoff_edit_rollback_and_drift(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            output = build(
                root,
                example(),
                extract(idea="Examine a sample and prepare a report."),
                count=2,
                pick="none",
            )
            self.assertIsNone(output["selected"])
            self.assertTrue((root / "proof.png").is_file())
            with self.assertRaisesRegex(ValueError, "overwrite"):
                build(root, example(), count=1)
            first = pick_version(root, "A")
            editable = Path(first["editable"])
            old = fingerprint(editable)
            report = edit(
                root, {"nodes": {"node-sample": {"colors": {"accent": "#D06044"}}}}
            )
            self.assertEqual(report["edit"]["changed"], ["node-sample"])
            self.assertEqual(report["selected"], "R001")
            failure = edit(root, {"nodes": {"node-sample": {"at": [0.5, 0.55]}}})
            self.assertEqual(failure["edit"]["status"], "blocked")
            self.assertEqual(failure["selected"], "R001")
            self.assertEqual(fingerprint(editable), old)
            with self.assertRaisesRegex(ValueError, "blocked"):
                pick_version(root, "R002")
            restore = pick_version(root, "A")
            self.assertNotEqual(restore["editable"], str(editable))
            self.assertEqual(fingerprint(Path(restore["editable"])), old)
            current = check(root, True)
            self.assertEqual(current["audited"]["R002"], "blocked draft")
            self.assertFalse(current["manually_changed"])
            Path(restore["editable"]).write_bytes(b"user edit")
            self.assertEqual(check(root)["manually_changed"], ["figure.pptx"])
            (root / "versions/A/figure.svg").write_text("changed", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "Frozen files"):
                pick_version(root, "A")
            self.assertEqual(Path(restore["editable"]).read_bytes(), b"user edit")
            (root / "figure_spec.json").write_text("{}", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "Frozen files"):
                check(root)

    def test_svg_and_pptx_gate(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            spec = example()
            scene = draw(spec, Design())
            write_set(scene, root)
            proof = (root / "figure.png").read_bytes()
            report = inspect(scene, spec, root, proof)
            self.assertEqual(report["status"], "pass", report["errors"])
            self.assertEqual(report["blueprint"]["flagged_grid_fraction"], 0)
            with ZipFile(root / "figure.pptx") as p:
                self.assertFalse(any(x.startswith("ppt/media/") for x in p.namelist()))
                self.assertIn(b"<p:grpSp>", p.read("ppt/slides/slide1.xml"))
            svg = root / "figure.svg"
            svg.write_text(
                svg.read_text(encoding="utf8")
                .replace('ph-from="node-sample"', 'ph-from="node-scope"')
                .replace(">Sample<", ">Wrong<"),
                encoding="utf8",
            )
            with ZipFile(root / "figure.pptx", "a") as p:
                p.writestr("ppt/media/image.png", proof)
            bad = inspect(scene, spec, root)
            self.assertEqual(bad["status"], "blocked")
            self.assertTrue(any("reversed" in m for m in bad["errors"]))
            self.assertTrue(any("drift" in m for m in bad["errors"]))
            self.assertTrue(any("embedded" in m for m in bad["errors"]))

    def test_chinese_and_escaped_labels(self):
        try:
            typeface("cjk", True)
        except ValueError:
            self.skipTest("CJK font not installed")
        spec = example(
            title="\u5236\u6837\u4e0e\u68c0\u67e5",
            subtitle='RNA & DNA < A > B "C"',
            components=[
                dict(id="node-a", label="\u7ec6\u80de", glyph="cell", ref="idea")
            ],
            relations=[],
        )
        with TemporaryDirectory() as temp:
            root = Path(temp)
            scene = draw(spec, Design())
            write_set(scene, root)
            self.assertEqual(inspect(scene, spec, root)["errors"], [])

    def test_optional_and_feedback_are_visible(self):
        spec = example()
        spec.relations[0].kind = "optional"
        spec.relations[1].kind = "feedback"
        scene = draw(spec, Design())
        self.assertGreater(len(scene.get("edge-1").marks[0].ops), 2)
        self.assertNotEqual(
            scene.get("edge-1").marks[0].stroke, scene.get("edge-2").marks[0].stroke
        )


if __name__ == "__main__":
    unittest.main()
