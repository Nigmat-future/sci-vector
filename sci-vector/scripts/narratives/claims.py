"""Read what one English sentence says about two named subjects.

The reader returns direction, sign, hedging and negation for the closest pair
of names. It is a small set of constructions, not a parser. When none of them
fits, it says that it found no statement.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from functools import lru_cache

from .language import SENTENCE, fold
from .names import Mention, Names, lowers


def _verbs(words: str) -> str:
    """Inflect regular verbs: activate, activates, activated, activating."""
    out = []
    for w in words.split():
        stem = re.escape(w).replace(r"\-", "[- ]?")
        if w.endswith("e"):
            out.append(stem[:-1] + "(?:e|es|ed|ing)")
        elif w.endswith("y") and w[-2] not in "aeiou":
            out.append(stem[:-1] + "(?:y|ies|ied|ying)")
        else:
            out.append(stem + "(?:e?s|ed|ing)?")
    return "|".join(out)


_RAISES = (
    r"positively (?:regulat|control|modulat)\w*|positive regulators? of|activators? of|inducers? of|"
    + _verbs(
        "activate induce promote enhance stimulate up-regulate increase boost elevate facilitate "
        "accelerate augment potentiate amplify strengthen raise support sustain maintain preserve improve enable "
        "trigger cause exacerbate aggravate worsen evoke elicit generate produce confer drive foster favor favour "
        "intensify stabilize stabilise recruit upregulate help extend expand prolong lengthen widen speed"
    )
    + r"|driven|drove|leads? to|led to|leading to|results? in|resulted in|resulting in|"
    r"contribut(?:e|es|ed|ing) (?:\w+ly )?to|gives? rise to|gave rise to|protects?(?! against)|"
    r"(?:required|needed|necessary|essential|critical|crucial|indispensable|important|vital|key|responsible|sufficient) "
    r"(?:for|to|in)"
)
_RESTORES = _verbs("rescue restore recover normalize normalise")
_LOWERS = (
    r"negatively (?:regulat|control|modulat)\w*|negative regulators? of|inhibitors? of|suppressors? of|"
    + _verbs(
        "inhibit inactivate block suppress repress reduce decrease attenuate down-regulate lower impair hamper "
        "compromise abolish abrogate blunt diminish prevent limit disrupt ameliorate alleviate mitigate antagonize "
        "antagonise counteract oppose reverse weaken silence eliminate deplete degrade delay slow restrict curb "
        "dampen hinder restrain destabilize destabilise arrest shorten relieve"
    )
    + r"|protect(?:s|ed|ing)? against|interfer(?:e|es|ed|ing) with"
)
_AFFECTS = (
    _verbs(
        "regulate modulate control affect influence alter govern impact shape determine coordinate change target "
        "cleave encode express secrete release convert catalyze catalyse ubiquitinate hydrolyze enter"
    )
    + r"|[^\W_]+ylat(?:e|es|ed|ing)|acts? on|acted on|involved in|implicated in|participat(?:e|es|ed|ing) in|roles? (?:\w+ )?(?:in|for)|"
    r"regulators? of|effects? (?:up)?on|influence on|upstream of"
)
_NEEDS = (
    r"requires?|required(?! for| to| in)|requiring|needs?|depend(?:s|ed|ing|ent)? (?:up)?on|reli(?:es|ed) on|"
    r"results? from|resulted from|resulting from|stem(?:s|med) from|aris(?:e|es|ing) from|due to|"
    r"downstream of|targets? of|effectors? of|substrates? of"
)
_LINKED = (
    r"associat(?:e|es|ed|ing) (?:\w+ly )?with|associations?|(?:\w+ly )?correlat(?:e|es|ed|ing|ions?)(?: with| between)?|"
    r"link(?:s|ed)? (?:to|with)|related to|accompanied by|coincid(?:e|es|ed|ing) with|relationships?|"
    r"co[- ]?occur\w*|covar\w+|in parallel with|concomitant with|predict(?:s|ed|ive)?(?: of)?"
)
_BINDS = (
    r"binds?(?: to)?|binding(?: to)?|bound(?: directly)?(?: to)?|interact(?:s|ed|ing)? (?:\w+ly )?with|interactions?|"
    r"co[- ]?locali[sz](?:e|es|ed|ing|ation)(?: with)?|complex(?:es)? with"
)
_COMPARES = r"compared (?:to|with)|relative to|versus|vs\.?|than"
_STATE_UP = r"higher|larger|greater|elevated|stronger|more|faster|longer|wider|rose|rises|grew|accumulat(?:e|es|ed)|enriched"
_STATE_DOWN = r"lower|smaller|less|fewer|weaker|shorter|slower|narrower|poorer|worse|fell|dropped|declined|declines|lost"
_SHOWS = r"show(?:s|ed|n|ing)?|exhibit(?:s|ed|ing)?|display(?:s|ed|ing)?|has|had|have|maintain(?:s|ed)?"

_RULES = [
    ("acts", 1, _RESTORES, "restores"),
    ("needs", 1, _NEEDS, ""),
    ("acts", -1, _LOWERS, ""),
    ("acts", 1, _RAISES, ""),
    ("affects", 0, _verbs("mediate"), "mediates"),
    ("affects", 0, _AFFECTS, ""),
    ("linked", 0, _LINKED, ""),
    ("binds", 0, _BINDS, ""),
    ("compared", 0, _COMPARES, ""),
    ("state", 1, _STATE_UP, ""),
    ("state", -1, _STATE_DOWN, ""),
    ("shows", 1, _SHOWS, ""),
]
_PREDICATE = re.compile(
    "|".join(
        rf"(?P<r{i}>(?<![^\W_])(?:{body})(?![^\W_]))"
        for i, (_, _, body, _) in enumerate(_RULES)
    ),
    re.IGNORECASE,
)
_CITATION = re.compile(
    r"\[[\d,\s-]+\]|\((?:[^()]*?(?:Fig(?:s|ure|ures)?\b|Tables?\b|Movie|Supplement|et al|(?:19|20)\d\d|[pPnr]\s*[<=>])[^()]*)\)"
)
_BREAK = re.compile(
    r"[;:](?!\d)|,(?!\d)|(?<![^\W_])(?:but|while|whereas|although|though|however|which)(?![^\W_])",
    re.IGNORECASE,
)
_AFTER_BREAK = re.compile(
    _BREAK.pattern + r"|(?<![^\W_])(?:and|or|without|suggesting|indicating)(?![^\W_])",
    re.IGNORECASE,
)
_STRONG = re.compile(
    r"(?<![^\W_])(?:may|might|could|would|possibl[ey]|possibility|presumabl[ey]|putative|propos\w*|seems?|appears?|appeared|"
    r"suggest\w*|hypothes\w*|speculat\w*|predicted|tentative\w*|uncertain\w*|inconclusive|unclear|unknown|"
    r"whether|perhaps|likely|unproven)(?![^\W_])|\?",
    re.IGNORECASE,
)
# Calcineurin is CaN.
_WEAK = re.compile(
    r"(?<![^\W_])(?:(?-i:[Cc]an)|potential(?:ly)?)(?![^\W_])", re.IGNORECASE
)
# A reported doubt covers the whole statement after "that", past any comma.
_REPORTED = re.compile(
    r"(?<![^\W_])(?:suggest\w*|hypothes\w*|speculat\w*|propos\w*|possib\w*|likely|unclear|unknown|uncertain|presum\w*|"
    r"test|examine|determine|investigate|ask)(?![^\W_])[^;]*?(?<![^\W_])(?:that|whether|how|if)(?![^\W_])",
    re.IGNORECASE,
)
_NOT = re.compile(
    r"(?<![^\W_])(?:not(?! only)|no(?! longer)|neither|nor|never|without|failed to|fails? to|cannot|unable to|unaffected|"
    r"unchanged|unaltered|irrespective of|independent(?:ly)? of|\w+n't)(?![^\W_])",
    re.IGNORECASE,
)
_BY = re.compile(r"^(?:\W*[^\W_]+){0,4}?\W*(?<![^\W_])by(?![^\W_])", re.IGNORECASE)
_THROUGH = re.compile(
    r"(?:via|through|by|using|by means of)\W+(?:(?:the|a|an|its|their)\W+)?$",
    re.IGNORECASE,
)
_WITHIN = re.compile(
    r"(?<![^\W_])(?:in|with|by|under|within|during|through|via|for|of|from)\W+(?:[^\W_][\w-]*\W+){0,2}$",
    re.IGNORECASE,
)
_BETWEEN = re.compile(
    r"(correlations?|relationships?|associations?|links?|interactions?|binding)\s+(?:\w+\s+)?between\W+(?:the\W+)?$",
    re.IGNORECASE,
)
_UNLIKE = re.compile(
    r"(?:unlike|in contrast to|rather than|instead of|but not|except(?: for)?)\W+(?:the\W+)?$",
    re.IGNORECASE,
)
# Words that may stand between a conjunction and a verb that keeps its subject.
_CARRIED = re.compile(
    r"(?:\W|(?<![^\W_])(?:\w+ly|which|that|who|and|or|to|by|not|did|does|do|was|were|is|are|be|been|has|have|had|could|can|"
    r"may|might|will|would|also|then|thus|thereby|hence|further|in|turn|even|both|either|its|the|a|an|even)(?![^\W_]))*",
    re.IGNORECASE,
)
_JOINT = re.compile(
    r"[,;]|(?<![^\W_])(?:and|but|while|whereas|although|however|which)(?![^\W_])",
    re.IGNORECASE,
)
_BE = re.compile(
    r"(?<![^\W_])(?:was|were|is|are|been|being|be)(?:\W+(?:\w+ly|also|not|then|further))*\W*$",
    re.IGNORECASE,
)
_SO = re.compile(
    r"(?:^|\W)(?:to|thereby|thus|hence|therefore)\W+(?:\w+ly\W+)?$", re.IGNORECASE
)
_ABLE = re.compile(
    r"(?:ability|abilities|capacity|capability|potential|failure)\W[^,;]*(?<![^\W_])to\W+(?:\w+ly\W+)?$",
    re.IGNORECASE,
)
_AGENT = re.compile(
    r"(?:inhibitor|antagonist|blocker|suppressor|activator|agonist)s?(?![^\W_])",
    re.IGNORECASE,
)
_APPOSED = re.compile(
    r"[\s,(]*(?:which\s+)?(?:(?:is|was|are|were|as)\s+)?(?:(?:an?|the)\s+)?(?:[^\W_]+\s+){0,2}$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Predicate:
    start: int
    end: int
    kind: str
    sign: int
    word: str
    rule: str = ""

    @property
    def participle(self) -> bool:
        return bool(
            re.search(r"(?:ed|driven|bound|lost)$", self.word.split()[0], re.IGNORECASE)
        )


@lru_cache(maxsize=4096)
def predicates(text: str) -> tuple[Predicate, ...]:
    found = []
    for m in _PREDICATE.finditer(text):
        kind, sign, _, rule = _RULES[int(m.lastgroup[1:])]
        found.append(Predicate(m.start(), m.end(), kind, sign, m[0], rule))
    return tuple(found)


@dataclass(frozen=True)
class Reading:
    """What a sentence says. `forward` is None when it states no direction."""

    kind: str  # acts, affects, linked, binds, compared or "" for no statement
    forward: bool | None
    sign: int  # effect of more of the left subject on the right one, 0 if unsigned
    verb_sign: int
    left: int  # what the sentence did to each subject: -1, 0 or 1
    right: int
    hedge: str = ""  # strong, weak or ""
    negated: bool = False
    clipped: bool = False
    distance: int = 0
    span: tuple[int, int] = (0, 0)
    restored: bool = False  # "rescued the loss of B" is good news for B


def quiet(text: str) -> str:
    """Blank out citations and statistics, keeping every position."""
    text = _CITATION.sub(lambda m: " " * len(m[0]), fold(text))
    text = re.sub(
        r"(?:with or without|with and without)",
        lambda m: "with" + " " * (len(m[0]) - 4),
        text,
    )
    return re.sub(r"not only", lambda m: " " * len(m[0]), text, flags=re.IGNORECASE)


def _last(
    items,
    kinds=("acts", "needs", "affects", "linked", "binds", "compared", "state", "shows"),
):
    return next((p for p in reversed(items) if p.kind in kinds), None)


def _governor(text: str, first: Mention) -> int:
    """The sign of the verb that has the first name as its object, or 0."""
    lead = text[max(0, first.start - 120) : first.start]
    verb = _last([p for p in predicates(lead) if p.kind == "acts"])
    if (
        verb
        and not _BREAK.search(lead, verb.end)
        and len(re.findall(r"[^\W_]+", lead[verb.end :])) <= 4
    ):
        return verb.sign
    return 0


def _new_subject(gap: str, verb: Predicate) -> bool:
    """Whether "X rose and Z reduced" gives the last verb a subject of its own."""
    joints = [m for m in _JOINT.finditer(gap, 0, verb.start)]
    if not joints:
        return False
    head, tail = gap[: joints[-1].start()], gap[joints[-1].end() : verb.start]
    stated = predicates(head) or re.search(
        r"(?<![^\W_])(?:was|were|is|are|had|has|did)(?![^\W_])", head
    )
    return bool(stated) and not _CARRIED.fullmatch(tail)


@dataclass(frozen=True)
class Link:
    """Which of two names acts, and with what verb. `at` is the verb's place in the gap."""

    kind: str = ""
    forward: bool | None = None
    sign: int = 0
    rule: str = ""
    at: int = 0


