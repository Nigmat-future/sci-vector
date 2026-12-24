"""Choose intact evidence from a manuscript, keeping its original passage IDs."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from harness.sources import normalize

from .language import (
    ASSOCIATION,
    CAUSE,
    DOWN,
    FORWARD,
    INHIBITION,
    SENTENCE,
    UP,
    entries,
)

# A character budget alone does not bound JSON overhead for thousands of tiny rows.
MAX_PASSAGES = 96
_HEADING = re.compile(
    r"^(?:#+\s*)?(?:(?:\d+(?:\.\d+)*|[IVX]+|[一二三四五六七八九十]+)[.、) ]\s*)?"
    r"(?:\*\*|【|\[)?\s*(?:"
    r"(?P<abstract>abstract|summary|摘要)|"
    r"(?P<results>results?|findings|results? (?:and|&) discussion|结果(?:与讨论)?|研究结果)|"
    r"(?P<conclusion>conclusions?|concluding remarks|结论|总结)|"
    r"(?P<discussion>discussion(?: (?:and|&) conclusions?)?|讨论(?:与结论)?)|"
    r"(?P<methods>(?:materials (?:and|&) |experimental )?methods?|methodology|(?:材料与|研究)?方法)|"
    r"(?P<background>introduction|background|引言|前言|背景)|"
    r"(?P<end>references?|bibliography|literature cited|works cited|参考文献)|"
    r"(?P<credits>acknowledg(?:e)?ments?|funding|author contributions?|致谢))"
    r"(?:\*\*|】|\])?\s*(?:[.:：]\s*(?:\*\*)?(?P<body>.*)|#*)$",
    re.IGNORECASE,
)
_SUMMARY = re.compile(
    r"^(?:in (?:conclusion|summary)|taken together|综上)", re.IGNORECASE
)
_FINDING = re.compile(
    r"\b(?:we (?:found|show|observed|demonstrate)|regulat\w*|facilitat\w*|"
    r"impair\w*|binds?|phosphorylat\w*|mediates?)\b|结果表明|发现|证实",
    re.IGNORECASE,
)


def informative(text: str) -> bool:
    """A retrieval cue only. Negated and uncertain results matter too."""
    return any(
        p.search(text)
        for p in (_FINDING, UP, INHIBITION, DOWN, CAUSE, ASSOCIATION, FORWARD)
    )


def sentence_spans(text: str) -> Iterator[tuple[int, int]]:
    """Preserve semicolons. The clause reader splits there for a different purpose."""
    start = 0
    for _, stop in SENTENCE.spans(text):
        if text[stop : stop + 1] in (";", "；"):
            continue
        if sentence := text[start:stop].strip():
            at = text.index(sentence, start)
            yield at, at + len(sentence)
        start = stop


def complete_sentences(text: str) -> Iterator[str]:
    for start, stop in sentence_spans(text):
        yield text[start:stop]


def own_text(rows: dict[str, dict[str, str]]) -> Iterator[str]:
    """The study's own words. A title in its reference list may define a name otherwise."""
    for ref, row in rows.items():
        if ref == "idea" and len(rows) > 1:
            continue
        heading = _HEADING.fullmatch(row["text"].strip())
        if ref != "idea" and heading and heading["end"]:
            return
        yield row["text"]


@dataclass(frozen=True)
class Passage:
    ref: str
    text: str
    section: str
    index: int


def select(source: dict[str, Any], limit: int) -> list[Passage]:
    """Reserve space for distinct sections before filling the remaining budget."""
    rows = entries(source)
    section = "body"
    candidates = []
    for index, (ref, row) in enumerate(rows.items()):
        if ref == "idea" and len(rows) > 1:
            continue
        text = row["text"]
        if ref != "idea" and (heading := _HEADING.fullmatch(text.strip())):
            section = next(k for k, v in heading.groupdict().items() if v)
            if section == "end":
                break
            if not heading["body"]:
                continue
            text = heading["body"].strip()
            if not text:
                continue
        if section == "credits" or len(ref) > 32:
            continue
        # harness.read splits at 1,100 characters. An imported source index
        # may instead contain a whole chapter under one ID. Never stitch text.
        if len(text) > min(2_000, limit):
            options = (s for s in complete_sentences(text) if len(s) <= limit)
            text = min(
                options, key=lambda s: (not informative(s), len(s) > 600), default=""
            )
            if not text:
                continue
        topic = "conclusion" if _SUMMARY.match(text) else section
        if index == 0 and section == "body" and len(text) < 300:
            topic = "front"
        candidates.append(Passage(ref, text, topic, index))

    def priority(p: Passage):
        rank = {
            "front": 0,
            "conclusion": 1,
            "abstract": 2,
            "results": 3,
            "discussion": 4,
            "body": 5,
            "methods": 6,
            "background": 7,
        }[p.section]
        return rank >= 6, not informative(p.text), rank, p.index

    # Keep a representative result even when the abstract alone fills the
    # budget. Duplicates in a better section win over introductory repeats.
    seen, sections, ranked = set(), set(), []
    for p in sorted(candidates, key=priority):
        key = normalize(p.text)
        if key in seen:
            continue
        seen.add(key)
        reserve = p.section != "background" and p.section not in sections
        ranked.append((not reserve, p))
        sections.add(p.section)
    selected = []
    for _, p in sorted(ranked, key=lambda row: row[0]):
        if len(p.text) <= limit:
            selected.append(p)
            limit -= len(p.text)
            if len(selected) == MAX_PASSAGES:
                break
    if not selected:
        raise ValueError("No complete passage fits the paper limit.")
    return sorted(selected, key=lambda p: p.index)
