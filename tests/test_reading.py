"""Source-space readings, atomic replay and offline provider routing."""

from __future__ import annotations

import argparse
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector" / "scripts"))

from harness.exports import svg_text
from reconstruction import Correction, apply, correct, reconstruct, select
from reconstruction.cli import register, run
from reconstruction.lettering import paragraphs
from reconstruction.reading import Reading, apply_reading, reading_task
from semantics.task import ModelError


def box(name, x, y, right, bottom):
    return {"name": name, "outline": [[x, y], [right, y], [right, bottom], [x, bottom]]}


class ReadDiagram(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "original.png"
        im = Image.new("RGB", (450, 350), "white")
        draw = ImageDraw.Draw(im)
        draw.ellipse((30, 15, 400, 335), "#adc7de")
        draw.ellipse((105, 67, 305, 283), "#a58cc3")
        draw.ellipse((172, 119, 247, 194), "#674686")
        draw.ellipse((186, 141, 211, 172), "#ffcc84")
        im.save(self.path)
        self.result = reconstruct(self.path, ocr=False)
        self.parts = [
            box("Cell", 15, 5, 425, 342),
            box("Nucleus", 106, 66, 299, 279),
            box("Nucleolus", 175, 120, 244, 194),
        ]

    def test_nested_selection_and_replay_in_each_order(self):
        index = self.result.index
        for parts in (self.parts, self.parts[::-1]):
            edits = [Correction(op="gather", **part) for part in parts]
            result = correct(self.result, edits)
            target = {o["name"]: o["id"] for o in result.report["objects"]}
            for name, point in (
                ("Cell", (70, 140)),
                ("Nucleus", (125, 162)),
                ("Nucleolus", (190, 158)),
                ("Nucleolus", (222, 142)),
            ):
                self.assertEqual(select(result, point=point), [target[name]])
            self.assertEqual(
                [o["name"] for o in result.report["objects"]],
                ["Cell", "Nucleus", "Nucleolus"],
            )
            replay = correct(self.result, result.report["corrections"])
            np.testing.assert_array_equal(replay.index, result.index)
            self.assertEqual(svg_text(replay.scene), svg_text(result.scene))
            np.testing.assert_array_equal(self.result.index, index)
            self.assertFalse(self.result.report["corrections"])

    def test_apply_validates_a_parsed_reply_without_mutating_the_source(self):
        result = apply(self.result, {"parts": [*self.parts, {"name": "Missing"}]})
        self.assertEqual(result.report["reading"]["applied"], 3)
        self.assertEqual(len(result.report["reading"]["skipped"]), 1)
        self.assertEqual(self.result.report["corrections"], [])
        with self.assertRaises(ValidationError):
            apply(self.result, {"parts": [], "unexpected": "ignored"})

    def test_bad_rows_are_skipped_but_envelope_and_explicit_edits_are_strict(self):
        entries = [
            *self.parts,
            box("Empty", 0, 0, 6, 6),
            box("Outside", 400, 300, 600, 500),
            {"name": "Malformed"},
            {"name": "Invalid", "outline": [[False, 2]] * 4},
        ]
        task = reading_task(self.result)
        reply = task.read(
            json.dumps(
                {"parts": entries, "corrections": [{"id": "label_018", "text": "X"}]}
            )
        )
        result = apply_reading(self.result, reply)
        self.assertEqual(result.report["reading"]["applied"], 3)
        self.assertEqual(len(result.report["reading"]["skipped"]), 5)
        self.assertTrue(
            all(row["reason"] for row in result.report["reading"]["skipped"])
        )
        self.assertEqual(len(result.report["corrections"]), 3)
        self.assertEqual(len(task.read(json.dumps({"parts": entries * 10})).parts), 50)
        with self.assertRaises(ModelError):
            task.read('{"parts":[],"command":"ignored"}')
        with self.assertRaises(ValidationError):
            Correction(op="gather", ids=["obj_001"], **self.parts[0])
        with self.assertRaises(ValueError):
            correct(self.result, [dict(op="gather", **e) for e in entries[:4]])
        self.assertEqual(self.result.report["corrections"], [])

    def test_first_160_of_each_kind_are_kept_and_overflow_is_listed(self):
        rows = [box(f"Item {i}", 0, 0, 1, 1) for i in range(163)]
        corrections = [{"id": f"word_{i}", "text": "A"} for i in range(162)]
        task = reading_task(self.result)
        short = task.read(json.dumps({"parts": rows[:71]}))
        self.assertEqual(len(short.parts), 71)
        reply = task.read(json.dumps({"parts": rows, "corrections": corrections}))
        self.assertEqual(
            [row.name for row in reply.parts], [f"Item {i}" for i in range(160)]
        )
        self.assertEqual(len(reply.corrections), 160)
        result = apply_reading(self.result, reply)
        skipped = result.report["reading"]["skipped"]
        self.assertEqual(
            [row["item"] for row in skipped if "item" in row],
            [
                "parts[160]",
                "parts[161]",
                "parts[162]",
                "corrections[160]",
                "corrections[161]",
            ],
        )
        self.assertEqual(len(skipped), 325)

    def test_reading_leaves_manual_history_space(self):
        rows = [
            {"op": "rename", "name": f"Name {i}", "ids": ["obj_001"]}
            for i in range(512)
        ]
        initial = correct(self.result, rows[:320])
        changed = correct(initial, rows[320:])
        self.assertEqual(len(changed.report["corrections"]), 512)
        with self.assertRaisesRegex(ValueError, "512"):
            correct(changed, rows[:1])

    def test_repeated_names_and_measured_edge(self):
        im = Image.new("RGB", (240, 128), "white")
        draw = ImageDraw.Draw(im)
        draw.rectangle((12, 12, 110, 116), fill="#4e809b")
        draw.rectangle((111, 12, 219, 116), fill="#e6a865")
        im.save(self.path)
        original = reconstruct(self.path, ocr=False)
        merged = correct(
            original, [{"op": "merge", "ids": select(original, box=(0, 0, 240, 128))}]
        )
        # Exercise the edge filter on one undivided region of touching paint.
        merged._state.atoms[merged.index > 0] = 1
        result = apply_reading(
            merged,
            Reading(
                parts=[box("T cell", 8, 7, 115, 118), box("T cell", 110, 7, 226, 121)]
            ),
        )
        names = {o["id"]: o["name"] for o in result.report["objects"]}
        self.assertEqual(names[select(result, point=(109, 77))[0]], "T cell 1")
        self.assertEqual(names[select(result, point=(112, 77))[0]], "T cell 2")

    def test_task_coordinates_and_patch_budget(self):
        im = Image.new("RGB", (3200, 2600), "white")
        pen = ImageDraw.Draw(im)
        for y in range(100, 2500, 270):
            for x in range(100, 3000, 280):
                pen.ellipse((x, y, x + 70, y + 70), "#35718a")
        im.save(self.path)
        original = reconstruct(self.path, ocr=False)
        task = reading_task(original)
        self.assertEqual(task.data["canvas"], [3200, 2600])
        self.assertEqual(task.data["views"]["page.png"], [0, 0, 3200, 2600])
        self.assertGreater(len(task.pictures), 1)
        for picture in task.pictures:
            with Image.open(io.BytesIO(picture.png)) as page:
                w, h = page.size
                self.assertLessEqual(max(w, h), 1568)
                self.assertLessEqual(ceil(w / 28) * ceil(h / 28), 1568)
        result = apply_reading(
            original, Reading(parts=[box("Last", 2600, 2210, 2750, 2390)])
        )
        hit = select(result, point=(2640, 2280))
        self.assertEqual(
            hit, [o["id"] for o in result.report["objects"] if o["name"] == "Last"]
        )
        self.assertTrue(hit)

    def test_cli_ask_reply_and_explicit_model(self):
        parser = argparse.ArgumentParser()
        register(parser.add_subparsers())
        out, folder = self.root / "result", self.root / "question"

        def invoke(*args):
            opts = parser.parse_args(
                [
                    "reconstruct",
                    str(self.path),
                    "--no-ocr",
                    "-o",
                    str(out),
                    *map(str, args),
                ]
            )
            with redirect_stdout(io.StringIO()):
                return run(opts)

        def export(result, folder):
            return dict(result.report, metrics={})

        with (
            patch("semantics.task.ask") as send,
            patch("reconstruction.cli._export", side_effect=export) as save,
        ):
            self.assertEqual(invoke("--ask", folder), 0)
            self.assertFalse(out.exists())
            self.assertTrue((folder / "page.png").is_file())
            answer = folder / "reply.json"
            answer.write_text(json.dumps({"parts": self.parts}), encoding="utf-8")
            self.assertEqual(invoke("--reply", folder), 0)
            self.assertEqual(save.call_args.args[0].report["reading"]["applied"], 3)
            send.assert_not_called()
            out = self.root / "second"
            send.return_value = Reading(parts=self.parts)
            self.assertEqual(invoke("--model", "local"), 0)
            self.assertEqual(send.call_args.args[1], "local")
            out = self.root / "third"
            self.assertEqual(invoke(), 0)
            send.assert_called_once()
            out = self.root / "fourth"
            (folder / "task.json").write_text('{"digest":"stale"}')
            with self.assertRaises(ModelError):
                invoke("--reply", folder)
            self.assertFalse(out.exists())
            with self.assertRaises(ValueError):
                invoke("--ask", out / "question")

    def test_paragraph_shares_one_print_style(self):
        rows = [
            {
                "text": "Some T cells",
                "fill": "#000000",
                "size": size,
                "family": family,
                "bold": bold,
                "box": [30, y, 245, y + 32],
            }
            for y, size, family, bold in [
                (10, 29, "sans", False),
                (48, 27, "serif", True),
                (86, 31, "sans", False),
            ]
        ]
        paragraphs(rows)
        self.assertEqual(
            {(w["family"], w["bold"], w["size"]) for w in rows}, {("sans", False, 29)}
        )


if __name__ == "__main__":
    unittest.main()
