"""Constructed language probes, separate from the historical article pilot."""

import pytest
from narratives import apply_plan, audit
from narratives.paper import mechanism
from test_paper_review import paper, proposal


def check(text, excerpt, label="激活", left="甲", right="乙", *, kind="flow"):
    source = paper(text)
    spec, _ = apply_plan(source, proposal(excerpt, left, label, right, kind))
    # Authored plans may quote only an excerpt. Model-assisted plans normally
    # expand it to a full sentence before the same evidence check runs.
    spec.relations[0].quote = excerpt
    edge = audit(spec, source)["objects"]["edge-1"]
    return {i["code"]: i["severity"] for i in edge["issues"] if i["severity"] != "info"}


@pytest.mark.parametrize(
    "sentence,code",
    [
        ("我们推测，甲激活乙。", "uncertainty_lost"),
        ("我们推测，在低光条件下，甲激活乙。", "uncertainty_lost"),
        ("研究结果提示：甲激活乙。", "uncertainty_lost"),
        ("甲激活乙，但仍有待证实。", "uncertainty_lost"),
        ("甲激活乙；这一结论尚待验证。", "uncertainty_lost"),
        ("我们未发现甲激活乙。", "negation_mismatch"),
        ("尚无证据表明甲激活乙。", "negation_mismatch"),
    ],
)
def test_chinese_sentence_frame_survives_an_excerpt(sentence, code):
    full = check(sentence, sentence)
    assert full.get(code) == "high" and "quote_clipped" not in full
    excerpt = check(sentence, "甲激活乙")
    assert excerpt.get(code) == "high" and excerpt.get("quote_clipped") == "review"
    assert mechanism(paper(sentence)) is None


def test_an_uncertain_neighbour_or_a_missing_endpoint_cannot_supply_the_claim():
    for sentence in (
        "我们推测丙抑制丁。甲激活乙。",
        "丙可能抑制丁，甲激活乙。",
        "甲激活乙，但丙可能抑制丁。",
        "我们尚未发现丙抑制丁；甲激活乙。",
    ):
        assert not check(sentence, "甲激活乙")
    assert not check("我们推测，甲激活乙。", "我们推测，甲激活乙。", kind="optional")
    assert "endpoints_unverified" in check("我们推测，甲激活乙。", "甲激活")


@pytest.mark.parametrize(
    "text,left,verb,right",
    [
        (
            "After 24 hours, AX1 activates BY2.",
            "AX1",
            "activates (After 24 hours)",
            "BY2",
        ),
        ("AX1 activates BY2 at 20 °C.", "AX1", "activates (at 20 °C)", "BY2"),
        ("At 2.5 h, BY2 was inhibited by AX1.", "AX1", "inhibited (At 2.5 h)", "BY2"),
        ("AX1在低光条件下抑制BY2。", "AX1", "抑制（在低光条件下）", "BY2"),
        ("甲在20 °C下激活乙。", "甲", "激活（在20 °C下）", "乙"),
        ("在低温条件下，甲激活乙。", "甲", "激活（在低温条件下）", "乙"),
    ],
)
def test_condition_is_retained_in_draft_and_omitting_it_is_flagged(
    text, left, verb, right
):
    source = paper(text)
    spec = mechanism(source)
    assert spec is not None
    names = {c.id: c.label for c in spec.components}
    (edge,) = spec.relations
    assert (names[edge.source], edge.label, names[edge.target]) == (left, verb, right)
    assert (edge.quote, edge.ref) == (text, "s0001")
    assert not check(text, text, verb, left, right)
    bare = verb.split(" (")[0].split("（")[0]
    assert "condition_omitted" in check(text, text, bare, left, right)


@pytest.mark.parametrize(
    "text",
    [
        "At 20 °C, AX1 may activate BY2.",
        "After 24 hours, AX1 did not activate BY2.",
        "After 12 hours, AX1 activates BY2 at 20 °C.",
        "AX1 activates BY2 after exposure to CX3.",
        "在低光条件下，甲在低温条件下激活乙。",
        "甲在低光条件下可能激活乙。",
    ],
)
def test_conditions_do_not_justify_unsupported_qualifications(text):
    assert mechanism(paper(text)) is None


def test_do_not_lend_the_adjacent_clauses_measurement_to_another_pair():
    text = "AX1 inhibits BY2 and CX3 activates DY4 after 2 hours."
    assert not check(text, text, "inhibits", "AX1", "BY2")
    assert "condition_omitted" in check(text, text, "activates", "CX3", "DY4")
    assert mechanism(paper(text)) is None
    text = "At 2 h, CX3 activates DY4, and AX1 inhibits BY2."
    assert not check(text, text, "inhibits", "AX1", "BY2")
    assert [e.label for e in mechanism(paper(text)).relations] == ["activates (At 2 h)"]
    text = "甲在低温条件下激活乙并且丙抑制丁。"
    assert [e.label for e in mechanism(paper(text)).relations] == [
        "激活（在低温条件下）"
    ]