def _relate(text: str, first: Mention, second: Mention) -> Link:
    """Read the closest construction that joins two names in a sentence."""
    gap = text[first.end : second.start]
    lead = text[max(0, first.start - 60) : first.start]
    # In "linked to stress-induced B" the compound belongs to B, not to the verb.
    preds = [p for p in predicates(gap) if p.start < 2 or gap[p.start - 1] != "-"]
    last = _last([p for p in preds if p.kind not in ("state", "shows")])
    if (m := _BETWEEN.search(lead)) and re.fullmatch(
        r"\W*(?:[^\W_]+\W+){0,3}(?:and|with)\W+(?:the\W+)?", gap, re.IGNORECASE
    ):
        return Link("binds" if m[1].lower()[:4] in ("inte", "bind") else "linked", True)
    # "B was inhibited by A".
    for passive in reversed(preds):
        if passive.participle and _BY.match(gap[passive.end :]):
            # "B is inhibited by A and promotes C": the agent of the first
            # predicate does not reverse the later one.
            # In "A encoded by B blocks C" the participle describes A as well.
            if (
                last
                and last.start > passive.end
                and (
                    _JOINT.search(gap, passive.end, last.start)
                    or not _BE.search(gap[: passive.start])
                    and re.search(r"[^s]s$", last.word)
                )
            ):
                continue
            return Link(
                "acts" if passive.kind == "needs" else passive.kind,
                False,
                passive.sign,
                passive.rule,
                passive.start,
            )
    # "inhibition of B by A", and "phosphorylation of B by A", which has no sign.
    if not last and re.fullmatch(
        r"\W*(?:[^\W_]+\W+){0,3}by\W+(?:(?:the|a|an)\W+)?", gap
    ):
        verb = _governor(text, first)
        return (
            Link("acts", False, verb or 1)
            if first.change or verb
            else Link("affects", False)
        )
    # "the CLTA inhibitor Pitstop 2" and "Pitstop 2, an inhibitor of CLTA".
    if (
        first.change
        and _AGENT.search(text[first.core[1] : first.end])
        and re.fullmatch(r"[\s,(]*", gap)
    ):
        return Link("acts", False, 1)
    if (
        second.change
        and _AGENT.search(text[second.start : second.core[0]])
        and _APPOSED.fullmatch(gap)
    ):
        return Link("acts", True, 1)
    # "B was reduced when A was lost", "B is reduced in A mutants", "B after A".
    where = _WITHIN.search(gap)
    # The "in" of "resulted in lower B" belongs to the verb.
    owned = where and any(p.end > where.start() for p in preds)
    if (
        second.condition
        or (second.change and where and not owned)
        or re.search(r"\btreated with\s+$", gap, re.IGNORECASE)
    ):
        effect = next((p for p in preds if p.kind in ("acts", "state")), None)
        if effect:
            return Link("acts", False, effect.sign, effect.rule, effect.start)
        if verb := _governor(text, first) or (1 if first.change else 0):
            return Link("acts", False, verb)
    # "mediating B via A", and "raises B by blocking A".
    if not last and _THROUGH.search(gap) and len(gap) < 40:
        return Link("acts", False, _governor(text, first) or 1)
    if (
        last
        and last.kind == "acts"
        and re.search(r"\b(?:by|via|through)\W+$", gap[: last.start])
        and last.word.endswith("ing")
        and (verb := _governor(text, first))
        and len(gap[: last.start].split()) <= 3
    ):
        return Link("acts", False, verb * last.sign, "", last.start)
    # "After A, B was reduced".
    if (
        (first.condition or (first.change and _WITHIN.search(lead)))
        and "," in gap
        and not last
    ):
        after = [
            p
            for p in predicates(text[second.end : second.end + 90])
            if p.kind in ("acts", "state")
        ]
        if after:
            return Link("acts", True, after[0].sign, after[0].rule)
        if second.change:
            return Link("acts", True, 1)
    if last:
        if _new_subject(gap, last):
            return Link()
        if last.kind == "needs":
            return Link("acts", False, 1, "", last.start)
        if (
            last.kind in ("acts", "affects")
            and " " not in last.word
            and last.participle
            and _BE.search(gap[: last.start])
        ):
            return Link()  # "B was raised in A" names no agent.
        sign = last.sign
        earlier = _last([p for p in preds if p.kind == "acts" and p.end <= last.start])
        if last.kind == "acts":
            so = _SO.search(gap[: last.start]) or re.match(
                r"(?:leading|resulting)", last.word
            )
            if earlier and (
                _ABLE.search(gap[: last.start])
                or re.search(r"which\W+(?:\w+\W+){0,3}$", gap[: last.start])
            ):
                sign *= earlier.sign
            elif so and not earlier and (verb := _governor(text, first)):
                sign *= verb  # "X blocks A, thereby raising B": less A, more B.
        return Link(last.kind, True, sign, last.rule, last.start)
    if second.change and _last(preds, ("shows", "state")):
        return Link("acts", True, 1)
    return Link()


