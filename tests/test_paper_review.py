"""Bounded manuscript selection and admission of model-proposed claims."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector/scripts"))

from narratives import Plan, apply_plan, audit, outline, plan_task, variations
from narratives.plan import MOST_SUBJECTS, PAPER_LIMIT, Subject, passages
from narratives.selection import MAX_PASSAGES


def paper(*texts):
    return {
        "format": "sci-vector.source/1",
        "kind": "paper",
        "file": "private-name.txt",
        "entries": {
            f"s{i:04d}": {"text": text, "location": f"private-path/{i}"}
            for i, text in enumerate(texts, 1)
        },
    }


def proposal(quote, left, label, right, kind="flow"):
    return Plan(
        title="Overview",
        title_ref="s0001",
        subjects=[
            {"id": key, "label": name, "glyph": "none", "ref": "s0001"}
            for key, name in (("node-a", left), ("node-b", right))
        ],
        relations=[
            {
                "source": "node-a",
                "target": "node-b",
                "ref": "s0001",
                "label": label,
                "quote": quote,
                "kind": kind,
            }
        ],
    )


def doubts(spec, source, *keys):
    """Every question a reader would see on these objects."""
    objects = audit(spec, source)["objects"]
    return {
        issue["code"]
        for key in keys or ("edge-1", "node-a", "node-b")
        for issue in objects[key]["issues"]
        if issue["severity"] != "info"
    }


class PaperSelection(unittest.TestCase):
    def test_late_findings_survive_repetition_and_section_imbalance(self):
        repeated = "Routine description. " * 28
        src = paper(
            "A short title",
            "## 1. Abstract",
            *(f"Summary sentence {i}. " * 34 for i in range(50)),
            "2. Materials and Methods",
            "Measurement by microscopy.",
            "### 3. Results and discussion",
            *([repeated] * 100),
            "ALPHA inhibits BETA.",
            "四、结论",
            "甲与乙相关。",
            "Acknowledgments",
            "Private credit.",
            "## 5. References",
            "False claim.",
        )
        src["entries"]["idea"] = {"text": "Private brief.", "location": "local"}
        task = plan_task(src)
        selected = task.data["passages"]
        self.assertEqual(selected, passages(src))
        self.assertEqual(list(selected), sorted(selected))
        self.assertEqual(task.digest, plan_task(src).digest)
        self.assertLessEqual(sum(map(len, selected.values())), PAPER_LIMIT)
        self.assertLessEqual(list(selected.values()).count(repeated), 1)
        for value in (
            "A short title",
            "Measurement by microscopy.",
            "ALPHA inhibits BETA.",
            "甲与乙相关。",
        ):
            self.assertIn(value, selected.values())
        for ref, text in selected.items():
            self.assertIn(text, src["entries"][ref]["text"])
        self.assertNotRegex(json.dumps(task.data), r"(?i)private|false claim|idea")

    def test_short_rows_and_oversized_imported_passages(self):
        source = paper(
            "Title",
            "Abstract",
            *(["An overview."] * 1500),
            "Results",
            "ALPHA inhibits BETA.",
            "Conclusion",
            "BETA activates GAMMA.",
        )
        self.assertEqual(
            list(passages(source).values()),
            ["Title", "An overview.", "ALPHA inhibits BETA.", "BETA activates GAMMA."],
        )
        selected = passages(paper(*(f"{i}." for i in range(3000)), "X inhibits Y."))
        self.assertLessEqual(len(selected), MAX_PASSAGES)
        self.assertIn("X inhibits Y.", selected.values())
        quote = "ALPHA inhibits BETA."
        source = paper("Filler. " * 3000 + quote)
        self.assertEqual(passages(source), {"s0001": quote})
        spec, _ = apply_plan(source, proposal(quote, "ALPHA", "inhibits", "BETA"))
        anchors = audit(spec, source)["objects"]["edge-1"]["matches"]
        self.assertEqual(len(anchors), 1)
        match = anchors[0]
        original = source["entries"][match["ref"]]["text"]
        self.assertEqual(original[match["start"] : match["end"]], quote)
        with self.assertRaisesRegex(ValueError, "complete passage"):
            passages(paper("x" * (PAPER_LIMIT + 1)))

    def test_inline_headings_keep_the_original_sentence_offsets(self):
        quote = "Light promotes growth."
        source = paper("## 3. Results: " + quote, "References: Other work.")
        self.assertEqual(passages(source), {"s0001": quote})
        spec, _ = apply_plan(source, proposal(quote, "Light", "promotes", "Growth"))
        match = audit(spec, source)["objects"]["edge-1"]["matches"][0]
        self.assertEqual(match["start"], len("## 3. Results: "))

    def test_excerpt_fallback_does_not_clip_qualifications_or_restore_exclusions(self):
        statement = "ALPHA may activate BETA; independent confirmation is needed."
        source = paper(
            "Title",
            "Introduction",
            *["Old observation."] * 15,
            "## Results",
            statement,
            statement,
            "Conclusions",
            "ALPHA and BETA were measured together.",
            "References",
            "A inhibits B.",
        )
        draft = outline(source)
        self.assertFalse(draft.relations)
        self.assertEqual(
            [c.label for c in draft.components],
            [statement, "ALPHA and BETA were measured together."],
        )
        self.assertEqual(audit(draft, source)["summary"]["high"], 0)
        source = paper("结果", "甲可能与乙相关。", "参考文献", "甲激活乙。")
        draft = outline(source)
        self.assertEqual([c.label for c in draft.components], ["甲可能与乙相关。"])
        self.assertFalse(draft.relations)


class ProposedArrows(unittest.TestCase):
    def test_copied_sentence_alone_is_insufficient(self):
        for text, left, label, right in (
            ("A and B were measured.", "A", "activates", "B"),
            ("A binds B.", "A", "activates", "B"),
            ("A regulates B.", "A", "inhibits", "B"),
            ("A activates B.", "A", "destroys", "B"),
            ("A activates B.", "A", "activates via Q", "B"),
            ("A activates B.", "A", "phosphorylates", "B"),
            ("A activates B.", "A", "stabilizes", "B"),
            ("A activates B.", "A", "binds", "B"),
            ("A activates B.", "B", "activates", "A"),
            ("A activates B and inhibits C.", "B", "inhibits", "C"),
            ("A activates B, whereas C inhibits D.", "A", "inhibits", "D"),
            ("A activates B, whereas C inhibits D.", "B", "inhibits", "D"),
            ("A correlates with B.", "A", "activates", "B"),
            ("A may activate B.", "A", "activates", "B"),
            ("A can reduce B.", "A", "reduces", "B"),
            ("A does not activate B.", "A", "does not inhibit", "B"),
            ("A does not activate B.", "B", "does not activate", "A"),
            ("Loss of ERK inhibits AKT.", "ERK", "activates", "AKT"),
            ("Dysfunction of X reduces Y.", "X", "reduces", "Y"),
            ("X dysfunction inhibits Y.", "X", "inhibits", "Y"),
            ("ERK-2 activates AKT.", "ERK", "activates", "AKT"),
            ("甲与乙相关。", "甲", "促进", "乙"),
            ("甲抑制乙。", "乙", "抑制", "甲"),
            ("甲激活乙并抑制丙。", "乙", "抑制", "丙"),
            ("敲低甲抑制乙。", "甲", "抑制", "乙"),
        ):
            with self.subTest(text=text, left=left, label=label):
                source = paper(text)
                spec, changes = apply_plan(source, proposal(text, left, label, right))
                self.assertEqual(changes, [])
                self.assertEqual(spec.relations[0].label, label)
                self.assertTrue(doubts(spec, source, "edge-1"))

    def test_complete_direct_and_qualified_statements_are_retained(self):
        for text, left, label, right, kind in (
            ("B is inhibited by A.", "A", "inhibits", "B", "flow"),
            ("X dysfunction inhibits Y.", "X dysfunction", "inhibits", "Y", "flow"),
            ("A activates B and inhibits C.", "A", "inhibits", "C", "flow"),
            ("A activates B, whereas C inhibits D.", "C", "inhibits", "D", "flow"),
            ("A may activate B.", "A", "activates", "B", "optional"),
            ("A correlates with B.", "A", "correlates with", "B", "flow"),
            ("A binds B.", "A", "binds", "B", "flow"),
            ("A phosphorylates B.", "A", "phosphorylates", "B", "flow"),
            ("A does not inhibit B.", "A", "does not inhibit", "B", "flow"),
            (
                "ERK knockdown did not reduce growth.",
                "ERK knockdown",
                "does not reduce",
                "growth",
                "flow",
            ),
            ("A激活B。", "A", "激活", "B", "flow"),
            ("乙被甲抑制。", "甲", "抑制", "乙", "flow"),
            ("甲激活乙并抑制丙。", "甲", "抑制", "丙", "flow"),
            ("敲低甲抑制乙。", "敲低甲", "抑制", "乙", "flow"),
        ):
            with self.subTest(text=text, label=label):
                source = paper(text)
                plan = proposal(text, left, label, right, kind)
                spec, changes = apply_plan(source, plan)
                self.assertEqual(spec.relations[0].quote, text)
                self.assertEqual((changes, doubts(spec, source)), ([], set()))

    def test_clipped_and_composite_quotes_cannot_hide_scope(self):
        whole = "A activates B only in the dark."
        for text, quote, shown, marked in (
            ("We wondered whether A activates B.", "A activates B.", None, True),
            (whole, "A activates B", whole, False),
            (whole, "a  activates b", whole, False),
            (
                "A activates B. B inhibits A.",
                "A activates B. B inhibits A.",
                "A activates B.",
                False,
            ),
            ("A activates B; this remains uncertain.", "A activates B", None, True),
            (
                "A activates B.",
                "A strongly activates B.",
                "A strongly activates B.",
                True,
            ),
        ):
            with self.subTest(quote=quote):
                source = paper(text)
                spec, _ = apply_plan(source, proposal(quote, "A", "activates", "B"))
                self.assertEqual(spec.relations[0].quote, shown or text)
                self.assertEqual(bool(doubts(spec, source, "edge-1")), marked)

    def test_cannot_borrow_subject_qualifiers_or_aliases_from_elsewhere(self):
        quote = "ERK activates AKT."
        source = paper(quote, "ERK expression was measured.")
        plan = proposal(quote, "ERK expression", "activates", "AKT")
        plan.subjects[0].ref = "s0002"
        spec, _ = apply_plan(source, plan)
        self.assertEqual(doubts(spec, source), {"endpoints_unverified"})
        quote = "Abscisic acid inhibits growth."
        plan = proposal(quote, "ABA", "inhibits", "growth")
        source = paper(quote, "References", "Abscisic acid (ABA).")
        spec, _ = apply_plan(source, plan)
        self.assertIn("label_unverified", doubts(spec, source, "node-a"))
        self.assertTrue(doubts(spec, source, "edge-1"))
        source = paper(quote, "Abscisic acid (ABA).")
        spec, _ = apply_plan(source, plan)
        self.assertEqual(spec.components[0].label, "ABA")
        self.assertEqual(doubts(spec, source), set())

    def test_a_right_correction_clears_the_mark(self):
        """A mark that stays after the arrow is right teaches people to ignore it."""
        binding = (
            "K strongly interacts with X to disrupt the assembly among X molecules."
        )
        complexes = "Upon W activation, the B complex is disrupted, resulting in the stabilization of B."
        rescue = "Overexpression of R rescued the dysfunction of G."
        twice = "H binds and stabilizes Y, thus loss of H lowers Y."
        calcineurin = "In neurons AK anchors calcineurin (CaN) and activates NF."
        for text, left, right, wrong, corrected in (
            (binding, "K", "X", "activates", "interacts with"),
            (complexes, "W activation", "B", "destroys", "stabilizes"),
            (rescue, "R overexpression", "dysfunction of G", "worsens", "rescues"),
            (twice, "H", "Y", "inhibits", "stabilizes"),
            (calcineurin, "AK", "NF", "inhibits", "activates"),
        ):
            source = paper(text)
            for label, marked in ((wrong, True), (corrected, False)):
                with self.subTest(text=text, label=label):
                    plan = proposal(text, left, label, right)
                    plan.subjects.append(
                        Subject(
                            id="node-c", label="B complex", glyph="none", ref="s0001"
                        )
                    )
                    spec, _ = apply_plan(source, plan)
                    self.assertEqual(bool(doubts(spec, source, "edge-1")), marked)

    def test_a_passive_without_its_agent_is_marked(self):
        text = "Upon W activation, the B complex is disrupted, stabilizing C."
        source = paper(text, "The K kinase is required for G growth.")
        for label, marked in (
            ("is disrupted", True),
            ("is then rapidly disrupted", True),
            ("disrupts", False),
        ):
            with self.subTest(label=label):
                spec, _ = apply_plan(
                    source, proposal(text, "W activation", label, "B complex")
                )
                self.assertEqual(
                    "passive_wording" in doubts(spec, source, "edge-1"), marked
                )
        needed = "The K kinase is required for G growth."
        spec, _ = apply_plan(
            source, proposal(needed, "K kinase", "is required for", "G growth")
        )
        self.assertEqual(doubts(spec, source, "edge-1"), set())
        chinese = "药物甲抑制蛋白乙。"
        for label, marked in (("被抑制", True), ("抑制", False)):
            with self.subTest(label=label):
                source = paper(chinese)
                spec, _ = apply_plan(
                    source, proposal(chinese, "药物甲", label, "蛋白乙")
                )
                self.assertEqual(bool(doubts(spec, source, "edge-1")), marked)

    def test_one_bad_arrow_does_not_cost_the_others(self):
        source = paper("A activates B.", "C inhibits D.")
        plan = proposal("A activates B.", "A", "activates", "B")
        good = plan.relations[0]
        plan.subjects += [
            Subject(
                id="node-c", label="C", glyph="custom", ref="s0001", group="group-x"
            ),
            Subject(id="node-c", label="D", glyph="none", ref="s9999"),
        ]
        plan.relations += [
            good.model_copy(update={"target": "node-missing"}),
            good.model_copy(update={"target": "node-a"}),
            good.model_copy(),
            # A wrong passage and a label in place of an ID can both be put right.
            good.model_copy(
                update={
                    "source": "node-c",
                    "target": "d",
                    "label": "inhibits",
                    "quote": "C inhibits D.",
                }
            ),
        ]
        spec, changes = apply_plan(source, plan)
        self.assertEqual(
            [(r.source, r.label, r.target, r.ref) for r in spec.relations],
            [
                ("node-a", "activates", "node-b", "s0001"),
                ("node-c", "inhibits", "node-subject-4", "s0002"),
            ],
        )
        self.assertEqual([c.ref for c in spec.components[2:]], ["s0002", "s0002"])
        self.assertEqual(doubts(spec, source, "edge-1", "edge-2"), set())
        self.assertEqual(len(changes), 4)
        self.assertEqual(sum("left out" in c for c in changes), 2)

    def test_long_copy_and_crowded_replies_are_drawn(self):
        text = "A binds to and then strongly activates the B protein in cultured cells."
        plan = proposal(text, "A", text[2:41], "B")
        record = plan.model_dump(mode="json")
        record["title"] = "$A$ and B " * 12
        record["subjects"] += [
            {"id": f"node-n{i}", "label": f"N{i}", "glyph": "none", "ref": "s0001"}
            for i in range(15)
        ]
        source = paper(text)
        spec, changes = apply_plan(source, plan_task(source).read(json.dumps(record)))
        self.assertEqual(spec.relations[0].label, text[2:41])
        self.assertNotIn("$", spec.title)
        self.assertEqual(len(spec.components), MOST_SUBJECTS)
        self.assertEqual(len(changes), 17 - MOST_SUBJECTS)
        self.assertEqual(len(variations(spec)), 4)
