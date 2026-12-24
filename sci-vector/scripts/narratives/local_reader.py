"""Ask a small local model for words and sentence numbers, then build a cited plan."""

from __future__ import annotations

from harness.spec import Strict
from pydantic import Field
from semantics import lexicon
from semantics.task import ModelError, Task, ask_local

from .plan import Arrow, Plan, Subject
from .selection import Passage, complete_sentences


class Claim(Strict):
    sentence: int = Field(ge=1, strict=True)
    subject: str = Field(min_length=1, max_length=50)
    verb: str = Field(min_length=1, max_length=36)
    target: str = Field(min_length=1, max_length=50)


class Claims(Strict):
    relations: list[Claim] = Field(max_length=7)


def read_local(chosen: list[Passage]) -> Plan:
    """The normal plan validator still checks names, direction and polarity."""
    lines = [
        (p.ref, sentence)
        for p in chosen
        for sentence in complete_sentences(p.text)
        if len(sentence) <= 600
    ]
    if not lines:
        raise ModelError("No complete sentence can be cited. Choose a shorter extract.")
    task = Task(
        "narratives.relations",
        """Extract up to seven explicit, fully supported relationships.
For each, copy subject, verb and target exactly from one numbered sentence.
Record its number in sentence. Keep the actual intervention and its direction.
Include at most eight distinct subjects and targets in total. Skip ambiguous,
negated, conditional, speculative or merely correlational claims. Do not add
identifiers, explanations or facts from outside the supplied sentences.""",
        {"sentences": {str(i): text for i, (_, text) in enumerate(lines, 1)}},
        Claims,
    )
    claims = ask_local(task, Plan)
    if isinstance(claims, Plan):
        return claims
    subjects: dict[str, Subject] = {}
    arrows = []
    for item in claims.relations:
        if item.sentence > len(lines):
            raise ModelError("The local reader cited a missing sentence.")
        ref, quote = lines[item.sentence - 1]
        for label in (item.subject, item.target):
            if label not in subjects:
                subjects[label] = Subject(
                    id=f"node-{len(subjects) + 1}",
                    label=label,
                    glyph=lexicon.glyph(label) or "none",
                    ref=ref,
                )
        edge = Arrow(
            source=subjects[item.subject].id,
            target=subjects[item.target].id,
            label=item.verb,
            quote=quote,
            ref=ref,
        )
        if edge not in arrows:
            arrows.append(edge)
    if not arrows:
        raise ModelError("The local reader did not identify a supported relationship.")
    if len(subjects) > 8:
        raise ModelError("The local reader returned more than eight subjects.")
    return Plan(
        title="Relationships in the source",
        title_ref=arrows[0].ref,
        subjects=list(subjects.values()),
        relations=arrows,
    )
