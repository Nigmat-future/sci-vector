"""Coordinates, projection, delivery and the command, without any download."""

from __future__ import annotations

import io
import json
import math
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import get_args
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "sci-vector" if (ROOT / "sci-vector/scripts/harness").exists() else ROOT
sys.path.insert(0, str(BASE / ".deps"))
sys.path.insert(0, str(BASE / "scripts"))

import sci_vector
from structures import cli
from structures.cif import StructureError, assemble, read
from structures.deliver import compose, drawn, locate, provenance
from structures.library import RECIPES, Group, project, recipe
from structures.looks import LOOKS
from structures.poster import PLATES, ink
from structures.scenes import SCENES
from studio.document import load_scene

COLUMNS = [
    *("group_PDB", "id", "type_symbol", "label_atom_id", "label_alt_id"),
    *("label_comp_id", "label_asym_id", "label_entity_id", "label_seq_id"),
    *("Cartn_x", "Cartn_y", "Cartn_z", "auth_seq_id", "auth_asym_id"),
    "pdbx_PDB_model_num",
]


def helix(count=60, radius=9.0, rise=2.6, step=0.6):
    """A right-handed helix along z: counterclockwise seen from +z while it rises."""
    k = np.arange(count)
    return np.stack(
        [radius * np.cos(k * step), radius * np.sin(k * step), k * rise], axis=1
    )


def row(n, xyz, *, kind="ATOM", el="C", name="CA", alt=".", comp="ALA", asym="A",
        entity="1", seq=None, auth=None, chain="H", model=1):  # fmt: skip
    seq = n if seq is None else seq
    auth = n if auth is None else auth
    x, y, z = xyz
    return (
        f"{kind} {n} {el} {name} {alt} {comp} {asym} {entity} {seq} "
        f"{x:.3f} {y:.3f} {z:.3f} {auth} {chain} {model}"
    )


def cif(rows):
    head = """data_TEST
_struct.entry_id TEST
_struct.title 'A rod, "drawn" for tests'
#
loop_
_entity.id
_entity.pdbx_description
1 'Test rod'
2 WATER
3 'MODIFIED RESIDUE'
#
_entity_poly.entity_id 1
_entity_poly.type polypeptide(L)
#
loop_
_pdbx_struct_assembly_gen.assembly_id
_pdbx_struct_assembly_gen.oper_expression
_pdbx_struct_assembly_gen.asym_id_list
1 1,2 A
2 1 A
#
loop_
_pdbx_struct_oper_list.id
"""
    names = [f"matrix[{i}][{j}]" for i in (1, 2, 3) for j in (1, 2, 3)]
    names += [f"vector[{i}]" for i in (1, 2, 3)]
    head += "".join(f"_pdbx_struct_oper_list.{n}\n" for n in names)
    head += "1 1 0 0 0 1 0 0 0 1 0 0 0\n2 -1 0 0 0 -1 0 0 0 1 40 0 0\n#\nloop_\n"
    head += "".join(f"_atom_site.{c}\n" for c in COLUMNS)
    return head + "\n".join(rows) + "\n#\n"


def rod():
    return [row(n + 1, p) for n, p in enumerate(helix())]


class StructuresTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.file = self.folder / "rod.cif"
        self.file.write_text(cif(rod()), encoding="utf-8")

    def call(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with (
            patch.object(sys, "argv", ["sci-vector", "structures", *map(str, args)]),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            code = sci_vector.main()
        return code, out.getvalue(), err.getvalue()

    def test_reader_keeps_one_conformer_of_the_first_model(self):
        rows = rod() + [
            row(61, (0, 0, 1), alt="A", name="CB", seq=5, auth=5),
            row(62, (0, 0, 2), alt="B", name="CB", seq=5, auth=5),
            row(63, (0, 0, 3), kind="HETATM", comp="MSE", seq=61),
            row(64, (0, 0, 4), el="H", name="H"),
            row(65, (0, 0, 5), kind="HETATM", comp="HOH", entity="2", seq="."),
            row(66, (0, 0, 6), model=2),
            row(67, (0, 0, 7), kind="HETATM", comp="HEM", entity="3", seq="."),
        ]
        self.file.write_text(cif(rows), encoding="utf-8")
        model = read(self.file)
        self.assertEqual(model.xyz[60:, 2].tolist(), [1.0, 3.0, 7.0])
        self.assertEqual(model.polymer[60:].tolist(), [True, True, False])
        self.assertEqual(model.title, 'A rod, "drawn" for tests')
        self.assertEqual(set(model.chain), {"H"})

    def test_reader_names_the_problem(self):
        self.file.write_text("data_X\n_struct.entry_id X\n", encoding="utf-8")
        with self.assertRaisesRegex(StructureError, "no atom_site records"):
            read(self.file)

    def test_assembly_operators_are_applied(self):
        whole = assemble(read(self.file), "1")
        self.assertEqual(len(whole.xyz), 120)
        self.assertEqual(len(np.unique(whole.copy)), 2)
        self.assertTrue(np.allclose(whole.xyz[60:, 0], 40 - whole.xyz[:60, 0]))
        self.assertTrue(np.allclose(whole.xyz[60:, 2], whole.xyz[:60, 2]))
        self.assertEqual(len(assemble(read(self.file), "2").xyz), 60)

    def test_projection_keeps_right_handed_helices_right_handed(self):
        # The front strands of a right-handed helix rise from lower left to upper
        # right. A mirrored projection reverses them, whatever the camera does.
        model = read(self.file)
        views = [Rotation.from_euler("x", -90, degrees=True)]
        views += [
            Rotation.from_euler("z", a, degrees=True) * views[0] for a in (0, 180)
        ]
        for view in views:
            subject = project(model, (Group("rod", "Rod", "clay"),), view)
            points = subject.parts[0].points
            depth = points[:, 2] - points[:, 2].mean()
            step = np.diff(points, axis=0)
            front = (depth[:-1] > 0) & (depth[1:] > 0) & (np.abs(step[:, 0]) > 1e-6)
            # The page has y down, so rising to the right is a negative slope.
            slope = step[front, 1] / step[front, 0]
            self.assertGreater(front.sum(), 10)
            self.assertTrue((slope < 0).all())

    def test_recipes_are_complete(self):
        self.assertEqual(len({r.id for r in RECIPES}), len(RECIPES))
        for r in RECIPES:
            with self.subTest(r.id):
                self.assertRegex(r.pdb, r"^[0-9][A-Z0-9]{3}$")
                self.assertAlmostEqual(math.hypot(*r.view), 1, places=3)
                keys = [g.key for g in r.groups]
                self.assertEqual(len(set(keys)), len(keys))
                self.assertTrue(r.label and r.zh)
                self.assertIs(recipe(r.id), r)

    def test_record_lists_visible_objects_only(self):
        model = read(self.file)
        scene = compose(model, None, "cutout", side=400)
        record = provenance(model, None, "cutout", scene)
        self.assertEqual(record["drawn"], drawn(scene))
        self.assertTrue(record["drawn"])
        self.assertTrue(all("Test rod" in v for v in record["drawn"]))
        scene.layers.clear()
        self.assertEqual(provenance(model, None, "cutout", scene)["drawn"], [])

    def test_offline_never_reaches_the_network(self):
        with (
            patch.dict("os.environ", {"SCIVECTOR_STRUCTURES": str(self.folder)}),
            patch("structures.deliver.urlopen", side_effect=AssertionError("network")),
        ):
            with self.assertRaisesRegex(StructureError, "9ZZZ is not in"):
                locate("9zzz", offline=True)
            (self.folder / "9ZZZ.cif").write_text("x", encoding="utf-8")
            self.assertEqual(locate("9zzz").name, "9ZZZ.cif")
            with self.assertRaisesRegex(StructureError, "neither a file nor"):
                locate("../secret")

    def test_download_is_cached_and_uses_the_bundled_roots(self):
        reply = io.BytesIO(b"data_9ZZZ")
        with (
            patch.dict("os.environ", {"SCIVECTOR_STRUCTURES": str(self.folder / "c")}),
            patch("structures.deliver.urlopen", return_value=reply) as fetch,
        ):
            self.assertEqual(locate("9zzz").read_bytes(), b"data_9ZZZ")
            self.assertEqual(locate("9ZZZ").name, "9ZZZ.cif")
        fetch.assert_called_once()
        request, options = fetch.call_args.args[0], fetch.call_args.kwargs
        self.assertEqual(request.full_url, "https://files.rcsb.org/download/9ZZZ.cif")
        self.assertGreater(options["context"].cert_store_stats()["x509_ca"], 50)

    def test_command_lists_what_exists(self):
        code, out, _ = self.call("--list")
        listing = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(
            [r["name"] for r in listing["structures"]], [r.id for r in RECIPES]
        )
        self.assertEqual(cli.LOOKS, tuple(LOOKS))
        self.assertEqual(cli.PAGES, tuple(PLATES))
        self.assertEqual(set(cli.SCENES), set(SCENES))

    def test_command_writes_every_look_of_a_local_file(self):
        target = self.folder / "art"
        code, out, err = self.call(
            self.file, "--look", "all", "--turn", 0, 90, 0, "--offline", "-o", target
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(len(json.loads(out)["written"]), len(LOOKS))
        for look in LOOKS:
            files = {p.name for p in (target / look).iterdir()}
            self.assertLessEqual(
                {"figure.svg", "figure.pptx", "figure.pdf", "figure.png",
                 "preview.png", "source.json"}, files,
            )  # fmt: skip
            record = json.loads((target / look / "source.json").read_text("utf-8"))
            self.assertEqual((record["look"], record["turn"]), (look, [0, 90, 0]))
            scene = load_scene(target / look)
            self.assertEqual(drawn(scene), record["drawn"])
            if look == "ribbon":
                self.assertTrue(all("chain H" in name for name in drawn(scene)))
        code, _, err = self.call(self.file, "-o", target)
        self.assertEqual(code, 2)
        self.assertIn("not empty", err)

    def test_studio_offers_every_look(self):
        from studio.panels import StructureLook

        self.assertEqual(get_args(StructureLook), ("auto", *LOOKS))
        page = (BASE / "scripts/studio/web/molecule.js").read_text("utf-8")
        self.assertIn(f"const looks='{' '.join(LOOKS)}'", page)

    def test_command_sets_a_focus_and_a_poster_page(self):
        target = self.folder / "lit"
        code, _, err = self.call(
            self.file, "--look", "poster", "--page", "mint", "--focus", "chain H",
            "-o", target,
        )  # fmt: skip
        self.assertEqual(code, 0, err)
        record = json.loads((target / "source.json").read_text("utf-8"))
        self.assertEqual(record["focus"], ["chain H"])
        ground, *parts = load_scene(target).layers
        self.assertEqual(ground.marks[0].fill, PLATES["mint"][0])
        for part in parts:
            lit = part.marks[0].fill == ink(PLATES["mint"][2])[0]
            self.assertEqual(lit, "chain H" in part.label)

    def test_command_explains_wrong_input(self):
        for args, message in (
            ((), "Supply one structure"),
            (("nucleosome", "--scene", "chromatin"), "Supply one structure"),
            (("nucleosome",), "--out"),
            (
                ("--scene", "chromatin", "--turn", 0, 9, 0, "-o", self.folder / "n"),
                "--turn",
            ),
            (("--scene", "chromatin", "--focus", "-o", self.folder / "n"), "--focus"),
            (
                (
                    self.file,
                    "--look",
                    "atoms",
                    "--page",
                    "red",
                    "-o",
                    self.folder / "n",
                ),
                "--look poster",
            ),
            ((self.file, "--focus", "-o", self.folder / "n"), "Name the parts"),
            ((self.file, "--focus", "x", "-o", self.folder / "n"), "Choose from"),
            (("no-such-thing", "-o", self.folder / "n"), "no-such-thing"),
        ):
            with self.subTest(message):
                code, _, err = self.call(*args)
                self.assertEqual(code, 2)
                self.assertIn(message, err)


if __name__ == "__main__":
    unittest.main()
