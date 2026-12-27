"""Compile complete English and Chinese commands into ordinary, atomic edits."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Final

from pydantic import ValidationError

from ._evidence import Evidence
from ._layout import layout
from ._phrases import clauses
from ._proposal import EditReply, edit_steps, edit_task
from ._verbs import arrange, beside
from .pigment import ALIASES, COLORS
from .state import EditError, Operation, Sheet, Step
from .targets import Clarification, References

__all__ = ["Clarification", "EditReply", "edit_steps", "edit_task", "parse"]

VERBS: Final[dict[str, Operation]] = {
    "取消隐藏": "show",
    "隐藏": "hide",
    "hide": "hide",
    "显示": "show",
    "show": "show",
    "unhide": "show",
    "reveal": "show",
    "取消锁定": "unlock",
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
    "copy": "duplicate",
    "置于顶层": "front",
    "置于底层": "back",
    "置顶": "front",
    "置底": "back",
    "bring to front": "front",
    "send to back": "back",
    "spotlight": "spotlight",
    "聚焦": "spotlight",
}
SPOTLIGHT_OFF: Final = {
    "spotlight off",
    "turn off spotlight",
    "turn off the spotlight",
    "turn the spotlight off",
    "取消聚焦",
    "关闭聚焦",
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
DISTANCE: Final = NUMBER + r" *(?:pixels?|px|(?:个 *)?像素)?"
TURN: Final = r"(counter[ -]?clockwise|anticlockwise|clockwise)"
EN_DIRECTION: Final = r"(up|down|left|right)(?:wards?)?"


def _offset(phrase: str) -> tuple[str, str, str] | None:
    # Both "move it right 12" and "move it 12 to the right" are relative.
    if m := re.fullmatch(
        rf"(?:(.*?) )??(?:to (?:the )?)?{EN_DIRECTION} (?:by )?{DISTANCE}", phrase
    ):
        return m[1] or "", m[2], m[3]
    if m := re.fullmatch(
        rf"(?:(.*?) )??(?:by )?{DISTANCE} *(?:to (?:the )?)?{EN_DIRECTION}", phrase
    ):
        return m[1] or "", m[3], m[2]
    return None


def _motion(refs: References, text: str) -> Step | None:
    def move(target: str, direction: str, value: str) -> Step:
        dx, dy = DIRECTIONS[direction]
        return Step(
            op="move",
            ids=refs.targets(target),
            dx=dx * float(value),
            dy=dy * float(value),
        )

    if m := re.fullmatch(r"(?:move|shift|nudge|slide|translate) (.+)", text):
        body = m[1]
        head, _, tail = body.rpartition(" and ")
        if (
            head
            and (first := _offset(head))
            and (second := _offset(tail))
            and not second[0]
        ):
            _, direction, value = second
            dx, dy = DIRECTIONS[direction]
            step = move(*first)
            if (dx and step.dx) or (dy and step.dy):
                raise EditError(
                    "Use a separate move for each distance along the same axis."
                )
            return Step(
                op="move",
                ids=step.ids,
                dx=step.dx + dx * float(value),
                dy=step.dy + dy * float(value),
            )
        if offset := _offset(body):
            return move(*offset)
    if m := re.fullmatch(
        rf"(?:移动|平移)?(.*?)(?:向|往|朝)?([上下左右])(?:平移|移动|移|挪动|挪)? *{DISTANCE}",
        text,
    ):
        return move(m[1], m[2], m[3])
    if m := re.fullmatch(
        rf"(?:向|往|朝)([上下左右])(?:平移|移动|移|挪动|挪)(.+?) *{DISTANCE}", text
    ):
        return move(m[2], m[1], m[3])

    if m := re.fullmatch(
        r"(?:rotate|spin|turn) (?:(.*?) )??(?:"
        + TURN
        + r" )?(?:by )?(-?\d+(?:\.\d+)?) *(?:degrees?|deg|°)?(?: ?"
        + TURN
        + r")?",
        text,
    ):
        target, before, value, after = m.groups()
        if (before and after) or (value.startswith("-") and (before or after)):
            raise EditError("Use a signed angle or a single rotation direction.")
        direction = before or after
        sign = -1 if direction and direction != "clockwise" else 1
        return Step(
            op="rotate", ids=refs.targets(target or ""), degrees=sign * float(value)
        )
    if m := re.fullmatch(
        r"(.*?)(逆时针|顺时针)?(?:旋转|转动|转) *(-?\d+(?:\.\d+)?) *[度°]?", text
    ):
        if m[2] and m[3].startswith("-"):
            raise EditError("Use a signed angle or a single rotation direction.")
        return Step(
            op="rotate",
            ids=refs.targets(m[1]),
            degrees=float(m[3]) * (-1 if m[2] == "逆时针" else 1),
        )
    return None


def _size(refs: References, text: str) -> Step | None:
    def size(target: str, mode: str, value: str) -> Step:
        amount = float(value) / 100
        if mode in {
            "enlarge",
            "increase",
            "grow",
            "larger",
            "bigger",
            "放大",
            "增大",
            "变大",
        }:
            amount = 1 + amount
        elif mode in {
            "shrink",
            "reduce",
            "decrease",
            "smaller",
            "缩小",
            "减小",
            "变小",
        }:
            amount = 1 - amount
        return Step(op="scale", ids=refs.targets(target), factor=amount)

    if m := re.fullmatch(
        r"(enlarge|grow|increase|reduce|shrink|decrease|scale|resize) "
        r"(?:(?:the )?size of )?(?:(.*?) )??(?:(by|to) )?" + NUMBER + " *%",
        text,
    ):
        target = m[2] or ""
        if target == "its size":
            target = "it"
        return size(target, "scale" if m[3] == "to" else m[1], m[4])
    if m := re.fullmatch(
        r"(?:make (.+?) )?" + NUMBER + r" *% (bigger|larger|smaller)", text
    ):
        return size(m[1] or "", m[3], m[2])
    if m := re.fullmatch(
        r"(.*?)(放大|缩小|缩放|增大|减小|变大|变小)(到|至)? *" + NUMBER + " *%", text
    ):
        return size(m[1], "scale" if m[3] else m[2], m[4])
    if m := re.fullmatch(r"(放大|缩小|缩放)(.+?)(到|至)? *" + NUMBER + " *%", text):
        return size(m[2], "scale" if m[3] else m[1], m[4])
    return None


def _opacity(refs: References, text: str) -> Step | None:
    def opacity(target: str, kind: str, value: str) -> Step:
        alpha = float(value) / 100
        if kind in {"transparency", "transparent", "透明度"}:
            alpha = 1 - alpha
        return Step(op="opacity", ids=refs.targets(target), alpha=alpha)

    if m := re.fullmatch(
        r"(?:(?:set|change|adjust) )?(?:the )?(opacity|transparency)(?: (?:of|for|on) (.+?))? (?:to |at )?"
        + NUMBER
        + " *%",
        text,
    ):
        return opacity(m[2] or "", m[1], m[3])
    if m := re.fullmatch(
        r"(?:set|change|adjust) (.+?)(?:['’]s)? (opacity|transparency) to "
        + NUMBER
        + " *%",
        text,
    ):
        return opacity("it" if m[1] == "its" else m[1], m[2], m[3])
    if m := re.fullmatch(
        r"(?:make (.+?) )?" + NUMBER + r" *% (opaque|transparent)", text
    ):
        return opacity(m[1] or "", m[3], m[2])
    if m := re.fullmatch(
        r"(.*?)(?:的)?(不透明度|透明度)(?:调到|调整为|调为|设为|设置为|改为|改成|为)? *"
        + NUMBER
        + " *%",
        text,
    ):
        return opacity(m[1], m[2], m[3])
    return None


def _step(refs: References, raw: str) -> Step:
    text = raw.casefold()
    if text in SPOTLIGHT_OFF:
        drawing = refs.sheet.drawing
        if not drawing or not drawing.lit:
            raise EditError("The spotlight is already off.")
        return Step(op="spotlight-off", ids=tuple(sorted(drawing.lit)))
    for verb, op in VERBS.items():
        if text == verb or text.startswith(verb + (" " if verb.isascii() else "")):
            return Step(
                op=op, ids=refs.targets(text[len(verb) :], deleting=op == "delete")
            )
        if not verb.isascii() and text.endswith(verb):
            return Step(
                op=op, ids=refs.targets(text[: -len(verb)], deleting=op == "delete")
            )
    if m := re.fullmatch(
        r"(?:bring|move|send|put) (.+?) to (?:the )?(front|back)", text
    ):
        return Step(op="front" if m[2] == "front" else "back", ids=refs.targets(m[1]))

    if m := (
        re.fullmatch(r"rename (.+?) (?:to|as) (.+)", raw, re.IGNORECASE)
        or re.fullmatch(r"(.*?)(?:重命名为|改名为|重命名成|改名成) *(.+)", raw)
    ):
        return Step(
            op="rename", ids=refs.targets(m[1]), text=refs.literals.replacement(m[2])
        )
    if m := (
        re.fullmatch(
            r"(?:replace|change|edit) (?:(?:the )?(?:text|label|caption) )?(.+?) (?:with|to) (.+)",
            raw,
            re.IGNORECASE,
        )
        or re.fullmatch(
            r"(?:把|将)?(?:文字|文本|标签)?(.+?)(?:替换为|改成|改为)(.+)", raw
        )
    ):
        old = refs.literals.quoted(m[1].strip())
        new = refs.literals.quoted(m[2].strip())
        if old is not None and new is not None:
            key, mark = refs.caption(m[1], old)
            return Step(op="text", ids=(key,), mark=mark, text=new)
    if m := (
        re.fullmatch(
            r"(?:change|replace|edit|set) (?:the )?(?:text|label|caption)(?: (?:in|on|of|for) (.+?))? (?:to|with) (.+)",
            raw,
            re.IGNORECASE,
        )
        or re.fullmatch(
            r"(?:change|replace|edit|set) (.+?)(?:['’]s)? (?:text|label|caption) (?:to|with) (.+)",
            raw,
            re.IGNORECASE,
        )
        or re.fullmatch(
            r"(.*?)(?:的文字|的文本|文字内容|的标签)(?:改为|改成|替换为|换成|设为) *(.+)",
            raw,
        )
    ):
        key = m[1] or ""
        return Step(
            op="text",
            ids=refs.targets("it" if key.casefold() == "its" else key),
            text=refs.literals.replacement(m[2]),
        )

    if m := re.fullmatch(
        r"(make|recolou?r|paint|colou?r|turn|change|set) (.+?)(?: (?:to|in))? "
        + COLOR
        + r" ((?:except(?: for)?|excluding) .+)",
        text,
    ):
        text = f"{m[1]} {m[2]} {m[4]} {m[3]}"
    m = re.fullmatch(
        r"(.*?)(?:的颜色)?(?:改为|改成|换成|设为|设置为|涂成|变成|改成了|改色为|改色|染成|变为|调成|调为) *"
        + COLOR,
        text,
    ) or re.fullmatch(
        r"(?:make|recolou?r|paint|colou?r|turn|change|set) "
        r"(?:(?:the )?(?:colou?r|fill) of )?(?:(.*?) )??(?:(?:to|in) )?" + COLOR,
        text,
    )
    if m:
        name = ALIASES.get(m[2], m[2])
        color = COLORS.get(name, name.removeprefix("#").upper())
        return Step(op="recolor", ids=refs.targets(m[1] or ""), color=color)

    for read in (_motion, _size, _opacity):
        if step := read(refs, text):
            return step
    if m := re.fullmatch(r"(?:move |shift |移动)(.+)", text):
        ids = refs.targets(m[1])
        raise EditError(
            f"Give a direction and distance for {', '.join(ids[:8])}, such as 10 px left."
        )
    raise EditError(
        f"Unsupported instruction “{refs.literals.display(raw)}”. Name an object and an action."
    )


def parse(
    sheet: Sheet,
    prompt: str,
    selection: Sequence[str] = (),
    *,
    clarifications: Mapping[str, str] | None = None,
    evidence: Evidence | None = None,
    scope: str = "",
) -> tuple[Step, ...]:
    """Resolve a complete edit. Retry a Clarification with its key and one candidate ID.

    Evidence marks the names that a reconstruction only guessed.
    """
    if len(prompt) > 1600:
        raise EditError("Use at most 1,600 characters per command.")
    refs = References(sheet, prompt, selection, clarifications, evidence, scope)
    steps: list[Step] = []
    for part in clauses(refs.literals.masked):
        try:
            moves = layout(refs, part, steps)
            if moves is None:
                moves = arrange(refs, part, steps)
            if moves is None:
                moves = beside(refs, part.casefold(), steps)
            if moves is not None:
                steps.extend(moves)
            else:
                step = _step(refs, part)
                steps.append(step)
                refs.focus = None if step.op in {"duplicate", "delete"} else step.ids
        except ValidationError as exc:
            issue = exc.errors()[0]
            field = ".".join(map(str, issue["loc"])) or "edit"
            raise EditError(f"Invalid {field}. {issue['msg']}") from exc
        if len(steps) > 64:
            raise EditError(
                "The command expands to more than 64 steps. Use fewer objects."
            )
    if refs.answers:
        raise EditError(
            "Unused clarification. Retry the original command and selection."
        )
    if not steps:
        raise EditError("The objects already have that layout.")
    return tuple(steps)
