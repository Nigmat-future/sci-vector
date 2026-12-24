"""A small, source-bound reply for a mechanism figure."""

from __future__ import annotations

import re
from typing import Any

from harness.glyphs import GLYPHS
from harness.spec import Component, FigureSpec, Group, Relation, Strict
from pydantic import Field
from semantics.task import Task

from .language import CHINESE, entries, fold
from .names import Names

PAPER_LIMIT = 16_000
GLYPH_IDS = tuple(g for g in GLYPHS if g != "custom")
METHOD_PREFIX = "node-method-"
_RULES = """
Choose up to eight subjects for one mechanism. Use only the supplied passages.
Copy each subject name from its ref or use an abbreviation defined in the paper.
Use a short descriptive title and the most relevant title_ref. Do not make a claim in the title.
Pick glyph ids from glyphs, using none for text alone. Use one emphasis at most.
Use node- ids, never node-method-. Use group- ids only for groups named by the paper.
List up to four methods separately under workflow in source order, without implying causality.
For each relation use subject ids and copy one complete sentence verbatim from its ref into quote.
It must name both subjects and support the direction, verb and sign. Keep perturbations,
conditions and qualifiers. Use kind optional for uncertainty. Never infer a cause from
an association, a sequence from a list or a positive effect from a loss experiment.
Omit unsupported relations. If no mechanism is stated, leave relations empty.
"""
_SECTION = re.compile(
    r"^(?:#+\s*)?(?:\d+(?:\.\d+)*\.?\s+)?(abstract|summary|results?|findings|"
    r"conclusions?|discussion|introduction|background|(?:materials and )?methods?|"
    r"references|acknowledg(?:e)?ments?|bibliography|摘要|结论|结果|讨论|方法|参考文献)(?:\s*[:：].*|\.?)$",
    re.IGNORECASE,
)


class Method(Strict):
    label: str = Field(min_length=1, max_length=50)
    glyph: str
    ref: str = Field(min_length=1)


class Subject(Method):
    id: str = Field(pattern=r"^node-[a-z0-9][a-z0-9-]*$")
    group: str | None = None
    emphasis: bool = False


class Arrow(Relation):
    quote: str = Field(min_length=1, max_length=600)
    label: str = Field(min_length=1, max_length=36)


class Plan(Strict):
    """The model selects library drawings and states the evidence for each arrow."""

    title: str = Field(min_length=1, max_length=85)
    title_ref: str = Field(min_length=1)
    subjects: list[Subject] = Field(min_length=1, max_length=8)
    groups: list[Group] = Field(default_factory=list, max_length=4)
    relations: list[Arrow] = Field(default_factory=list, max_length=10)
    workflow: list[Method] = Field(default_factory=list, max_length=4)


def passages(source: dict[str, Any]) -> dict[str, str]:
    """Prefer the front matter, conclusions and results. Omit the bibliography and brief."""
    rows = entries(source)
    priority = []
    section = ""
    for index, (ref, row) in enumerate(rows.items()):
        if ref == "idea" and len(rows) > 1:
            continue
        text = row["text"]
        heading = _SECTION.match(text)
        if heading:
            section = heading[1].lower()
        if section in ("references", "bibliography", "参考文献"):
            break
        if index == 0:
            rank = 0
        elif (
            section.startswith(("conclusion", "abstract", "summary", "摘要", "结论"))
            or (not section and index < 6)
            or re.search(r"\bin (?:conclusion|summary)\b|^综上", text, re.IGNORECASE)
        ):
            rank = 1
        elif section.startswith(("result", "finding", "discussion", "结果", "讨论")):
            rank = 2
        elif section.endswith(("methods", "方法")):
            rank = 3
        else:
            rank = 4
        priority.append((rank, index, ref, text))
    selected, remaining = {}, PAPER_LIMIT
    for _, _, ref, text in sorted(priority):
        if len(text) <= remaining:
            selected[ref] = text
            remaining -= len(text)
    if not selected:
        raise ValueError("No complete passage fits the paper limit.")
    return {k: selected[k] for k in rows if k in selected}


def plan_task(source: dict[str, Any]) -> Task[Plan]:
    """Only indexed passages are sent. Paths, author briefs and unsent text stay local."""
    return Task(
        name="narratives.plan",
        rules=_RULES,
        data={
            "passages": passages(source),
            "character_limit": PAPER_LIMIT,
            "glyphs": list(GLYPH_IDS),
        },
        reply=Plan,
    )


def _named(name: str, text: str, names: Names) -> bool:
    """Require a contiguous name. Fuzzy matching is reserved for review questions."""
    if CHINESE.search(name):
        return name in text
    pattern = rf"(?<![^\W_]){re.escape(name)}(?![^\W_])"
    return bool(re.search(pattern, text) or re.search(pattern, names.short(fold(text))))


def methods(items: list[Method]) -> list[Component]:
    return [
        Component(id=f"{METHOD_PREFIX}{i}", kind="operation", **m.model_dump())
        for i, m in enumerate(items, 1)
    ]


def apply_plan(source: dict[str, Any], plan: Plan) -> FigureSpec:
    """Reject unsupported names or quotations before making an editable plan."""
    from .review import audit

    table = passages(source)
    names = Names(table.values())

    def passage(ref: str) -> str:
        if ref not in table:
            raise ValueError(f"Unknown passage {ref!r}. Use one ref from this task.")
        return table[ref]

    passage(plan.title_ref)
    for group in plan.groups:
        if not _named(group.label, passage(group.ref), names):
            raise ValueError(f"{group.id}: group name is absent from {group.ref}.")
    for item in [*plan.subjects, *plan.workflow]:
        if item.glyph not in GLYPH_IDS:
            raise ValueError(f"Unknown library glyph {item.glyph!r}.")
        if not _named(item.label, passage(item.ref), names):
            raise ValueError(
                f"{item.label!r} is absent from {item.ref} and has no matching definition."
            )
    subjects = {s.id: s for s in plan.subjects}
    if any(k.startswith(METHOD_PREFIX) for k in subjects):
        raise ValueError(f"Reserve {METHOD_PREFIX} ids for the workflow.")
    if sum(s.emphasis for s in plan.subjects) > 1:
        raise ValueError("Choose at most one focal subject.")
    for i, edge in enumerate(plan.relations, 1):
        if edge.quote not in passage(edge.ref):
            raise ValueError(f"edge-{i}: quote is not verbatim in {edge.ref}.")
        for key in (edge.source, edge.target):
            if key not in subjects:
                raise ValueError(f"edge-{i}: unknown subject {key!r}.")
            name = subjects[key].label
            if not (
                _named(name, edge.quote, names) or names.find(name, fold(edge.quote))
            ):
                raise ValueError(f"edge-{i}: quote does not name {name!r}.")
    spec = FigureSpec(
        title=plan.title,
        title_ref=plan.title_ref,
        kicker="MANUSCRIPT DRAFT FOR REVIEW"
        if "idea" not in table
        else "AUTHOR BRIEF FOR REVIEW",
        footer="Schematic. Check each relation against the cited text.",
        reading_direction="left-to-right",
        aspect_ratio=16 / 9,
        components=[Component(**s.model_dump()) for s in plan.subjects]
        + methods(plan.workflow),
        groups=plan.groups,
        relations=[Relation(**edge.model_dump()) for edge in plan.relations],
    )
    for issue in audit(spec, source)["issues"]:
        if issue["id"].startswith("edge-") and issue["severity"] == "high":
            raise ValueError(f"{issue['id']}: {issue['code']}. {issue['message']}")
    return spec
