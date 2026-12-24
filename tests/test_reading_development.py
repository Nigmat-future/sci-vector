"""Manual outlines for five public-domain development images. No images are downloaded."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector" / "scripts"))

from reconstruction import correct, reconstruct, select
from reconstruction.reading import Reading, apply_reading

# Each corresponding Wikimedia Commons record has LicenseShortName "Public domain".
# These are development guides in the pixel coordinates of the local PNGs.
OUTLINES = {
    "Animal_cell_structure_en": [
        (
            "Mitochondrion 1",
            [
                [875, 355],
                [884, 341],
                [944, 345],
                [971, 352],
                [988, 375],
                [978, 398],
                [937, 400],
                [899, 394],
                [878, 377],
            ],
        ),
        (
            "Mitochondrion 2",
            [
                [689, 544],
                [705, 535],
                [771, 544],
                [794, 558],
                [804, 576],
                [790, 605],
                [729, 600],
                [693, 583],
            ],
        ),
        (
            "Nucleus",
            [
                [586, 376],
                [593, 338],
                [620, 313],
                [672, 310],
                [714, 328],
                [729, 361],
                [723, 408],
                [698, 428],
                [646, 434],
                [597, 414],
            ],
        ),
        (
            "Nucleolus",
            [[625, 374], [640, 350], [659, 353], [671, 381], [659, 396], [635, 394]],
        ),
        (
            "Golgi apparatus",
            [
                [431, 360],
                [480, 338],
                [517, 302],
                [546, 333],
                [546, 361],
                [528, 395],
                [473, 425],
                [443, 389],
            ],
        ),
        ("Centrosome", [[759, 436], [814, 449], [822, 472], [796, 503], [763, 491]]),
        ("Peroxisome", [[792, 302], [814, 302], [816, 325], [791, 326]]),
    ],
    "Cell_membrane_detailed_diagram_en": [
        (
            "Protein channel",
            [[29, 179], [94, 166], [109, 190], [108, 333], [49, 334], [35, 270]],
        ),
        (
            "Integral protein",
            [
                [494, 181],
                [511, 155],
                [550, 154],
                [572, 189],
                [561, 320],
                [526, 333],
                [495, 315],
            ],
        ),
        (
            "Globular protein",
            [[125, 154], [146, 134], [184, 141], [195, 165], [143, 177]],
        ),
        (
            "Peripheral protein",
            [[265, 330], [294, 265], [331, 255], [371, 327], [345, 350], [281, 339]],
        ),
    ],
    "Antibody": [
        (
            "Antibody",
            [
                [80, 748],
                [174, 728],
                [212, 618],
                [629, 1010],
                [719, 1010],
                [1130, 620],
                [1271, 748],
                [948, 1082],
                [819, 1049],
                [819, 1590],
                [545, 1590],
                [545, 1049],
                [404, 1084],
            ],
        ),
        ("Antigen", [[9, 668], [153, 525], [207, 618], [110, 724], [49, 716]]),
    ],
    "Endocytosis_types": [
        (
            "Phagosome",
            [
                [219, 469],
                [237, 430],
                [300, 416],
                [345, 440],
                [358, 490],
                [333, 528],
                [282, 546],
                [235, 527],
            ],
        ),
        (
            "Vesicle",
            [
                [587, 483],
                [616, 455],
                [661, 450],
                [700, 473],
                [709, 525],
                [674, 566],
                [612, 565],
                [588, 534],
            ],
        ),
        (
            "Coated vesicle",
            [
                [1030, 503],
                [1060, 453],
                [1117, 435],
                [1169, 450],
                [1196, 495],
                [1186, 560],
                [1120, 596],
                [1054, 585],
            ],
        ),
        ("solid particle", [[290, 137], [376, 99], [390, 124], [361, 162], [295, 175]]),
    ],
    "T_cell_activation": [
        (
            "T cell 1",
            [
                [59, 109],
                [101, 33],
                [174, 33],
                [218, 139],
                [193, 218],
                [104, 235],
                [57, 187],
            ],
        ),
        (
            "T cell 2",
            [
                [637, 756],
                [677, 700],
                [748, 700],
                [789, 748],
                [777, 829],
                [712, 858],
                [650, 834],
            ],
        ),
        (
            "T cell 3",
            [
                [629, 1108],
                [651, 932],
                [741, 927],
                [786, 1040],
                [788, 1110],
                [725, 1154],
                [659, 1132],
            ],
        ),
        (
            "Infected cell 1",
            [
                [155, 1198],
                [180, 1165],
                [249, 1185],
                [317, 1167],
                [341, 1229],
                [300, 1274],
                [214, 1260],
            ],
        ),
        (
            "Infected cell 2",
            [
                [483, 1612],
                [511, 1570],
                [657, 1589],
                [668, 1667],
                [621, 1697],
                [526, 1675],
            ],
        ),
    ],
}


@unittest.skipUnless(
    os.environ.get("SCI_VECTOR_TEST_DEVELOPMENT") == "1",
    "Requires the optional local development PNGs and OCR",
)
class DevelopmentReadings(unittest.TestCase):
    def test_manual_replies(self):
        for name, rows in OUTLINES.items():
            with self.subTest(figure=name):
                result = reconstruct(
                    ROOT / "out" / "dev-figures" / "figs" / f"{name}.png"
                )
                corrections = []
                if name.startswith("Cell_membrane"):
                    corrections = [
                        {"id": "label_003", "text": "Carbohydrate"},
                        {"id": "label_005", "text": "Hydrophilic heads"},
                    ]
                reading = Reading(
                    parts=[
                        {"name": label, "outline": points} for label, points in rows
                    ],
                    corrections=corrections,
                )
                new = apply_reading(result, reading)
                self.assertEqual(new.report["reading"]["skipped"], [])
                replay = correct(result, new.report["corrections"])
                np.testing.assert_array_equal(replay.index, new.index)
                if name == "Animal_cell_structure_en":
                    self.assertGreater(new.report["healed_pixels"], 0)
                    self.assertIn(
                        "Plasma membrane", [w["text"] for w in new.report["labels"]]
                    )
                    by_id = {o["id"]: o["name"] for o in new.report["objects"]}
                    for p, label in [
                        ((904, 355), "Mitochondrion 1"),
                        ((938, 390), "Mitochondrion 1"),
                        ((720, 552), "Mitochondrion 2"),
                        ((744, 583), "Mitochondrion 2"),
                        ((652, 386), "Nucleolus"),
                        ((648, 405), "Nucleus"),
                        ((493, 391), "Golgi apparatus"),
                        ((447, 376), "Golgi apparatus"),
                    ]:
                        self.assertEqual(
                            [by_id[i] for i in select(new, point=p)], [label]
                        )
