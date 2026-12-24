"""Independent raster-only cases for schematic outlines, connectors and callouts."""

from __future__ import annotations

import io
import json
import math
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector" / "scripts"))

from harness.exports import render_png, svg_text
from harness.scene import typeface
from reconstruction import Correction, correct, reconstruct, select


def _pointer(draw, a, b, width=4):
    axis = np.subtract(b, a).astype(float)
    axis /= np.linalg.norm(axis)
    normal = np.array([-axis[1], axis[0]]) * width
    base = b - axis * (width * 5)
    draw.line([tuple(a), tuple(base)], fill="black", width=width)
    draw.polygon(
        [tuple(base + normal * 2), tuple(b), tuple(base - normal * 2)], "black"
    )


class DiagramTests(unittest.TestCase):
    def recover(self, image, *, jpeg=False, quality=92, words=()):
        with TemporaryDirectory() as folder:
            path = Path(folder) / ("input.jpg" if jpeg else "input.png")
            image.save(path, quality=quality)
            with (
                patch("labels.detect", return_value=(list(words), [])),
                patch(
                    "reconstruction.recognition.refine",
                    side_effect=lambda _, x, y: (x, y),
                ),
            ):
                result = reconstruct(path, ocr=bool(words))
        json.dumps(result.report, allow_nan=False)
        return result

    def test_hollow_graph_works_across_encodings(self):
        image = Image.new("RGB", (685, 268), "white")
        draw = ImageDraw.Draw(image)
        centers = [(83, 132), (332, 132), (591, 132)]
        for x, y in centers:
            draw.ellipse((x - 51, y - 67, x + 51, y + 67), outline="black", width=4)
        _pointer(draw, (134, 132), (281, 132))
        _pointer(draw, (540, 132), (383, 132))
        for jpeg in (False, True):
            with self.subTest(jpeg=jpeg):
                result = self.recover(image, jpeg=jpeg)
                ids = [select(result, point=(x, y - 65))[0] for x, y in centers]
                self.assertEqual(len(set(ids)), 3)
                links = result.report["arrows"]
                self.assertEqual(len(links), 2)
                self.assertEqual({a["source"] for a in links}, {ids[0], ids[2]})
                self.assertEqual({a["target"] for a in links}, {ids[1]})
                self.assertTrue(all(a["editable_route"] for a in links))
                self.assertEqual(len(result.report["objects"]), 5)
                for point in centers:
                    self.assertFalse(select(result, point=point))
                if not jpeg:
                    self.assertEqual(
                        np.count_nonzero(result.index),
                        np.sum(np.array(image)[:, :, 0] == 0),
                    )
                    self.assertLess(result.report["path_commands"], 60)

    def test_angled_arrows_touching_both_rings(self):
        for i in range(18):
            angle = math.radians(17 + i * 20)
            axis = np.array([math.cos(angle), math.sin(angle)])
            normal = np.array([-axis[1], axis[0]])
            a, b = 186 - 121 * axis, 186 + 121 * axis
            r, s = 29 + i % 9, 36 + i % 6
            pixels = np.full((372, 372, 3), 255, np.uint8)
            tone = (16, 27, 48)
            for center, radius in [(a, r), (b, s)]:
                cv2.circle(
                    pixels,
                    tuple(np.rint(center).astype(int)),
                    radius,
                    tone,
                    3,
                    cv2.LINE_AA,
                )
            tail = a + axis * (r - 1)
            tip = b - axis * (s - 1)
            base = tip - axis * (18 + i % 11)
            cv2.line(
                pixels,
                tuple(np.rint(tail).astype(int)),
                tuple(np.rint(base).astype(int)),
                tone,
                4,
                cv2.LINE_AA,
            )
            head = np.rint([base + 10 * normal, tip, base - 10 * normal]).astype(
                np.int32
            )
            cv2.fillConvexPoly(pixels, head, tone, cv2.LINE_AA)
            for jpeg in (False, True):
                with self.subTest(angle=math.degrees(angle), jpeg=jpeg):
                    result = self.recover(
                        Image.fromarray(pixels), jpeg=jpeg, quality=82
                    )
                    source = select(result, point=tuple(a + r * normal))
                    target = select(result, point=tuple(b + s * normal))
                    self.assertNotEqual(source, target)
                    self.assertEqual(len(result.report["objects"]), 3)
                    self.assertEqual(len(result.report["arrows"]), 1)
                    route = result.report["arrows"][0]
                    self.assertEqual([route["source"]], source)
                    self.assertEqual([route["target"]], target)
                    self.assertTrue(route["editable_route"])

    def test_crossing_pointer_and_terminal_rule(self):
        image = Image.new("RGB", (618, 354), "white")
        draw = ImageDraw.Draw(image)
        draw.rectangle((210, 67, 391, 295), fill="#B4CAD4", outline="black", width=3)
        _pointer(draw, (64, 49), (295, 210), width=5)
        draw.line((440, 70, 554, 70), fill="black", width=4)
        _pointer(draw, (497, 295), (497, 70))
        result = self.recover(image)
        routes = [a for a in result.report["arrows"] if a["editable_route"]]
        self.assertEqual(len(routes), 2)
        for start, end in [((64, 49), (295, 210)), ((497, 295), (497, 70))]:
            self.assertTrue(
                any(
                    math.dist(a["tip"], end) < 6 and math.dist(a["tail"], start) < 6
                    for a in routes
                )
            )
        self.assertNotEqual(
            select(result, point=(497, 167)), select(result, point=(451, 70))
        )
        self.assertNotEqual(
            select(result, point=(180, 130)), select(result, point=(354, 179))
        )
        np.testing.assert_array_equal(result.index > 0, np.array(image)[:, :, 0] != 255)

    def test_dot_and_open_terminals_have_no_direction(self):
        image = Image.new("RGB", (426, 268), "white")
        d = ImageDraw.Draw(image)
        for y, fill in [(71, "white"), (179, "black")]:
            d.line((46, y, 320, y), fill="black", width=4)
            d.ellipse((320, y - 16, 352, y + 16), fill, outline="black", width=4)
        self.assertFalse(self.recover(image).report["arrows"])

    def test_dark_callout_preserves_two_paints_without_drawing_underneath(self):
        image = Image.new("RGB", (516, 316), "white")
        draw = ImageDraw.Draw(image)
        draw.rectangle((118, 66, 463, 159), fill="#BDE2EE")
        draw.rectangle((118, 160, 463, 266), fill="#F0BE91")
        draw.line((102, 40, 323, 215), fill="black", width=3)
        draw.ellipse((317, 209, 329, 221), fill="black")
        result = self.recover(image)
        top = select(result, point=(150, 107))
        bottom = select(result, point=(350, 205))
        leader = select(result, point=(323, 215))
        self.assertEqual(top, select(result, point=(330, 107)))
        self.assertEqual(len(set(top + bottom + leader)), 3)
        self.assertEqual(leader, select(result, point=(212, 127)))
        self.assertFalse(result.report["arrows"])
        self.assertEqual(
            [m.name for m in result.scene.get(leader[0]).marks], ["Leader", "Dot"]
        )
        np.testing.assert_array_equal(result.index > 0, np.array(image)[:, :, 0] != 255)

    def test_an_outline_does_not_swallow_its_independent_insets(self):
        image = Image.new("RGB", (516, 316), "white")
        d = ImageDraw.Draw(image)
        d.rounded_rectangle(
            (42, 32, 451, 255), radius=25, fill="#A2D2EF", outline="#20252F", width=4
        )
        for x in (145, 245, 345):
            d.ellipse((x - 21, 101, x + 21, 143), fill="#CB5833")
        result = self.recover(image)
        self.assertEqual(len(select(result, color="#CB5833", tolerance=1)), 3)
        self.assertNotEqual(
            select(result, point=(245, 125)), select(result, point=(245, 202))
        )

    def test_complete_frames_preserve_holes_and_reduce_path_commands(self):
        image = Image.new("RGB", (978, 532), "white")
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle(
            (34, 46, 439, 206), radius=36, fill="#83BCDA", outline="#204E71", width=8
        )
        draw.rounded_rectangle(
            (508, 46, 932, 206), radius=43, outline="#325B75", width=9
        )
        draw.ellipse((104, 293, 394, 478), outline="#325B75", width=7)
        draw.ellipse((550, 293, 884, 478), fill="#C5D9DF", outline="#325B75", width=8)
        for jpeg in (False, True):
            with self.subTest(jpeg=jpeg):
                result = self.recover(image, jpeg=jpeg)
                self.assertEqual(len(result.report["objects"]), 4)
                self.assertFalse(select(result, point=(764, 111)))
                self.assertFalse(select(result, point=(233, 345)))
                rendered = render_png(svg_text(result.scene), image.width)
                with Image.open(io.BytesIO(rendered)) as view:
                    self.assertGreater(
                        min(view.convert("RGB").getpixel((233, 345))), 245
                    )
                if not jpeg:
                    self.assertLessEqual(result.report["path_commands"], 75)
                    key = select(result, point=(192, 168))[0]
                    body = result.scene.get(key)
                    self.assertEqual(len(body.marks), 2)
                    for mark in body.marks:
                        self.assertEqual(sum(c[0] == "C" for c in mark.ops), 4)

    def test_shallow_necks_are_separate_but_a_capsule_has_no_hidden_seams(self):
        image = Image.new("RGB", (658, 274), "white")
        draw = ImageDraw.Draw(image)
        for i in range(7):
            x = 80 + 69 * i
            draw.ellipse((x - 52, 32, x + 52, 106), fill="#1B809A")
        draw.rounded_rectangle((57, 158, 598, 239), radius=40, fill="#1B809A")
        result = self.recover(image)
        self.assertEqual(len(select(result, box=(5, 14, 612, 132))), 7)
        self.assertEqual(len(select(result, box=(5, 145, 612, 254))), 1)
        np.testing.assert_array_equal(result.index > 0, np.array(image)[:, :, 0] != 255)

    def test_grey_stroke_survives_on_a_black_fill(self):
        image = Image.new("RGB", (350, 245), "white")
        ImageDraw.Draw(image).ellipse(
            (35, 51, 311, 208), fill="black", outline="#696969", width=7
        )
        result = self.recover(image)
        layer = result.scene.get(select(result, point=(155, 142))[0])
        self.assertEqual([m.fill for m in layer.marks], ["696969", "000000"])

    def test_regular_patterns_are_ordered_suggestions_only(self):
        image = Image.new("RGB", (640, 456), "white")
        draw = ImageDraw.Draw(image)
        for i in range(5):
            for x, y, color in [
                (32 + 69 * i, 47, "#C5603D"),
                (460, 70 + 64 * i, "#524684"),
                (72 + 70 * i, 399 - 58 * i, "#21988B"),
            ]:
                draw.rectangle((x - 11, y - 10, x + 11, y + 10), color)
        for theta in np.arange(7) * 2 * np.pi / 7:
            x, y = round(554 + 53 * np.cos(theta)), round(165 + 53 * np.sin(theta))
            draw.ellipse((x - 9, y - 9, x + 9, y + 9), "#4C88B1")
        result = self.recover(image)
        patterns = {p["kind"]: p for p in result.report["patterns"]}
        self.assertEqual(set(patterns), {"row", "column", "diagonal", "circular"})
        self.assertEqual(sum(len(p["ids"]) for p in patterns.values()), 22)
        self.assertEqual(len(result.report["objects"]), 22)
        self.assertEqual(
            patterns["diagonal"]["ids"][0], select(result, point=(72, 399))[0]
        )
        self.assertTrue(all(p["needs_review"] for p in patterns.values()))

    def test_labels_inside_hollow_frames_beside_keys_and_on_leaders(self):
        image = Image.new("RGB", (678, 290), "white")
        d = ImageDraw.Draw(image)
        d.ellipse((29, 22, 191, 156), outline="#265689", width=4)
        d.rectangle((304, 67, 320, 84), fill="#9B546E")
        d.ellipse((528, 193, 602, 267), fill="#317F8B")
        d.line((349, 162, 520, 226), width=3, fill="#343C46")
        words = []
        for text, xy in [
            ("Gain", (110, 90)),
            ("Signal", (359, 75)),
            ("Delay", (312, 159)),
        ]:
            face = ImageFont.truetype(typeface()[0], 17)
            d.text(xy, text, anchor="mm", font=face, fill="black")
            x, y, r, b = d.textbbox(xy, text, anchor="mm", font=face)
            words.append(
                {"text": text, "box": [x - 2, y - 2, r + 2, b + 2], "confidence": 0.99}
            )
        result = self.recover(image, words=words)
        labels = result.report["labels"]
        self.assertEqual(
            [w["association"] for w in labels], ["inside", "aligned", "leader"]
        )
        for loc, word in zip([(31, 88), (315, 74), (560, 220)], labels):
            key = select(result, point=loc)[0]
            self.assertEqual(word["layer_id"], key)
            self.assertEqual(result.scene.get(key).label, word["text"])
        ref = labels[-1]
        self.assertIn(ref["leader_id"], result.report["review"])
        self.assertNotEqual(ref["leader_id"], ref["layer_id"])
        edited = correct(
            result,
            [
                Correction(op="rename", ids=[ref["layer_id"]], name="Reviewed"),
                Correction(op="text", ids=[ref["id"]], text="Time"),
                Correction(op="detach", ids=[ref["id"]]),
            ],
        )
        self.assertNotIn("leader_id", edited.report["labels"][-1])
        self.assertEqual(edited.scene.get(ref["layer_id"]).label, "Reviewed")
        self.assertEqual(edited.scene.get(ref["id"]).label, "Time")
        np.testing.assert_array_equal(edited.index, result.index)


if __name__ == "__main__":
    unittest.main()
