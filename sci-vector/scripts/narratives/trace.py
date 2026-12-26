"""Conservative, verbatim claim metadata. These checks cannot verify a result."""

from __future__ import annotations

import re

from .language import ASSOCIATION, CAUSE, HEDGE, NEGATED, sign
from .review import _amounts

# Deliberately retain complete qualifiers. Never infer a population or a unit.
_LEADING = re.compile(
    r"^(?:in|within|under|at|after|during|among|for|following|before|when|with) [^,;.!?]{1,90}(?=,)"
    r"|^在[^，。；]{1,70}(?=，)",
    re.IGNORECASE,
)
_TRAILING = re.compile(
    r"\b(?:in|within|under|after|at|among|during|before|for) [^,;!?]{1,90}(?=[,;!?]|\.?$)"
    r"|在[^。，；]{1,60}(?:时|后|前|下|中)",
    re.IGNORECASE,
)
_SAMPLE = re.compile(
    r"\b(?:human|mouse|mice|rats?|participants?|patients?|subjects?|samples?|"
    r"specimens?|plants?|leaves|seedlings?|panels?|plots?|cells?|cohorts?)\b"
    r"|样本|小鼠|大鼠|细胞|患者|参与者|植株|幼苗|样品",
    re.IGNORECASE,
)
_PASSIVE = re.compile(r"\b(?:was|were|is|are|been)\b.{1,50}\bby\b|被", re.IGNORECASE)


def _plain(text: str) -> str:
    return " ".join(text.casefold().split()).strip(". ")


def inspect_claim(
    quote: str, left: str, verb: str, right: str, context: str = ""
) -> dict:
    """Compare each assertion with one quote, not an entire paragraph."""
    conditions = list(
        dict.fromkeys(
            m.group(0).rstrip(". ")
            for rule in (_LEADING, _TRAILING)
            for m in rule.finditer(quote.strip())
        )
    )
    noun = f"{left} {verb} {right}"
    stated = _plain(noun + " " + context)
    risks = []
    if not quote:
        risks.append("Missing source quotation.")
    if not verb.strip():
        risks.append("Missing relation wording.")
    negated = bool(NEGATED.search(quote))
    if negated != bool(NEGATED.search(verb)):
        risks.append("Negation differs from the quoted claim.")
    if ASSOCIATION.search(quote):
        strength = "association"
        if not ASSOCIATION.search(verb):
            risks.append("An association cannot support a causal arrow.")
    elif HEDGE.search(quote):
        strength = "qualified"
        if not HEDGE.search(verb):
            risks.append("A qualification disappeared from the wording.")
    elif CAUSE.search(quote):
        strength = "causal wording"
    else:
        strength = "reported relation"
    amounts = list(dict.fromkeys((n, u) for n, u in _amounts(quote) if u))
    supplied = {(n, u) for n, u in _amounts(noun + " " + context) if u}
    if set(amounts) != supplied:
        risks.append("Match every value and unit to the source.")
    if any(_plain(c) not in stated for c in conditions):
        risks.append("Retain the quoted condition or add it to the evidence record.")
    if context and _plain(context) not in _plain(quote):
        risks.append("Additional context must be copied verbatim from the quote.")
    q = _plain(quote)
    a, b = q.find(_plain(left)), q.find(_plain(right))
    if (
        a >= 0
        and b >= 0
        and a != b
        and _plain(left) not in _plain(right)
        and _plain(right) not in _plain(left)
        and (a > b) != bool(_PASSIVE.search(quote[min(a, b) : max(a, b)]))
    ):
        risks.append("Direction appears reversed. Check both endpoints.")
    if {sign(verb), sign(quote)} == {"up", "down"}:
        risks.append("The stated effect differs from the source. Check its sign.")
    return {
        "conditions": conditions,
        "sample": list(dict.fromkeys(m.group(0) for m in _SAMPLE.finditer(quote))),
        "negated": negated,
        "strength": strength,
        "units": [{"value": n, "unit": u} for n, u in amounts],
        "risks": risks,
    }
