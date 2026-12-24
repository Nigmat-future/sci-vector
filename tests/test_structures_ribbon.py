"""Handedness, overlap, fallback geometry and safe local structure imports."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pyclipper
from harness.graph import Graph
from harness.scene import Box, Scene
from scipy.spatial.transform import Rotation
from structures import backbone, overlap, place, sweep
from structures.cif import StructureError, _expression, assemble, read
from structures.deliver import compose, provenance
from structures.library import choose, project, recipe, trace
from test_structures import cif, helix, row


class RibbonTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.cif"
        points = helix(18, radius=2.3, rise=1.5, step=np.deg2rad(100))
        self.rows = [row(i, xyz) for i, xyz in enumerate(points, 1)]
        self.model = self.read_rows(self.rows)

    def read_rows(self, rows, extra=""):
        self.path.write_text(cif(rows) + extra, encoding="utf-8")
        return read(self.path)

    def test_helix_front_rises_to_the_right(self):
        view = Rotation.from_euler("x", -90, degrees=True)
        subject = project(self.model, view=view, trace=True)
        chain = subject.parts[0].chains[0]
        self.assertTrue((chain.kind == backbone.HELIX).all())
        (coil,) = sweep.protein(chain, sweep.Size.at(subject.scale), 8)
        self.assertEqual(coil.kind, "Helix")
        # In the y-down drawing the front edge rises as x increases.
        front = coil.path[:, 2] > 0
        step = np.diff(coil.path, axis=0)[front[:-1] & front[1:]]
        self.assertGreater(len(step), 30)
        self.assertTrue((step[:, 0] * step[:, 1] < 0).all())

    def test_strand_twist_and_arrow_follow_the_atoms(self):
        # The test strand winds clockwise about +z. Alternate carbonyls point
        # to opposite sides of the sheet. Negating page y reverses that turn.
        rows = []
        for i in range(10):
            theta = -0.14 * i
            side = (-1) ** i * np.array([np.cos(theta), np.sin(theta), 0])
            xyz = np.array([0, 0, 3.4 * i]) + 0.45 * side
            for name, point in (
                ("CA", xyz),
                ("C", xyz + [0, 0, 1]),
                ("O", xyz + side + [0, 0, 1]),
            ):
                rows.append(
                    row(len(rows) + 1, point, name=name, seq=i + 1, auth=50 + i)
                )
        model = self.read_rows(rows)
        subject = project(model, view=Rotation.identity(), trace=True, scale=8)
        chain = subject.parts[0].chains[0]
        self.assertTrue((chain.kind == backbone.STRAND).all())
        (arrow,) = sweep.protein(chain, sweep.Size.at(subject.scale), 8)
        angle = np.unwrap(np.arctan2(arrow.wide[:, 1], arrow.wide[:, 0]))
        self.assertAlmostEqual(float(angle[-1] - angle[0]), 9 * 0.14, delta=0.05)
        self.assertEqual((arrow.kind, arrow.first, arrow.last), ("Strand", 50, 59))
        self.assertGreater(arrow.path[-1, 2], arrow.path[0, 2])
        self.assertGreater(arrow.half.argmax(), len(arrow.half) / 2)
        self.assertLess(arrow.half[-1], arrow.half[0])

    def test_deposited_label_ranges_override_geometry_and_keep_gaps(self):
        extra = """_struct_conf.conf_type_id HELX_P
