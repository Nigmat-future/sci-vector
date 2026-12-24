"""End-to-end native files, OCR integration, edit replay and seeded mask scores."""

from __future__ import annotations

import argparse
import io
import json
import random
import runpy
import sys
import unittest
from contextlib import redirect_stdout
from functools import cached_property
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector" / "scripts"))

from harness.exports import svg_text
from harness.scene import typeface
from reconstruction import Correction, correct, reconstruct, select
from reconstruction.cli import register, run
from studio.document import load_scene


class Exports(unittest.TestCase):
    @cached_property
    def root(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return Path(temp.name)

    @property
    def source(self):
        return self.root / "input.png"

    @property
    def word(self):
        return {"text": "Input pool", "box": [45, 89, 226, 143], "confidence": 0.97}

    def setUp(self):
        im = Image.new("RGB", (600, 240), "white")
        draw = ImageDraw.Draw(im)
        draw.rounded_rectangle((28, 47, 239, 179), radius=26, fill="#B5DCE7")
        draw.polygon(
            [
                (250, 110),
                (319, 110),
                (319, 99),
                (344, 114),
                (319, 129),
                (319, 118),
                (250, 118),
            ],
            fill="#18394D",
        )
        draw.ellipse((359, 39, 553, 193), fill="#F6DBC4")
        draw.text(
            (135, 115),
            "Input pool",
            font=ImageFont.truetype(typeface("sans", True)[0], 27),
            anchor="mm",
            fill="#222B38",
        )
        im.save(self.source)

    def invoke(self, folder, *args):
        parser = argparse.ArgumentParser()
        register(parser.add_subparsers(dest="cmd", required=True))
        opts = parser.parse_args(
            ["reconstruct", str(self.source), "-o", str(folder), *map(str, args)]
        )
        stream = io.StringIO()
        with (
            redirect_stdout(stream),
            patch("labels.detect", return_value=([self.word], [])),
        ):
            self.assertEqual(run(opts), 0)
        return json.loads(stream.getvalue())

    def test_native_exports_and_reopened_group(self):
        before = self.source.read_bytes()
        folder = self.root / "delivery"
        summary = self.invoke(folder)
        self.assertEqual(summary["live_text"], 1)
        self.assertEqual(summary["arrow_candidates"], 1)
        self.assertEqual(self.source.read_bytes(), before)
        report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["audit"]["pictures"], 0)
        self.assertGreaterEqual(report["audit"]["groups"], 1)
        self.assertEqual(report["labels"][0]["association"], "inside")
        textref = report["labels"][0]["layer_id"]
        scene = load_scene(folder / "graph.json")
        self.assertEqual(scene.get(textref).marks[-1].text, "Input pool")
        self.assertTrue(any(mark.ops for mark in scene.get(textref).marks))
        self.assertEqual(
            svg_text(scene), (folder / "figure.svg").read_text(encoding="utf8")
        )
        doc = ET.parse(folder / "figure.svg")
        self.assertFalse(doc.findall(".//{*}image"))
        self.assertIn("Input pool", [item.text for item in doc.findall(".//{*}text")])
        with ZipFile(folder / "figure.pptx") as package:
            self.assertIsNone(package.testzip())
            self.assertFalse(
                any(
                    name.startswith(("ppt/media/", "ppt/embeddings/"))
                    for name in package.namelist()
                )
            )
            slide = ET.fromstring(package.read("ppt/slides/slide1.xml"))
            self.assertTrue(slide.findall(".//{*}cubicBezTo"))
            self.assertFalse(slide.findall(".//{*}pic"))
            self.assertIn(
                "Input pool", [el.text for el in slide.findall(".//{*}grpSp//{*}t")]
            )
        pdf = PdfReader(folder / "figure.pdf")
        self.assertEqual(len(pdf.pages), 1)
        self.assertFalse(pdf.pages[0].images.keys())
        self.assertIn("Input pool", pdf.pages[0].extract_text())
        for file in (
            "figure.png",
            "comparison.png",
            "preview.png",
            "difference.png",
            "parts.png",
            "index.png",
        ):
            with Image.open(folder / file) as im:
                im.verify()
        with self.assertRaises(FileExistsError):
            self.invoke(folder)

    def test_text_correction_does_not_change_contours(self):
        with patch("labels.detect", return_value=([self.word], [])):
            source = reconstruct(self.source)
        loc = source.report["labels"][0]
        ref = loc["layer_id"]
        self.assertIn(ref, source.report["review"])
        revised = correct(
            source, [Correction(op="text", ids=[loc["id"]], text="Subset 2")]
        )
        self.assertEqual(revised.scene.get(ref).marks[-1].text, "Subset 2")
        self.assertEqual(revised.report["labels"][0]["raw_text"], "Input pool")
        self.assertEqual(source.scene.get(ref).marks[-1].text, "Input pool")
        np.testing.assert_array_equal(revised.index, source.index)
        self.assertEqual(
            revised.scene.get(ref).marks[:-1], source.scene.get(ref).marks[:-1]
        )
        revised2 = correct(revised, [Correction(op="text", ids=[ref], text="Revised")])
        self.assertIn(">Revised</text>", svg_text(revised2.scene))
        with self.assertRaises(ValueError):
            correct(
                revised, [Correction(op="text", box=(35, 88, 226, 145), text="Overlap")]
            )

    def test_label_association_can_be_overridden_without_cutting_art(self):
        with patch("labels.detect", return_value=([self.word], [])):
            r = reconstruct(self.source)
        lid = r.report["labels"][0]["id"]
        detached = correct(r, [Correction(op="detach", ids=[lid])])
        self.assertEqual(detached.scene.get(lid).marks[0].text, "Input pool")
        target = select(r, point=(430, 100))[0]
        moved = correct(detached, [Correction(op="attach", ids=[lid, target])])
        self.assertEqual(moved.report["labels"][0]["layer_id"], target)
        self.assertEqual(moved.scene.get(target).marks[-1].text, "Input pool")
        self.assertEqual(moved.report["labels"][0]["association"], "manual")
        np.testing.assert_array_equal(r.index, moved.index)
        with self.assertRaises(ValueError):
            correct(r, [Correction(op="attach", ids=[lid, "absent"])])

    def test_json_correction_binding_and_rollback(self):
        first, second = self.root / "first", self.root / "second"
        self.invoke(first)
        saved = json.loads((first / "corrections.json").read_text(encoding="utf8"))
        saved["corrections"] = [{"op": "text", "ids": ["label_001"], "text": "Changed"}]
        path = self.root / "review.json"
        path.write_text(json.dumps(saved), encoding="utf8")
        self.invoke(second, "--corrections", path)
        self.assertIn(
            ">Changed</text>", (second / "figure.svg").read_text(encoding="utf8")
        )
        self.assertNotIn(
            ">Changed</text>", (first / "figure.svg").read_text(encoding="utf8")
        )
        saved["source_sha256"] = "0" * 64
        path.write_text(json.dumps(saved), encoding="utf8")
        bad = self.root / "bad"
        with self.assertRaisesRegex(ValueError, "different source"):
            self.invoke(bad, "--corrections", path)
        self.assertFalse(bad.exists())
        with (
            patch("harness.exports.write_set", side_effect=OSError("disk unavailable")),
            self.assertRaises(OSError),
        ):
            self.invoke(bad)
        self.assertFalse(bad.exists())
        self.assertFalse(list(self.root.glob(".reconstruct-*")))

    def test_manual_label_only_and_renamed_standalone(self):
        image = Image.new("RGB", (420, 130), "white")
        ImageDraw.Draw(image).text(
            (12, 18),
            "Input pool",
            font=ImageFont.truetype(typeface()[0], 30),
            fill="#234A66",
        )
        image.save(self.source)
        word = dict(self.word, box=[3, 10, 210, 74])
        with patch("labels.detect", return_value=([word], [])):
            result = reconstruct(self.source)
        self.assertEqual(result.report["live_text"], 1)
        ref = select(result, point=(52, 41))
        self.assertEqual(ref, ["label_001"])
        renamed = correct(result, [Correction(op="rename", ids=ref, name="Legend")])
        self.assertEqual(renamed.scene.get("label_001").label, "Legend")
        self.assertIn(">Input pool</text>", svg_text(renamed.scene))

    def test_cli_input_and_output_budgets_leave_no_partial_exports(self):
        target, edits = self.root / "small", self.root / "edits.json"
        edits.write_bytes(b" " * (1024 * 1024 + 1))
        with self.assertRaisesRegex(ValueError, "1 MiB"):
            self.invoke(target, "--corrections", edits)
        self.assertFalse(target.exists())
        with (
            patch("reconstruction.cli.MAX_OUTPUT_BYTES", 10),
            self.assertRaisesRegex(ValueError, "96 MiB"),
        ):
            self.invoke(target)
        self.assertFalse(target.exists())
        self.assertFalse(list(self.root.glob(".reconstruct-*")))

    def test_seeded_visible_mask_benchmark(self):
        benchmark = runpy.run_path(str(ROOT / "examples/reconstruction/benchmark.py"))
        for name in ("contacts", "occlusion", "directions", "monochrome"):
            with self.subTest(name=name):
                folder = self.root / name
                folder.mkdir()
                plate = benchmark[name](random.Random(91))
                path, truth = plate.write(folder, jpeg=name == "occlusion")
                result = reconstruct(path, ocr=False)
                scores = benchmark["score"](plate, truth, result)
                self.assertGreaterEqual(scores["recall"], 0.88)
                self.assertGreaterEqual(scores["precision"], 0.78)
                self.assertGreater(scores["mean_iou"], 0.75)
                if name == "directions":
                    self.assertEqual(scores["direction_correct"], 12)
                    self.assertGreaterEqual(
                        sum(a["editable_route"] for a in result.report["arrows"]), 10
                    )
                if name == "monochrome":
                    self.assertEqual(scores["direction_correct"], 4)
                    self.assertEqual(scores["matched_iou50"], 29)
                    self.assertEqual(len(select(result, box=(40, 153, 885, 266))), 11)
                    self.assertEqual(len(select(result, box=(40, 274, 905, 390))), 9)
                    for x in range(98, 835, 92):
                        self.assertEqual(select(result, point=(x, 335)), [])
                    for candidate in result.report["arrows"]:
                        self.assertTrue(candidate["source"] and candidate["target"])
                        self.assertNotEqual(candidate["source"], candidate["target"])
                if name == "occlusion":
                    self.assertEqual(len(select(result, box=[44, 322, 811, 347])), 3)
                    self.assertIn("hidden", result.report["hidden_regions"])
                    hint = result.report["occlusions"][0]
                    self.assertEqual(hint["inferred_pixels"], 0)
                    merged = correct(
                        result, [Correction(op="merge", ids=hint["fragments"])]
                    )
                    np.testing.assert_array_equal(result.index > 0, merged.index > 0)
                    self.assertEqual(
                        select(merged, point=[382, 333]), [hint["between"]]
                    )
                    self.assertFalse(merged.report["occlusions"])

    def test_invisible_boundaries_require_guided_evidence(self):
        benchmark = runpy.run_path(str(ROOT / "examples/reconstruction/benchmark.py"))
        plate = benchmark["joined"](random.Random(12))
        path, truth = plate.write(self.root)
        raw = reconstruct(path, ocr=False)
        self.assertEqual(len(select(raw, box=[110, 250, 699, 325])), 1)
        guided = correct(
            raw, [Correction(op="split", points=[(205, 297), (405, 297), (605, 297)])]
        )
        self.assertEqual(len(select(guided, box=[110, 250, 699, 325])), 3)
        self.assertEqual(benchmark["score"](plate, truth, guided)["matched_iou50"], 6)
        np.testing.assert_array_equal(raw.index > 0, guided.index > 0)
        strip = guided.index[252:340, 110:698]
        self.assertTrue((strip == strip[0]).all())

    def test_compressed_artwork_resaved_as_png(self):
        benchmark = runpy.run_path(str(ROOT / "examples/reconstruction/benchmark.py"))
        for name, total in (("contacts", 30), ("directions", 12)):
            plate = benchmark[name](random.Random(73))
            image = plate.rgb.resize(plate.size, Image.Resampling.LANCZOS)
            jpeg = self.root / f"{name}.jpg"
            image.save(jpeg, quality=75)
            with Image.open(jpeg) as jpg:
                jpg.convert("RGBA").save(self.source)
            for path in (jpeg, self.source):
                with self.subTest(case=name, path=path):
                    result = reconstruct(path, ocr=False)
                    self.assertEqual(len(result.report["objects"]), total)
                    if name == "directions":
                        self.assertEqual(len(result.report["arrows"]), 12)

    @unittest.skipUnless(find_spec("rapidocr_onnxruntime"), "Local OCR package absent")
    def test_live_local_ocr_with_synthetic_diagram(self):
        benchmark = runpy.run_path(str(ROOT / "examples/reconstruction/benchmark.py"))
        plate = benchmark["mechanism"](random.Random(16))
        path, truth = plate.write(self.root)
        result = reconstruct(path)
        scores = benchmark["score"](plate, truth, result)
        self.assertGreaterEqual(scores["text_exact"], 4)
        self.assertGreaterEqual(scores["correct_owner"], 4)
        self.assertEqual(scores["direction_correct"], 4)


if __name__ == "__main__":
    unittest.main()
