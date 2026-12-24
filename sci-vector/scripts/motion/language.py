"""Translate a short, explicit motion request without sending the scene anywhere."""

from __future__ import annotations

import re

from harness.graph import Graph
from harness.scene import Scene
from semantics.task import Task
from studio._inventory import inventory
from studio._kinds import is_a
from studio._space import Space
from studio.state import Sheet
from studio.targets import resolve

from .storyboard import Beat, Storyboard, direct
from .timeline import Timeline

_RULES = """
Direct the requested motion in order, one action per beat, using exact existing
layer IDs. Never invent a layer, an event or a scientific claim. If ambiguous,
do not choose a candidate. Use a target for approach, enter, leave, move-along
(one open guide stroke), bind, release and swap (the replacement layer).
Omit the target otherwise. Fade means disappear. Focus enlarges a detail in place.
Use a caption only when requested. A cargo layer travels with its owner.
An uptake layer is an alternate drawing of its owner during entry.
Boxes are [left, top, width, height]. The y axis points down.
"""

_SPLIT = re.compile(
    r"[,，;；。.!！\n]+|\s+(?:and\s+)?(?:then|finally|next|afterwards?)\s+|"
    r"\s+and\s+(?=highlight|show|pulse|fade|focus|swap|move|grow|release|bind)|"
    r"随后|然后|接着|最后|再|并且",
    re.IGNORECASE,
)
_PACE = re.compile(
    r"\b(slowly|gently|quickly|rapidly)\b|缓慢地?|慢慢地?|快速地?|迅速地?",
    re.IGNORECASE,
)
_IN = r"(?:the )?(.+?) (?:inside|within)(?: it)?|(?:内部|里面|其中)的?\s*(.+)|(?:the )?(?:inner|internal) (.+)"
_UPTAKE = (
    r"(?:(?:show|depict|illustrate) )?(?:the |its )?(?:uptake|internalization)(?: process)?|"
    r"(?:show )?(?:it |the vesicle )?(?:being |is )?(?:taken up|internalized)|"
    r"(?:展示|显示|演示|呈现)?(?:其|它的|囊泡的?)?(?:摄取|内吞|被摄取|被内吞)(?:的?过程)?"
)
_SINGLE = {
    "appear": ("appear|fade in|show|reveal", "appears?|fades? in", "出现|淡入|显示"),
    "fade": ("fade out|fade|hide", "fades?(?: out)?|disappears?", "消失|淡出|隐去"),
    "highlight": ("highlight|emphasize|emphasise", "", "突出显示|突出|强调|高亮"),
    "grow": ("enlarge|grow", "grows?", "放大|变大|增大"),
    "pulse": ("pulse", "pulses?", "脉动|跳动|闪动"),
    "focus": ("focus on|zoom in on", "", "聚焦于|聚焦|特写"),
}
_PAIR = {
    "approach": (
        "approach",
        "towards?|closer to|up to",
        "approach(?:es)?|moves? towards?",
        "靠近|接近",
    ),
    "enter": ("", "into", "enters?|moves? into", "进入|移入"),
    "leave": ("", "out of", "leaves?|exits?", "离开|移出"),
    "bind": ("bind", "to", "binds? to", "结合到|结合至"),
    "release": (
        "release|detach",
        "from",
        "detaches? from|is released from",
        "脱离|离开",
    ),
    "move-along": ("", "along", "moves? along|travels? along|follows?", "沿着|沿"),
    "swap": ("swap|replace|crossfade", "for|with|to", "", "替换为|换成|切换为"),
}


