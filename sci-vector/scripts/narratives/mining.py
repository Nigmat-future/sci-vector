"""Conservative English noun phrases and finite clauses for the offline draft."""

from __future__ import annotations

import re

from semantics import lexicon

from .claims import predicates, quiet
from .language import MEASURED_CONTEXT
from .names import Names

_LEAD = re.compile(
    r"^(?:(?:abstract|results?|conclusions?|findings)[:.]\s*|"
    r"(?:mechanistically|here|in conclusion|in summary|in this study|collectively|thus|"
    r"furthermore|taken together|importantly|interestingly|moreover|notably|additionally|"
    r"subsequently|however|finally|in addition|conversely),?\s+|"
    r"(?:(?:we|(?:our|the|these) (?:results|data|findings)|this study) "
    r"(?:(?:also|further|here|have|has) )?(?:found|find|show(?:ed|s)?|demonstrate[ds]?|"
    r"reveal(?:ed|s)?|indicate[ds]?|observe[ds]?|confirm(?:ed|s)?|report(?:ed|s)?)|"
    r"we are the first to demonstrate|it (?:is|was) (?:shown|demonstrated|found)) that )+",
    re.IGNORECASE,
)
_ID = re.compile(
    r"(?:[A-Z]|(?=[\w/-]{2,25}$)(?=.*(?:[A-Z].*[A-Z]|\d))[A-Za-zα-ω][\w/-]*)"
)
# Require a noun head for unknown multiword names. Never salvage the last
# identifier of an unrecognised phrase ("failed removal of X" is not "X").
_HEAD = (
    r"expression|uptake|progression|activation|signall?ing|release|proliferation|secretion|"
    r"growth|migration|production|phosphorylation|transcription|translation|translocation|"
    r"activity|levels?|abundance|concentration|synthesis|accumulation|formation|transport|"
    r"development|function|regulation|degradation|responses?|resistance|susceptibility|"
    r"sensitivity|transmission|absorption|balance|ratio|stability|viability|survival|"
    r"differentiation|death|invasion|motility|apoptosis|autophagy|stress|injury|damage|"
    r"fibrosis|inflammation|atrophy|closure|opening|germination|elongation|senescence|"
    r"efficiency|yield|biomass|photosynthesis|permeability|dynamics|morphology|markers?|"
    r"length|height|width|mass|density|size|weight|area|content|pigmentation|flowering|"
    r"light|heat|cold|drought|salinity|rainfall|temperature|pressure|humidity|moisture|"
    r"evaporation|runoff|absorbance|fluorescence|intensity|conductivity|diffusion|"
    r"friction|roughness|stiffness|drag|torque|tension|strain|load|thickness|viscosity|"
    r"reflectance|visibility|gloss|smoke|abrasion|opacity|radiance|wavelength|velocity|"
    r"pathways?|receptors?|channels?|proteins?|enzymes?|genes?|complex|inflammasome|"
    r"cells?|tissues?|roots?|leaves|plants?|seeds?|seedlings?|metabolism|acid|metabolites?"
)
_CHANGE = (
    r"knock[- ]?(?:down|out)|silencing|depletion|deletion|deficiency|suppression|"
    r"blockade|inhibition|over[- ]?expression|(?:up|down)[- ]?regulation|induction|"
    r"restoration|activation|disruption|dysfunction|inactivation|treatment|removal|shRNA|siRNA"
)
SUFFIX = re.compile(rf" (?:{_HEAD}|{_CHANGE}|loss)$", re.IGNORECASE)
_PREFIX = re.compile(
    rf"^(?:(?:{_CHANGE}|expression|levels?|production|secretion|release|activity|"
    r"phosphorylation|modulation|regulation|transcription) of (?:the )?|"
    r"[\w/-]+-induced (?:increases?|decreases?|reductions?) (?:of|in) |"
    r"(?:silencing|depleting|inhibiting|blocking|knocking (?:out|down)|"
    r"over[- ]?expressing|(?:up|down)[- ]?regulating|deleting|removing|activating) )",
    re.IGNORECASE,
)
_NOUN = re.compile(rf"(?:[\w/-]+ ){{0,3}}(?:{_HEAD})", re.IGNORECASE)
_STOP = re.compile(
    r"\b(?:as|by|for|to|the|of|in|on|and|or|at|from|under|after|with|through|via|"
    r"that|which|was|were|are|is|this|these|our|its|such|other|their|those|both|"
    r"only|than|when|during|then|using|upon|following|caused|found|revealed|"
    r"showed|observed|known|how|loss|effect|aim|ability|study|analysis|levels?)\b",
    re.IGNORECASE,
)
_INHIBITOR = re.compile(
    r"\b([A-Za-z][\w-]{1,15}) inhibitor,? ([A-Z][\w-]{1,20}(?: \d{1,3})?)(?=[ ,.]|$)"
)
_ADV = (
    r"(?:(?:also|further|then|directly|significantly|strongly|markedly|greatly|"
    r"considerably|substantially|dramatically|consistently|robustly|potently|"
    r"effectively|notably|strikingly) )*"
)
_VOICE = re.compile(
    rf"(?<!\S)(?:(?P<be>is|are|was|were|ha[sd] been|have been) )?{_ADV}"
    r"(?P<modifier>partially |partly |indirectly |jointly |synergistically )?$",
    re.IGNORECASE,
)
_CONTEXT = re.compile(
    r"(?:in|within|under|during) (?:[\w-]+ ){0,5}[\w-]+", re.IGNORECASE
)
_JOIN = re.compile(r",?\s+and\s+|,\s+", re.IGNORECASE)


