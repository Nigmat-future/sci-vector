"""A small, source-bound reply for a mechanism figure."""

from __future__ import annotations

import re
from typing import Any

from harness.glyphs import GLYPHS
from harness.spec import Component, FigureSpec, Group, Relation, Strict
from pydantic import Field
from semantics import lexicon
from semantics.task import Task

from .language import CHINESE, fold
from .names import Names
from .selection import select, sentence_spans

PAPER_LIMIT = 16_000
MOST_SUBJECTS = 12
MOST_RELATIONS = 18
MOST_METHODS = 4
LONGEST_QUOTE = 600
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
Include the final punctuation. Use a verb from that sentence, not a more specific mechanism.
It must name both subjects and support the direction, verb and sign. Keep perturbations,
conditions and qualifiers. Use kind optional for uncertainty. Never infer a cause from
an association, a sequence from a list or a positive effect from a loss experiment.
Omit unsupported relations. If no mechanism is stated, leave relations empty.
"""


def _asked(limit: int, accepted: int, key: str = "maxLength", **options: Any) -> Any:
    """Ask the model for short copy, but do not refuse a reply that runs over."""
    return Field(max_length=accepted, json_schema_extra={key: limit}, **options)


class Method(Strict):
    label: str = _asked(50, 120, min_length=1)
    glyph: str
    ref: str = Field(min_length=1)


class Subject(Method):
    id: str = Field(pattern=r"^node-[a-z0-9][a-z0-9-]*$")
    group: str | None = None
    emphasis: bool = False


class Arrow(Relation):
    quote: str = _asked(LONGEST_QUOTE, 4000, min_length=1)
    label: str = _asked(36, 120, min_length=1)


class Plan(Strict):
    """The model selects library drawings and states the evidence for each arrow."""

    title: str = _asked(85, 200, min_length=1)
    title_ref: str = Field(min_length=1)
    subjects: list[Subject] = _asked(8, 60, "maxItems", min_length=1)
    groups: list[Group] = _asked(4, 20, "maxItems", default_factory=list)
    relations: list[Arrow] = _asked(10, 60, "maxItems", default_factory=list)
    workflow: list[Method] = _asked(4, 20, "maxItems", default_factory=list)


def passages(source: dict[str, Any]) -> dict[str, str]:
    """Share the same source-ordered evidence with the model and local reader."""
    return {p.ref: p.text for p in select(source, PAPER_LIMIT)}


def plan_task(source: dict[str, Any]) -> Task[Plan]:
    """Only indexed passages are sent. Paths, author briefs and unsent text stay local."""
    from .local_reader import read_local

    chosen = select(source, PAPER_LIMIT)
    return Task(
        name="narratives.plan",
        rules=_RULES,
        data={
            "passages": {p.ref: p.text for p in chosen},
            "sections": {p.ref: p.section for p in chosen if p.section != "body"},
            "character_limit": PAPER_LIMIT,
            "glyphs": list(GLYPH_IDS),
        },
        reply=Plan,
        local_reader=lambda: read_local(chosen),
    )


def _named(name: str, text: str, names: Names) -> bool:
    """Require a contiguous name. Fuzzy matching is reserved for review questions."""
    name, text = fold(name), fold(text)
    if CHINESE.search(name):
        return name in text

    def matches(label: str, sentence: str) -> bool:
        # Allow adjacent Han prose, but never recover X from anti-X or X-2.
        word = r"[^\W\u3400-\u9fff]"
        body = re.escape(label)
        if re.fullmatch(r"[A-Za-z][a-z]{2,}(?: [a-z]+)*", label):
            body = rf"(?i:{body})"
        pattern = rf"(?<!{word})(?<!{word}-){body}(?!{word}|-[A-Z0-9])"
        return bool(re.search(pattern, sentence))

    return matches(name, text) or matches(names.short(name), names.short(text))


def methods(items: list[Method]) -> list[Component]:
    return [
        Component(id=f"{METHOD_PREFIX}{i}", kind="operation", **m.model_dump())
        for i, m in enumerate(items, 1)
    ]


def _plain(text: str) -> str:
    """Keep the words of a label that carries TeX delimiters or control characters."""
    return " ".join(re.sub(r"[\x00-\x1f$]", " ", text).split())


def _cited(
    edge: Arrow, ends: tuple[str, str], table: dict[str, str], names: Names
) -> tuple[str, str]:
    """Find the quotation in the paper and give back its complete sentence.

    A quotation that is nowhere in the paper is returned as it came, and the
    audit marks the arrow.
    """
    words = fold(edge.quote).rstrip(" .").split()
    pattern = re.compile(r"\s+".join(map(re.escape, words)), re.IGNORECASE)
    for ref in dict.fromkeys([edge.ref, *table]):
        text = table.get(ref, "")
        if not words or not (found := pattern.search(fold(text))):
            continue
        spans = [
            (a, b)
            for a, b in sentence_spans(text)
            if a < found.end() and found.start() < b
        ]
        both = [
            (a, b)
            for a, b in spans
            if all(names.find(name, fold(text[a:b])) for name in ends)
        ]
        start, stop = both[0] if both else (spans[0][0], spans[-1][1])
        if stop - start > LONGEST_QUOTE:
            start, stop = found.span()
        return ref, text[start:stop][:LONGEST_QUOTE]
    return edge.ref, edge.quote[:LONGEST_QUOTE]


def apply_plan(source: dict[str, Any], plan: Plan) -> tuple[FigureSpec, list[str]]:
    """Draw what the reply proposes, and say what was left out or replaced.

    A doubtful arrow stays in the drawing, where it can be corrected. `audit`
    compares each one with its sentence and marks those to check. Only an arrow
    that has no two ends to join is left out.
    """
    table = passages(source)
    names = Names(table.values())
    changes: list[str] = []

    def cite(label: str, ref: str) -> str:
        """Prefer a passage that names the subject over a wrong or missing one."""
        if ref in table and _named(label, table[ref], names):
            return ref
        return next((k for k, v in table.items() if _named(label, v, names)), ref)

    def drawing(item: Method) -> dict[str, Any]:
        label = _plain(item.label) or "Unnamed"
        glyph = item.glyph
        if glyph not in GLYPH_IDS:
            glyph = lexicon.glyph(label) or "none"
            changes.append(f"{label}: replaced the unknown drawing {item.glyph!r}.")
        return {"label": label, "glyph": glyph, "ref": cite(label, item.ref)}

    groups = {g.id: g for g in reversed(plan.groups)}
    subjects: dict[str, Subject] = {}
    known: dict[str, str] = {}
    for item in plan.subjects:
        fields = drawing(item)
        name = fields["label"]
        if len(subjects) == MOST_SUBJECTS:
            changes.append(f"{name}: left out after the first {MOST_SUBJECTS}.")
            continue
        key, n = item.id, len(subjects)
        while key in subjects or key.startswith(METHOD_PREFIX):
            n += 1
            key = f"node-subject-{n}"
        if item.group and item.group not in groups:
            changes.append(f"{name}: removed from the unknown group {item.group!r}.")
        subjects[key] = Subject(
            id=key,
            group=item.group if item.group in groups else None,
            emphasis=item.emphasis and not any(s.emphasis for s in subjects.values()),
            **fields,
        )
        known.setdefault(item.id, key)
        known.setdefault(name.casefold(), key)

    relations: list[Relation] = []
    for edge in plan.relations:
        ends = [
            known.get(k) or known.get(k.casefold()) for k in (edge.source, edge.target)
        ]
        left, right = (
            subjects[k].label if k else name
            for k, name in zip(ends, (edge.source, edge.target), strict=True)
        )
        arrow = f"{left} {edge.label} {right}"
        if None in ends or ends[0] == ends[1]:
            changes.append(f"{arrow}: left out, because it does not join two subjects.")
            continue
        ref, quote = _cited(edge, (left, right), table, names)
        relation = Relation(
            source=ends[0],
            target=ends[1],
            label=_plain(edge.label),
            kind=edge.kind,
            ref=ref,
            quote=quote,
        )
        if relation in relations:
            continue
        if len(relations) == MOST_RELATIONS:
            changes.append(f"{arrow}: left out after the first {MOST_RELATIONS}.")
            continue
        relations.append(relation)
    changes += [
        f"{m.label}: left out after the first {MOST_METHODS} methods."
        for m in plan.workflow[MOST_METHODS:]
    ]
    spec = FigureSpec(
        title=_plain(plan.title) or "Relationships in the source",
        title_ref=plan.title_ref if plan.title_ref in table else next(iter(table)),
        kicker="MANUSCRIPT DRAFT FOR REVIEW"
        if "idea" not in table
        else "AUTHOR BRIEF FOR REVIEW",
        footer="Schematic. Check each relation against the cited text.",
        reading_direction="left-to-right",
        aspect_ratio=16 / 9,
        components=[Component(**s.model_dump()) for s in subjects.values()]
        + methods([Method(**drawing(m)) for m in plan.workflow[:MOST_METHODS]]),
        groups=[
            g.model_copy(
                update={"label": _plain(g.label) or g.id, "ref": cite(g.label, g.ref)}
            )
            for g in reversed(groups.values())
        ],
        relations=relations,
    )
    return spec, changes
