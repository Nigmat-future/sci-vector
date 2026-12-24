"""Dense illustrations and acquisition texture must take different paths."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector" / "scripts"))

from reconstruction import reconstruct, select
from reconstruction.model import MAX_OBJECTS
from reconstruction.partition import CROSS, MAX_REGIONS, check_surface, partition


def illustrated_field(connected=False):
    step, width = (12, 8) if connected else (9, 6)
    y, x = np.indices((72 * step, 72 * step))
    image = np.full((*x.shape, 3), 255, np.uint8)
    if connected:
        image[4:-4, 4:-4] = (209, 179, 235)
    dots = (x % step < width) & (y % step < width)
    dots &= (x >= step) & (x < 71 * step) & (y >= step) & (y < 71 * step)
    image[dots] = (56, 112, 203)
    image[dots & ((x // step + y // step) % 2 == 0)] = (240, 127, 48)
    cv2.ellipse(image, (255, 240), (79, 38), 25, 0, 360, (40, 70, 80), -1)
    return image


class SurfaceTests(unittest.TestCase):
    def test_tight_crop_with_repeated_ink_at_two_scales(self):
        y, x = np.indices((136, 188))
        palette = np.array([[40, 42, 78], [150, 220, 172], [193, 79, 82]], np.uint8)
        image = palette[((x + y // 3) // 2) % 3]
        for row in range(19, 136, 45):
            for col in range(20, 188, 46):
                cv2.ellipse(image, (col, row), (12, 7), -30, 0, 360, (23, 68, 88), -1)
        grad = cv2.morphologyEx(image, cv2.MORPH_GRADIENT, CROSS).max(2)
        self.assertGreater((grad > 24).mean(), 0.55)
        self.assertLess((grad < 10).mean(), 0.18)
        check_surface(image)
        with self.assertRaisesRegex(ValueError, "texture"):
            check_surface(palette[(x + y) % 3])

    def test_dense_pattern_crossings_but_real_exterior_ticks(self):
        image = np.full((180, 225, 3), 255, np.uint8)
        for y in range(6, 175, 9):
            for x in range(6, 220, 9):
                color = (65, 128, 225) if x % 2 else (226, 146, 85)
                cv2.circle(image, (x, y), 4, color, -1, cv2.LINE_AA)
                cv2.circle(image, (x, y), 4, (18, 36, 45), 1, cv2.LINE_AA)
        cv2.circle(image, (113, 89), 33, (124, 80, 160), -1)
        check_surface(image)
        plot = np.pad(image, ((15, 35), (40, 15), (0, 0)), constant_values=255)
        plot[8:205, 32:35] = 0
        plot[202:205, 32:270] = 0
        plot[15:199:28, 25:35] = 0
        plot[202:213, 41:265:30] = 0
        with self.assertRaisesRegex(ValueError, "plot"):
            check_surface(plot)

    def test_noisy_inset_and_diffuse_signal_blocked_before_ocr(self):
        rng = np.random.default_rng(426)
        image = np.full((512, 512, 3), 255, np.uint8)
        image[100:380, 92:396] = rng.integers(256, size=(280, 304, 3), dtype=np.uint8)
        signal = np.zeros((288, 384, 3), np.uint8)
        for center in rng.integers((0, 0), (384, 288), (450, 2)):
            cv2.ellipse(signal, center, (10, 4), 33, 0, 360, (0, 180, 0), -1)
        signal = cv2.GaussianBlur(signal, (11, 11), 0)
        signal = np.clip(signal + rng.normal(0, 4, signal.shape), 0, 255).astype(
            np.uint8
        )
        with (
            TemporaryDirectory() as folder,
            patch("labels.detect", side_effect=AssertionError("OCR called")),
        ):
            path = Path(folder) / "panel.png"
            for sample in (image, signal):
                Image.fromarray(sample).save(path)
                with self.assertRaisesRegex(ValueError, "texture"):
                    reconstruct(path)

    def test_many_independent_marks_replay_and_keep_their_source_pixels(self):
        image = illustrated_field()
        ink = image.min(2) < 255
        self.assertGreater(
            cv2.connectedComponents(ink.astype(np.uint8))[0], MAX_REGIONS
        )
        with TemporaryDirectory() as folder:
            path = Path(folder) / "field.png"
            Image.fromarray(image).save(path)
            first = reconstruct(path, ocr=False)
            second = reconstruct(path, ocr=False)
        np.testing.assert_array_equal(first.index > 0, ink)
        np.testing.assert_array_equal(first.index, second.index)
        self.assertEqual(first._state.partition_sha256, second._state.partition_sha256)
        self.assertLess(len(first.report["objects"]), MAX_OBJECTS)
        self.assertEqual(select(first, point=(9, 9)), select(first, point=(14, 14)))
        self.assertNotEqual(
            select(first, point=(9, 9)), select(first, point=(255, 240))
        )
        self.assertFalse(select(first, point=(16, 16)))

    def test_connected_marker_overflow_keeps_an_unseeded_stroke(self):
        image = illustrated_field(connected=True)
        image[1, 10:61] = 0
        visible = np.ones(image.shape[:2], bool)
        warnings = []
        index, parts, _, dropped = partition(image, visible, False, False, warnings)
        self.assertTrue(any("marker budget" in note for note in warnings))
        self.assertLess(len(parts), MAX_OBJECTS)
        self.assertEqual(dropped, 0)
        np.testing.assert_array_equal(index > 0, image.min(2) < 255)
        self.assertNotEqual(index[1, 25], index[8, 25])
        self.assertEqual(set(np.unique(index)), {0, *parts})
