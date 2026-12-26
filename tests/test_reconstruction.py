"""Model-free separation and source-coordinate correction regressions."""

from __future__ import annotations

import io
import json
import re
import sys
import unittest
from functools import cached_property
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector" / "scripts"))

from harness.exports import render_png, svg_text
from harness.scene import Scene, typeface
from reconstruction import Correction, correct, reconstruct, select
from reconstruction.geometry import describe
from reconstruction.model import MAX_OBJECTS, MAX_OPS, MAX_SHAPE_OPS


class ReconstructionTests(unittest.TestCase):
    @cached_property
    def root(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return Path(temp.name)

    @property
    def path(self):
        return self.root / "local.png"

    def get(self, image, *, jpeg=False, **opts):
        image.save(self.path, format="JPEG" if jpeg else "PNG", quality=91)
        return reconstruct(self.path, ocr=False, **opts)

    def two(self):
        image = Image.new("RGB", (460, 200), "white")
        pen = ImageDraw.Draw(image)
        pen.ellipse((18, 48, 125, 155), "#8646AA")
        pen.rectangle((184, 28, 422, 162), "#248869")
        return self.get(image)

    def test_touching_and_outlined_repeats(self):
        im = Image.new("RGB", (592, 240), "white")
        pen = ImageDraw.Draw(im)
        for i in range(9):
            x = 30 + i * 58
            pen.ellipse((x, 25, x + 60, 85), "#7941B1")
            pen.ellipse((x, 136, x + 60, 196), "#7D47A8", outline="#3E2556", width=3)
        for jpeg in (False, True):
            with self.subTest(jpeg=jpeg):
                with patch(
                    "segments.Segmenter", side_effect=AssertionError("No model needed")
                ):
                    r = self.get(im, jpeg=jpeg)
                self.assertIsInstance(r.scene, Scene)
                self.assertEqual(r.report["canvas"], [592, 240])
                self.assertEqual(len(r.report["objects"]), 18)
                self.assertEqual(len(select(r, color="#7941B1", tolerance=20)), 18)
                self.assertEqual(select(r, color="#FFAA01"), [])
                self.assertGreaterEqual(len(r.report["families"]), 1)
                self.assertTrue(r.report["review"])
                labels = {layer.id for layer in r.scene.layers}
                self.assertTrue(
                    all(re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]*", key) for key in labels)
                )
                self.assertEqual(len(labels), len(r.scene.layers))
                hits = {
                    select(r, point=[60 + 58 * i, y])[0]
                    for i in range(9)
                    for y in (55, 166)
                }
                self.assertEqual(len(hits), 18)
                for item in r.report["objects"]:
                    self.assertGreaterEqual(item["confidence"], 0)
                    self.assertLessEqual(item["confidence"], 1)
                    self.assertNotRegex(
                        item["name"].lower(), "receptor|antibody|cell|protein"
                    )
                json.dumps(r.report, allow_nan=False)

    def test_selection_uses_painted_pixels_not_overlapping_frames(self):
        im = Image.new("RGBA", (210, 200), (255, 255, 255, 0))
        d = ImageDraw.Draw(im)
        d.ellipse((20, 20, 189, 189), fill="#814D86")
        d.ellipse((55, 55, 155, 155), fill=(255, 255, 255, 0))
        d.rectangle((77, 77, 89, 89), fill="white")
        r = self.get(im)
        self.assertNotIn("ground", [layer.id for layer in r.scene.layers])
        self.assertEqual(select(r, point=[100, 100]), [])
        self.assertEqual(select(r, box=[99, 99, 110, 111]), [])
        ring = select(r, point=[35, 110])
        self.assertEqual(len(ring), 1)
        self.assertNotEqual(ring, select(r, point=[81, 81]))
        self.assertEqual(len(select(r, box=[18, 20, 200, 200])), 2)
        self.assertGreaterEqual(
            sum(op[0] == "M" for op in r.scene.get(ring[0]).marks[0].ops), 2
        )
        view = r.index
        view[:] = 0
        self.assertTrue(r.index.any())
        invalid: tuple[dict[str, Any], ...] = (
            {"point": [210, 0]},
            {"point": [float("nan"), 0]},
            {"box": [3, 4, 3, 5]},
            {"color": "purple"},
            {"point": [0, 2], "color": "#FFFFFF"},
        )
        for selector in invalid:
            with self.assertRaises(ValueError):
                select(r, **selector)

    def test_real_cubic_and_native_arrow_geometry(self):
        im = Image.new("RGB", (540, 220), "white")
        d = ImageDraw.Draw(im)
        d.ellipse((25, 49, 154, 178), fill="#D6743C")
        d.rectangle((375, 59, 511, 166), fill="#4C81B8")
        d.polygon(
            (
                (170, 109),
                (321, 109),
                (321, 93),
                (355, 113),
                (321, 132),
                (321, 117),
                (170, 117),
            ),
            fill="#25334A",
        )
        r = self.get(im)
        self.assertEqual(len(r.report["arrows"]), 1)
        link = r.report["arrows"][0]
        self.assertEqual(link["source"], select(r, point=(65, 110))[0])
        self.assertEqual(link["target"], select(r, point=(425, 110))[0])
        edge = r.scene.get(link["id"])
        self.assertEqual((edge.source, edge.target), (link["source"], link["target"]))
        self.assertEqual([m.name for m in edge.marks], ["Route", "Arrowhead"])
        self.assertTrue(
            any(op[0] == "C" for op in r.scene.get(edge.source).marks[0].ops)
        )
        self.assertTrue(link["needs_review"])
        self.assertNotIn("<image", svg_text(r.scene))

    def test_arrows_in_both_directions_and_plain_rules(self):
        src = np.zeros((160, 160), np.uint8)
        cv2.fillPoly(
            src,
            [
                np.array(
                    [
                        (15, 77),
                        (113, 77),
                        (113, 65),
                        (141, 80),
                        (113, 95),
                        (113, 83),
                        (15, 83),
                    ]
                )
            ],
            1,
        )
        plain = np.zeros_like(src)
        cv2.line(plain, (15, 80), (141, 80), 1, 6)
        for angle in range(0, 360, 15):
            matrix = cv2.getRotationMatrix2D((80, 80), angle, 1)

            def rotate(source, matrix=matrix):
                return cv2.warpAffine(
                    source, matrix, (160, 160), flags=cv2.INTER_NEAREST
                ).astype(bool)

            _, arrow = describe(rotate(src))
            if arrow is None:
                self.fail(f"Missing arrow at {angle} degrees")
            expected = matrix @ np.array([141, 80, 1])
            self.assertLess(np.linalg.norm(arrow["tip"] - expected), 2.5)
            self.assertIsNone(describe(rotate(plain))[1], angle)

    def test_split_merge_rename_and_replay_without_data_loss(self):
        source = self.two()
        untouched = select(source, point=(55, 100))[0]
        target = select(source, point=(210, 120))[0]
        original = source.index
        before = svg_text(source.scene)
        split = correct(
            source,
            [Correction(op="split", ids=[target], points=[(227, 100), (369, 100)])],
        )
        halves = select(split, box=(185, 30, 421, 160))
        self.assertEqual(len(halves), 2)
        self.assertEqual(select(split, point=(227, 100)), [target])
        self.assertEqual(split.scene.get(untouched), source.scene.get(untouched))
        np.testing.assert_array_equal(split.index > 0, original > 0)
        edits = [
            Correction(op="merge", ids=halves),
            Correction(op="rename", ids=[target], name='手动合并 & "A"'),
        ]
        merged = correct(split, edits)
        self.assertEqual(merged.scene.get(target).label, '手动合并 & "A"')
        self.assertEqual(len(merged.scene.get(target).marks), 2)
        self.assertEqual(merged.scene.get(untouched), source.scene.get(untouched))
        np.testing.assert_array_equal(merged.index, original)
        self.assertEqual(before, svg_text(source.scene))
        self.assertEqual(source.report["corrections"], [])
        replay = correct(source, json.loads(json.dumps(merged.report["corrections"])))
        self.assertEqual(svg_text(replay.scene), svg_text(merged.scene))
        self.assertEqual(replay.report, merged.report)

    def test_click_extract_box_clip_and_color_across_merged_art(self):
        r = self.two()
        keys = select(r, box=[0, 0, 460, 200])
        merged = correct(r, [Correction(op="merge", ids=keys, name="Joined")])
        self.assertEqual(len(merged.scene.get(keys[0]).marks), 2)
        for opts in (
            {"op": "split", "points": [[63, 93]]},
            {"op": "color", "color": "#8646AA", "tolerance": 0, "name": "Violet"},
            {"op": "color", "color": "#248869", "tolerance": 0, "name": "Green"},
        ):
            result = correct(merged, [Correction.model_validate(opts)])
            self.assertEqual(len(result.report["objects"]), 2)
            self.assertNotEqual(
                select(result, point=[63, 93]), select(result, point=[215, 145])
            )
            np.testing.assert_array_equal(r.index > 0, result.index > 0)
        cut = correct(r, [Correction(op="split", box=(220, 50, 300, 110))])
        self.assertEqual(len(cut.report["objects"]), 3)
        self.assertNotEqual(
            select(cut, point=(299, 109)), select(cut, point=(300, 109))
        )
        self.assertEqual(select(cut, point=(220, 110)), select(r, point=(220, 110)))
        color = correct(
            r, [Correction(op="color", color="#248869", box=(220, 50, 300, 110))]
        )
        np.testing.assert_array_equal(color.index, cut.index)

    def test_failed_batch_is_atomic_and_coordinates_are_checked(self):
        source = self.two()
        k = select(source, point=(210, 100))
        prior = svg_text(source.scene)
        for op in [
            Correction(op="split", ids=k, points=[(210, 100), (20, 20)]),
            Correction(op="split", ids=k, box=(0, 0, 460, 200)),
            Correction(op="split", ids=k, box=(200, 0, 461, 200)),
            Correction(op="split", points=[(210, 100), (210, 100)]),
            Correction(op="split", box=(0, 0, 460, 200)),
            Correction(op="merge", ids=[*k, "absent"]),
            Correction(op="color", color="#FFCC22"),
            Correction(op="text", ids=k, text="Missing"),
        ]:
            with self.assertRaises(ValueError):
                correct(source, [Correction(op="rename", ids=k, name="Changed"), op])
            self.assertEqual(svg_text(source.scene), prior)
            self.assertEqual(len(source.report["corrections"]), 0)
        with self.assertRaises(ValueError):
            correct(source, [Correction(op="rename", ids=k, name="A")] * 513)

    def test_schema_rejects_bad_or_ambiguous_commands(self):
        for data in [
            {"op": "merge", "ids": ["x", "x"]},
            {"op": "merge", "ids": ["x"]},
            {"op": "rename", "ids": ["x"], "name": "\x01"},
            {"op": "rename", "ids": ["x"], "name": "\nWrong"},
            {"op": "rename", "ids": ["x"], "name": ""},
            {"op": "rename", "ids": ["x"], "name": "OK", "box": [0, 0, 1, 1]},
            {"op": "split", "box": [10, 10, 5, 1]},
            {"op": "split", "box": [0, 0, 2, 2], "points": [[1, 1]]},
            {"op": "color", "color": "#333"},
            {"op": "split", "points": [[False, 3]]},
            {"op": "text", "ids": ["x"], "text": "a", "unexpected": 3},
        ]:
            with self.subTest(data=data), self.assertRaises(ValidationError):
                Correction.model_validate(data)

    def test_exif_and_large_original_coordinates(self):
        im = Image.new("RGB", (2600, 720), "white")
        ImageDraw.Draw(im).rectangle((1400, 100, 2250, 519), fill="#5887C7")
        exif = Image.Exif()
        exif[274] = 6
        im.save(self.path, exif=exif)
        r = reconstruct(self.path, ocr=False)
        with Image.open(self.path) as image:
            self.assertEqual(
                ImageOps.exif_transpose(image).size, (r.scene.w, r.scene.h)
            )
        self.assertEqual(r.report["canvas"], [720, 2600])
        self.assertEqual(max(r.report["working_canvas"]), 1536)
        keys = select(r, point=(400, 2000))
        self.assertEqual(len(keys), 1)
        box = r.report["objects"][0]["box"]
        np.testing.assert_allclose(box, [200, 1400, 620, 2251], atol=3)
        edit = Correction(op="split", ids=keys, points=[(400, 1550), (400, 2100)])
        corrected = correct(r, [edit])
        self.assertNotEqual(
            select(corrected, point=[400, 1550]), select(corrected, point=[400, 2100])
        )
        detailed = reconstruct(self.path, ocr=False, detail=True)
        self.assertEqual(max(detailed.report["working_canvas"]), 2048)
        self.assertEqual(detailed.report["canvas"], r.report["canvas"])

    def test_manual_text_and_rejected_repeat_stays_as_art(self):
        im = Image.new("RGB", (420, 180), "white")
        pen = ImageDraw.Draw(im)
        face = ImageFont.truetype(typeface()[0], 32)
        pen.text((30, 25), "Signal", font=face, fill="black")
        for x in (35, 145, 255):
            pen.line([(x, 92), (x + 23, 116), (x + 48, 92)], width=8, fill="#D45477")
            pen.line([(x + 23, 115), (x + 23, 145)], width=8, fill="#D45477")
        im.save(self.path)
        suspect = {"text": "YYY", "box": [15, 80, 325, 159], "confidence": 0.998}
        with patch("labels.detect", return_value=([suspect], [])):
            r = reconstruct(self.path)
        self.assertEqual(r.report["live_text"], 0)
        self.assertTrue(r.report["rejected"])
        self.assertEqual(len(select(r, box=(20, 70, 340, 160))), 3)
        revised = correct(
            r, [Correction(op="text", box=(20, 17, 150, 70), text="Signal")]
        )
        self.assertEqual(revised.report["live_text"], 1)
        self.assertEqual(len(revised.report["objects"]), 3)
        self.assertEqual(
            select(revised, point=[48, 35]), [revised.report["labels"][0]["layer_id"]]
        )
        self.assertIn(">Signal</text>", svg_text(revised.scene))
        self.assertNotIn("<text ", svg_text(r.scene))

    def test_local_ocr_unavailable_and_invalid_inputs(self):
        self.two()
        with patch("labels.detect", side_effect=ImportError()):
            r = reconstruct(self.path)
        self.assertEqual(r.report["ocr"], "unavailable")
        self.assertEqual(len(r.report["objects"]), 2)
        for im in [
            Image.new("RGB", (7, 40)),
            Image.new("RGB", (1200, 50)),
            Image.new("RGB", (8193, 680)),
            Image.new("1", (4500, 4001)),
            Image.new("RGBA", (50, 50)),
            Image.new("RGB", (80, 120), "white"),
            Image.fromarray(
                np.random.default_rng(84).integers(0, 255, (256, 256, 3), np.uint8)
            ),
        ]:
            with self.assertRaises(ValueError):
                self.get(im)
        Image.new("RGB", (100, 100), "red").save(self.path, format="GIF")
        with self.assertRaises(ValueError):
            reconstruct(self.path, ocr=False)
        Image.new("RGB", (100, 100), "red").save(
            self.path,
            save_all=True,
            append_images=[Image.new("RGB", (100, 100), "blue")],
        )
        with self.assertRaises(ValueError):
            reconstruct(self.path, ocr=False)
        self.path.write_bytes(b"Not an image")
        with self.assertRaises(ValueError):
            reconstruct(self.path, ocr=False)
        with self.path.open("wb") as stream:
            stream.truncate(32 * 1024 * 1024 + 1)
        with self.assertRaisesRegex(ValueError, "32 MiB"):
            reconstruct(self.path, ocr=False)

    def test_transparent_holes_and_invisible_rgb_noise(self):
        im = Image.new("RGBA", (300, 190), "white")
        pen = ImageDraw.Draw(im)
        pen.ellipse((24, 18, 100, 94), fill="#3892AF")
        pen.rectangle((177, 101, 196, 122), fill=(22, 34, 55, 0))
        result = self.get(im)
        data = render_png(svg_text(result.scene), result.scene.w)
        with Image.open(io.BytesIO(data)) as proof:
            self.assertEqual(
                proof.convert("RGBA").getchannel("A").getpixel((185, 110)), 0
            )
        buf = np.random.default_rng(108).integers(0, 256, (110, 175, 4), np.uint8)
        buf[:, :, 3] = 0
        buf[10:50, 30:70] = [95, 60, 130, 255]
        self.assertEqual(len(self.get(Image.fromarray(buf)).report["objects"]), 1)

    def test_ticked_axes_blocked_before_ocr_but_plain_connectors_work(self):
        image = Image.new("RGB", (512, 346), "white")
        pen = ImageDraw.Draw(image)
        pen.line([50, 20, 50, 290, 480, 290], fill="black", width=3)
        self.assertTrue(self.get(image).report["objects"])
        for x in range(50, 482, 80):
            pen.line((x, 291, x, 300), fill="black", width=2)
        for y in range(30, 295, 45):
            pen.line((40, y, 50, y), fill="black", width=2)
        image.save(self.path)
        with (
            patch("labels.detect", side_effect=AssertionError("No OCR for a plot")),
            self.assertRaisesRegex(ValueError, "plot"),
        ):
            reconstruct(self.path)

    def test_dense_fills_fit_the_real_scene_budget_as_editable_regions(self):
        # Sixteen native compound fills. Without the aggregate limit their
        # irregular pinholes require more than 440k commands.
        img = np.full((1440, 1440, 3), 255, np.uint8)
        for i in range(4):
            for j in range(4):
                cv2.circle(
                    img,
                    (i * 360 + 180, j * 360 + 180),
                    170,
                    (17 + i * 24, 80 + j * 26, 187),
                    -1,
                )
        rng = np.random.default_rng(31)
        y, x = np.mgrid[0:1440:4, 0:1440:4]
        img[y + rng.integers(0, 4, y.shape), x + rng.integers(0, 4, x.shape)] = 255
        result = self.get(Image.fromarray(img))
        report = result.report
        self.assertEqual(len(report["objects"]), 16)
        self.assertTrue(report["simplified"])
        self.assertLessEqual(report["path_commands"], MAX_OPS)
        self.assertEqual(report["pictures"], 0)
        self.assertTrue(
            all(row["id"] in report["review"] for row in report["simplified"])
        )
        commands = [
            len(mark.ops) for layer in result.scene.layers for mark in layer.marks
        ]
        self.assertEqual(report["path_commands"], sum(commands))
        self.assertLessEqual(max(commands), MAX_SHAPE_OPS)

    def test_retrace_splits_a_complex_fill_without_changing_its_neighbours(self):
        im = Image.new("RGB", (440, 280), "white")
        pen = ImageDraw.Draw(im)
        pen.ellipse((16, 16, 255, 255), "#125A88")
        for x in range(30, 246, 11):
            for y in range(30, 246, 11):
                pen.point((x, y), fill="white")
        pen.rectangle((285, 75, 394, 188), "#BBA044")
        pen.line((270, 53, 396, 53), fill="black", width=2)
        with patch("reconstruction.paint.MAX_SHAPE_OPS", 500):
            original = self.get(im)
            (row,) = original.report["simplified"]
            self.assertEqual(row["method"], "flat")
            self.assertIn("simplified", original.scene.get(row["id"]).label)
            step = Correction(op="retrace", ids=[row["id"]])
            updated = correct(original, [step])
            self.assertFalse(updated.report["simplified"])
            self.assertGreater(updated.report["path_commands"], 500)
            self.assertTrue(
                all(len(m.ops) <= 500 for m in updated.scene.get(row["id"]).marks)
            )
            for layer in original.scene.layers:
                if layer.id != row["id"]:
                    self.assertEqual(updated.scene.get(layer.id), layer)
            with (
                patch("reconstruction.scene.MAX_OPS", original.report["path_commands"]),
                self.assertRaisesRegex(ValueError, "exceed the drawing budget"),
            ):
                correct(original, [step])
            self.assertEqual(len(original.report["simplified"]), 1)
            replay = correct(self.get(im), updated.report["corrections"])
            self.assertEqual(svg_text(updated.scene), svg_text(replay.scene))
            with self.assertRaisesRegex(ValueError, "Only simplified"):
                correct(updated, [step])

    def test_trace_work_and_resource_limits_keep_the_finished_art(self):
        from reconstruction.paint import compose

        expected = self.two()
        for error in (MemoryError(), TimeoutError()):
            calls = 0

            def fail_second(*args, error=error):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise error
                return compose(*args)

            with patch("reconstruction.scene.compose", side_effect=fail_second):
                result = self.two()
            self.assertEqual(result.scene.layers[:2], expected.scene.layers[:2])
            self.assertEqual(len(result.report["simplified"]), 1)
            self.assertIn(
                result.scene.layers[-1].id, " ".join(result.report["warnings"])
            )
        with patch("reconstruction.scene.MAX_WORK_CANVASES", 0):
            result = self.two()
            self.assertEqual(len(result.report["simplified"]), 2)
            selected = result.report["simplified"][0]["id"]
            changed = correct(result, [Correction(op="retrace", ids=[selected])])
            self.assertEqual(len(changed.report["simplified"]), 1)
            self.assertEqual(changed.scene.get(selected), expected.scene.get(selected))
            self.assertEqual(changed.scene.layers[-1], result.scene.layers[-1])

    def test_geometry_and_object_limits(self):
        im = Image.new("RGB", (360, 360), "white")
        pen = ImageDraw.Draw(im)
        for y in range(8, 350, 12):
            for x in range(8, 350, 12):
                pen.rectangle((x, y, x + 5, y + 5), fill="black")
        # A regular grid can be grouped if all its ink survives within budget.
        grid = self.get(im)
        np.testing.assert_array_equal(grid.index > 0, np.asarray(im)[:, :, 0] == 0)
        self.assertLessEqual(len(grid.report["objects"]), MAX_OBJECTS)
        self.assertTrue(any("grouped" in w for w in grid.report["warnings"]))
        # Keep the same number, area and shape of marks, without the lattice.
        scattered = Image.new("RGB", im.size, "white")
        pen = ImageDraw.Draw(scattered)
        rng = np.random.default_rng(12)
        for y in range(8, 350, 12):
            for x in range(8, 350, 12):
                u, v = (x, y) + rng.integers(-2, 3, size=2)
                pen.rectangle((u, v, u + 5, v + 5), fill="black")
        with self.assertRaisesRegex(ValueError, "contours"):
            self.get(scattered)
        with (
            patch("reconstruction.scene.MAX_OPS", 5),
            self.assertRaisesRegex(ValueError, "budget"),
        ):
            self.two()
        with (
            patch("reconstruction.scene.MAX_MARKS", 2),
            self.assertRaisesRegex(ValueError, "budget"),
        ):
            self.two()


if __name__ == "__main__":
    unittest.main()