def _scope(text: str, first: Mention, second: Mention) -> tuple[int, int]:
    """The clause around both names, up to the next comma or conjunction."""
    start = 0
    for m in _BREAK.finditer(text, 0, first.start):
        start = m.end()
    stop = _AFTER_BREAK.search(text, second.end)
    return start, stop.start() if stop else len(text)


def _blank(text: str, *mentions: Mention) -> str:
    for m in mentions:
        text = text[: m.start] + "\x01" * (m.end - m.start) + text[m.end :]
    return text


def _coordinated_verb(text: str, first: Mention, second: Mention) -> Mention:
    """In "X reduced A and increased B", increased is a verb, not part of B."""
    if not second.change or second.start == second.core[0]:
        return second
    prefix = text[second.start : second.core[0]].strip()
    verbs = predicates(prefix)
    if len(verbs) != 1 or not verbs[0].participle or verbs[0].word != prefix:
        return second
    gap = text[first.end : second.start]
    if not re.search(r"\b(?:and|but)\s+$", gap, re.IGNORECASE):
        return second
    # In "X led to reduced A and increased B", both changes are adjectives.
    previous = predicates(gap)
    if (
        len(previous) == 1
        and previous[0].kind in ("acts", "affects")
        and previous[0].participle
        and " " not in previous[0].word
        and _CARRIED.fullmatch(gap[: previous[0].start])
    ):
        return replace(second, start=second.core[0], change=0)
    return second


