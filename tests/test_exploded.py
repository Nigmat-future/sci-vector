"""Layers, recipes, membranes and the full set of an exploded view, without downloads."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import numpy as np
from pptx import Presentation
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "sci-vector" if (ROOT / "sci-vector/scripts/harness").exists() else ROOT
sys.path.insert(0, str(BASE / ".deps"))
sys.path.insert(0, str(BASE / "scripts"))

import sci_vector
from exploded import automatic, library, plan, stack
from exploded.forms import Membrane
from exploded.paint import INKS, Plate, Sheet, washes
from structures.cif import StructureError, read

COLUMNS = (
    "group_PDB id type_symbol label_atom_id label_alt_id label_comp_id label_asym_id "
    "label_entity_id label_seq_id Cartn_x Cartn_y Cartn_z auth_seq_id auth_asym_id "
    "pdbx_PDB_model_num"
).split()
TURN = Rotation.from_euler("xyz", (35, 50, 20), degrees=True)


def helix(count, radius=4.0, rise=1.5, step=1.745):
    k = np.arange(count)
    x = [radius * np.cos(k * step), radius * np.sin(k * step), (k - count / 2) * rise]
    return np.stack(x, 1)


def cif(chains, copies=6):
    """Chains as (letter, name, residue, points), repeated around z, then tilted.

    The first copies of a chain come from the operators, as in a real assembly.
    """
    turns = Rotation.from_rotvec(
        np.outer(np.arange(copies) * 2 * np.pi / copies, [0, 0, 1])
    )
    rows, n = [], 0
    for i, (letter, _, comp, xyz) in enumerate(chains):
        for k, (x, y, z) in enumerate(TURN.apply(xyz)):
            n += 1
            rows.append(
                f"ATOM {n} C CA . {comp} {letter} {i + 1} {k + 1} {x:.3f} {y:.3f} "
                f"{z:.3f} {k + 1} {letter} 1"
            )
    ring = [c[0] for c in chains if c[1].startswith("Ring")]
    alone = [c[0] for c in chains if not c[1].startswith("Ring")]
    text = ["data_TEST", "_struct.entry_id TEST", "_struct.title 'A small machine'"]
    text += ["#", "loop_", "_entity.id", "_entity.pdbx_description"]
    text += [f"{i + 1} '{c[1]}'" for i, c in enumerate(chains)]
    text += ["#", "loop_"]
    for name in ("assembly_id", "oper_expression", "asym_id_list"):
        text.append(f"_pdbx_struct_assembly_gen.{name}")
    if ring:
        text.append(f"1 1-{copies} {','.join(ring)}")
    if alone:
        text.append(f"1 1 {','.join(alone)}")
    text += ["#", "loop_", "_pdbx_struct_oper_list.id"]
    text += [
        f"_pdbx_struct_oper_list.matrix[{i}][{j}]" for i in (1, 2, 3) for j in (1, 2, 3)
    ]
    text += [f"_pdbx_struct_oper_list.vector[{i}]" for i in (1, 2, 3)]
    for i in range(copies):
        matrix = (TURN * turns[i] * TURN.inv()).as_matrix().ravel()
        text.append(f"{i + 1} " + " ".join(f"{v:.8f}" for v in matrix) + " 0 0 0")
    text += ["#", "loop_"] + [f"_atom_site.{c}" for c in COLUMNS]
    return "\n".join([*text, *rows, "#", ""])


def machine():
    """A ring of six greasy helices, a ring of six on top of it and a cap."""
    return [
        ("A", "Ring protein, lower", "LEU", helix(30) + [24, 0, 0]),
        ("a", "Ring protein, upper", "GLU", helix(30) + [30, 0, 62]),
        ("C", "Cap", "SER", helix(24)[:, [2, 1, 0]] + [3, 0, 104]),
    ]


RECIPE = {
    "title": "A small machine",
    "axis": {"along": "fold", "of": "A"},
    "up": "C",
    "layers": [
        {"name": "Cap", "parts": [{"chains": "C", "ink": "sage"}]},
        {
            "name": "Upper ring",
            "detail": "six copies",
            "parts": [{"chains": "a", "name": "Upper", "ink": "teal"}],
        },
        {
            "name": "Rotor",
            "parts": [{"match": "lower", "name": "Lower", "ink": "ochre"}],
            "membrane": {"through": "A"},
        },
    ],
    "accent": {"chain": "a", "head": "One copy"},
}


class ExplodedTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def file(self, chains=None, name="machine.cif"):
        path = self.folder / name
        path.write_text(cif(machine() if chains is None else chains), encoding="utf-8")
        return path

    def recipe(self, **change):
        return {**json.loads(json.dumps(RECIPE)), "pdb": str(self.file()), **change}

    def call(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with (
            patch.object(sys, "argv", ["sci-vector", "explode", *map(str, args)]),
            patch("structures.deliver.urlopen", side_effect=AssertionError("network")),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            try:
                code = sci_vector.main()
            except SystemExit as exc:
                code = exc.code
        return code or 0, out.getvalue(), err.getvalue()

    # ------------------------------------------------ automatic layers

    def test_layers_follow_the_axis_and_no_ring_is_torn(self):
        found = automatic.stack(read(self.file()))
        count = {t.label: len(t.forms) for t in found.tiers}
        self.assertEqual(
            count, {"Cap": 1, "Ring protein, upper": 6, "Ring protein, lower": 6}
        )
        axis = np.array(found.checks["axis"])
        self.assertGreater(abs(axis @ TURN.apply([0, 0, 1])), 0.9999)
        self.assertEqual(found.checks["fold"], 6)
        # Copies made by the operators and chains A and a keep names of their own.
        keys = [f.key for _, f in found.forms()]
        self.assertEqual(len(set(keys)), 13)
        self.assertEqual(sum(f.accent for _, f in found.forms()), 1)

    def test_closed_layers_are_the_deposited_molecule_and_not_its_mirror_image(self):
        model = read(self.file())
        _, before, _ = automatic.reduce(model)
        want = np.vstack([c.xyz for c in sorted(before, key=lambda c: c.name)])
        for found in (
            automatic.stack(model),
            plan.stack(self.recipe(), read),
        ):
            parts = {}
            for _, form in found.forms():
                if not isinstance(form, Membrane):
                    name = form.label.split("chain ")[-1]
                    parts[name] = np.vstack([p.xyz for p in form.pieces])
            have = np.vstack([parts[k] for k in sorted(parts)])
            self.assertEqual(have.shape, want.shape)
            a, b = have - have.mean(0), want - want.mean(0)
            turn, off = Rotation.align_vectors(b, a)
            self.assertLess(off / np.sqrt(len(a)), 1e-3)
            self.assertAlmostEqual(np.linalg.det(turn.as_matrix()), 1)

    def test_a_local_axis_of_a_shell_is_not_taken_for_a_symmetry(self):
        # Six chains stand around every threefold axis, as in many capsids.
        corner = np.ones(3) / np.sqrt(3)
        one = helix(40) + 90 * corner + [14, -14, 0]
        pair = [one, one @ Rotation.from_rotvec(corner * np.pi / 3).as_matrix().T]
        names = np.full(40, "ALA")
        chains = [
            automatic.Chain(f"{i}-{j}", "1", i, turn.apply(x), np.arange(40), names)
            for i, turn in enumerate(Rotation.create_group("I"))
            for j, x in enumerate(pair)
        ]
        axes = automatic.turns(chains, 8.0)
        self.assertEqual(axes[0][1], 5)
        self.assertNotIn(6, [order for _, order, _ in axes])

    def test_what_has_no_layers_is_refused_with_a_reason(self):
        one = self.file([("B", "Rod", "ALA", helix(60))], "one.cif")
        with self.assertRaisesRegex(StructureError, "single chain"):
            automatic.stack(read(one))
        # Two strands wound around each other share every height.
        k = np.arange(120)[:, None] * [0.35, 0.35, 0]
        wound = [
            np.c_[10 * np.cos(k[:, 0] + a), 10 * np.sin(k[:, 0] + a), k[:, 0] * 5]
            for a in (0, np.pi)
        ]
        pair = self.file(
            [("A", "Strand", "ALA", wound[0]), ("B", "Strand", "ALA", wound[1])],
            "pair.cif",
        )
        with self.assertRaisesRegex(StructureError, "Write a recipe"):
            automatic.stack(read(pair))

    # ------------------------------------------------ recipes

    def test_recipes_in_the_package_use_known_fields_and_inks(self):
        self.assertEqual(
            library.names(), ["coat", "motor", "nucleosome", "pore", "virus"]
        )
        for name in plan.names():
            item = plan.read(plan.FOLDER / f"{name}.json")
            plan.check(item, plan.RECIPE, name)
            for layer in item["layers"]:
                plan.check(layer, plan.LAYER, name)
                plan.check(layer.get("membrane", {}), plan.SHEET, name)
                for part in layer.get("parts", []):
                    plan.check(part, plan.PART, name)
                    self.assertIn(part.get("ink", "slate"), INKS)

    def test_a_recipe_must_account_for_every_chain_once(self):
        found = plan.stack(self.recipe(), read)
        self.assertEqual([t.label for t in found.tiers], ["Cap", "Upper ring", "Rotor"])
        layers = RECIPE["layers"]
        cases = {
            "unknown fields colour": dict(colour="red"),
            "No layer holds chain C": dict(layers=layers[1:]),
            "repeats chain a": dict(layers=[*layers, layers[1]]),
            "finds no chain Z": dict(
                layers=[*layers, dict(name="Z", parts=[dict(chains="Z")])]
            ),
            "no ink puce": dict(
                layers=[dict(name="Cap", parts=[dict(chains="C", ink="puce")])]
            ),
            "Layer 1 is empty": dict(layers=[dict(name="Nothing")]),
            "axis along must be": dict(axis=dict(along="up")),
        }
        for message, change in cases.items():
            with self.subTest(message), self.assertRaisesRegex(StructureError, message):
                plan.stack(self.recipe(**change), read)
        left = plan.stack(self.recipe(layers=layers[1:], omit="C"), read)
        self.assertEqual(left.checks["left out"], ["C"])
        part = json.loads(json.dumps(layers))
        part[0]["parts"][0]["residues"] = "1-10 15"
        cut = plan.stack(self.recipe(layers=part), read)
        self.assertEqual(cut.checks["residues left out"], {"C": 13})

    # ------------------------------------------------ membranes

    def test_a_membrane_lies_at_the_greasy_ring_and_leaves_room_for_it(self):
        found = plan.stack(self.recipe(), read)
        form = found.tiers[-1].forms[-1]
        self.assertIsInstance(form, Membrane)
        ring = np.vstack([p.xyz for f in found.tiers[-1].forms[:-1] for p in f.pieces])
        self.assertAlmostEqual(form.middle, ring[:, 2].mean(), delta=4)
        cloud = form.cloud()[0]
        gap = np.linalg.norm(cloud[:, None] - ring[None], axis=2).min()
        self.assertGreater(gap, 2.5)
        record = found.checks["membranes"][0]
        self.assertEqual(record["crossed_by"], ["A"])

    def test_a_pore_is_open_and_its_two_halves_meet_at_the_waist(self):
        size = dict(radius=200, middle=5.0, pore=60, bend=60, gap=90)
        whole = Membrane("m", "Envelope", **size)
        upper = Membrane("u", "Outer", half="upper", **size)
        lower = Membrane("l", "Inner", half="lower", **size)
        x = np.array([[0, 0, 5], [40, 0, 5], [60, 0, 5], [150, 0, 50], [150, 0, 5.0]])
        inside = np.max(whole.solid(x)[0], 0) < 0
        self.assertEqual(inside.tolist(), [False, False, True, True, False])
        self.assertGreaterEqual(upper.cloud()[0][:, 2].min(), 5)
        self.assertLessEqual(lower.cloud()[0][:, 2].max(), 5)

    # ------------------------------------------------ order and page

    def test_the_fixed_order_puts_near_parts_last(self):
        wins = np.zeros((3, 3))
        wins[0, 1], wins[1, 2] = 100, 100  # 0 covers 1, and 1 covers 2.
        self.assertEqual(stack.sort(wins, [0, 1, 2], [0, 0, 0]), [2, 1, 0])
        self.assertEqual(stack.misplaced(wins, [2, 1, 0]), 0)
        self.assertEqual(stack.misplaced(wins, [0, 1, 2]), 1)

    def test_layers_open_without_touching_and_a_shift_never_changes_a_part(self):
        found = automatic.stack(read(self.file()))
        sheet, base, lifts = stack.arrange(found, 1.0)
        self.assertEqual(lifts[-1], 0)
        self.assertTrue(all(a > b for a, b in zip(lifts, lifts[1:])))
        view = Sheet(1, 1, 0, sheet.scale, sheet.elevation, sheet.azimuth)
        xyz = found.tiers[0].forms[0].cloud()[0]
        flat = view.see(xyz + [0, 0, 70.0], 0)[0] - view.see(xyz, 0)[0]
        np.testing.assert_allclose(flat[:, 0], 0, atol=1e-6)
        np.testing.assert_allclose(flat[:, 1], -70 * view.rise, atol=1e-6)
        box = [stack.Profile(sheet, t, 0, sheet.w) for t in found.tiers]
        level = [base - sheet.rise * v for v in lifts]
        for i, (a, b) in enumerate(zip(box, box[1:])):
            both = a.used & b.used
            gap = level[i + 1] + b.top[both] - level[i] - a.low[both]
            self.assertGreater(gap.min(), 20)

    def test_the_darkest_tone_covers_the_whole_shape(self):
        plate = Plate(2.0, (0, 0, 60, 60))
        plate.splat(np.array([[30.0, 30.0]]), np.array([0.0]), 20.0)
        value = np.full(plate.mask.shape, -0.2)
        value[:, plate.w // 2 :] = 0.9
        marks = washes(plate, "Ball", value, plate.mask, "slate", 5)
        self.assertEqual(len(marks), 5)
        x = [p[0] for op in marks[0][1] for p in op[1:]]
        self.assertLess(min(x), 11)
        self.assertGreater(max(x), 49)
        x = [p[0] for op in marks[1][1] for p in op[1:]]
        self.assertGreater(min(x), 28)

    # ------------------------------------------------ command

    def test_the_command_writes_the_whole_set(self):
        path = self.folder / "machine.json"
        path.write_text(json.dumps(self.recipe()), encoding="utf-8")
        out = self.folder / "out"
        code, text, err = self.call(path, "-o", out, "--draft")
        self.assertEqual(code, 0, err)
        names = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
        want = {"art.png", "art.svg", "closed.png", "closed.svg", "figure.pdf"}
        want |= {"figure.png", "figure.pptx", "figure.svg", "graph.json", "source.json"}
        want |= {"open-close.html", "open-close.pptx", "parts/1-cap.svg"}
        want |= {"parts/2-upper-ring.png", "parts/3-rotor.svg"}
        self.assertLessEqual(want, names)
        record = json.loads((out / "source.json").read_text("utf-8"))
        self.assertEqual(
            [v["name"] for v in record["layers"]], ["Cap", "Upper ring", "Rotor"]
        )
        self.assertEqual(record["sources"][0]["pdb"], "TEST")
        self.assertIn("deposited places", record["drawn"])
        page = (out / "open-close.html").read_text("utf-8")
        self.assertNotIn("http", page.split("<body>")[1])
        # The same layers stand on both slides, and only their height differs.
        slides = Presentation(out / "open-close.pptx").slides
        groups = [
            {s.name: s for s in slide.shapes if s.name.startswith("!!")}
            for slide in slides
        ]
        self.assertEqual(len(groups), 2)
        self.assertEqual(list(groups[0]), list(groups[1]))
        self.assertIn("!!Cap", groups[0])
        for name, a in groups[0].items():
            b = groups[1][name]
            self.assertEqual((a.left, a.width, a.height), (b.left, b.width, b.height))
        self.assertGreater(groups[1]["!!Cap"].top, groups[0]["!!Cap"].top)
        # A second run never writes over the first.
        code, _, err = self.call(path, "-o", out, "--draft")
        self.assertNotEqual(code, 0)
        self.assertIn("not empty", err)

    def test_the_command_lists_recipes_and_layers_without_drawing(self):
        code, text, _ = self.call("--list")
        self.assertEqual((code, json.loads(text)["recipes"]), (0, library.names()))
        code, text, _ = self.call(self.file(), "--layers")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(text)["layers"][1]["groups"], 6)
        for args, message in (
            ((), "Supply a recipe"),
            (("motor",), "--out"),
            (("nothing-here", "--layers", "--offline"), "Recipes: coat"),
        ):
            code, _, err = self.call(*args)
            self.assertNotEqual(code, 0)
            self.assertIn(message, err)


if __name__ == "__main__":
    unittest.main()
