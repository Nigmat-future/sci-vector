"""Extract short, explicit statements. Keep the original sentence on every edge."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from harness.spec import Component, FigureSpec, Relation
from semantics import lexicon

from .claims import read, wording
from .language import (
    ASSOCIATION,
    CHINESE,
    CONTRAST,
    HEDGE,
    NEGATED,
    SENTENCE,
    fold,
    sign,
)
from .mining import SUFFIX, english_phrases
from .mining_zh import chinese_phrases
from .names import Names
from .plan import Method, passages
from .selection import complete_sentences

_SKIP = re.compile(
    r"\b(?:whether|if|unless|unlike|except|neither|nor|aimed?|hypothes\w*|"
    r"predicted|examine\w*|investigat\w*|tested|reported|postulated|would|"
    r"appears?|unclear|unknown|no longer|proposed|failed|instead|whereas|but|"
    r"respectively|although|rather than|only|inconsistent|independent of|unconfirmed|"
    r"unproven|appeared|presumed|suspected|contested|questionable|perhaps|will)\b",
    re.IGNORECASE,
)
_METHOD = re.compile(
    r"\b(?:mass spectrometry|flow cytometry|(?:quantitative |real-time )?PCR|qRT-PCR|"
    r"immunohistochemistry|immunoblotting|western blot(?:ting)?|confocal microscopy|"
    r"electron microscopy|fluorescence microscopy|RNA sequencing|RNA-seq|ELISA|"
    r"transwell assays?|colony formation assays?|centrifugation)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Statement:
    left: str
    verb: str
    right: str
    ref: str
    quote: str


def _phrases(text: str, names: Names):
    if CHINESE.search(text):
        yield from chinese_phrases(text)
        return
    for left, verb, right in english_phrases(names.short(fold(text)), names):
        readings = read(text, names, left, right)
        if readings:
            r = readings[0]
            if (
                r.forward
                and r.kind in ("acts", "affects")
                and not r.negated
                and not r.hedge
            ):
                yield left, verb, right


def _statements(table: dict[str, str], names: Names):
    for ref, text in table.items():
        for quote in complete_sentences(text):
            if len(quote) > 600 or any(
                x.search(quote) for x in (HEDGE, NEGATED, ASSOCIATION, CONTRAST, _SKIP)
            ):
                continue
            # A semicolon limits the grammar but must not truncate the quotation.
            for clause in SENTENCE.split(quote):
                for left, verb, right in _phrases(clause.strip(), names):
                    if left != right:
                        yield Statement(left, verb, right, ref, quote)


def _polarity(verb: str) -> int:
    if CHINESE.search(verb):
        return {"up": 1, "down": -1}.get(sign(verb.partition("（")[0]), 0)
    return wording(verb).sign


def _select(statements) -> list[Statement]:
    edges: dict[tuple[str, str], Statement] = {}
    conflicting = set()
    for s in statements:
        key = s.left, s.right
        previous = edges.setdefault(key, s)
        if _polarity(previous.verb) * _polarity(s.verb) < 0:
            conflicting.add(key)
    for key in conflicting:
        del edges[key]
    # Prefer showing the intermediate step over drawing a redundant shortcut.
    result, labels = set(), set()
    # When space is tight, show a signed result before a generic "affects".
    for a, b in sorted(edges, key=lambda key: _polarity(edges[key].verb) == 0):
        if any((a, k) in edges and (k, b) in edges for k, _ in edges):
            continue
        if len(labels | {a, b}) <= 8:
            labels.update((a, b))
            result.add((a, b))
        if len(result) == 7:
            break
    return [s for key, s in edges.items() if key in result]


def _glyph(label: str, names: Names) -> str:
    base = SUFFIX.sub("", label)
    return lexicon.glyph(base) or lexicon.glyph(names.long.get(base, "")) or "none"


def workflow_items(table: dict[str, str]) -> list[Method]:
    """List named methods without inferring a sequence of experiments."""
    found = {}
    for ref, text in table.items():
        for m in _METHOD.finditer(text):
            label = m[0]
            # Keep mass spectrometry as text until the library has the instrument.
            glyph = (
                "none"
                if label.lower() == "mass spectrometry"
                else lexicon.glyph(label) or "none"
            )
            found.setdefault(label.lower(), Method(label=label, ref=ref, glyph=glyph))
            if len(found) == 4:
                return list(found.values())
    return list(found.values())


def mechanism(source: dict[str, Any]) -> FigureSpec | None:
    """Return no plan when the text does not state an interpretable relation."""
    from .review import audit

    table = passages(source)
    names = Names(table.values())
    chosen = _select(_statements(table, names))
    if not chosen:
        return None
    nodes, edges = {}, []
    for claim in chosen:
        for label in (claim.left, claim.right):
            if label not in nodes:
                glyph = _glyph(label, names)
                nodes[label] = Component(
                    id=f"node-{len(nodes) + 1}",
                    label=label,
                    ref=claim.ref,
                    glyph=glyph,
                    glyph_angle=(len(nodes) * 67) % 150 if glyph == "globule" else 0,
                )
        edges.append(
            Relation(
                source=nodes[claim.left].id,
                target=nodes[claim.right].id,
                label=claim.verb,
                ref=claim.ref,
                quote=claim.quote,
            )
        )
    # A compact heading names two subjects without asserting another relation.
    zh = CHINESE.search(chosen[0].quote)
    headline = (
        f"{chosen[0].left} 与 {chosen[0].right}"
        if zh
        else f"{chosen[0].left} and {chosen[0].right}"
    )
    spec = FigureSpec(
        title=headline,
        title_ref=chosen[0].ref,
        kicker="文稿草图  /  需人工核对" if zh else "MANUSCRIPT DRAFT FOR REVIEW",
        footer="请结合原文复核每条关系。图形仅为示意。"
        if zh
        else "Schematic. Check each relation against the cited text.",
        reading_direction="left-to-right",
        aspect_ratio=16 / 9,
        components=list(nodes.values()),
        relations=edges,
    )
    # The conservative draft must not silently publish a disputed arrow.
    flagged = {
        i["id"] for i in audit(spec, source)["issues"] if i["severity"] == "high"
    }
    kept = [
        e
        for i, e in enumerate(edges, 1)
        if {f"edge-{i}", e.source, e.target}.isdisjoint(flagged)
    ]
    if not kept:
        return None
    if "heading" in flagged or kept[0] is not edges[0]:
        spec.title = "原文所述关系" if zh else "Relations in the source"
        spec.title_ref = kept[0].ref
    ids = {key for edge in kept for key in (edge.source, edge.target)}
    spec.components = [c for c in spec.components if c.id in ids]
    spec.relations = kept
    return spec