def read(
    sentence: str,
    names: Names,
    left: str,
    right: str,
    within: tuple[int, int] | None = None,
    others: Iterable[str] = (),
) -> list[Reading]:
    """Readings of one sentence, best first. `within` limits the names to a quotation.

    `others` are longer subjects of the same figure. "The B complex" is not B.
    """
    text = quiet(sentence)
    longer = [m.core for k in others for m in names.find(k, text)]

    def places(label: str) -> list[Mention]:
        found = names.find(label, text)
        own = [
            m
            for m in found
            if not any(
                a <= m.core[0] and m.core[1] <= b and b - a > m.core[1] - m.core[0]
                for a, b in longer
            )
        ]
        return own or found

    lefts, rights = places(left), places(right)
    if within:
        a, b = within
        lefts, rights = (
            [m for m in ms if a <= m.core[0] and m.core[1] <= b]
            for ms in (lefts, rights)
        )
    found = []
    for one in lefts:
        for two in rights:
            if one.core[0] < two.core[1] and two.core[0] < one.core[1]:
                continue
            swapped = one.core[0] > two.core[0]
            first, second = (two, one) if swapped else (one, two)
            if first.end > second.start:
                # "HMGB1-induced IL-18": a perturbation word sits between two names.
                first = replace(first, end=min(first.end, second.start))
                if first.end < first.core[1]:
                    continue
            if first.act[1]:
                first = replace(
                    first, start=first.act[0], change=(first.change or 1) * first.act[1]
                )
            second = _coordinated_verb(text, first, second)
            clean = _blank(text, first, second)
            link = _relate(text, first, second)
            kind, forward, verb = link.kind, link.forward, link.sign
            a, b = _scope(clean, first, second)
            # "did not change X but reduced B": the negation stays with X.
            for m in re.finditer(
                r"(?<![^\W_])(?:but|yet|whereas|while)(?![^\W_])",
                text[first.end : first.end + link.at],
            ):
                a = first.end + m.end()
            region = clean[a:b]
            reported = [m for m in _REPORTED.finditer(clean[: first.start])]
            doubt = bool(reported) and not re.search(
                r"[,;]\s*(?:but|while|whereas)", clean[reported[-1].end() : first.start]
            )
            strong = [m for m in _STRONG.finditer(region)]
            negations = [m for m in _NOT.finditer(region)]
            changed = {id(first): first.change or 1, id(second): second.change or 1}
            target = second if forward else first
            sign = verb * changed[id(first)] * changed[id(second)]
            if link.rule == "restores" and target.change:
                sign = abs(verb) * changed[id(second if target is first else first)]
            if link.rule == "mediates" and target.change:
                kind, sign = "acts", changed[id(first)] * changed[id(second)]
            outside = [m.start() + a for m in strong + negations] + (
                [reported[-1].start()] if doubt else []
            )
            found.append(
                Reading(
                    kind=kind,
                    forward=None if forward is None else forward != swapped,
                    sign=sign,
                    verb_sign=verb,
                    left=(second if swapped else first).change,
                    right=(first if swapped else second).change,
                    hedge="strong"
                    if strong or doubt
                    else "weak"
                    if _WEAK.search(region)
                    else "",
                    negated=bool(negations)
                    or bool(
                        _UNLIKE.search(text[max(0, first.start - 40) : first.start])
                    ),
                    clipped=bool(within)
                    and any(not within[0] <= p < within[1] for p in outside),
                    distance=second.start - first.end,
                    span=(first.start, second.end),
                    restored=link.rule == "restores" and target.change < 0,
                )
            )
    return sorted(
        found, key=lambda r: (not r.kind, r.kind in ("compared", "binds"), r.distance)
    )


