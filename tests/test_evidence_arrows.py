"""Regression checks on synthetic sentences. No article scores are recomputed here."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector/scripts"))

from harness.sources import extract
from harness.spec import FigureSpec, Relation
from narratives import audit
from narratives.arrows import relation
from narratives.names import Names


class ArrowEvidence(unittest.TestCase):
    def test_sentence_readings(self):
        path = ROOT / "tests/fixtures/evidence/sentences.json"
        questions = {
            "inferred_effect",
            "polarity_unverified",
            "causality_unverified",
            "direction_unverified",
            "comparison_unverified",
        }
        for text, left, label, right, expected in json.loads(
            path.read_text(encoding="utf8")
        ):
            with self.subTest(text=text, left=left, label=label):
                seen = {}
                edge = Relation(
                    source="node-a",
                    target="node-b",
                    ref="s0001",
                    label=label,
                    quote=text,
                )

                def flag(code, _en, _zh, severity="review", seen=seen):
                    if severity != "info":
                        seen[code] = severity

                relation(edge, left, right, [{"text": text}], Names([text]), flag)
                self.assertEqual(
                    seen,
                    {
                        k.split(":")[0]: "review"
                        if k in questions or k.endswith(":review")
                        else "high"
                        for k in expected
                    },
                )

    def test_quoted_sentence_controls_sign_scope_and_numbers(self):
        def check(passage, quote, label):
            spec = FigureSpec.model_validate(
                {
                    "title": "Example",
                    "title_ref": "idea",
                    "reading_direction": "left-to-right",
                    "aspect_ratio": 1.8,
                    "components": [
                        {"id": "node-a", "label": "A", "ref": "idea"},
                        {"id": "node-b", "label": "B", "ref": "idea"},
                    ],
                    "relations": [
                        {
                            "source": "node-a",
                            "target": "node-b",
                            "ref": "idea",
                            "label": label,
                            "quote": quote,
                        }
                    ],
                }
            )
            report = audit(spec, extract(idea=passage))
            self.assertTrue(report["review_required"])
            item = report["objects"]["edge-1"]
            self.assertEqual(item["quote"], quote)
            return {q["code"] for q in item["issues"] if q["severity"] != "info"}

        text = "A activates B. A inhibits B. A reduces B by 5%."
        self.assertIn("polarity_mismatch", check(text, "A inhibits B.", "activates"))
        self.assertFalse(check(text, "A activates B.", "activates"))
        self.assertIn("number_mismatch", check(text, "A inhibits B.", "inhibits by 5%"))
        self.assertIn("quote_mismatch", check(text, "A inhibited B.", "inhibits"))
        self.assertIn("endpoints_unverified", check(text, "A inhibits", "inhibits"))
        clipped = check(
            "We suspect, but it is unclear whether A activates B.",
            "A activates B.",
            "activates",
        )
        self.assertTrue({"quote_clipped", "uncertainty_lost"} <= clipped)
        self.assertIn(
            "association_as_causation",
            check("A correlates with B. A drives B.", "A correlates with B.", "drives"),
        )

    def test_nominal_perturbations_and_defined_names(self):
        for text, left, right in (
            ("Blockade of CLTA suppresses growth.", "CLTA blockade", "growth"),
            (
                "Growth was reduced when CAPG was suppressed.",
                "CAPG suppression",
                "growth",
            ),
            ("Abscisic acid blocks growth.", "ABA", "growth"),
        ):
            with self.subTest(sentence=text):
                names = Names(["Abscisic acid (ABA)", text])
                flags = []
                edge = Relation(
                    source="node-a",
                    target="node-b",
                    label="promotes",
                    ref="s0001",
                    quote=text,
                )
                relation(
                    edge,
                    left,
                    right,
                    [{"text": text}],
                    names,
                    lambda code, *args, flags=flags: flags.append(code),
                )
                self.assertIn("polarity_mismatch", flags)


if __name__ == "__main__":
    unittest.main()
