"""Split "the arrows next to the vesicle" into a subject, a relation and an anchor."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

from ._nouns import is_place

AND: Final = "\ue002"


@dataclass(frozen=True)
class Relation:
    subject: str
    name: str
    anchor: str
    other: str = ""


_EN: Final = {
    "from-to": r"(?:going |leading |pointing )?from",
    "between": r"between",
    "left": r"(?:(?:to|on) the )?left(?:[- ]hand)?(?: side)? of",
    "right": r"(?:(?:to|on) the )?right(?:[- ]hand)?(?: side)? of",
    "connected": r"connected (?:to|with)|linked (?:to|with)|joined to",
    "attached": r"attached to|bound to",
    "to": r"pointing (?:to|at|towards?)|leading to",
    "above": r"(?:directly |just )?above|on top of",
    "below": r"(?:directly |just )?(?:below|beneath|underneath|under)",
    "near": r"next to|beside|near(?: to)?|nearest(?: to)?|clos(?:e|est) to|around|surrounding|adjacent to",
    "outside": r"outside(?: of)?",
    "inside": r"inside(?: of)?|within|enclosed by|contained in",
    "on": r"on(?: the surface of)?|embedded in|across|spanning|touching",
    "in": r"in",
}
_ENGLISH = re.compile(
    r"(?: (?:that|which) (?:is|are|sits?|lies?))? (?:"
    + "|".join(f"(?P<{k.replace('-', '_')}>{v})" for k, v in _EN.items())
    + r") (?=\S)"
)
_ZH: Final = {
    "above": "上方|之上|上面",
    "below": "下方|下面|之下|底下",
    "left": "左边|左侧|左方|左面",
    "right": "右边|右侧|右方|右面",
    "near": "旁边|附近|周围|四周|边上|旁",
    "outside": "外部|外面|之外|外侧|外",
    "inside": "内部|里面|之内|内侧|内|里",
    "on": "表面上|表面|上",
    "in": "中",
}
_CHINESE = re.compile("|".join(f"(?P<{k}>{v})" for k, v in _ZH.items()))
_LINKED = [
    (
        "from-to",
        re.compile(r"(?!从)(.+?)(?:指向|连接到|连到|到)(.+?)的(箭头|连线|抑制线|线)"),
    ),
    ("from-to", re.compile(r"从(.+?)(?:指向|连到|连接到|到)(.+?)的(.+)")),
    ("between", re.compile(rf"(?:在|位于)?(.+?){AND}(.+?)之间的?(.+)")),
    ("connected", re.compile(rf"{AND}(.+?)(?:相连接?|连接|相接|连着)的?(.+)")),
    ("connected", re.compile(r"(?:连接着?|连着|连到|连接到)(.+?)的(.+)")),
    ("to", re.compile(r"指向(.+?)的(.+)")),
    ("from", re.compile(r"从(.+?)(?:出发|发出|引出)的(.+)")),
    ("near", re.compile(r"(?:距离?|离)(.+?)最近的(.+)")),
]
_PAIR = [
    re.compile(r"(?<=\bbetween )(.+?) and (?=.+)", re.IGNORECASE),
    re.compile(r"([^、，]+?)(?:和|与|跟)(?=[^、，]+?之间)"),
    re.compile(r"(^|[有的])(?:和|与|跟|同)(?=[^、，]+?(?:相连|连接|相接|连着))"),
]


def protect(text: str) -> str:
    """Keep the "and" of "between A and B" out of the list of targets."""
    text = _PAIR[0].sub(rf"\1 {AND} ", text)
    return _PAIR[2].sub(rf"\1{AND}", _PAIR[1].sub(rf"\1{AND}", text))


def readings(text: str) -> list[Relation]:
    """Every way to split this phrase. The caller keeps the first that resolves."""
    found = []
    for name, pattern in _LINKED:
        if m := pattern.fullmatch(text):
            if name in {"from-to", "between"}:
                found.append(Relation(m[3], name, m[1], m[2]))
            else:
                found.append(Relation(m[2], name, m[1]))
    for m in _ENGLISH.finditer(text):
        name = next(k for k, v in m.groupdict().items() if v).replace("_", "-")
        subject, anchor = text[: m.start()], text[m.end() :]
        if not subject or is_place(anchor):
            continue
        if name in {"from-to", "between"}:
            joint = " to " if name == "from-to" else f" {AND} "
            anchor, _, other = anchor.partition(joint)
            found.append(Relation(subject, name if other else "from", anchor, other))
        else:
            found.append(Relation(subject, name, anchor))
    spots = [m for m in _CHINESE.finditer(text) if m.start() and m.end() < len(text)]
    # "T细胞旁边的箭头上方的文字" is a text above an arrow, so read the last one first.
    for strict in (True, False):
        for m in reversed(spots):
            rest = text[m.end() :]
            if strict != rest.startswith("的"):
                continue
            subject = rest.removeprefix("的")
            anchor = re.sub(
                r"^(?:位于|处于|嵌在|镶嵌在|附着在|在)", "", text[: m.start()]
            )
            if subject and anchor and not is_place(anchor):
                found.append(Relation(subject, m.lastgroup or "", anchor))
    return found
