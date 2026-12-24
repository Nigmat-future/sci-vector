"""A small, source-bound reply for a mechanism figure."""

from __future__ import annotations

import re
from typing import Any

from harness.glyphs import GLYPHS
from harness.spec import Component, FigureSpec, Group, Relation, Strict
from pydantic import Field
from semantics.task import Task

from .claims import predicates, wording
from .language import CHINESE, fold, literal
from .names import Names
from .selection import complete_sentences, select

PAPER_LIMIT = 16_000
GLYPH_IDS = tuple(g for g in GLYPHS if g != "custom")
METHOD_PREFIX = "node-method-"
_AUXILIARIES = frozenset(
    [
        "to",
        "by",
        "is",
        "was",
        "were",
        "are",
        "be",
        "does",
        "did",
        "do",
        "may",
        "can",
        "might",
        "could",
        "possibly",
        "not",
        "no",
        "with",
        "on",
    ]
)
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


def _supported_verb(edge: Arrow) -> bool:
    """Reject an invented operation or modifier even if its sign would fit."""
    label, quote = fold(edge.label), fold(edge.quote)
    if CHINESE.search(label):
        return label in quote
    claim = wording(label)
    verbs = predicates(label)
    if (
        not claim.kind
        or not verbs
        or len([v for v in verbs if v.kind in ("acts", "affects", "needs")]) > 1
    ):
        return False
    # An extra prepositional phrase can smuggle a third, uncited subject
    # into an otherwise supported arrow, e.g. "activates via X".
    extra = label
    for v in reversed(verbs):
        extra = extra[: v.start] + " " + extra[v.end :]
    for word in re.findall(r"[\w-]+", extra):
        if word.lower() not in _AUXILIARIES and not literal(word).search(quote):
            return False
    if claim.kind not in ("affects", "acts"):
        return True
    # A generic effect may paraphrase a directional statement. Specific
    # verbs (e.g. "secretes" and "phosphorylates") are not synonyms.
    verb = verbs[-1].word.lower()
    if claim.kind == "acts" and not re.match(
        r"stabili[sz]|destabili[sz]|degrad|recruit|generat|produc|synthesi[sz]|rescu|restor",
        verb,
    ):
        return True
    if re.fullmatch(
        r"(?:affect|influence|regulate|modulate)s?|acts? on|effects? on", verb
    ):
        return True
    stem = re.sub(r"(?:ing|ed|es|s|e)$", "", verb)
    return bool(
        re.search(rf"\b{re.escape(stem)}(?:ing|ed|es|s|e)?\b", quote, re.IGNORECASE)
    )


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
            if not _named(name, edge.quote, names):
                raise ValueError(f"edge-{i}: quote does not name {name!r}.")
        if edge.quote not in complete_sentences(passage(edge.ref)):
            raise ValueError(f"edge-{i}: copy one complete sentence from {edge.ref}.")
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
    # Unsent passages (including the brief) must not supply a missing alias.
    sent = {
        ref: {**source["entries"][ref], "text": text} for ref, text in table.items()
    }
    for issue in audit(spec, {**source, "entries": sent})["issues"]:
        # A question can stay on an authored drawing. Model-generated arrows
        # need affirmative support before they enter an editable spec.
        if issue["severity"] == "high" or (
            issue["id"].startswith("edge-") and issue["severity"] == "review"
        ):
            raise ValueError(f"{issue['id']}: {issue['code']}. {issue['message']}")
    for i, edge in enumerate(plan.relations, 1):
        if not _supported_verb(edge):
            raise ValueError(
                f"edge-{i}: relation_unverified. Use the verb in the quote."
            )
    return spec
