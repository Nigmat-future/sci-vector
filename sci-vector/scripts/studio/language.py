"""Small, explicit Chinese/English editing language. Unsupported clauses fail closed."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Final

from .pigment import ALIASES, COLORS
from .state import EditError, Operation, Sheet, Step
from .targets import resolve

VERBS: Final[dict[str, Operation]] = {
    "隐藏": "hide",
    "hide": "hide",
    "显示": "show",
    "show": "show",
    "锁定": "lock",
    "lock": "lock",
    "解锁": "unlock",
    "unlock": "unlock",
    "删除": "delete",
    "移除": "delete",
    "remove": "delete",
    "delete": "delete",
    "复制": "duplicate",
    "duplicate": "duplicate",
    "置顶": "front",
    "置底": "back",
    "bring to front": "front",
    "send to back": "back",
}
DIRECTIONS: Final = {
    "上": (0, -1),
    "下": (0, 1),
    "左": (-1, 0),
    "右": (1, 0),
    "up": (0, -1),
    "down": (0, 1),
    "left": (-1, 0),
    "right": (1, 0),
}
NUMBER: Final = r"(\d+(?:\.\d+)?)"
COLOR: Final = r"(#[\da-f]{6}|" + "|".join([*COLORS, *ALIASES]) + r")色?"


def _step(sheet: Sheet, clause: str, selected: Sequence[str]) -> Step:
    raw = re.sub(
        r"^(?:请|仅|只|帮我|please\s+)+", "", clause.strip(), flags=re.IGNORECASE
    )
    s = raw.casefold()

    def targets(key: str) -> tuple[str, ...]:
        return resolve(sheet, key.strip(), selected)

    for verb, op in VERBS.items():
        if s.startswith(verb) and (
            not verb.isascii() or s == verb or s[len(verb)] == " "
        ):
            return Step(op=op, ids=targets(s[len(verb) :]))
        if not verb.isascii() and s.endswith(verb):
            return Step(op=op, ids=targets(s[: -len(verb)]))
    if ("命名" in raw or "改名" in raw or s.startswith("rename ")) and (
        m := re.fullmatch(
            r"(?:rename\s+|把|将)?(.+?)(?:重命名为|改名为|\s+to\s+)[“\"']?([^”\"']+)[”\"']?",
            raw,
            re.IGNORECASE,
        )
    ):
        return Step(op="rename", ids=targets(m[1]), text=m[2])
    if m := re.fullmatch(
        r"""(?:change|replace|set) (?:the )?text (?:in|on|of) (.*?) (?:to|with) [“"']?(.+?)[”"']?""",
        raw,
        re.IGNORECASE,
    ):
        return Step(op="text", ids=targets(m[1]), text=m[2])
    if m := re.fullmatch(
        r"(?:把|将)?(.*?)(?:的文字|的文本|文字内容)(?:改为|改成|替换为)[“\"']?([^”\"']+)[”\"']?",
        raw,
    ):
        return Step(op="text", ids=targets(m[1]), text=m[2])
    m = re.fullmatch(
        r"(.*?)(?:的颜色)?(?:改为|改成|换成|设为|涂成|变成|改成了|改色为|改色|染成)\s*"
        + COLOR,
        s,
    )
    if not m:
        m = re.fullmatch(
            r"(?:make|recolou?r|paint|colou?r|turn|change)\s+(.*?)(?:\s+(?:to|in))?\s+"
            + COLOR,
            s,
        )
    if m:
        name = ALIASES.get(m[2], m[2])
        color = COLORS.get(name, name.removeprefix("#").upper())
        return Step(op="recolor", ids=targets(m[1]), color=color)
    m = re.fullmatch(
        r"(.*?)(?:向|往)?([上下左右])(?:平移|移|移动)?\s*"
        + NUMBER
        + r"\s*(?:像素|px)?",
        s,
    )
    if not m:
        m = re.fullmatch(
            r"move\s+(.*?)\s+(up|down|left|right)(?:\s+by)?\s*"
            + NUMBER
            + r"\s*(?:pixels?|px)?",
            s,
        )
    if m:
        dx, dy = DIRECTIONS[m[2]]
        return Step(
            op="move", ids=targets(m[1]), dx=dx * float(m[3]), dy=dy * float(m[3])
        )
    m = re.fullmatch(r"(.*?)(放大到|放大|缩小到|缩小|缩放至)\s*" + NUMBER + "%", s)
    if m:
        value = float(m[3]) / 100
        factor = 1 + value if m[2] == "放大" else 1 - value if m[2] == "缩小" else value
        return Step(op="scale", ids=targets(m[1]), factor=factor)
    if m := re.fullmatch(
        r"(enlarge|shrink|scale)\s+(.*?)\s+(?:(by|to) )?" + NUMBER + "%", s
    ):
        value = float(m[4]) / 100
        factor = (
            value
            if m[3] == "to" or m[1] == "scale"
            else 1 + value
            if m[1] == "enlarge"
            else 1 - value
        )
        return Step(op="scale", ids=targets(m[2]), factor=factor)
    if m := re.fullmatch(r"(.*?)(逆时针|顺时针)?旋转\s*(-?[\d.]+)\s*[度°]?", s):
        return Step(
            op="rotate",
            ids=targets(m[1]),
            degrees=float(m[3]) * (-1 if m[2] == "逆时针" else 1),
        )
    if m := re.fullmatch(r"rotate (.*?)(?: by)? (-?[\d.]+)\s*(?:degrees?|deg|°)?", s):
        return Step(op="rotate", ids=targets(m[1]), degrees=float(m[2]))
    if m := re.fullmatch(
        r"(.*?)(?:的)?(不透明度|透明度)(?:调到|设为|改为)?\s*" + NUMBER + "%", s
    ):
        opacity = float(m[3]) / 100
        return Step(
            op="opacity",
            ids=targets(m[1]),
            alpha=1 - opacity if m[2] == "透明度" else opacity,
        )
    if m := re.fullmatch(r"(?:set )?(?:the )?opacity of (.+?) to " + NUMBER + "%", s):
        return Step(op="opacity", ids=targets(m[1]), alpha=float(m[2]) / 100)
    raise EditError(
        f"Unsupported instruction “{clause}”. Name one object and an action."
    )


def parse(sheet: Sheet, prompt: str, selection: Sequence[str] = ()) -> tuple[Step, ...]:
    """Resolve all targets against one snapshot before applying any change."""
    if len(prompt) > 1600 or re.search(
        r"不要|不得|不能|别把|不要动|不许|\b(?:never|don't|don’t|not|except)\b",
        prompt,
        re.IGNORECASE,
    ):
        raise EditError("Use a direct positive command.")
    clauses = [
        p.strip()
        for p in re.split(
            r"[，,;；。\n]|(?:\s+and\s+)|然后",
            prompt.strip().rstrip("."),
            flags=re.IGNORECASE,
        )
        if p.strip()
        and not re.fullmatch(
            r"(?:其他|其它|其余)(?:内容|图层|部分)?(?:完全|保持)?(?:不变|不动|保持原样)",
            p.strip(),
        )
    ]
    if not 1 <= len(clauses) <= 16:
        raise EditError("Provide 1 to 16 edit instructions.")
    return tuple(_step(sheet, s, selection) for s in clauses)
