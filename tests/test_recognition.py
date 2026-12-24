"""OCR refinement must preserve diagram ink, even for confident misreadings."""

from __future__ import annotations

import sys
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector" / "scripts"))

from harness.scene import typeface
from reconstruction import recognition
from reconstruction.model import MAX_LABELS
from reconstruction.source import lettering


def draw_word(image, text, x, y, size=36):
    font = ImageFont.truetype(typeface()[0], size)
    pen = ImageDraw.Draw(image)
    pen.text((x, y), text, anchor="lt", font=font, fill="black")
    left, top, right, bottom = pen.textbbox((x, y), text, anchor="lt", font=font)
    return [left - 3, top - 3, right + 3, bottom + 3]


def hit(text, box):
    return {"text": text, "box": box, "confidence": 0.997}


class RecognitionTests(unittest.TestCase):
    def test_recover_clipped_letters_inside_a_ring_without_erasing_the_frame(self):
        image = Image.new("RGBA", (230, 165), "white")
        pen = ImageDraw.Draw(image)
        pen.ellipse((48, 12, 188, 152), outline="black", width=6)
        pen.line((8, 82, 50, 82), fill="black", width=5)
        expected = np.array(image)
        _, top, right, bottom = draw_word(image, "27", 77, 62, 52)
        rough = hit("27", [48, top + 7, right, bottom - 7])
        original = np.array(image)
        with patch("labels.detect", return_value=([rough], [])):
            clean, words, rejected, _ = lettering(original, True, [])
        self.assertFalse(rejected)
        self.assertEqual([w["text"] for w in words], ["27"])
        x, y, _, b = words[0]["box"]
        self.assertGreater(x, 54)
        self.assertLess(y, top + 7)
        self.assertGreater(b, bottom - 7)
        np.testing.assert_array_equal(clean, expected)
        np.testing.assert_array_equal(original, np.array(image))
        self.assertEqual(rough["box"][0], 48)

    def test_reject_wire_and_arrow_crossing_a_detection(self):
        image = Image.new("RGBA", (340, 116), "white")
        pen = ImageDraw.Draw(image)
        pen.line((15, 53, 296, 53), fill="black", width=5)
        pen.polygon([(270, 29), (318, 53), (270, 77)], fill="black")
        pen.polygon([(129, 22), (170, 53), (129, 84)], outline="black", width=5)
        pen.line((170, 22, 170, 84), fill="black", width=6)
        ink = np.array(image)
        guesses = [hit("K", [122, 18, 177, 90]), hit("A", [258, 25, 324, 80])]
        with patch("labels.detect", return_value=(guesses, [])):
            clean, words, rejected, _ = lettering(ink, True, [])
        self.assertFalse(words)
        self.assertEqual(len(rejected), 2)
        np.testing.assert_array_equal(clean, ink)

    def test_recover_letter_beside_a_terminal_misread_as_part_of_the_word(self):
        image = Image.new("RGBA", (312, 124), "white")
        pen = ImageDraw.Draw(image)
        pen.ellipse((73, 40, 108, 75), outline="black", width=5)
        pen.line((106, 57, 300, 57), fill="black", width=5)
        expected = np.array(image)
        draw_word(image, "B", 22, 42, 40)
        weak = dict(hit("B", [19, 36, 54, 80]), reason="weak recognition")
        with (
            patch(
                "labels.detect", return_value=([hit("BO", [15, 34, 115, 82])], [weak])
            ),
            patch.object(recognition, "_recognize", return_value=[("B", 0.99)]),
        ):
            clean, words, rejected, _ = lettering(np.array(image), True, [])
        self.assertEqual([w["text"] for w in words], ["B"])
        self.assertEqual([w["text"] for w in rejected], ["BO"])
        np.testing.assert_array_equal(clean, expected)

    def test_one_needs_both_a_matching_silhouette_and_numeric_context(self):
        image = Image.new("RGBA", (330, 100), "white")
        digit = hit("1", draw_word(image, "1", 30, 30, 44))
        alone, rejected = recognition.refine(np.array(image), [digit], [])
        self.assertFalse(alone)
        self.assertTrue(rejected)
        peer = hit("42", draw_word(image, "42", 109, 30, 44))
        pen = ImageDraw.Draw(image)
        pen.line((202, 30, 202, 62), width=4, fill="black")
        pen.ellipse((250, 30, 282, 62), outline="black", width=4)
        pen.ellipse((300, 30, 320, 62), outline="black", width=4)
        false = [
            hit("1", [195, 25, 210, 68]),
            hit("0", [245, 25, 288, 68]),
            hit("0", [295, 25, 326, 68]),
        ]
        with patch.object(recognition, "_recognize", side_effect=OSError):
            words, rejected = recognition.refine(
                np.array(image), [digit, peer, *false], []
            )
        self.assertEqual([w["text"] for w in words], ["1", "42"])
        self.assertTrue(words[0]["verified_glyph"])
        self.assertNotIn("verified_glyph", words[1])
        self.assertNotIn("verified_glyph", digit)
        self.assertEqual(len(rejected), len(false))

    def test_hidden_rgb_has_no_say_in_retry_and_a_failed_retry_keeps_primary_text(self):
        image = Image.new("RGBA", (350, 160), "white")
        primary = hit("First", draw_word(image, "First", 33, 25))
        draw_word(image, "A", 212, 94)
        rgba = np.array(image)
        rgba[:, 180:, 3] = 0
        with patch.object(recognition, "_recognize", side_effect=RuntimeError) as read:
            found, rejected = recognition.refine(rgba, [primary], [])
            read.assert_not_called()
            self.assertEqual([e["text"] for e in found], ["First"])
            self.assertFalse(rejected)
            found, rejected = recognition.refine(np.array(image), [primary], [])
            read.assert_called_once()
            self.assertEqual([e["text"] for e in found], ["First"])
            self.assertFalse(rejected)

    def test_separate_repeated_symbols_stay_as_geometry(self):
        image = Image.new("RGBA", (335, 135), "white")
        boxes = [hit("Y", draw_word(image, "Y", x, 50, 48)) for x in (32, 134, 236)]
        with patch("labels.detect", return_value=(boxes, [])):
            clean, words, rejected, _ = lettering(np.array(image), True, [])
        self.assertFalse(words)
        self.assertEqual(len(rejected), len(boxes))
        np.testing.assert_array_equal(clean, np.array(image))

    def test_two_lowered_glyphs_must_each_match_their_own_ink(self):
        image = Image.new("RGBA", (220, 140), "white")
        _, _, right, bottom = draw_word(image, "R", 50, 40, 52)
        draw_word(image, "H", right, bottom - 11, 32)
        for second, valid in (("H", True), ("X", False)):
            with (
                self.subTest(second=second),
                patch.object(
                    recognition,
                    "_recognize",
                    return_value=[("R", 0.998), (second, 0.996)],
                ) as read,
            ):
                words, _ = recognition.refine(np.array(image), [], [])
                read.assert_called_once()
                self.assertEqual(len(read.call_args.args[0]), 2)
                self.assertEqual([w["text"] for w in words], ["RH"] if valid else [])

    def test_terminal_punctuation_correction_requires_an_agreeing_reread(self):
        image = Image.new("RGBA", (380, 160), "white")
        x, y, r, b = draw_word(image, "Source area", 12, 25, 29)
        ImageDraw.Draw(image).line((r + 4, b - 8, 312, 126), fill="black", width=2)
        guess = hit("Source area.", [x, y, r + 14, b])
        for reading, expected in (
            ("Source area", "Source area"),
            ("Sour", "Source area."),
        ):
            with (
                self.subTest(reading=reading),
                patch.object(recognition, "_recognize", return_value=[(reading, 0.99)]),
            ):
                words, _ = recognition.refine(np.array(image), [guess], [])
                self.assertEqual(words[0]["text"], expected)
                self.assertLess(words[0]["box"][2], r + 4)
                self.assertEqual(words[0].get("raw_text", expected), guess["text"])

    def test_one_bounded_batch_and_no_more_than_the_existing_budget(self):
        image = Image.new("RGBA", (750, 480), "white")
        for y in range(30, 460, 75):
            for x in range(30, 720, 75):
                draw_word(image, "A", x, y, 35)
        image = np.array(image)
        with patch.object(recognition, "_recognize", side_effect=OSError) as read:
            self.assertEqual(recognition.refine(image, [], []), ([], []))
            read.assert_called_once()
            self.assertLessEqual(len(read.call_args.args[0]), 24)
            read.reset_mock()
            rejected = [dict(hit("?", [2, 2, 6, 8]), reason="weak recognition")] * (
                2 * MAX_LABELS
            )
            self.assertEqual(recognition.refine(image, [], rejected), ([], rejected))
            read.assert_not_called()

    @unittest.skipUnless(find_spec("rapidocr_onnxruntime"), "Local OCR package absent")
    def test_local_recognition_recovers_a_small_phrase_and_an_isolated_letter(self):
        image = Image.new("RGBA", (315, 165), "white")
        draw_word(image, "High output", 15, 23, 18)
        draw_word(image, "A", 193, 86, 42)
        with patch("labels.detect", return_value=([], [])):
            _, words, _, _ = lettering(np.array(image), True, [])
        self.assertCountEqual([w["text"] for w in words], ["High output", "A"])


if __name__ == "__main__":
    unittest.main()
