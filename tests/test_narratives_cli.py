"""Offline delivery and evidence links. No Office process is started."""

from __future__ import annotations

import argparse
import json
import sys
import unittest
from contextlib import redirect_stdout
from html.parser import HTMLParser
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples/narratives"
sys.path.insert(0, str(ROOT / "sci-vector/scripts"))

from harness.exports import svg_text
from harness.sources import extract, read_json, save_json
from harness.spec import load_spec
from narratives import LAYOUTS
from narratives.cli import register, run
from studio.document import load_scene


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.links, self.tags = [], [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        fields = dict(attrs)
        if "id" in fields:
            self.ids.append(fields["id"])
        if "href" in fields:
            self.links.append(fields["href"])


def invoke(dest, *args):
    parser = argparse.ArgumentParser()
    register(parser.add_subparsers(dest="cmd"))
    result = StringIO()
    with redirect_stdout(result):
        status = run(
            parser.parse_args(["narratives", "-o", str(dest), *map(str, args)])
        )
    return status, json.loads(result.getvalue())


class ReviewDelivery(unittest.TestCase):
    def test_english_gallery_uses_the_authored_labels_for_review_links(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / "lighting"
            status, result = invoke(
                dest,
                "--paper",
                SAMPLE / "lighting.txt",
                "--spec",
                SAMPLE / "lighting.json",
                "--layout",
                "panels",
            )
            self.assertEqual(status, 0)
            self.assertEqual(result["geometry"], {"panels": "pass"})
            text = (dest / "review.html").read_text(encoding="utf8")
            self.assertIn('<html lang="en">', text)
            self.assertNotRegex(text, r"[\u3400-\u9fff]")
            self.assertIn(
                'aria-label="edge-3 · Image A – if needed – Manual review (optional)"',
                text,
            )
            self.assertIn(
                'aria-label="edge-4 · Image B – if needed – Manual review (optional)"',
                text,
            )
            self.assertIn("Image B may enter manual review if needed.", text)
            html = Links()
            html.feed(text)
            self.assertTrue(
                all(k.startswith("#") and k[1:] in html.ids for k in html.links)
            )

    def test_all_formats_and_direct_click_targets(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / "review"
            status, result = invoke(
                dest, "--paper", SAMPLE / "atlas.txt", "--spec", SAMPLE / "atlas.json"
            )
            self.assertEqual(status, 0)
            self.assertTrue(result["review_required"])
            self.assertEqual(result["geometry"], dict.fromkeys(LAYOUTS, "pass"))
            self.assertEqual(
                load_spec(dest / "figure_spec.json"), load_spec(SAMPLE / "atlas.json")
            )
            self.assertTrue((dest / "proof.png").is_file())
            for name in LAYOUTS:
                layer_dir = dest / "versions" / name
                self.assertEqual(read_json(layer_dir / "geometry.json")["errors"], [])
                self.assertEqual(
                    svg_text(load_scene(layer_dir)),
                    (layer_dir / "figure.svg").read_text(encoding="utf8"),
                )
                for suffix in ("svg", "png", "pdf", "pptx"):
                    self.assertGreater(
                        (layer_dir / f"figure.{suffix}").stat().st_size, 100
                    )
            html = Links()
            html.feed((dest / "review.html").read_text(encoding="utf8"))
            self.assertEqual(len(html.ids), len(set(html.ids)))
            self.assertTrue(
                all(k.startswith("#") and k[1:] in html.ids for k in html.links)
            )
            self.assertIn("#review-node-leaf", html.links)
            self.assertIn("#review-edge-3", html.links)
            self.assertIn("#source-s0007", html.links)
            self.assertNotIn("script", html.tags)
            with self.assertRaises(FileExistsError):
                invoke(dest, "--idea", "Do not overwrite the review")

    def test_one_layout_source_index_and_inert_passages(self):
        with TemporaryDirectory() as tmp:
            src = Path(tmp) / "input.json"
            text = 'Look at <script>alert("x")</script> & <img src="file://secret">.'
            save_json(src, extract(idea=text))
            dest = Path(tmp) / "draft"
            status, result = invoke(
                dest, "--source", src, "--layout", "panels", "--theme", "marine"
            )
            self.assertEqual(status, 0)
            self.assertEqual(list(result["graphs"]), ["panels"])
            html = Links()
            html.feed((dest / "review.html").read_text(encoding="utf8"))
            self.assertNotIn("script", html.tags)
            self.assertNotIn("img", html.tags)
            self.assertTrue(all(k.startswith("#") for k in html.links))
            self.assertEqual(
                read_json(dest / "audit.json")["objects"]["node-1"]["passages"][0][
                    "text"
                ],
                text,
            )
            with self.assertRaisesRegex(ValueError, "source index"):
                invoke(Path(tmp) / "invalid", "--source", src, "--idea", "unindexed")
            with self.assertRaisesRegex(ValueError, "theme"):
                invoke(Path(tmp) / "invalid", "--source", src, "--theme", "unknown")
            self.assertFalse((Path(tmp) / "invalid").exists())

    def test_disputed_observation_keeps_review_without_drawing(self):
        spec = {
            "title": "Example",
            "title_ref": "s0001",
            "reading_direction": "left-to-right",
            "aspect_ratio": 2,
            "components": [
                {
                    "id": "node-plot",
                    "label": "Estimate",
                    "ref": "s0001",
                    "plot": {
                        "domain": [0, 1],
                        "points": [
                            {
                                "label": "Alpha",
                                "value": "0.52",
                                "quote": "Alpha 0.51",
                                "ref": "s0001",
                            }
                        ],
                    },
                }
            ],
        }
        with TemporaryDirectory() as tmp:
            src, plan = Path(tmp) / "paper.txt", Path(tmp) / "plan.json"
            src.write_text("Estimate. Alpha 0.51. Beta 0.52.", encoding="utf8")
            save_json(plan, spec)
            dest = Path(tmp) / "disputed"
            status, result = invoke(dest, "--paper", src, "--spec", plan)
            self.assertEqual(status, 3)
            self.assertTrue(result["plots_withheld"])
            self.assertFalse((dest / "versions").exists())
            self.assertTrue((dest / "review.html").is_file())
            self.assertGreater(read_json(dest / "audit.json")["summary"]["high"], 0)
            spec["components"][0]["plot"]["points"][0]["value"] = "0.51"
            save_json(plan, spec)
            corrected = Path(tmp) / "corrected"
            status, _ = invoke(
                corrected, "--paper", src, "--spec", plan, "--layout", "focus"
            )
            self.assertEqual(status, 0)
            html = Links()
            html.feed((corrected / "review.html").read_text(encoding="utf8"))
            self.assertGreaterEqual(html.links.count("#review-point-node-plot-1"), 3)
            self.assertTrue(
                all(k.startswith("#") and k[1:] in html.ids for k in html.links)
            )

    def test_audit_only_and_unresolved_references(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / "review"
            status, result = invoke(
                dest,
                "--spec",
                SAMPLE / "atlas.json",
                "--idea",
                "No matching paragraphs",
                "--audit-only",
            )
            self.assertEqual(status, 3)
            self.assertEqual(result["graphs"], {})
            self.assertFalse((dest / "proof.png").exists())
            self.assertIn(
                "unknown_reference",
                [i["code"] for i in read_json(dest / "audit.json")["issues"]],
            )


if __name__ == "__main__":
    unittest.main()
