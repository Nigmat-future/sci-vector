"""Offline glyph, connector and source-space gather regression cases."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector" / "scripts"))

from harness.scene import typeface
from reconstruction import correct, reconstruct, select
from reconstruction import recognition as ocr
from reconstruction.reading import apply_reading
from reconstruction.source import lettering


def word(image, text, xy, size=24):
    face = ImageFont.truetype(typeface()[0], size)
    pen = ImageDraw.Draw(image)
    pen.text(xy, text, anchor="lt", font=face, fill="black")
    x, y, r, b = pen.textbbox(xy, text, anchor="lt", font=face)
    return {"text": text, "confidence": 0.995, "box": [x - 3, y - 3, r + 3, b + 3]}


class FineReading(unittest.TestCase):
    def test_two_rows_with_overlapping_detector_boxes_become_disjoint(self):
        im = Image.new("RGBA", (320, 140), "white")
        first = word(im, "First", (30, 15))
        second = word(im, "Second", (27, 47))
        first["box"][3] = 43
        second["box"][1] = 40
        second["reason"] = "overlap"
        labels, rejected = ocr.refine(np.array(im), [first], [second])
        self.assertEqual([w["text"] for w in labels], ["First", "Second"])
        self.assertFalse(rejected)
        self.assertLessEqual(labels[0]["box"][3], labels[1]["box"][1])
        self.assertIn("reason", second)

    def test_vertical_wire_between_words_survives_erasure(self):
        im = Image.new("RGBA", (320, 140), "white")
        ImageDraw.Draw(im).line((138, 5, 138, 130), fill="black", width=3)
        expected = np.array(im)
        a = word(im, "Start", (29, 52))
        b = word(im, "End", (163, 52))
        box = a["box"][:2] + b["box"][2:]
        with patch(
            "labels.detect", return_value=([dict(a, box=box, text="Start End")], [])
        ):
            clean, words, rejected, _ = lettering(np.array(im), True, [])
        self.assertFalse(rejected)
        self.assertEqual([row["text"] for row in words], ["Start", "End"])
        np.testing.assert_array_equal(clean, expected)

    def test_connector_with_end_bar_is_not_a_hyphen(self):
        im = Image.new("RGBA", (360, 140), "white")
        pen = ImageDraw.Draw(im)
        pen.line((120, 45, 150, 45), fill="black", width=2)
        pen.line((150, 41, 150, 49), fill="black", width=2)
        expected = np.array(im)
        hit = word(im, "Start", (20, 34), 32)
        end = word(im, "End", (170, 34), 32)
        hit.update(text="Start-End", box=hit["box"][:2] + end["box"][2:])
        ordinary = word(im, "Alpha-beta", (30, 92), 23)
        with patch("labels.detect", return_value=([hit, ordinary], [])):
            clean, words, _, _ = lettering(np.array(im), True, [])
        self.assertEqual([row["text"] for row in words], ["Start", "End", "Alpha-beta"])
        np.testing.assert_array_equal(clean[:75], expected[:75])

    def test_greek_correction_needs_the_visible_glyph_and_keeps_raw_spelling(self):
        im = Image.new("RGBA", (380, 200), "white")
        spec = word(im, "λ = 85", (26, 20), 36)
        spec["text"] = "入 = 85"
        latin = word(im, "Key", (26, 110), 36)
        found, _ = ocr.refine(np.array(im), [spec, latin], [])
        self.assertEqual(found[0]["text"], "λ = 85")
        self.assertEqual(found[0]["raw_text"], spec["text"])
        self.assertEqual(found[1]["text"], "Key")

    def test_recovery_of_small_text_requires_matching_strokes(self):
        im = Image.new("RGBA", (280, 120), "white")
        word(im, "ATP", (32, 28), 18)
        for proposal, expected in (("ATP", ["ATP"]), ("XXZ", [])):
            with patch.object(ocr, "_recognize", return_value=[(proposal, 0.998)]):
                labels, _ = ocr.refine(np.array(im), [], [])
            self.assertEqual([w["text"] for w in labels], expected)

    def test_rough_gather_preserves_letters_neighbour_and_crossing_arrows(self):
        im = Image.new("RGB", (480, 340), "white")
        pen = ImageDraw.Draw(im)
        pen.rectangle((50, 90, 250, 260), "#7CABE5")
        pen.ellipse((90, 130, 140, 220), "#C96446")
        pen.ellipse((272, 130, 312, 170), "#2C8819")
        word(im, "Uncertain", (80, 52), 22)
        pen.line((24, 199, 291, 199), fill="black", width=4)
        pen.polygon([(291, 187), (315, 199), (291, 211)], fill="black")
        pen.line([(12, 108), (74, 108), (120, 124), (266, 124)], fill="black", width=3)
        pen.polygon([(265, 115), (290, 124), (265, 133)], fill="black")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "shape.png"
            im.save(path)
            result = reconstruct(path, ocr=False)
        outline = [[42, 42], [301, 42], [301, 280], [42, 280]]
        updated = apply_reading(
            result, {"parts": [{"name": "Body", "outline": outline}]}
        )
        self.assertEqual(updated.report["reading"]["applied"], 1)
        body = select(updated, point=(88, 150))
        self.assertEqual(body, select(updated, point=(115, 175)))
        for pt in [(280, 150), (90, 199), (88, 112), (270, 124)]:
            self.assertNotEqual(body, select(updated, point=pt))
        self.assertFalse(set(body) & set(select(updated, box=(78, 47, 180, 75))))
        np.testing.assert_array_equal(result.index > 0, updated.index > 0)
        replay = correct(result, updated.report["corrections"])
        np.testing.assert_array_equal(replay.index, updated.index)
        self.assertEqual(replay.report["objects"], updated.report["objects"])
