"""Local planning, paper evidence and composition choices, without any model calls."""

from __future__ import annotations

import argparse
import json
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector/scripts"))

from harness.gate import geometry
from harness.sources import extract
from narratives import (
    apply_plan,
    audit,
    compose,
    outline,
    parse_mix,
    plan_task,
    variations,
)
from narratives.cli import register, run
from narratives.plan import PAPER_LIMIT
from semantics.task import ModelError

ARTICLES = ROOT / "examples/evidence/articles"
REPLIES = ROOT / "examples/narratives"
PAPER = ARTICLES / "PMC10660914.txt"
REPLY = REPLIES / "PMC10660914.reply.json"


def index(*lines):
    return {
        "format": "sci-vector.source/1",
        "kind": "paper",
        "entries": {
            f"s{i:04}": {"location": f"line {i}", "text": line}
            for i, line in enumerate(lines, 1)
        },
    }


def invoke(*args):
    parser = argparse.ArgumentParser()
    register(parser.add_subparsers(dest="cmd"))
    output = StringIO()
    with redirect_stdout(output):
        status = run(parser.parse_args(["narratives", *map(str, args)]))
    return status, json.loads(output.getvalue())


class PaperPlans(unittest.TestCase):
    def test_local_draft_keeps_explicit_steps_and_inhibition(self):
        src = extract(PAPER, "This brief says X activates Y.")
        spec = outline(src)
        nodes = {c.id: c.label for c in spec.components}
        self.assertEqual(
            {(nodes[r.source], nodes[r.target]) for r in spec.relations},
            {
                ("Pitstop 2", "CLTA"),
                ("CLTA", "CAPG expression"),
                ("CAPG expression", "sEV uptake"),
                ("sEV uptake", "HCC progression"),
            },
        )
        for r in spec.relations:
            self.assertTrue(r.quote)
            self.assertIn(r.quote, src["entries"][r.ref]["text"])
        self.assertFalse(any(c.glyph == "document" for c in spec.components))
        self.assertEqual(audit(spec, src)["summary"]["high"], 0)
        self.assertIn("inhibits", [r.label for r in spec.relations])

    def test_explicit_subjects_and_unclear_papers(self):
        conflicting = outline(index("ERK activates AKT.", "ERK inhibits AKT."))
        self.assertFalse(conflicting.relations)
        self.assertEqual(len(conflicting.components), 2)
        src = index(
            "Results",
            "Macrophages release extracellular vesicles.",
            "AKT is inhibited by PTEN.",
        )
        draft = outline(src)
        labels = {c.id: c.label for c in draft.components}
        self.assertEqual(
            [(labels[e.source], labels[e.target]) for e in draft.relations],
            [("Macrophages", "extracellular vesicles"), ("PTEN", "AKT")],
        )
        for text in (
            "A is associated with B.",
            "A does not inhibit B.",
            "A may activate B.",
            "We tested whether ERK activates AKT.",
            "A activates B?",
            "Loss of AKT activates ERK.",
        ):
            with self.subTest(text=text):
                paper = index("Abstract", text)
                spec = outline(paper)
                self.assertFalse(spec.relations)
                self.assertEqual(spec.components[0].label, text)
                self.assertIn("Excerpts only", spec.footer)

    def test_selected_passages_are_bounded_and_exclude_the_brief(self):
        src = index(
            "Title",
            "Abstract",
            "A inhibits B.",
            "Introduction",
            *["Introduction. " * 70] * 25,
            "Conclusion",
            "B regulates C.",
            "References",
            "Wrong paper.",
        )
        src["entries"]["idea"] = {
            "location": "brief",
            "text": "Unrelated author instructions.",
        }
        task = plan_task(src)
        texts = task.data["passages"]
        self.assertLessEqual(sum(map(len, texts.values())), PAPER_LIMIT)
        self.assertIn("B regulates C.", texts.values())
        self.assertNotIn("Wrong paper.", texts.values())
        self.assertNotIn("idea", texts)

    def test_missing_names_and_unverifiable_claims_are_drawn_and_marked(self):
        src = extract(PAPER)
        task = plan_task(src)
        intact, _ = apply_plan(src, task.read(REPLY.read_bytes()))
        for section, key, value, reason in (
            ("subjects", "label", "Unsupported subject", "label_unverified"),
            ("relations", "quote", "Pitstop 2 activates CLTA.", "quote_mismatch"),
            (
                "relations",
                "quote",
                src["entries"]["s0003"]["text"].split(". ")[0],
                "endpoints_unverified",
            ),
            ("relations", "label", "activates", "polarity_mismatch"),
        ):
            with self.subTest(field=key, value=value):
                reply = task.read(REPLY.read_bytes())
                item = getattr(reply, section)[0]
                setattr(item, key, value)
                spec, changes = apply_plan(src, reply)
                self.assertEqual(changes, [])
                self.assertEqual(len(spec.relations), len(intact.relations))
                key = item.id if section == "subjects" else "edge-1"
                issues = audit(spec, src)["objects"][key]["issues"]
                self.assertIn(reason, {i["code"] for i in issues})
        # A wrong passage ID or drawing is put right, because the paper settles it.
        reply = task.read(REPLY.read_bytes())
        reply.subjects[0].glyph = "custom"
        reply.relations[0].ref = "s9999"
        spec, changes = apply_plan(src, reply)
        self.assertEqual(spec.relations, intact.relations)
        self.assertEqual(len(changes), 1)
        self.assertIn("custom", changes[0])
        wrong = json.loads(REPLY.read_bytes())
        del wrong["relations"][0]["quote"]
        with self.assertRaisesRegex(ModelError, "quote"):
            task.read(json.dumps(wrong))

    def test_replies_retain_endpoints_in_four_distinct_compositions(self):
        for path in sorted(REPLIES.glob("PMC*.reply.json")):
            with self.subTest(path=path):
                source = extract(ARTICLES / (path.name.split(".")[0] + ".txt"))
                spec, changes = apply_plan(
                    source, plan_task(source).read(path.read_bytes())
                )
                self.assertEqual(changes, [])
                original = spec.model_dump_json()
                self.assertGreaterEqual(len(spec.relations), 2)
                self.assertEqual(audit(spec, source)["summary"]["high"], 0)
                positions = set()
                for name, scene in variations(spec, workflow=path == REPLY).items():
                    errors = []
                    metrics = geometry(scene, spec, errors, [])
                    self.assertEqual(errors, [], name)
                    self.assertEqual(metrics["crossings"], 0, name)
                    positions.add(
                        tuple(g.frame.center for g in scene.layers if g.role == "node")
                    )
                    self.assertEqual(
                        [
                            (g.source, g.target)
                            for g in scene.layers
                            if g.role == "edge"
                        ],
                        [(r.source, r.target) for r in spec.relations],
                    )
                self.assertEqual(len(positions), 4)
                self.assertEqual(spec.model_dump_json(), original)

    def test_mix_is_independent_and_bilingual(self):
        expected = {"layout_name": "focus", "style": "wash", "workflow": True}
        for text in (
            "Keep Focus, use the wash drawing style and add the workflow from Flow",
            "保留聚焦，用水彩风格，添加流程图的工作流",
            "保留 Focus，使用 wash 风格，加上 Flow 的工作流",
        ):
            self.assertEqual(parse_mix(text), expected)
        self.assertEqual(
            parse_mix("Panels without methods"),
            {"layout_name": "panels", "workflow": False},
        )
        with self.assertRaises(ValueError):
            parse_mix("Use ink or wash")
        src = extract(PAPER)
        spec, _ = apply_plan(src, plan_task(src).read(REPLY.read_bytes()))
        plain = compose(spec, "focus")
        self.assertFalse(any(g.id.startswith("node-method-") for g in plain.layers))
        scene = compose(spec, **expected)
        self.assertTrue(scene.get("node-method-1").marks)
        self.assertNotEqual(
            compose(spec, "focus", style="ink").get("node-sev").marks,
            plain.get("node-sev").marks,
        )
        with self.assertRaisesRegex(ValueError, "style"):
            compose(spec, "focus", style="missing")

    def test_local_workflow_keeps_methods_separate_from_mechanism(self):
        source = index(
            "ERK activates AKT.", "Flow cytometry and mass spectrometry were used."
        )
        spec = outline(source, workflow=True)
        self.assertEqual(len(spec.relations), 1)
        self.assertEqual(
            [c.label for c in spec.components if c.kind == "operation"],
            ["Flow cytometry", "mass spectrometry"],
        )
        scene = compose(spec, "focus", workflow=True)
        self.assertGreater(
            scene.get("node-method-1").frame.y, scene.get("node-1").frame.bottom
        )
        errors = []
        geometry(scene, spec, errors, [])
        self.assertFalse(errors)
        with self.assertRaisesRegex(ValueError, "No cited workflow"):
            compose(outline(index("ERK activates AKT.")), "focus", workflow=True)

    def test_one_crowded_composition_does_not_fail_a_new_draft(self):
        """The other compositions are usable. A check of a saved plan stays strict."""

        def inspect(blocked):
            def check(scene, spec, folder):
                status = "blocked" if folder.name in blocked else "pass"
                return {"status": status, "errors": [], "warnings": []}

            return patch("harness.gate.inspect", check)

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "question"
            invoke("--paper", PAPER, "--ask", folder)
            (folder / "reply.json").write_bytes(REPLY.read_bytes())
            new = ("--paper", PAPER, "--reply", folder)
            with inspect({"focus"}):
                status, result = invoke(*new, "-o", root / "new")
                self.assertEqual(status, 0)
                self.assertEqual(result["geometry"]["focus"], "blocked")
                self.assertEqual(result["geometry"]["flow"], "pass")
                saved = root / "new"
                status, _ = invoke(
                    "--source",
                    saved / "sources.json",
                    "--spec",
                    saved / "figure_spec.json",
                    "-o",
                    root / "checked",
                )
                self.assertEqual(status, 3)
                status, _ = invoke(*new, "--layout", "focus", "-o", root / "one")
                self.assertEqual(status, 3)

    def test_cli_ask_reply_mocks_model_and_detects_stale_task(self):
        with (
            TemporaryDirectory() as tmp,
            patch(
                "semantics.providers.send",
                return_value=REPLY.read_text(encoding="utf8"),
            ) as send,
        ):
            root = Path(tmp)
            folder, output = root / "question", root / "figure"
            status, _ = invoke("--paper", PAPER, "--ask", folder)
            self.assertEqual(status, 0)
            self.assertTrue((folder / "task.json").is_file())
            (folder / "reply.json").write_bytes(REPLY.read_bytes())
            status, result = invoke(
                "--paper",
                PAPER,
                "--reply",
                folder,
                "-o",
                output,
                "--mix",
                "Keep Focus, use wash and add the workflow from Flow",
            )
            self.assertEqual(status, 0)
            self.assertEqual(result["geometry"], {"focus": "pass"})
            report = json.loads((output / "audit.json").read_bytes())
            self.assertIn("Pitstop 2", report["objects"]["edge-1"]["quote"])
            self.assertIn(
                "#review-node-method-1",
                (output / "review.html").read_text(encoding="utf8"),
            )
            with self.assertRaisesRegex(ModelError, "different input"):
                invoke(
                    "--paper",
                    ARTICLES / "PMC10307812.txt",
                    "--reply",
                    folder,
                    "-o",
                    root / "wrong",
                )
            self.assertFalse((root / "wrong").exists())
            send.assert_not_called()
            status, result = invoke(
                "--paper",
                PAPER,
                "--model",
                "local",
                "--audit-only",
                "-o",
                root / "model",
            )
            self.assertEqual((status, result["relations"]), (0, 4))
            self.assertEqual(send.call_count, 1)
            self.assertEqual(send.call_args.args[1], "local")


if __name__ == "__main__":
    unittest.main()
