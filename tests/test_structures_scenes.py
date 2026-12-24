"""Depth scenes, built from a small synthetic channel without any download."""

from __future__ import annotations

import json
import math
import re
import sys
import tempfile
import unittest
from dataclasses import replace
from itertools import pairwise
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "sci-vector" if (ROOT / "sci-vector/scripts/harness").exists() else ROOT
sys.path.insert(0, str(BASE / ".deps"))
sys.path.insert(0, str(BASE / "scripts"))

from harness.exports import svg_text
from structures import scenes
from structures.cif import Model
from structures.library import Group, Recipe, prepare
from structures.scenes import CAMERA, SCENES, Actor, Plane, arrange, build, place


def bundle():
    """Four straight rods around the z axis with KcsA residue numbers.

    Residue 45 to 87 sits at the outer edge of the core and 26 and 113 at the
    inner edge, so the outer side points to positive z here.
    """
    height = {26: -15.0, 113: -15.0, 45: 15.0, 62: 15.0, 87: 15.0}
    xyz, chain, seq = [], [], []
    for k, name in enumerate("ABCD"):
        turn = k * math.pi / 2
        for number in range(24, 116):
            z = height.get(number, -26 + 52 * (number - 24) / 91)
            wobble = 0.8 * number
            x, y = 13 + 4 * math.cos(wobble), 4 * math.sin(wobble)
            c, s = math.cos(turn), math.sin(turn)
            xyz.append((x * c - y * s, x * s + y * c, z))
            chain.append(name)
            seq.append(number)
    for z in (8.0, 4.5):
        xyz.append((0, 0, z))
        chain.append("K")
        seq.append(400)
    count = len(xyz)
    polymer = np.array(chain) != "K"
    return Model(
        id="TEST",
        title="Synthetic bundle",
        xyz=np.array(xyz, np.float32),
        asym=np.array(chain),
        chain=np.array(chain),
        entity=np.array(["1"] * count),
        seq=np.array(seq),
        comp=np.where(polymer, "ALA", "K"),
        atom=np.where(polymer, "CA", "K"),
        polymer=polymer,
        names={"1": "Rod"},
        kinds={"1": "polypeptide(L)"},
        copy=np.zeros(count, int),
    )


def load(key):
    groups = tuple(
        Group(f"rod-{c.lower()}", "Rod", tone, (c,))
        for c, tone in zip("ABCD", ("clay", "ink", "ochre", "steel"))
    )
    return bundle(), Recipe(key, "Rods", "", "TEST", groups, (0, 0, 0, 1))


SMALL = replace(
    SCENES["chromatin"],
    w=400,
    h=500,
    planes=(Plane("far", 1.2, 0.6, 2.0), Plane("hero", 6.0, 0.0, 6.0)),
    actors=(
        Actor("nucleosome", "hero", 120, 430, (0, 70, 0)),
        Actor("nucleosome", "far", 280, 120, (30, 40, 0)),
        Actor("nucleosome", "far", 120, 140, (0, 90, 0)),
    ),
)


def curves(mark):
    """The points of every closed shape in a mark."""
    found = []
    for op in mark.ops:
        if op[0] == "M":
            found.append([])
        found[-1] += op[1:]
    return [np.array(points) for points in found]


def spread(layers):
    """Bounds of every part except the paper backing."""
    boxes = [m.box for a in layers for m in a.marks if m.name == "Shade"]
    return (
        min(b.x for b in boxes),
        min(b.y for b in boxes),
        max(b.right for b in boxes),
        max(b.bottom for b in boxes),
    )


