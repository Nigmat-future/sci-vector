"""Small offline checks for the external fixture masks and editing metrics."""

import gzip
import json
import runpy
import sys
import unittest
from collections import Counter
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector" / "scripts"))

from reconstruction import reconstruct

bench = runpy.run_path(str(ROOT / "examples/reconstruction/external/evaluate.py"))


class ExternalCases(unittest.TestCase):
    def test_report_inputs_and_totals(self):
        base = ROOT / "examples/reconstruction"
        for kind in ("external", "heldout"):
            folder = base / kind
            for tag in ("v0.2.0", "v1.0.0"):
                report = json.loads((folder / tag / "scores.json").read_bytes())
                total = Counter()
                self.assertEqual(
                    set(report["cases"]), {f.stem for f in folder.glob("*.json")}
                )
                for key, row in report["cases"].items():
                    self.assertEqual(row["ocr"], "rapidocr")
                    for file, field in (
                        (".png", "source_sha256"),
                        ("-targets.png", "mask_sha256"),
                    ):
                        data = (folder / (key + file)).read_bytes()
                        self.assertEqual(sha256(data).hexdigest(), row[field])
                    total.update(row["counts"])
                self.assertEqual(total, report["counts"])

    def test_browser_samples_use_the_evaluated_images(self):
        from harness.graph import Graph

        data = ROOT / "examples/reconstruction/external"
        site = ROOT / "docs/play/studies"
        scores = json.loads((data / "v1.0.0" / "scores.json").read_bytes())
        for key in bench["CASES"]:
            with self.subTest(name=key):
                source = key + ".png"
                self.assertEqual(
                    (site / source).read_bytes(), (data / source).read_bytes()
                )
                payload = json.loads(
                    gzip.decompress((site / (key + ".svz")).read_bytes())
                )
                figure = Graph.model_validate(payload["graph"])
                labels = [
                    m.text for layer in figure.layers for m in layer.marks if m.text
                ]
                expected = scores["cases"][key]["predicted_labels"]
                self.assertCountEqual(labels, [word["text"] for word in expected])
                self.assertTrue(
                    payload["source"].startswith("https://commons.wikimedia.org/")
                )

    def test_frozen_inputs_and_anchors(self):
        totals = []
        for name in bench["CASES"]:
            with self.subTest(name=name):
                path, spec, truth = bench["load_case"](name)
                with Image.open(path) as source:
                    w, h = source.size
                self.assertEqual(truth.shape, (h, w))
                self.assertEqual(truth.max(), len(spec["targets"]))
                for key, target in enumerate(spec["targets"], 1):
                    x, y = target["point"]
                    self.assertTrue(0 <= x < w and 0 <= y < h)
                    self.assertEqual(truth[y, x], key)
                    if "arrow" in target:
                        a, b, u, v = target["arrow"]
                        self.assertTrue(0 <= a < w and 0 <= u < w)
                        self.assertTrue(0 <= b < h and 0 <= v < h)
                        self.assertNotEqual((a, b), (u, v))
                for label in spec["labels"]:
                    x, y, u, v = label["box"]
                    self.assertTrue(0 <= x < u <= w and 0 <= y < v <= h)
                    self.assertTrue(label["text"])
                totals.append(
                    (
                        len(spec["targets"]),
                        sum("arrow" in t for t in spec["targets"]),
                        len(spec["labels"]),
                    )
                )
        self.assertEqual(tuple(map(sum, zip(*totals))), (72, 20, 45))

    def test_clicks_reject_shared_layers_and_unannotated_spill(self):
        truth = np.array([[1, 1, 1, 2, 3, 0, 0, 4]], dtype=np.uint8)
        targets = [{"point": [x, 0]} for x in (0, 3, 4, 7)]
        result = SimpleNamespace(
            index=np.array([[1, 1, 1, 1, 2, 2, 2, 3]], dtype=np.uint16),
            report={
                "objects": [
                    {"id": name, "index_value": i} for i, name in enumerate("abc", 1)
                ]
            },
        )
        with patch("reconstruction.select", side_effect=[["a"], ["a"], ["b"], ["c"]]):
            rows = bench["click_scores"](targets, truth, result)
        self.assertEqual(rows[0]["iou"], 0.75)
        self.assertTrue(rows[0]["shared"])
        self.assertAlmostEqual(rows[2]["iou"], 1 / 3, places=4)
        self.assertEqual([row["hit"] for row in rows], [False, False, False, True])

    def test_text_is_exact_local_and_one_to_one(self):
        label = {"text": "5100 km", "box": [10, 10, 70, 30]}
        other = dict(label, box=[110, 50, 170, 70])
        recognised = dict(label, id="line")
        rows = bench["match"]([label, label, other], [recognised], bench["label_match"])
        self.assertEqual(sum(row["match"] is not None for row in rows), 1)
        self.assertIsNone(rows[-1]["match"])
        self.assertFalse(bench["label_match"](label, dict(recognised, text="5100km")))

    def test_route_needs_both_ordered_endpoints_and_editability(self):
        reference = {"arrow": [0, 30, 100, 30]}
        route = {"tail": [4, 30], "tip": [99, 30], "editable_route": True}
        matches = bench["arrow_match"]
        self.assertTrue(matches(reference, route))
        self.assertFalse(matches(reference, dict(route, tail=[45, 30])))
        self.assertFalse(matches(reference, dict(route, tail=[100, 30], tip=[0, 30])))
        self.assertFalse(matches(reference, dict(route, editable_route=False)))

    def test_real_png_without_ocr(self):
        source, spec, truth = bench["load_case"]("carnot")
        result = reconstruct(source, ocr=False)
        scores = bench["score"](spec, truth, result)
        self.assertEqual(scores["counts"]["targets"], 6)
        self.assertEqual(scores["counts"]["arrows"], 3)
        self.assertEqual(scores["counts"]["exact"], 0)
        self.assertGreater(scores["counts"]["clicks"], 0)


if __name__ == "__main__":
    unittest.main()