@dataclass(frozen=True)
class Wording:
    """What an arrow's own label claims."""

    kind: str
    sign: int
    hedged: bool
    negated: bool
    inverse: bool = False


def wording(label: str) -> Wording:
    text = re.sub(r"\breducing (?=agents?|conditions?)", "", fold(label))
    items = predicates(text)
    last = _last(
        items, ("acts", "needs", "affects", "linked", "binds", "compared")
    ) or _last(items)
    kind, sign, inverse = ("", 0, False)
    if last:
        kind, sign = last.kind, last.sign
        inverse = kind == "needs" or (
            last.participle and bool(_BY.match(text[last.end :]))
        )
        kind = {
            "needs": "acts",
            "state": "compared" if "than" in text else "acts",
            "shows": "",
        }.get(kind, kind)
        if kind == "compared":
            sign = 0
        # "leads to degradation of" lowers its object, as "degrades" does.
        elif kind == "acts" and lowers(text[last.end :]):
            sign = -sign
    return Wording(
        kind,
        sign,
        bool(_STRONG.search(text) or _WEAK.search(text)),
        bool(_NOT.search(text)),
        inverse,
    )


def sentences(
    text: str, within: tuple[int, int] | None = None
) -> list[tuple[int, int]]:
    """Sentence spans, limited to those that touch a quotation."""
    spans = SENTENCE.spans(text)
    return [s for s in spans if not within or (s[0] < within[1] and s[1] > within[0])]


def locate(quote: str, text: str) -> tuple[int, int] | None:
    """An indexed quotation must preserve every character, including units and dashes."""
    at = text.find(quote) if quote else -1
    return (at, at + len(quote)) if at >= 0 else None