class Arranged(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = arrange(SMALL, load)

    def of(self, prefix):
        return [a for a in self.scene.layers if a.id.startswith(prefix)]

    def test_layer_ids_are_unique_and_carry_the_molecule(self):
        ids = [a.id for a in self.scene.layers]
        self.assertEqual(len(ids), len(set(ids)))
        for prefix in ("far-1-", "far-2-", "hero-1-"):
            self.assertGreaterEqual(len(self.of(prefix)), 3, prefix)
        self.assertEqual(ids[0], "paper")

    def test_far_planes_are_drawn_first(self):
        planes = [a.id.split("-")[0] for a in self.scene.layers[1:]]
        self.assertEqual(planes, sorted(planes))  # "far" before "hero"

    def test_page_crops_a_hero_that_stays_complete(self):
        left, _, _, bottom = spread(self.of("hero-1-"))
        self.assertTrue(left < 0 or bottom > SMALL.h)
        self.assertEqual((self.scene.w, self.scene.h), (SMALL.w, SMALL.h))
        art = svg_text(self.scene)
        self.assertRegex(art, r'viewBox="0 0 400(\.0)? 500(\.0)?"')
        self.assertEqual(self.of("paper")[0].bounds.w, SMALL.w)

    def test_every_molecule_hides_what_is_behind_it(self):
        for prefix in ("far-1-", "far-2-", "hero-1-"):
            first = self.of(prefix)[0]
            self.assertEqual([m.name for m in first.marks], ["Backing"])
            self.assertEqual(first.marks[0].fill, SMALL.paper)
            outer, inner = first.bounds, spread(self.of(prefix)[1:])
            self.assertLess(outer.x, inner[0])
            self.assertLess(outer.y, inner[1])
            self.assertGreater(outer.right, inner[2])
            self.assertGreater(outer.bottom, inner[3])

    def test_mark_boxes_match_the_outlines(self):
        for mark in (m for a in self.of("hero-1-") for m in a.marks):
            points = np.array([p for op in mark.ops for p in op[1:]])
            self.assertLessEqual(mark.box.x, points[:, 0].min() + 1)
            self.assertGreaterEqual(mark.box.right, points[:, 0].max() - 1)

    def test_a_molecule_outside_the_page_is_refused(self):
        spec = replace(SMALL, actors=(Actor("nucleosome", "far", 2000, 100),))
        with self.assertRaisesRegex(ValueError, "far-1 lies outside the page"):
            arrange(spec, load)

    def test_one_scale_holds_within_a_plane(self):
        wide = []
        for scale in (1.5, 3.0):
            scene = scenes.page(SMALL)
            place(
                scene,
                prepare(*load("rods")),
                200,
                250,
                scale,
                prefix="one-",
                tones=SMALL.tones,
                paper=SMALL.paper,
            )
            left, _, right, _ = spread(scene.layers[1:])
            wide.append((right - left) / scale)
        # The rods span 34 A between atom centres. The surface adds a few Angstrom.
        self.assertAlmostEqual(wide[0], wide[1], delta=1.5)
        self.assertTrue(all(33 < w < 44 for w in wide), wide)


class Membrane(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = build("membrane", load)

    def test_layer_ids_are_unique(self):
        ids = [a.id for a in self.scene.layers]
        self.assertEqual(len(ids), len(set(ids)))
        for k in range(1, 7):
            self.assertTrue(any(i.startswith(f"channel-{k}-") for i in ids), k)

    def test_channel_stands_upright_with_its_outer_side_up(self):
        view, middle = scenes.upright(bundle())
        np.testing.assert_allclose(view.apply([0, 0, 1]), [0, 1, 0], atol=1e-3)
        np.testing.assert_allclose(middle, [0, 0, 0], atol=0.1)

    def test_bilayer_has_plausible_dimensions_at_the_front_scale(self):
        heads = {"outer": [], "inner": []}
        for layer in self.scene.layers:
            found = re.fullmatch(r"lipid-(outer|inner)-\d+", layer.id)
            if found:
                shade = next(m for m in layer.marks if m.name == "Head shade")
                heads[found[1]].append((shade.box.cx, shade.box.y, shade.box.bottom))
        # The first lipid of each leaflet stands at nearly the same place.
        top, low = heads["outer"][0], heads["inner"][0]
        self.assertAlmostEqual((low[2] - top[1]) / CAMERA.front, 40, delta=2)
        core = low[1] - top[2]
        self.assertTrue(24 < core / CAMERA.front < 32)
        steps = np.diff([x for x, _, _ in heads["outer"][:8]]) / CAMERA.front
        self.assertAlmostEqual(float(steps.mean()), scenes.PITCH, delta=0.5)

    def test_channel_spans_the_bilayer_at_the_same_scale(self):
        parts = [a for a in self.scene.layers if a.id.startswith("channel-1-rod")]
        _, top, _, bottom = spread(parts)
        # 52 A of atom centres, seen a little from above.
        self.assertTrue(50 < (bottom - top) / CAMERA.front < 68)

    def test_front_subunit_is_open_and_sites_are_marked(self):
        ids = [a.id for a in self.scene.layers]
        self.assertNotIn("channel-1-rod-a", ids)
        self.assertEqual(sum(i.startswith("pore-ion-") for i in ids), 2)
        labels = {a.label for a in self.scene.layers if "ion-" in a.id}
        self.assertEqual(
            labels,
            {"Potassium ion, deposited site", "Potassium ion, placed freely"},
        )

    def test_shapes_in_one_path_never_overlap(self):
        """PowerPoint would turn an overlap inside a path into a hole."""
        rows = [a for a in self.scene.layers if a.id.startswith("lipids-")]
        checked = 0
        for mark in (m for a in rows for m in a.marks if m.name != "Surface"):
            spans = sorted((c[:, 0].min(), c[:, 0].max()) for c in curves(mark))
            for (_, right), (left, _) in pairwise(spans):
                self.assertLess(right, left, mark.name)
                checked += 1
        self.assertGreater(checked, 1000)

    def test_same_scene_gives_the_same_art(self):
        again = build("membrane", load)
        self.assertEqual(svg_text(self.scene), svg_text(again))


class Record(unittest.TestCase):
    def test_every_record_says_schematic_and_lists_its_entries(self):
        expected = {"chromatin": ["1AOI"], "membrane": ["1BL8"]}
        for name in SCENES:
            record = scenes.record(name)
            self.assertTrue(record["schematic"])
            self.assertIn("Arranged schematic", record["note"])
            self.assertIn("do not record", record["note"])
            self.assertEqual(record["pdb"], expected.get(name, record["pdb"]))
            self.assertTrue(all(re.fullmatch(r"\d\w{3}", p) for p in record["pdb"]))
            self.assertTrue(record["pdb"] and record["invented"])
            self.assertTrue(record["measured"])

    def test_membrane_record_matches_what_is_drawn(self):
        note = scenes.record("membrane")["structures"][0]["note"]
        self.assertNotIn("hidden", note)
        self.assertIn("nearest channel only", note)

    def test_unknown_scene_is_named(self):
        with self.assertRaisesRegex(ValueError, "nowhere.*chromatin"):
            build("nowhere", load)

    def test_write_leaves_a_complete_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "membrane"
            scenes.write("membrane", target, load, side=1600)
            names = {p.name for p in target.iterdir()}
            self.assertTrue(
                {"figure.svg", "figure.pptx", "figure.pdf", "figure.png", "graph.json"}
                <= names
            )
            self.assertTrue({"preview.png", "source.json"} <= names)
            record = json.loads((target / "source.json").read_text(encoding="utf-8"))
            self.assertTrue(record["schematic"])
            head = (target / "preview.png").read_bytes()[16:24]
            self.assertEqual(int.from_bytes(head[:4], "big"), 1600)


if __name__ == "__main__":
    unittest.main()
