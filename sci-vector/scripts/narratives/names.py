"""Find a subject under any name the paper defines for it, and what was done to it.

"CAPG suppression", "suppressed CAPG" and "when CAPG was suppressed" all name
CAPG with less of it. The two parts are kept apart, so a sentence about losing
a protein cannot silently support an arrow from the protein itself.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from itertools import islice, pairwise, product

from .language import fold

_NEUTRAL = (
    "expressions?|proteins?|mrnas?|transcripts?|genes?|levels?|signall?ing|activity|pathways?|"
    "axis|abundance|amounts?|concentrations?|treatment|markers?"
)
_LESS_NOUN = (
    "knock[- ]?downs?|knock[- ]?outs?|kd|ko|silencing|depletion|deletion|deficiency|deficient|"
    "ablation|loss(?:[- ]of[- ]function)?|lack|absence|reductions?|decreases?|declines?|"
    "suppression|repression|inhibition|inhibitors?|inactivation|blockade|blockers?|antagonists?|"
    "down[- ]?regulation|degradation|attenuation|shrnas?|sirnas?|rnai|sgrna|mutants?|mutations?|null|"
    "neutrali[sz]ation|removal|withdrawal|impairment|disruption|dysfunction|targeting|interference|suppressors?"
)
_MORE_NOUN = (
    "over[- ]?expression|over[- ]?expressing|up[- ]?regulation|activation|activators?|agonists?|"
    "induction|increases?|elevations?|enhancement|accumulation|stimulation|restoration|gain"
)
_LESS_ADJ = (
    "low|lower|smaller|shorter|poor|poorer|worse|weaker|fewer|less|deficient|absent|defective|"
    "reduced|decreased|diminished|impaired|suppressed|silenced|inhibited|depleted|attenuated|"
    "down[- ]?regulated|compromised|blocked|inactivated|disrupted|lacking|devoid of|deficient in|depleted of"
)
_MORE_ADJ = (
    "high|higher|larger|greater|stronger|excess|excessive|active|longer|"
    "increased|elevated|enhanced|augmented|activated|induced|overexpressed|up[- ]?regulated|accelerated"
)
_LESS_ACT = (
    "blocking|silencing|inhibiting|targeting|suppressing|reducing|depleting|deleting|removing|"
    "neutrali[sz]ing|knocking down|knocking out|inactivating|disrupting|decreasing|lowering|losing|down[- ]?regulating"
)
_MORE_ACT = "over[- ]?expressing|activating|increasing|restoring|elevating|enhancing|inducing|raising|up[- ]?regulating"
_WORD = rf"(?:(?:the|a|an|its|their|this|these|both|endogenous|cellular|total|significant|{_NEUTRAL})\s+(?:of\s+)?)"
_SHORT_WORD = frozenset(
    [
        "of",
        "the",
        "a",
        "an",
        "in",
        "and",
        "or",
        "for",
        "with",
        "by",
        "from",
        "to",
        "on",
        "at",
    ]
)
_EDGE = r"(?<![^\W_])"


def _compile(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


# "CLTA increases CAPG" has a verb where "CLTA overexpression" has a noun.
_HOMOGRAPH = (
    "reductions?|decreases?|declines?|lack|increases?|elevations?|gain|targeting"
)
_AFTER = [
    (
        s,
        _compile(
            rf"(?:[\s-]+(?:{_NEUTRAL}|cells?))*[\s-]+(?!(?:{_HOMOGRAPH})(?![^\W_]))({n})(?![^\W_])"
        ),
    )
    for s, n in ((-1, _LESS_NOUN), (1, _MORE_NOUN))
]
_BEFORE = [
    (s, _compile(rf"{_EDGE}({n})\s+(?:of|in|for|to)\s+{_WORD}{{0,4}}$"))
    for s, n in ((-1, _LESS_NOUN), (1, _MORE_NOUN))
]
_ADJECTIVE = [
    (s, _compile(rf"{_EDGE}({n})\s+{_WORD}{{0,2}}$"))
    for s, n in ((-1, _LESS_ADJ), (1, _MORE_ADJ))
]
_ACTING = [
    (s, _compile(rf"{_EDGE}({n})\s+(?:of\s+)?{_WORD}{{0,3}}$"))
    for s, n in ((-1, _LESS_ACT), (1, _MORE_ACT))
]
_STATE = [
    (
        s,
        _compile(
            rf"(?:\s+(?:{_NEUTRAL}))*\s+(?:was|were|is|are|had been|has been|being)\s+"
            rf"(?:\w+ly\s+|also\s+)?({n})(?![^\W_])"
        ),
    )
    for s, n in (
        (-1, _LESS_ADJ + "|knocked down|knocked out|deleted|lost"),
        (1, _MORE_ADJ),
    )
]
_USE = (
    r"(?:(?:the\s+)?(?:addition|administration|exposure|stimulation|treatment|incubation|infection|"
    r"injection|application|use|presence|intake)\s+(?:of|to|with|by)\s+)"
)
_CONDITION = _compile(
    rf"{_EDGE}(?:(?:when|after|once|if|upon|following|in response to|in the presence of)\s+{_USE}?|on\s+{_USE})"
    rf"{_WORD}{{0,3}}$"
)
_TREATED = _compile(
    r"[- ](?:treated|stimulated|exposed|fed|infected|injected|supplemented|challenged)(?![^\W_])"
)
# "increased B" is a verb after a subject or "and", and an adjective after "the".
_VERBAL = _compile(
    r"(?:reduced|decreased|increased|enhanced|elevated|suppressed|impaired|inhibited|blocked|"
    r"activated|induced|attenuated|diminished|disrupted|compromised|augmented|silenced|accelerated|"
    r"(?:up|down)[- ]?regulated|overexpressed|depleted|inactivated)$"
)
_ATTRIBUTE = _compile(
    r"(?:^|[(,;:]\s*|(?<![^\W_])(?:the|a|an|of|to|in|with|by|from|for|on|showed|shows|had|has|exhibited|displayed|"
    r"caused|and|or|via|through|this|its|their|when|after|under|between|than)\s+)$"
)


def _change(rules, text: str) -> tuple[int, re.Match[str] | None]:
    for sign, pattern in rules:
        if match := pattern.search(text):
            return sign, match
    return 0, None


def abbreviations(texts: Iterable[str]) -> dict[str, str]:
    """Short form -> long form, for definitions such as "abscisic acid (ABA)".

    Each letter of the short form must appear in order in the long form, and
    the first must start a word (Schwartz and Hearst, 2003).
    """
    found: dict[str, str] = {}
    for text in map(fold, texts):
        for m in re.finditer(r"\(([^()]{2,60})\)", text):
            inner = re.split(r"[,;]", m[1])[0].strip()
            before = text[: m.start()].rstrip()
            word = re.search(r"\S+$", before)
            if _is_short(inner):
                pairs = [(inner, before)]
            elif word and _is_short(word[0]):
                pairs = [(word[0], inner)]
            else:
                continue
            for short, context in pairs:
                if len(short) > 3 and short.endswith("s") and short[-2].isupper():
                    short = short[:-1]
                words = context.split()[-min(len(short) + 5, len(short) * 2) :]
                if long := _long_form(short, " ".join(words)):
                    found.setdefault(short, long)
    return found


def _is_short(text: str) -> bool:
    return bool(
        re.fullmatch(r"[^\W_][\w./+-]{1,9}", text)
        and re.search(r"[A-Z]", text)
        and not re.fullmatch(r"(?:Fig|Figure|Table|Ref|see)\w*", text, re.IGNORECASE)
    )


def _long_form(short: str, context: str) -> str:
    letters = [c for c in short.lower() if c.isalnum()]
    # Prefer one letter per word, as in "unilateral ureteral obstruction (UUO)".
    initials = context.split()[-len(letters) :]
    if [w[0].lower() for w in initials] == letters and "," not in "".join(initials):
        return _singular(" ".join(initials))
    j = len(context) - 1
    lower = context.lower()
    for k in range(len(letters) - 1, -1, -1):
        while j >= 0 and (
            lower[j] != letters[k] or (k == 0 and j > 0 and lower[j - 1].isalnum())
        ):
            j -= 1
        if j < 0:
            return ""
        j -= 1
    long = context[j + 1 :].strip(" -")
    if (
        len(long) <= len(short)
        or re.search(r"[.;:()\[\]]", long)
        or len(long.split()) > 9
    ):
        return ""
    return _singular(long)


def _singular(text: str) -> str:
    return re.sub(r"(?<=[a-hj-rt-z])s$", "", text) if not text.endswith("ies") else text


@dataclass(frozen=True)
class Mention:
    """`start` and `end` cover the perturbation too. `change` is -1, 0 or 1."""

    start: int
    end: int
    change: int
    core: tuple[int, int]
    act: tuple[int, int] = (
        0,
        0,
    )  # start and sign of a preceding verb such as "blocking"
    condition: bool = False


_NAMED = [
    (
        -1,
        _compile(
            rf"{_EDGE}(?:(?:{_LESS_NOUN}|{_LESS_ACT})(?![^\W_])|(?:{_LESS_ADJ})(?![^\W_]|-))"
        ),
    ),
    (
        1,
        _compile(
            rf"{_EDGE}(?:(?:{_MORE_NOUN}|{_MORE_ACT})(?![^\W_])|(?:{_MORE_ADJ})(?![^\W_]|-))"
        ),
    ),
]


@lru_cache(maxsize=2048)
def split_label(label: str) -> tuple[tuple[str, ...], int]:
    """The content words of a label, and the change it names (0 for none)."""

    def content(text: str) -> list[str]:
        words = [w.strip("(),;:.") for w in text.split()]
        return [w for w in words if w.strip("-") and w.lower() not in _SHORT_WORD]

    text, prefixes = re.subn(r"(?<![^\W_])(?:si|sh)(?=[A-Z](?!NA))", "", fold(label))
    change, named = (-1) ** prefixes, bool(prefixes)
    for sign, pattern in _NAMED:
        rest, n = pattern.subn(" ", text)
        if n and content(rest):
            text, change, named = rest, change * sign**n, True
    words = content(text)
    core = [w for w in words if not re.fullmatch(_NEUTRAL, w, re.IGNORECASE)]
    return tuple(core or words or fold(label).split()), change if named else 0


def lowers(text: str) -> bool:
    """Whether the words after a verb name a loss, as in "promotes degradation"."""
    return bool(re.search(rf"{_EDGE}(?:{_LESS_NOUN})(?![^\W_])", text, re.IGNORECASE))


def neutral(word: str) -> bool:
    """Words such as "expression" that say which form of a subject is meant."""
    return bool(re.fullmatch(_NEUTRAL, word, re.IGNORECASE))


def _atom(word: str) -> re.Pattern[str]:
    pieces = [re.escape(p) for p in re.split(r"[-\s]+", word) if p]
    body = r"[-\s]?".join(pieces)
    if len(word) > 3 and not re.search(r"\d$", word):
        if word.endswith("y") and word[-2] not in "aeiou":
            body = body[:-1] + "(?:y|ies)"
        elif word.endswith("s") and not word.endswith("ss"):
            body += "?"
        elif not word.endswith("s"):
            body += "(?:e?s)?"
    elif len(word) > 1 and word[-1].isupper():
        body += "s?"
    # "tumor" and "tumour", "signaling" and "signalling".
    body = re.sub(r"(tum|col|behavi|fav|lab)ou?r", r"\1ou?r", body, flags=re.IGNORECASE)
    prefix = r"(?:(?<![^\W_])|(?<=(?<![^\W_])si)|(?<=(?<![^\W_])sh))"
    return re.compile(
        prefix + body + r"(?![^\W_])", 0 if len(word) == 1 else re.IGNORECASE
    )


class Names:
    """The abbreviations defined anywhere in one source."""

    def __init__(self, texts: Iterable[str] = ()):
        self.long = abbreviations(texts)
        self._short = {v.lower(): k for k, v in self.long.items()}

    def variants(self, words: tuple[str, ...]) -> list[tuple[str, ...]]:
        """The same words with short and long forms exchanged."""
        phrase = " ".join(words)
        options = []
        for word in words:
            base = word[:-1] if word.endswith("s") and word[:-1] in self.long else word
            long = self.long.get(base)
            options.append([(word,), tuple(long.split())] if long else [(word,)])
        result = [
            tuple(w for part in combo for w in part)
            for combo in islice(product(*options), 16)
        ]
        for long, short in self._short.items():
            match = re.search(
                rf"{_EDGE}{re.escape(long)}s?(?![^\W_])", phrase, re.IGNORECASE
            )
            if match:
                result.append(
                    tuple(
                        (
                            phrase[: match.start()] + short + phrase[match.end() :]
                        ).split()
                    )
                )
        return list(dict.fromkeys(result))

    def short(self, text: str) -> str:
        """Use a defined abbreviation wherever its long form occurs."""
        for long, key in sorted(self._short.items(), key=lambda row: -len(row[0])):
            # The reverse definition "ABC (alpha beta complex)" otherwise
            # becomes "ABC (ABC)" and hides the boundary of the noun phrase.
            text = re.sub(
                rf"{_EDGE}({re.escape(key)}s?)\s*\({re.escape(long)}s?\)",
                r"\1",
                text,
                flags=re.IGNORECASE,
            )
            text = re.sub(
                rf"{_EDGE}{re.escape(long)}(s?)(?:\s*\({re.escape(key)}s?\))?(?![^\W_])",
                lambda m, key=key: key + m[1],
                text,
                flags=re.IGNORECASE,
            )
        return text

    def find(self, label: str, text: str) -> list[Mention]:
        """Every place where folded `text` names the label, longest reading first."""
        words, _ = split_label(label)
        spans: list[tuple[int, int]] = []
        for variant in self.variants(words):
            spans.extend(_windows(variant, text))
        spans.sort(key=lambda s: (s[0], -s[1]))
        kept: list[tuple[int, int]] = []
        for span in spans:
            if not kept or span[0] >= kept[-1][1]:
                kept.append(span)
        return [_mention(text, a, b) for a, b in kept]


def _windows(words: tuple[str, ...], text: str) -> list[tuple[int, int]]:
    """Spans that hold all the words with at most two others between them."""
    places = [[m.span() for m in _atom(w).finditer(text)] for w in words]
    if not all(places):
        return []
    result = []
    rare = min(range(len(words)), key=lambda i: len(places[i]))
    for anchor in places[rare]:
        chosen = [anchor]
        for i, options in enumerate(places):
            if i == rare:
                continue
            free = [
                s for s in options if all(s[1] <= c[0] or s[0] >= c[1] for c in chosen)
            ]
            if not free:
                break
            chosen.append(min(free, key=lambda s: (abs(s[0] - anchor[0]), s[0])))
        else:
            order = sorted(chosen)
            between = [text[a[1] : b[0]] for a, b in pairwise(order)]
            extra = [w for gap in between for w in re.findall(r"[^\W_]+", gap)]
            extra = [
                w
                for w in extra
                if w.lower() not in _SHORT_WORD
                and not re.fullmatch(_NEUTRAL, w, re.IGNORECASE)
            ]
            if len(extra) <= 2 and not any(
                re.search(r"[,;:]|\b(?:was|were|is|are)\b", g) for g in between
            ):
                result.append((order[0][0], order[-1][1]))
    return result


def _mention(text: str, a: int, b: int) -> Mention:
    """Extend a name over the words that say it was removed, raised or blocked."""
    start, end, change = a, b, 1
    known = False
    if a >= 2 and re.search(r"(?<![^\W_])(?:si|sh)$", text[:a]):
        start, change, known = a - 2, -1, True
    # Keep a definition such as "clathrin light chain A (CLTA)" in one piece.
    if m := re.match(r"\s*\((?=[^()]*[A-Z])[^()\s]{2,10}\)", text[end:]):
        end += m.end()
    for sign, pattern in _AFTER:
        if m := pattern.match(text, end):
            end, change, known = m.end(), change * sign, True
            break
    sign, m = _change(_BEFORE, text[max(0, start - 90) : start])
    if m:
        start, change, known = start - (len(m.string) - m.start()), change * sign, True
    sign, m = _change(_ADJECTIVE, text[max(0, start - 60) : start])
    if m:
        at = start - (len(m.string) - m.start())
        if not _VERBAL.search(m[1]) or _ATTRIBUTE.search(text[:at]):
            start, change, known = at, change * sign, True
    condition = bool(_TREATED.match(text, end))
    if m := _CONDITION.search(text[max(0, start - 60) : start]):
        condition = True
        for sign, pattern in _STATE:
            if state := pattern.match(text, end):
                end, change, known = state.end(), change * sign, True
                break
        start -= len(m.string) - m.start()
    act = (0, 0)
    sign, m = _change(_ACTING, text[max(0, start - 60) : start])
    if m:
        act = (start - (len(m.string) - m.start()), sign)
    return Mention(start, end, change if known else 0, (a, b), act, condition)