def _noun(text: str, names: Names) -> str:
    """Check the entire label, including any explicitly named intervention."""
    label = re.sub(r"^(?:[Tt]he|[Aa]n|a) ", "", text.strip())
    if not label or len(label) > 46:
        return ""
    core = _PREFIX.sub("", label, count=1)
    if not core:
        return ""
    base = SUFFIX.sub("", core)
    if (
        core in names.long
        or base in names.long
        or _ID.fullmatch(base)
        or lexicon.concept(base)
        or lexicon.concept(core)
        or re.fullmatch(
            r"[a-z]{3,}(?:ine|ol|ose|in|ate|ide|one|ase)", base, re.IGNORECASE
        )
    ):
        return label
    if _NOUN.fullmatch(core) and not _STOP.search(base) and not _verbs(base + " "):
        return label
    if re.fullmatch(
        r"(?:susceptibility|resistance|sensitivity|response) to [\w-]+",
        core,
        re.IGNORECASE,
    ):
        return label
    return ""


def _group(text: str, names: Names) -> str:
    """Keep a joint subject intact. A joint effect need not hold individually."""
    terms = _JOIN.split(text)
    if len(terms) == 1:
        return _noun(text, names)
    if len(text) <= 46 and all(_noun(t, names) for t in terms):
        return text
    return ""


def _objects(text: str, names: Names):
    parts = re.split(r",?\s+and\s+|,\s*", text, flags=re.IGNORECASE)
    labels = [_noun(p, names) for p in parts]
    if not all(labels):
        return
    if len(labels) > 1 and (
        re.match(
            r"(?:expression|secretion|activity|production|release|levels?|phosphorylation) of ",
            labels[0],
            re.IGNORECASE,
        )
        or (
            _ID.fullmatch(labels[0])
            and _ID.fullmatch(SUFFIX.sub("", labels[-1]))
            and SUFFIX.search(labels[-1])
        )
    ):
        # "A and B expression" and "expression of A and B" have a shared head.
        if len(text) <= 46:
            yield text
        return
    yield from labels


