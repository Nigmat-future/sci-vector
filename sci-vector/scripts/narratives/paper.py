"""Extract short, explicit statements. Keep the original sentence on every edge."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from harness.spec import Component, FigureSpec, Relation
from semantics import lexicon

from .claims import predicates, read, wording
from .language import ASSOCIATION, CONTRAST, HEDGE, NEGATED, SENTENCE, fold
from .names import Names
from .plan import Method, passages

_SKIP = re.compile(
    r"\b(?:whether|if|unless|unlike|except|neither|nor|aimed?|hypothes\w*|"
    r"predicted|examine\w*|investigat\w*|tested|reported|postulated|would|"
    r"appears?|unclear|unknown|no longer|proposed|failed|instead|whereas|but)\b",
    re.IGNORECASE,
)
_LEAD = re.compile(
    r"^(?:(?:abstract|results?|conclusions?|findings)[:.]\s*|"
    r"(?:mechanistically|here|in conclusion|in summary|collectively|thus|furthermore|"
    r"taken together|importantly|interestingly|moreover),\s*|"
    r"(?:we|our (?:results|data|findings)) (?:found|show(?:ed)?|demonstrate[ds]?|reveal[eds]*) that )+",
    re.IGNORECASE,
)
_ID = re.compile(
    r"(?:[A-Z][A-Z0-9-]{1,14}|[A-Za-zα-ω][\wα-ω-]{0,14}\d[\wα-ω-]{0,6}|[a-z][A-Z]{2,8}|[A-Z])"
)
_SUFFIX = re.compile(
    r" (?:expression|uptake|progression|activation|signaling|signalling|release|"
    r"proliferation|secretion|growth|migration|production|phosphorylation|"
    r"knockdown|suppression|blockade|overexpression|deficiency|loss|activity)$",
    re.IGNORECASE,
)
_INHIBITOR = re.compile(
    r"\b([A-Za-z][\w-]{1,15}) inhibitor,? ([A-Z][\w-]{1,20}(?: \d{1,3})?)(?=[ ,.]|$)"
)
_ACT = re.compile(
    r"activat|inhibit|suppress|repress|promot|enhanc|induc|facilitat|stimulat|"
    r"up[- ]?regulat|down[- ]?regulat|increas|decreas|reduc|block|impair|attenuat|"
    r"driv|caus|mediat|regulat|secret|releas|trigger|results? in|leads? to|led to|resulted in",
    re.IGNORECASE,
)
_METHOD = re.compile(
    r"\b(?:mass spectrometry|flow cytometry|(?:quantitative |real-time )?PCR|qRT-PCR|"
    r"immunohistochemistry|immunoblotting|western blot(?:ting)?|confocal microscopy|"
    r"electron microscopy|fluorescence microscopy|RNA sequencing|RNA-seq|ELISA|"
    r"transwell assays?|colony formation assays?|centrifugation)\b",
    re.IGNORECASE,
)
_PASSIVE = re.compile(r" (?:is|are|was|were)(?: \w+ly)?$", re.IGNORECASE)


@dataclass(frozen=True)
class Statement:
    left: str
    verb: str
    right: str
    ref: str
    quote: str


def _subject(phrase: str, names: Names) -> str:
    """Match the whole noun phrase so that, for example, loss of X never becomes X."""
    label = re.sub(r"^(?:[Tt]he|[Aa]n?) ", "", phrase.strip())
    if not label or len(label) > 46:
        return ""
    base = _SUFFIX.sub("", label)
    if (
        base in names.long
        or _ID.fullmatch(base)
        or lexicon.concept(base)
        or lexicon.concept(label)
    ):
        return label
    return ""


def _phrases(text: str, names: Names):
    """Simple active and passive clauses, including an explicitly stated purpose."""
    for match in _INHIBITOR.finditer(text):
        if target := _subject(match[1], names):
            yield match[2], "inhibits", target
    clause = _LEAD.sub("", text).rstrip(".")
    # Preserve a purpose clause only for an explicitly raised expression or uptake.
    clause = re.split(r", thereby\b", clause, maxsplit=1, flags=re.IGNORECASE)[0]
    verbs = [v for v in predicates(clause) if _ACT.match(v.word)]
    if not verbs or len(verbs) > 2:
        return
    v = verbs[0]
    head = clause[: v.start].strip()
    tail = clause[v.end :].strip()
    if _PASSIVE.search(head) and v.participle and tail.startswith("by "):
        left = _subject(tail[3:], names)
        right = _subject(_PASSIVE.sub("", head), names)
        if left and right:
            # Keep the source verb in the active past tense.
            word = {"driven": "drove"}.get(v.word, v.word)
            yield left, word, right
        return
    if v.word.endswith("ing"):
        return
    left = _subject(re.sub(r" (?:directly|significantly|strongly)$", "", head), names)
    if not left:
        return
    if len(verbs) == 2:
        second = verbs[1]
        mid = clause[v.end : second.start].strip()
        if v.sign != 1 or not mid.endswith((" expression to", " uptake to")):
            return
        middle = _subject(mid[:-3], names)
        right = _subject(clause[second.end :], names)
        if middle and right and second.sign == 1:
            yield left, v.word, middle
            yield middle, "to " + second.word, right
    elif right := _subject(tail, names):
        yield left, v.word, right


def _statements(table: dict[str, str], names: Names):
    for ref, text in table.items():
        for quote in SENTENCE.split(text):
            quote = quote.strip()
            if (
                not quote
                or len(quote) > 600
                or any(
                    x.search(quote)
                    for x in (HEDGE, NEGATED, ASSOCIATION, CONTRAST, _SKIP)
                )
            ):
                continue
            for left, verb, right in _phrases(names.short(fold(quote)), names):
                if left == right:
                    continue
                readings = read(quote, names, left, right)
                if not readings:
                    continue
                r = readings[0]
                if (
                    r.forward
                    and r.kind in ("acts", "affects")
                    and not r.negated
                    and not r.hedge
                ):
                    yield Statement(left, verb, right, ref, quote)


def _select(statements) -> list[Statement]:
    edges: dict[tuple[str, str], Statement] = {}
    conflicting = set()
    for s in statements:
        key = s.left, s.right
        previous = edges.setdefault(key, s)
        if wording(previous.verb).sign * wording(s.verb).sign < 0:
            conflicting.add(key)
    for key in conflicting:
        del edges[key]
    # Prefer showing the intermediate step over drawing a redundant shortcut.
    result, labels = [], set()
    for (a, b), s in edges.items():
        if any((a, k) in edges and (k, b) in edges for k, _ in edges):
            continue
        if len(labels | {a, b}) <= 8:
            labels.update((a, b))
            result.append(s)
        if len(result) == 7:
            break
    return result


def _glyph(label: str, names: Names) -> str:
    base = _SUFFIX.sub("", label)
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
    headline = f"{chosen[0].left} and {chosen[0].right}"
    spec = FigureSpec(
        title=headline,
        title_ref=chosen[0].ref,
        kicker="MANUSCRIPT DRAFT FOR REVIEW",
        footer="Schematic. Check each relation against the cited text.",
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
    ids = {key for edge in kept for key in (edge.source, edge.target)}
    spec.components = [c for c in spec.components if c.id in ids]
    spec.relations = kept
    return spec