def _read(part: str) -> tuple[str, str, str]:
    """Patterns consume the entire clause. Residual words must name a real layer."""
    if m := re.fullmatch(r"fade (.+) (in|out)", part):
        return ("appear" if m[2] == "in" else "fade"), m[1], ""
    for action, (prefix, suffix, zh) in _SINGLE.items():
        if m := re.fullmatch(rf"(?:{prefix}) (.+)|(?:{zh})\s*(.+)", part):
            return action, m[1] or m[2], ""
        if m := re.fullmatch(rf"(.+?)\s*(?:{zh})", part):
            return action, m[1], ""
        if suffix and (m := re.fullmatch(rf"(.+) (?:{suffix})", part)):
            return action, m[1], ""
    if m := re.fullmatch(r"(.+?)(?:与|和)(.+?)结合", part):
        return "bind", m[1], m[2]
    for action, (verb, prep, infix, zh) in _PAIR.items():
        imperative = (
            "move" if action in {"approach", "enter", "leave", "move-along"} else verb
        )
        if m := re.fullmatch(rf"(?:{imperative}) (.+?) (?:{prep}) (.+)", part):
            return action, m[1], m[2]
        if infix and (m := re.fullmatch(rf"(?:(.+?) )?(?:{infix}) (.+)", part)):
            return action, m[1] or "it", m[2]
        if m := re.fullmatch(rf"(.*?)(?:{zh})(.+)", part):
            target = m[2]
            if action == "move-along":
                target = re.sub(r"(?:移动|运动|前进)$", "", target)
            return action, m[1] or "it", target
    raise ValueError(
        f"Unsupported motion “{part}”. Name a layer and a supported action."
    )


def storyboard(scene: Scene, text: str) -> Storyboard:
    """Resolve each noun phrase once against the unchanged drawing."""
    if not text.strip() or len(text) > 1600:
        raise ValueError("Use 1 to 1,600 characters for a motion request.")
    if re.search(
        r"\b(?:not|no|never|don['’]t|without|avoid)\b|不要|别|禁止|不能|不许",
        text,
        re.IGNORECASE,
    ):
        raise ValueError("Use direct, positive motion instructions.")
    sheet = Sheet(graph=Graph.model_validate(scene))
    beats: list[Beat] = []

    def one(phrase: str) -> str:
        phrase = phrase.strip()
        if phrase in {"it", "它", "它自己"} and beats:
            return beats[-1].subject
        ids = resolve(sheet, phrase)
        if len(ids) != 1:
            raise ValueError(
                f"Name one layer for “{phrase}”. Candidates: {', '.join(ids[:8])}."
            )
        return ids[0]

    for raw in _SPLIT.split(text.casefold()):
        part = re.sub(
            r"^(?:(?:please|and|then|finally|let|have|make|first|next) +|让|请|把|将|先)+",
            "",
            raw.strip(),
        )
        if not part:
            continue
        pace = "normal"
        speeds = list(_PACE.finditer(part))
        if len(speeds) > 1:
            raise ValueError("Use one pace per action.")
        if speeds:
            pace = (
                "fast"
                if re.match("quickly|rapidly|快速|迅速", speeds[0][0])
                else "slow"
            )
            part = _PACE.sub("", part)
        part = re.sub(r"\s+", " ", part).strip()
        if re.fullmatch(_UPTAKE, part):
            if not beats or beats[-1].action != "approach":
                raise ValueError("For uptake, first approach a named membrane or cell.")
            previous = beats[-1]
            subject, target = previous.subject, previous.target
            obj = sheet.objects[target]
            if not (is_a(obj, "cell") or is_a(obj, "membrane")):
                raise ValueError("Uptake needs a named cell or membrane.")
            action = "enter"
        else:
            action, who, where = _read(part)
            interior = re.fullmatch(_IN, who)
            if interior:
                if not beats:
                    raise ValueError("Name the enclosing object first.")
                who = interior[1] or interior[2] or interior[3]
            subject = one(who)
            target = one(where) if where else None
            if interior and not Space(sheet).inside((subject,), (beats[-1].subject,)):
                raise ValueError(
                    "The drawing does not place this detail inside that object."
                )
        beats.append(Beat(action=action, subject=subject, target=target, pace=pace))
        if len(beats) > 24:
            raise ValueError("Use at most 24 motion beats.")
    return Storyboard(beats=tuple(beats))


def storyboard_task(scene: Scene, text: str) -> Task[Storyboard]:
    sheet = Sheet(graph=Graph.model_validate(scene))
    return Task("motion.storyboard", _RULES, inventory(sheet, text), Storyboard)


def describe(scene: Scene, text: str) -> Timeline:
    """Local sentence-to-timeline entry point used by Studio and the CLI."""
    return direct(scene, storyboard(scene, text))