_struct_conf.beg_label_asym_id A
_struct_conf.end_label_asym_id A
_struct_conf.beg_label_seq_id 1
_struct_conf.end_label_seq_id 6
_struct_conf.pdbx_PDB_helix_class 1
#
_struct_sheet_range.beg_label_asym_id A
_struct_sheet_range.end_label_asym_id A
_struct_sheet_range.beg_label_seq_id 12
_struct_sheet_range.end_label_seq_id 18
#
"""
        model = self.read_rows(self.rows[:8] + self.rows[9:], extra)
        a, b = project(model, trace=True).parts[0].chains
        self.assertEqual(a.number[-1], 8)
        self.assertEqual(b.number[0], 10)
        self.assertEqual(a.kind.tolist(), [1] * 6 + [0] * 2)
        self.assertEqual(b.kind.tolist(), [0] * 2 + [2] * 7)

    def test_crossing_leaves_paper_on_both_sides_of_the_front_strip(self):
        facets = sweep.Facets()
        for k, (x, y) in enumerate(((50, 10), (10, 50))):
            corners = np.array(
                [[90 + a * x, 90 + b * y, 10 * k] for a in (-1, 1) for b in (-1, 1)]
            )
            facets.add(corners, 1, k, k, 0)
        visible = overlap.visible(facets, 2)
        self.assertEqual([len(visible[k]) for k in range(2)], [2, 1])
        area = sum(abs(pyclipper.Area(p)) for p in visible[0]) / overlap.UNIT**2
        self.assertAlmostEqual(area, (100 - 20 - 4) * 20)

    def test_auto_uses_assembly_size_and_records_actual_choice(self):
        self.assertEqual(choose(self.model), "ribbon")
        scene = compose(self.model, None)
        self.assertEqual(provenance(self.model, None, "auto", scene)["look"], "ribbon")
        self.assertTrue(trace(self.model))
        self.model.assemblies["1"] *= 21
        self.assertEqual(choose(self.model), "cutout")
        self.assertEqual(choose(self.model, None, "engraving"), "engraving")
        self.assertEqual(choose(self.model, recipe("ribosome")), "cutout")

    def test_inset_fits_a_rectangle_and_preserves_owners(self):
        scene = Scene(800, 400, "Inset")
        box = Box(100, 50, 390, 200)
        groups = place(scene, self.path, box, color="#227744", offline=True)
        self.assertTrue(all(not v.bounds.outside(box) for v in groups))
        self.assertTrue(any(m.fill == "227744" for v in groups for m in v.marks))
        dest = scene.layer("other", "node", "Second copy", box)
        place(dest, self.path, box, offline=True)
        self.assertTrue(dest.marks and all(m.owner == "other" for m in dest.marks))
        Graph.model_validate(scene)

    def test_operator_limits_precede_expansion_and_copying(self):
        for expression in ("1-999999999", "(1-400)(1-400)", "1-4000,1-4000"):
            with self.assertRaisesRegex(StructureError, "operator"):
                _expression(expression)
        self.assertEqual(_expression("(X0)(1-2)"), [("X0", "1"), ("X0", "2")])
        with (
            patch("structures.cif.MAX_SITES", 35),
            patch.object(self.model, "take", side_effect=AssertionError),
            self.assertRaisesRegex(StructureError, "sites"),
        ):
            assemble(self.model)

    def test_nonfinite_coordinates_are_rejected(self):
        with self.assertRaisesRegex(StructureError, "non-finite"):
            self.read_rows([row(1, (0, np.nan, 0))])

    def test_phosphate_only_model_shows_no_invented_bases(self):
        self.model.atom[:] = "P"
        self.model.kinds["1"] = "polydeoxyribonucleotide"
        scene = compose(self.model, None, "ribbon")
        marks = [mark for layer in scene.layers for mark in layer.marks]
        self.assertTrue(marks and all(m.name.startswith("Backbone") for m in marks))

    def test_large_assembly_uses_cropped_windows(self):
        self.model.assemblies["1"] = [
            (["A"], np.eye(3), np.array([i * 14, j * 14, 0]))
            for i in range(11)
            for j in range(11)
        ]
        with patch("structures.cutout.stack", side_effect=AssertionError):
            scene = compose(self.model, None)
        self.assertEqual(scene.look, "cutout")
        self.assertGreater(len(scene.layers), 50)
        Graph.model_validate(scene)

    def test_different_case_in_author_names_keeps_unique_layers(self):
        rows = self.rows + [
            row(i + 18, xyz + [30, 0, 0], asym="B", chain="h", seq=i)
            for i, xyz in enumerate(self.model.xyz, 1)
        ]
        model = self.read_rows(rows)
        model.assemblies.clear()
        scene = compose(model, None, "ribbon")
        self.assertEqual(len(scene.layers), 2)
        self.assertEqual({v.label[-1] for v in scene.layers}, {"H", "h"})
        Graph.model_validate(scene)

    def test_virtual_file_without_memory_mapping(self):
        with patch.dict(sys.modules, {"mmap": None}):
            copy = read(self.path)
        np.testing.assert_array_equal(copy.xyz, self.model.xyz)
        self.assertEqual(copy.kinds, self.model.kinds)


if __name__ == "__main__":
    unittest.main()