def _verbs(text: str):
    # Exclude compounds such as "stress-induced" and gerunds like "silencing X".
    return [
        v
        for v in predicates(text)
        if v.kind in ("acts", "affects")
        and not v.word.lower().endswith("ing")
        and not text[v.end :].lower().startswith((" of ", " in "))
        and (not v.start or text[v.start - 1] == " ")
        and text[v.end : v.end + 1] == " "
        and (
            " " not in v.word
            or re.match(
                r"(?:(?:positively|negatively) (?:regulat|modulat|control)|"
                r"(?:up|down) regulat|leads? to|led to|results? in|resulted in|contribut\w* to)",
                v.word,
                re.IGNORECASE,
            )
        )
    ]


def _conjuncts(text: str):
    """Split before another predicate, never between the names in a list."""
    start = 0
    verbs = _verbs(text)
    for m in _JOIN.finditer(text):
        if not any(start <= v.start < m.start() for v in verbs):
            continue
        following = next((v for v in verbs if v.start >= m.end()), None)
        if following and not _JOIN.search(text, m.end(), following.start):
            yield text[start : m.start()]
            start = m.end()
    yield text[start:]


def _context(text: str) -> bool:
    if MEASURED_CONTEXT.fullmatch(text):
        return True
    return bool(
        _CONTEXT.fullmatch(text)
        and not predicates(text)
        and not re.search(
            r"\b(?:order|contrast|addition|turn|part|fact|particular|case|response|spite|absence|presence|combination|which|that|or)\b",
            text,
            re.IGNORECASE,
        )
    )


def english_phrases(text: str, names: Names):
    """Propose triples. The evidence reader checks them against the original."""
    text = " ".join(quiet(text).split()).rstrip(".")
    for m in _INHIBITOR.finditer(text):
        if target := _noun(m[1], names):
            yield m[2], "inhibits", target
    clause = _LEAD.sub("", text)
    first, comma, rest = clause.partition(", ")
    condition = ""
    if comma and _context(first):
        condition, clause = first, _LEAD.sub("", rest)
    clause = re.split(
        r", (?:thereby|resulting in|leading to|promoting|indicating|establishing)\b",
        clause,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    # A trailing context can apply to all coordinated objects and verbs.
    end = re.search(
        r" ((?:in|within|under|during|after|at|for) [^,]+)$", clause, re.IGNORECASE
    )
    if end and not re.search(
        r"\bresult(?:s|ed)?$", clause[: end.start()], re.IGNORECASE
    ):
        # Do not salvage a preceding conjunct when the scope of a final
        # condition is unclear or another condition was already attached.
        if condition or not _context(end[1]):
            return
        if (
            MEASURED_CONTEXT.fullmatch(end[1])
            and len(_verbs(clause[: end.start()])) > 1
        ):
            return
        clause, condition = clause[: end.start()], end[1]
    carried = ""
    for part in _conjuncts(clause):
        verbs = _verbs(part)
        if not verbs or len(verbs) > 2:
            return
        v = verbs[0]
        head, tail = part[: v.start], part[v.end :].strip()
        voice = _VOICE.search(head)
        subject = head[: voice.start()].strip()
        if subject and carried and MEASURED_CONTEXT.fullmatch(condition):
            # Do not transfer a measurement window to a second independent clause.
            return
        left = _group(subject, names) if subject else carried
        if not left:
            return
        verb = (voice["modifier"] or "") + v.word
        if condition:
            verb += f" ({condition})"
        if len(verb) > 48:
            return
        carried = left
        if voice["be"]:
            if (
                v.participle
                and tail.lower().startswith("by ")
                and (agent := _group(tail[3:], names))
            ):
                yield agent, verb.replace("driven", "drove"), left
            continue
        if len(verbs) == 2:
            second = verbs[1]
            mid = part[v.end : second.start].strip()
            if v.sign == second.sign == 1 and mid.endswith(
                (" expression to", " uptake to")
            ):
                middle = _noun(mid[:-3], names)
                right = _noun(part[second.end :], names)
                if middle and right and not condition:
                    yield left, verb, middle
                    yield middle, "to " + second.word, right
            continue
        for right in _objects(tail, names):
            yield left, verb, right
