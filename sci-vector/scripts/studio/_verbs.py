"""Verbs that relate objects to each other, compiled into ordinary steps."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Final

from harness.scene import Box, union

from . import _kinds as kinds
from ._assembly import link_kind
from ._layout import placed
from .pigment import primary
from .state import EditError, Link, Step
from .targets import Clarification, References, Unit, bounds

_PROPERTY: Final = {
    "size": "size", "big": "size", "large": "size", "small": "size",
    "大小": "size", "尺寸": "size", "大": "size", "小": "size",
    "color": "color", "colour": "color", "颜色": "color",
    "width": "width", "wide": "width", "宽度": "width", "宽": "width",
    "height": "height", "tall": "height", "high": "height", "高度": "height", "高": "height",
}  # fmt: skip
_ZH_PROPERTY = r"颜色|大小|尺寸|宽度|高度"
_ALIKE = [
    re.compile(p)
    for p in (
        r"(?:make|give|set|turn|paint|colou?r) (?P<a>.+?) (?:to )?(?:be )?(?:in )?(?:the )?same (?P<p>size|colou?r|width|height) (?:as|like) (?P<b>.+)",
        r"match (?:the )?(?P<p>size|colou?r|width|height) of (?P<a>.+?) (?:to|with) (?:(?:that|the (?:size|colou?r|width|height)) of )?(?P<b>.+)",
        r"match (?P<a>.+?)['’]s (?P<p>size|colou?r|width|height) (?:to|with) (?P<b>.+?)(?:['’]s(?: (?:size|colou?r|width|height))?)?",
        r"make (?P<a>.+?) as (?P<p>big|large|small|wide|tall|high) as (?P<b>.+)",
        rf"(?P<a>.+?)(?:的(?P<p>{_ZH_PROPERTY}))?(?:改成|改为|改得|调成|调整为|调整到|设为|变成|变得|换成|涂成|做成)(?:和|与|跟|同)(?P<b>.+?)(?:的(?:{_ZH_PROPERTY}))?(?:一样|相同|一致|同样)的?(?P<q>{_ZH_PROPERTY}|[大小宽高])?",
        rf"(?P<a>.+?)(?:的(?P<p>{_ZH_PROPERTY}))?(?:和|与|跟|同)(?P<b>.+?)(?:的(?:{_ZH_PROPERTY}))?(?:一样|相同|一致|同样)的?(?P<q>{_ZH_PROPERTY}|[大小宽高])?",
        rf"(?P<a>.+?)(?:和|与|跟|同)(?P<b>.+?)(?:的)?(?P<p>{_ZH_PROPERTY})(?:保持)?(?:一样|相同|一致)",
    )
]
_SWAP = [
    re.compile(p)
    for p in (
        r"(?:swap|exchange|switch|interchange) (?:the )?(?:positions?|places|locations?) of (.+)",
        r"(?:swap|exchange|switch|interchange) (.+?)(?:['’]s?)?(?: (?:positions|places|around))?",
        r"(?:交换|对调|调换|互换)(.+?)(?:的)?(?:位置)?",
        r"(.+?)(?:的位置)?(?:互换|对调|交换|调换)(?:一下)?(?:位置)?",
    )
]
_LINKS: Final[dict[str, Link]] = {
    "inhib": "inhibition", "blunt": "inhibition", "t-bar": "inhibition", "t bar": "inhibition",
    "抑制": "inhibition", "t形": "inhibition", "t型": "inhibition",
    "arrow": "arrow", "箭头": "arrow",
    "line": "line", "线": "line",
}  # fmt: skip
_KIND = (
    r"(?:(?:inhibition|inhibitory|blunt(?:[- ]end(?:ed)?)?|activation) (?:arrow|bar|line|edge)|"
    r"t[- ]bar|(?:straight |plain )?line|arrow)"
)
_KIND_ZH = r"(?:抑制(?:箭头|符号|线|标记)|[tT][形型]?线|激活箭头|箭头|直线|连线|线)"
_CONNECT = [
    re.compile(p)
    for p in (
        rf"(?:connect|link|join) (?P<both>.+) (?:with|by|using|via) (?:an? |the )?(?P<k>{_KIND})",
        rf"(?:draw|add|put|insert) (?:an? )?(?P<k>{_KIND}) (?:from|between) (?P<both>.+)",
        r"(?:connect|link|join) (?P<both>.+)",
        rf"用(?:一)?(?:条|个|根)?(?P<k>{_KIND_ZH})(?:来)?(?:连接|相连)(?P<both>.+)",
        rf"用(?:一)?(?:条|个|根)?(?P<k>{_KIND_ZH})(?:把|将)?(?P<both>.+?)(?:连接起来|连起来|相连|连接)?",
        rf"(?:从|在)?(?P<both>.+?)(?:之间)?(?:画|加|添加|加上|画上)(?:上)?(?:一)?(?:条|个|根)?(?P<k>{_KIND_ZH})",
        rf"(?P<a>.+?)用(?:一)?(?:条|个|根)?(?P<k>{_KIND_ZH})(?:连接到|连到|指向|连向|接到|和|与)(?P<b>.+?)(?:相连|连接)?",
        r"(?P<a>.+?)(?:连接到|连到|连向|接到)(?P<b>.+)",
    )
]
_REVERSE = [
    re.compile(p)
    for p in (
        r"(?:reverse|flip|turn around)(?: the direction of)? (?P<e>.+?)(?:['’]s direction)?",
        r"(?:make|point) (?P<e>.+?) (?:point )?(?:the other way|the opposite way|backwards?)",
        r"(?P<e>.*?)(?:的)?(?:方向)?(?:反过来|倒过来|反向|反转|掉头|调头|调转|颠倒)(?:过来|一下|方向)*",
        r"(?:反转|调转|颠倒)(?P<e>.+?)(?:的方向)?",
    )
]
_RELINK = [
    re.compile(p)
    for p in (
        rf"(?:make|turn|change|convert|switch) (?P<e>.+) (?:in)?to (?:an? )?(?P<k>{_KIND})",
        rf"(?:make|turn) (?P<e>.+) an? (?P<k>{_KIND})",
        rf"(?P<e>.*?)(?:改成|改为|变成|变为|换成|设为)(?:一)?(?:条|个|根)?(?P<k>{_KIND_ZH})",
    )
]
_JOINTS = [
    " to ",
    " with ",
    " and ",
    "连接到",
    "连到",
    "指向",
    "连向",
    "接到",
    "到",
    "和",
    "与",
    "跟",
]
_NAMED = r"(?:named|called|under the name|under|as|and (?:name|call) (?:it|them))"
_GROUP = [
    re.compile(p, re.IGNORECASE)
    for p in (
        rf"(?:group|combine|merge) (.+?)(?: together)?(?: into (?:an? |one )(?:single )?(?:group|object))?(?: {_NAMED} (.+))?",
        r"(.+?)(?:编成|编为|组成|组合成|组合为|合并成|合并为|合成|归为|归成)(?:同一个|一个|一)?组(?:合)?(?: ?(?:命名为|取名为|起名为|叫做|叫作|叫|称为|名为) ?(.+))?",
        r"(.+?)(?:编组|组合起来|组合|成组|合并)(?: ?(?:命名为|取名为|起名为|叫做|叫作|叫|称为|名为) ?(.+))?",
        r"(?:编组|组合|合并)(.+?)(?: ?(?:命名为|取名为|起名为|叫做|叫作|叫|称为|名为) ?(.+))?",
    )
]
_EXTRACT = [
    re.compile(p)
    for p in (
        r"(?:extract|isolate|separate|split|lift) (.+?)(?: out)?(?: (?:as|into|in) (?:(?:its|their|an?|one|own|separate|individual|independent|distinct) )*(?:groups?|objects?|layers?))?",
        r"(?:make|turn) (.+?) (?:into )?(?:its|their) own (?:groups?|objects?|layers?)",
        r"(.+?)(?:单独|逐个|逐一|一个个)?(?:地)?(?:提取|抽取|拆分|分离|独立|抠)(?:出来|出)?(?:来)?(?:(?:成|为|作为)(?:单独的?|独立的?)?(?:一个|一)?(?:组|对象|图层|编组))?",
    )
]
_SIDES: Final = {
    "above": "above", "over": "above", "below": "below", "under": "below",
    "to the left of": "left", "left of": "left", "to the right of": "right", "right of": "right",
    "inside": "inside", "into": "inside", "in the middle of": "inside",
    "next to": "", "beside": "",
    "上方": "above", "上面": "above", "下方": "below", "下面": "below",
    "左边": "left", "左侧": "left", "右边": "right", "右侧": "right",
    "里面": "inside", "内部": "inside", "中间": "inside", "中央": "inside",
    "旁边": "", "附近": "",
}  # fmt: skip
_PLACE = [
    re.compile(
        r"(?:move|put|place|position|shift) (.+?) ("
        + "|".join(k for k in sorted(_SIDES, key=len, reverse=True) if k.isascii())
        + r") (.+)"
    ),
    re.compile(
        r"(.+?)(?:移动|移|放置|放|挪动|挪)(?:到|在|至)(.+?)的?("
        + "|".join(k for k in _SIDES if not k.isascii())
        + ")"
    ),
]


def _box(refs: References, unit: Unit, prior: Sequence[Step]) -> Box:
    return union(bounds(placed(refs, k, prior)) for k in unit)


def _ends(refs: References, text: str) -> tuple[Unit, Unit] | None:
    """Split "A to B" where both sides name one object."""
    trouble: EditError | None = None
    for joint in _JOINTS:
        for m in re.finditer(re.escape(joint), text):
            a, b = text[: m.start()], text[m.end() :]
            if not a.strip() or not b.strip():
                continue
            try:
                left, right = refs.units(a), refs.units(b)
            except Clarification:
                raise
            except EditError as exc:
                trouble = trouble or exc
                continue
            if len(left) == len(right) == 1:
                return left[0], right[0]
            trouble = trouble or EditError("Connect one object to one other object.")
    if trouble:
        raise trouble
    return None


def _connect(refs: References, text: str) -> list[Step] | None:
    for pattern in _CONNECT:
        m = pattern.fullmatch(text)
        if not m:
            continue
        parts = m.groupdict()
        if both := parts.get("both"):
            ends = _ends(refs, both)
        else:
            left, right = refs.units(parts["a"] or ""), refs.units(parts["b"] or "")
            ends = (left[0], right[0]) if len(left) == len(right) == 1 else None
        if ends is None:
            raise EditError("Name the two objects to connect.")
        if any(len(unit) > 1 for unit in ends):
            raise EditError("Group the layers of each end before connecting them.")
        name = (parts.get("k") or "arrow").casefold()
        link = next(v for k, v in _LINKS.items() if k in name)
        return [Step(op="connect", ids=(ends[0][0], ends[1][0]), link=link)]
    return None


def _redirect(refs: References, text: str) -> list[Step] | None:
    """Correct an arrow in place: its direction, or whether it promotes or inhibits."""
    for pattern in [*_REVERSE, *_RELINK]:
        m = pattern.fullmatch(text)
        if not m:
            continue
        ids = refs.targets(m["e"])
        edges = [refs.known[k] for k in ids]
        if not all(o.source and o.target for o in edges):
            return None
        steps = []
        for edge in edges:
            kind = link_kind(edge)
            if not kind or (kind == "line" and pattern in _REVERSE):
                raise EditError(f"{edge.id} has no direction to change.")
            ends = (edge.source, edge.target)
            if pattern in _REVERSE:
                ends = ends[::-1]
            else:
                kind = next(v for k, v in _LINKS.items() if k in m["k"].casefold())
            steps.append(Step(op="connect", ids=ends, link=kind))
        return steps
    return None


def _swap(refs: References, text: str, prior: Sequence[Step]) -> list[Step] | None:
    m = next((m for p in _SWAP if (m := p.fullmatch(text))), None)
    if not m:
        return None
    units = refs.units(m[1].replace(" with ", " and "))
    if len(units) != 2:
        raise EditError(f"Name exactly two objects to swap, not {len(units)}.")
    a, b = (_box(refs, u, prior) for u in units)
    dx, dy = b.cx - a.cx, b.cy - a.cy
    if abs(dx) + abs(dy) < 1e-6:
        raise EditError("The two objects already share one position.")
    return [
        Step(op="move", ids=units[0], dx=dx, dy=dy),
        Step(op="move", ids=units[1], dx=-dx, dy=-dy),
    ]


def _alike(refs: References, text: str, prior: Sequence[Step]) -> list[Step] | None:
    m = next(
        (
            m
            for p in _ALIKE
            if (m := p.fullmatch(text)) and any(m.groupdict().get(k) for k in "pq")
        ),
        None,
    )
    if not m:
        return None
    named = {_PROPERTY[v] for k in "pq" if (v := m.groupdict().get(k))}
    if len(named) != 1:
        raise EditError("Match one property at a time, such as size or colour.")
    (what,) = named
    models = refs.units(m["b"])
    if len(models) != 1:
        raise EditError(
            f"“{refs.literals.display(m['b'])}” names {len(models)} objects. Match one."
        )
    model = models[0]
    subjects = refs.units(m["a"])
    if any(set(u) & set(model) for u in subjects):
        raise EditError("Match an object to a different one.")
    ids = tuple(k for u in subjects for k in u)
    if what == "color":
        chief = max(model, key=refs.space.size_of)
        color = primary(refs.known[chief]).upper()
        # An earlier recolour in this command already changed the model.
        color = next(
            (s.color for s in reversed(prior) if s.color and chief in s.ids), color
        )
        if all(primary(refs.known[k]).upper() == color for k in ids):
            raise EditError("They already share that colour.")
        return [Step(op="recolor", ids=ids, color=color)]
    if any(len(u) > 1 for u in (*subjects, model)):
        raise EditError("Group the layers of each object before matching sizes.")
    target = _box(refs, model, prior)
    steps = []
    for unit in subjects:
        box = _box(refs, unit, prior)
        if what == "size":
            # Compare drawn area, so a turned copy of one shape keeps its size.
            factor = (refs.space.size(model) / max(1, refs.space.size(unit))) ** 0.5
            for step in prior:
                if step.op == "scale":
                    factor *= step.factor if model[0] in step.ids else 1
                    factor /= step.factor if unit[0] in step.ids else 1
        else:
            factor = target.w / box.w if what == "width" else target.h / box.h
        if abs(factor - 1) > 0.02:
            steps.append(Step(op="scale", ids=unit, factor=round(factor, 4)))
    if not steps:
        raise EditError(f"They already share that {what}.")
    return steps


def _own_groups(refs: References, text: str) -> list[Step] | None:
    m = next((m for p in _EXTRACT if (m := p.fullmatch(text))), None)
    if not m:
        return None
    units = refs.units(m[1])
    loose = [k for u in units for k in u if len(u) == 1 and kinds.traced(refs.known[k])]
    if len(loose) > 1:
        units = [u for u in units if u[0] not in loose] + refs.space.clusters(loose)
    split = [u for u in units if len(u) > 1]
    if not split:
        raise EditError(
            f"Each of the {len(units)} objects is already its own group."
            if len(units) > 1
            else f"{units[0][0]} is already its own group."
        )
    steps = []
    for i, unit in enumerate(split, 1):
        name = max(
            (refs.known[k] for k in unit), key=lambda o: refs.space.size_of(o.id)
        ).label
        name = re.sub(r"[\s_-]*\d+$", "", name) or "Group"
        steps.append(
            Step(op="group", ids=unit, text=f"{name} {i}" if len(split) > 1 else name)
        )
    return steps


def _group(refs: References, raw: str) -> list[Step] | None:
    m = next((m for p in _GROUP if (m := p.fullmatch(raw))), None)
    if not m:
        return None
    ids = refs.targets(m[1])
    if m[2]:
        name = refs.literals.replacement(m[2].strip())
    else:
        stems = {re.sub(r"[\s_-]*\d+$", "", refs.known[k].label) for k in ids}
        name = stems.pop() if len(stems) == 1 else "Group"
    return [Step(op="group", ids=ids, text=name or "Group")]


def beside(refs: References, text: str, prior: Sequence[Step]) -> list[Step] | None:
    """Place one object against another, centred on it, with a small clear gap."""
    found = None
    if m := _PLACE[0].fullmatch(text):
        found = m[1], m[2], m[3]
    elif m := _PLACE[1].fullmatch(text):
        found = m[1], m[3], m[2]
    if not found:
        return None
    side = _SIDES[found[1]]
    if not side:
        raise EditError("Say above, below, left of or right of that object.")
    anchors = refs.units(found[2])
    subject = refs.targets(found[0])
    if len(anchors) != 1 or set(anchors[0]) & set(subject):
        raise EditError("Place the object beside one other object.")
    a, b = _box(refs, subject, prior), _box(refs, anchors[0], prior)
    gap = 0.02 * min(refs.sheet.graph.w, refs.sheet.graph.h)
    dx, dy = b.cx - a.cx, b.cy - a.cy
    if side == "above":
        dy = b.y - gap - a.bottom
    elif side == "below":
        dy = b.bottom + gap - a.y
    elif side == "left":
        dx = b.x - gap - a.right
    elif side == "right":
        dx = b.right + gap - a.x
    refs.focus = subject
    page = refs.sheet.graph
    if not (0 <= a.cx + dx <= page.w and 0 <= a.cy + dy <= page.h):
        raise EditError("There is no room for it on that side.")
    return [Step(op="move", ids=subject, dx=dx, dy=dy)]


def arrange(refs: References, raw: str, prior: Sequence[Step]) -> list[Step] | None:
    """Try each relational verb. None leaves the clause to the ordinary ones."""
    text = raw.casefold()
    steps = (
        _swap(refs, text, prior)
        or _alike(refs, text, prior)
        or _redirect(refs, text)
        or _connect(refs, text)
        or _own_groups(refs, text)
        or _group(refs, raw)
    )
    if steps:
        joined = steps[0].op in {"connect", "group"}
        refs.focus = (
            None if joined else tuple(dict.fromkeys(k for s in steps for k in s.ids))
        )
    return steps
