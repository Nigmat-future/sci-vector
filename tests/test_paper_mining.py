"""Offline mechanism mining with complete quotations and explicit endpoints."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector/scripts"))

from harness.sources import extract
from narratives import audit
from narratives.paper import mechanism


def index(*lines):
    return {
        "format": "sci-vector.source/1",
        "entries": {
            f"s{i:04}": {"location": str(i), "text": text}
            for i, text in enumerate(lines, 1)
        },
    }


class OfflinePaperMining(unittest.TestCase):
    def triples(self, sentence):
        source = index("Abstract", sentence)
        spec = mechanism(source)
        self.assertIsNotNone(spec)
        self.assertEqual(audit(spec, source)["summary"]["high"], 0)
        labels = {c.id: c.label for c in spec.components}
        for edge in spec.relations:
            self.assertEqual((edge.ref, edge.quote), ("s0002", sentence))
        return [(labels[e.source], e.label, labels[e.target]) for e in spec.relations]

    def test_coordinated_effects_keep_the_intervention(self):
        text = (
            "Here, we show that knockdown of LUM1 significantly decreased leaf growth "
            "and increased root length (Fig. 2A)."
        )
        self.assertEqual(
            self.triples(text),
            [
                ("knockdown of LUM1", "decreased", "leaf growth"),
                ("knockdown of LUM1", "increased", "root length"),
            ],
        )
        self.assertEqual(
            self.triples(
                "Silencing ARB2 reduced stomatal closure and seed germination."
            ),
            [
                ("Silencing ARB2", "reduced", "stomatal closure"),
                ("Silencing ARB2", "reduced", "seed germination"),
            ],
        )

    def test_passive_does_not_reverse_the_next_predicate(self):
        self.assertEqual(
            self.triples("AL1 is inhibited by BH2 and promotes CL3."),
            [
                ("BH2", "inhibited", "AL1"),
                ("AL1", "promotes", "CL3"),
            ],
        )
        self.assertEqual(
            self.triples(
                "Under drought stress, root growth was strongly inhibited by FS2 overexpression."
            ),
            [("FS2 overexpression", "inhibited (Under drought stress)", "root growth")],
        )

    def test_independent_subjects_and_intact_quote(self):
        self.assertEqual(
            self.triples("AR1 increases BG2, and CY3 lowers DR4; DR4 inhibits EF5."),
            [
                ("AR1", "increases", "BG2"),
                ("CY3", "lowers", "DR4"),
                ("DR4", "inhibits", "EF5"),
            ],
        )

    def test_joint_subject_and_shared_head_are_not_distributed(self):
        self.assertEqual(
            self.triples("AT1 and BT2 stimulate the expression of CY3 and DY4."),
            [("AT1 and BT2", "stimulate", "the expression of CY3 and DY4")],
        )

    def test_alias_definitions_in_both_orders(self):
        for subject in ("leaf growth factor (LGF)", "LGF (leaf growth factor)"):
            with self.subTest(subject=subject):
                self.assertEqual(
                    self.triples(f"In leaves, {subject} increased root growth."),
                    [("LGF", "increased (In leaves)", "root growth")],
                )

    def test_chinese_condition_intervention_and_coordination(self):
        self.assertEqual(
            self.triples(
                "结果显示，在低光条件下，敲低AX1显著降低了叶绿素含量并抑制幼苗生长。"
            ),
            [
                ("敲低AX1", "降低（在低光条件下）", "叶绿素含量"),
                ("敲低AX1", "抑制（在低光条件下）", "幼苗生长"),
            ],
        )
        self.assertEqual(
            self.triples("结果表明，光照激活生长因子（GF），GF上调叶绿素含量。"),
            [("光照", "激活", "GF"), ("GF", "上调", "叶绿素含量")],
        )
        self.assertEqual(
            self.triples("幼苗生长受到低温的明显抑制。"), [("低温", "抑制", "幼苗生长")]
        )
        self.assertEqual(
            self.triples("种子萌发被低温抑制。"), [("低温", "抑制", "种子萌发")]
        )

    def test_no_unqualified_arrow_from_ambiguous_or_qualified_text(self):
        for sentence in (
            "AX1 does not promote BY2.",
            "Knockdown of AX1 might reduce BY2 expression.",
            "In roots, AX1 was associated with higher BY2 expression.",
            "AX1 and BY2 enhanced CX3 and DY4, respectively.",
            "We investigated whether AX1 activates BY2.",
            "AX1 activates BY2; this remains unproven.",
            "在低温下，敲低AX1并未抑制幼苗生长。",
            "我们推测，AX1可能激活BY2。",
            "AX1可促进BY2表达。",
            "AX1表达与BY2呈正相关。",
            "AX1促进BY2的假说仍需验证。",
            "当AX1升高时，BY2激活CX3。",
            "AX1激活BY2。AX1抑制BY2。",
            "AX1 activates BY2. AX1 inhibits BY2.",
        ):
            with self.subTest(sentence=sentence):
                self.assertIsNone(mechanism(index(sentence)))

    def test_development_excerpts_preserve_source_and_endpoints(self):
        articles = ROOT / "examples/evidence/articles"
        for path in sorted(articles.glob("PMC*.txt")):
            with self.subTest(article=path.stem):
                source = extract(path)
                spec = mechanism(source)
                self.assertIsNotNone(spec)
                self.assertTrue(spec.relations)
                self.assertEqual(audit(spec, source)["summary"]["high"], 0)
                for edge in spec.relations:
                    self.assertTrue(edge.quote)
                    self.assertIn(edge.quote, source["entries"][edge.ref]["text"])
