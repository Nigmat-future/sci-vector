"""Bind explicit parts of a request before inference and check them again after."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from harness.scene import mix

from .pigment import ALIASES, COLORS
from .state import EditError, Sheet, Step
from .targets import NAMES, ORDINAL, resolve

_HUE = re.compile(
    r"(?<![a-z])(?:(dark(?:er)?|deep|muted|subdued|dusty|light(?:er)?|pale|soft(?:er)?|pastel|深|浅|淡|低饱和度|柔和)"
    r"[- ]*的?)?(#[0-9a-f]{6}|" + "|".join([*COLORS, *ALIASES]) + r")色?(?![a-z])"
)
_ORDINAL = re.compile(
    r"(?:\b(?:\d+(?:st|nd|rd|th)|" + "|".join(ORDINAL) + r"|last)\s+|"
    r"第(?:\d+|[一二三四五六七八九十])(?:个|条|只)?)"
    r"(?:" + "|".join(sorted(NAMES, key=len, reverse=True)) + r")(?![a-z])"
)
_AXES = {
    ("dx", 1): r"\bright(?:wards?)?\b|[向往朝]右|右[移挪推]",
    ("dx", -1): r"\bleft(?:wards?)?\b|[向往朝]左|左[移挪推]",
    ("dy", 1): r"\b(?:down(?:wards?)?|drop|lower)\b|[向往朝]下|下[移挪推调]",
    ("dy", -1): r"\b(?:up(?:wards?)?|lift|raise)\b|[向往朝]上|上[移挪推调]|抬高",
}
_ACTIONS = {
    "move": r"\b(?:move|shift|slide|nudge|push|pull|translate|align|position|space|spacing|room|center|centre)\b|移动|挪|平移|对齐|居中",
    "recolor": r"\b(?:(?:re)?colou?r|paint|tint|hue|shade|fill)\b|改色|上色|染成|涂成|颜色|色调",
    "scale": r"\b(?:scale|resize|enlarge|expand|grow|shrink|larger|smaller|bigger|size)\b|缩放|放大|增大|缩小|减小|大小",
    "rotate": r"\b(?:rotate|spin|clockwise|anticlockwise|counterclockwise|degrees?)\b|旋转|转动|时针|°",
    "opacity": r"\b(?:opacity|opaque|alpha|transparency|transparent|fade)\b|透明|淡化",
}
_PROPERTY = r"(?:position|location|size|rotation|opacity|colou?r)s?"
_PROPERTY_ZH = r"(?:位置|大小|颜色|透明度|角度)"
_FIXED = re.compile(
    r"\b(?:without (?:changing|altering|affecting)|keep|leave|preserve|do not change) "
    rf"(?:(?:the|its|their|current|original) )*{_PROPERTY}(?: and {_PROPERTY})*"
    r"(?: unchanged| fixed| intact| as is)?\b|\bwithout moving\b|"
    rf"不(?:要)?(?:改变|调整|动|改动|修改)(?:它们?的)?{_PROPERTY_ZH}|"
    rf"(?:保持)?{_PROPERTY_ZH}(?:和{_PROPERTY_ZH})*(?:保持)?不变"
)
_PRESERVE = {
    "move": r"position|location|moving|位置",
    "rotate": r"rotation|角度",
    "scale": r"size|大小",
    "opacity": r"opacity|透明度",
    "recolor": r"colou?r|颜色",
}
_UNSAFE = re.compile(
    r"\b(?:delete|remove|erase|hide|show|lock|unlock|duplicate|rename|except|not|never|without|don['’]t)\b"
    r"|删除|移除|隐藏|显示|锁定|解锁|复制|改名|不要|不许|禁止|不得|别把|别动|避免|无需|不必"
)
_SPLIT = "Specify one target group and one value per operation, or split the request."
_CLAUSE = re.compile(r"[,，;；。]|\s+(?:and|then|while|plus)\s+|并且?|然后|同时|再")
_Actions = dict[str, dict[str, str | float]]


def _paint(text: str) -> str:
    colors = set()
    for match in _HUE.finditer(text):
        # A color before a noun usually identifies an existing object.
        tail = text[match.end() :].lstrip()
        if re.match(r"[a-z\u4e00-\u9fff]", tail) and not re.match(
            r"(?:and|then|please|for|on|tint|tone|shade|fill|hue|colou?r)\b|并|同时|然后|再|吧",
            tail,
        ):
            continue
        shade, name = match.groups()
        color = COLORS.get(ALIASES.get(name, name), name.lstrip("#").upper())
        if shade in {"dark", "darker", "deep", "深"}:
            color = mix(color, "000000", 0.32)
        elif shade in {"muted", "subdued", "dusty", "低饱和度"}:
            color = mix(color, "888888", 0.45)
        elif shade:
            color = mix(color, "FFFFFF", 0.48)
        colors.add(color)
    if len(colors) > 1:
        raise EditError(_SPLIT)
    return next(iter(colors), "")


def _amounts(text: str, actions: _Actions) -> None:
    """Pin explicit units. A transparency percentage is the complement of alpha."""
    if "rotate" in actions:
        degrees = re.findall(r"(-?\d+(?:\.\d+)?)\s*(?:degrees?|deg|°|度)", text)
        if len(degrees) > 1:
            raise EditError(_SPLIT)
        if degrees:
            angle = float(degrees[0])
            if re.search(r"(?:counter|anti)[ -]?clockwise|逆时针", text):
                angle = -abs(angle)
            if not 0 < abs(angle) <= 360:
                raise EditError("Use a nonzero rotation of up to 360 degrees.")
            actions["rotate"]["degrees"] = angle
    for part in _CLAUSE.split(text):
        percentages = re.findall(r"(-?\d+(?:\.\d+)?)\s*%", part)
        if not percentages:
            continue
        scale = re.search(_ACTIONS["scale"], part)
        opacity = re.search(_ACTIONS["opacity"], part)
        if (
            len(percentages) > 1
            or bool(scale) == bool(opacity)
            or percentages[0].startswith("-")
        ):
            raise EditError(_SPLIT)
        value = float(percentages[0]) / 100
        if opacity:
            if re.search(r"\bby\b|增加|降低|减少|提高", part) or actions["opacity"]:
                raise EditError("Give an absolute opacity or transparency percentage.")
            if re.search(r"transparen|(?<!不)透明", part):
                value = 1 - value
            value = round(value, 8)
            if not 0.1 <= value <= 1:
                raise EditError("Use opacity between 10% and 100%.")
            actions["opacity"]["alpha"] = value
        else:
            if actions["scale"]:
                raise EditError(_SPLIT)
            if not re.search(r"(?:\bto\b|到|至)\s*\d", part):
                if re.search(
                    r"larger|bigger|enlarge|expand|grow|scale .*?\bup\b|放大|增大", part
                ):
                    value += 1
                elif re.search(r"smaller|shrink|scale .*?\bdown\b|缩小|减小", part):
                    value = 1 - value
            if not 0.25 <= value <= 4:
                raise EditError("Use a scale between 25% and 400%.")
            actions["scale"]["factor"] = round(value, 8)


def _motion(text: str, actions: _Actions) -> dict[str, int]:
    """Separate explicit vectors from target descriptions and property adjustments."""
    signs: dict[str, int] = {}
    for part in _CLAUSE.split(text):
        # Exclude the adjective in 'the left box' and the adverb in 'scale up'.
        part = re.sub(
            r"\b(?:the|a|this|that) (?:left|right|lower|upper)[ -](?!(?:by|to)\b)(?=[a-z])",
            "",
            part,
        )
        if not re.search(_ACTIONS["move"], part):
            if "move" not in actions and not re.search(r"\d+\s*(?:px|pixel)", part):
                part = re.sub(r"\b(?:left|right)\b", "", part)
            if re.search(_ACTIONS["opacity"] + "|" + _ACTIONS["scale"], part):
                part = re.sub(r"\b(?:lower|raise|up|down)\b|[上下]调", "", part)
        axes = [
            (axis, sign)
            for (axis, sign), pattern in _AXES.items()
            if re.search(pattern, part)
        ]
        if not axes:
            continue
        move = actions.setdefault("move", {})
        distances = re.findall(r"(-?\d+(?:\.\d+)?)\s*(?:pixels?|px|像素)", part)
        if distances and (
            len(axes) != 1
            or len(distances) != 1
            or not 0 < float(distances[0]) <= 32768
        ):
            raise EditError("Give one positive distance along each axis.")
        for axis, sign in axes:
            if axis in signs:
                raise EditError(_SPLIT)
            signs[axis] = sign
            if distances:
                move[axis] = sign * float(distances[0])
    if len(signs) == 1:
        actions["move"]["dy" if "dx" in signs else "dx"] = 0
    return signs


@dataclass
class Intent:
    actions: _Actions
    targets: tuple[str, ...]
    signs: dict[str, int]

    def check(self, steps: tuple[Step, ...]) -> None:
        if (
            len(steps) != len(self.actions)
            or {s.op for s in steps} != self.actions.keys()
        ):
            raise EditError(
                "The proposed actions differ from your request. Try separate edits."
            )
        targets = set(self.targets or steps[0].ids)
        for step in steps:
            if set(step.ids) != targets:
                raise EditError(
                    "The proposed targets do not match. Select one group and try again."
                )
            for key, value in self.actions[step.op].items():
                if getattr(step, key) != value:
                    raise EditError(
                        f"The proposed {key} does not match the requested {step.op}."
                    )
            if step.op == "move" and any(
                getattr(step, k) * v <= 0 for k, v in self.signs.items()
            ):
                raise EditError("The proposed movement has the wrong direction.")


def intent(sheet: Sheet, prompt: str, selection: Sequence[str]) -> Intent:
    text = re.sub(r"\s+", " ", prompt.casefold().replace("％", "%"))
    positive = _FIXED.sub("", text)
    if _UNSAFE.search(positive):
        raise EditError("Use a positive request for a supported visual change.")
    words = set(re.findall(r"[a-z][a-z0-9_-]*", positive))
    objects = sheet.objects
    keys = {key for key in objects if key.casefold() in words}
    unknown = words - {k.casefold() for k in keys}
    if any(re.fullmatch(r"[a-z][a-z0-9_-]*[-_]\d+", t) for t in unknown):
        raise EditError("Select an existing object or use its exact ID.")
    for match in _ORDINAL.finditer(positive):
        keys.update(resolve(sheet, match[0]))
    if selection and keys and keys != set(selection):
        raise EditError("The named objects differ from the current selection.")
    if (
        not selection
        and not keys
        and re.search(
            r"\b(?:selected|selection|these|those)\b|选中|所选|选择的", positive
        )
    ):
        raise EditError("Select the intended objects first.")
    targets = tuple(selection) or tuple(k for k in objects if k in keys)

    actions: _Actions = {
        k: {} for k, pattern in _ACTIONS.items() if re.search(pattern, positive)
    }
    if color := _paint(positive):
        actions["recolor"] = {"color": color}

    signs = _motion(positive, actions)
    if not actions:
        raise EditError("Specify a movement, color, scale, rotation or opacity.")
    if len(keys) > 1 and len(actions) > 1:
        raise EditError(_SPLIT)
    protected = " ".join(m[0] for m in _FIXED.finditer(text))
    if any(re.search(_PRESERVE[op], protected) for op in actions):
        raise EditError("The request both changes and preserves the same property.")
    _amounts(positive, actions)
    return Intent(actions, targets, signs)
