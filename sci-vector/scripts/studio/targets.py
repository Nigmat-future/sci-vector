"""Conservative bilingual object resolution. Never guess between like objects."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from hashlib import blake2s
from typing import Final

from harness.graph import ObjectLayer
from harness.motifs import catalog
from harness.scene import Box, union

from ._phrases import Literals
from .pigment import ALIASES, COLORS, family, primary
from .state import EditError, Sheet

NAMES: Final = {
    "膜受体": r"receptors?|受体",
    "受体": r"receptors?|受体",
    "receptor": r"receptors?|受体",
    "蛋白": r"proteins?|蛋白",
    "protein": r"proteins?|蛋白",
    "抗体": r"antibod(?:y|ies)|抗体",
    "antibody": r"antibod(?:y|ies)|抗体",
    "rna": r"(?<![a-z])rna\b|核糖核酸",
    "细胞": r"cells?|细胞",
    "cell": r"cells?|细胞",
    "磷脂": r"phospholipid|磷脂",
    "囊泡": r"vesicle|囊泡",
    "蛋白质": r"protein|蛋白",
    "箭头": r"arrow|edge|箭头",
    "arrow": r"arrow|edge|箭头",
    "文字": r"text|title|label|legend|文字",
    "文本": r"text|title|label|legend|文字",
    "text": r"text|title|label|legend|文字",
    "标题": r"title|heading|标题",
    "内腔": r"lumen|内腔",
    "脂质双层": r"bilayer|脂质双层",
    "外膜": r"outer membrane|外膜",
    "背景": r"background|ground|paper|背景",
    "membrane receptor": r"receptors?|受体",
    "title": r"title|heading|标题",
    "label": r"text|title|label|legend|文字",
    "标签": r"text|title|label|legend|文字",
    "edge": r"arrow|edge|connector|箭头|连线",
    "connector": r"arrow|edge|connector|箭头|连线",
    "连线": r"arrow|edge|connector|箭头|连线",
    "vesicle": r"vesicle|囊泡",
    "node": r"node|节点",
    "节点": r"node|节点",
    "background": r"background|ground|paper|背景",
    "wing": r"(?:fore|hind)?wings?|翅",
    "forewing": r"forewings?|前翅",
    "hindwing": r"hindwings?|后翅",
    "前翅": r"forewings?|前翅",
    "后翅": r"hindwings?|后翅",
    "antenna": r"antenna(?:e)?|触角",
    "触角": r"antenna(?:e)?|触角",
}
ORDINAL: Final = {
    word: i
    for i, word in enumerate(
        (
            "first",
            "second",
            "third",
            "fourth",
            "fifth",
            "sixth",
            "seventh",
            "eighth",
            "ninth",
            "tenth",
        ),
        1,
    )
}
MOTIFS: Final = {
    alias.casefold(): item["id"]
    for item in catalog()
    for alias in (item["zh"], item["id"], item["label"])
}
NUM: Final = {
    "both": 2,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
}

_POSITION = {
    (0, 0): "top left|upper left|左上角|左上方|左上",
    (1, 0): "top right|upper right|右上角|右上方|右上",
    (0, 1): "bottom left|lower left|左下角|左下方|左下",
    (1, 1): "bottom right|lower right|右下角|右下方|右下",
    (0, None): "leftmost|left|最左边|最左侧|最左|左侧|左边",
    (1, None): "rightmost|right|最右边|最右侧|最右|右侧|右边",
    (None, 0): "topmost|uppermost|top|upper|最上面|最上方|最上|上方|上面",
    (None, 1): "bottommost|lowermost|bottom|lower|最下面|最下方|最下|下方|下面",
    (0.5, 0.5): "middle|center|centre|central|正中间|中间|中央|中心",
}
PLACES = {word: xy for xy, names in _POSITION.items() for word in names.split("|")}
_PLACE = "|".join(sorted(PLACES, key=len, reverse=True))
_ORD = (
    r"(倒数)?第([一二两三四五六七八九十]|\d+)(?:个|条|只|颗|枚)?|最后一?(?:个|条|只)?|"
    r"(?:(\d+)(?:st|nd|rd|th)|(" + "|".join(ORDINAL) + r"|last|penultimate))(?= |$)"
)
_COUNT = (
    r"([一二两三四五六七八九十]|\d+)(?:个|条|只|颗|枚)|(both|two|three|four|five|\d+) "
)
_RANGE = r"(first|last) (two|three|four|five|\d+) |最?([前后])([一二两三四五六七八九十]|\d+)(?:个|条|只|颗|枚)"
_COLOR = (
    r"(#[a-f0-9]{6}|"
    + "|".join(sorted([*COLORS, *ALIASES], key=len, reverse=True))
    + r")(?:色| )"
)
_MANY = r"^(?:所有的?|全部的?|每(?:一)?个|all (?:of )?(?:the )?|each |every )"
_GENERIC = {
    "对象",
    "图层",
    "元素",
    "object",
    "objects",
    "layer",
    "layers",
    "items",
    "shapes",
}
_LIST = r"\s+(?:and|&)\s+|、|和|与|以及"
_SINGULAR = {
    "it",
    "this",
    "that",
    "this one",
    "that one",
    "它",
    "其",
    "该对象",
    "该图层",
}
_PLURAL = {
    "them",
    "these",
    "those",
    "these objects",
    "those objects",
    "它们",
    "这些对象",
    "这些图层",
}


class Clarification(EditError):
    """One unresolved phrase. Only an ID from this question is an answer."""

    def __init__(self, key: str, target: str, candidates: tuple[str, ...]):
        self.key = key
        self.target = target
        self.candidates = candidates
        phrase = target if target.startswith("“") else f"“{target}”"
        super().__init__(
            f"Which object do you mean by {phrase}? Choose one of "
            + ", ".join(candidates[:8])
            + ("…" if len(candidates) > 8 else ".")
        )


def _number(text: str) -> int:
    return NUM[text] if text in NUM else int(text)


def bounds(obj: ObjectLayer) -> Box:
    """Ink bounds without recreating the object's paths."""
    return union(m.box.box() for m in obj.marks) if obj.marks else obj.frame.box()


def _ordinal(m: re.Match[str]) -> int:
    if m[2] or m[3]:
        n = _number(m[2] or m[3])
        if n < 1:
            raise EditError("Object numbering starts at one.")
        if m[3]:
            suffix = (
                "th"
                if 11 <= n % 100 <= 13
                else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
            )
            if not m[0].endswith(suffix):
                raise EditError(f"Use {n}{suffix} for that position.")
        return -n if m[1] else n
    if m[4] == "penultimate":
        return -2
    return ORDINAL.get(m[4], -1)


@dataclass
class _Filter:
    name: str
    many: bool = False
    color: str = ""
    place: str = ""
    index: int = 0
    count: int = 0
    end: str = ""

    def read(self) -> None:
        """Consume each modifier once. Colour always filters before ranking."""
        text = re.sub(r"\b(top|bottom|lower|upper)-(left|right)\b", r"\1 \2", self.name)
        text = re.sub(r"\b(left|right|top|bottom)-most\b", r"\1most", text)
        text = re.sub(r"\bsecond(?:-| )to(?:-| )last\b", "penultimate", text)
        if m := re.search(
            rf" (?:on|at|in|from) (?:the )?(?:far )?({_PLACE})(?: corner| side)?$", text
        ):
            self.place = m[1]
            text = text[: m.start()]
        elif m := re.match(r"从([左右上下])(?:往[左右上下])?数(?:起)?的?", text):
            self.place = {"左": "left", "右": "right", "上": "top", "下": "bottom"}[
                m[1]
            ]
            text = text[m.end() :]
        if m := re.match(_RANGE, text):
            self.end = m[1] or m[3]
            self.count = _number(m[2] or m[4])
            if not self.count:
                raise EditError("Specify a positive object count.")
            text = text[m.end() :].lstrip(" 的")
        while text:
            if text in MOTIFS or text in NAMES:
                break
            if not self.place and (
                m := re.match(
                    rf"(?:from (?:the )?)?({_PLACE})(?: corner)?(?= |[^\x00-\x7f])",
                    text,
                )
            ):
                self.place = m[1]
            elif not self.index and not self.count and (m := re.match(_ORD, text)):
                self.index = _ordinal(m)
            elif not self.index and not self.count and (m := re.match(_COUNT, text)):
                self.count = _number(m[1] or m[2])
                if not self.count:
                    raise EditError("Specify a positive object count.")
            elif not self.color and (m := re.match(_COLOR, text)):
                self.color = ALIASES.get(m[1], m[1])
            else:
                break
            text = text[m.end() :].lstrip(" 的")
        query = text
        if query.endswith("s") and (query[:-1] in NAMES or query[:-1] in MOTIFS):
            query = query[:-1]
        self.name = {
            "antibodies": "antibody",
            "antennae": "antenna",
            "mitochondria": "mitochondrion",
            "nuclei": "nucleus",
            "stomata": "stoma",
            "rna链": "rna",
            "单链rna": "rna",
        }.get(query, query)

    def matches(self, obj: ObjectLayer) -> bool:
        query = self.name
        if query in {"文字", "文本", "text", "label", "标签"}:
            return bool(obj.marks) and all(m.text for m in obj.marks)
        if query in _GENERIC:
            return self.many or bool(self.color)
        if (motif := MOTIFS.get(query)) and (
            MOTIFS.get(obj.label.casefold()) == motif
            or re.fullmatch(re.escape(motif) + r"-\d+(?:-copy-\d+)*", obj.id)
        ):
            return True
        if token := NAMES.get(query):
            return bool(
                re.search(
                    r"(?<![a-z])(?:" + token + r")(?![a-z])",
                    f"{obj.role} {obj.label} {obj.id}",
                    re.IGNORECASE,
                )
            )
        return bool(query and query in (obj.label.casefold(), obj.id.casefold()))

    def tint(self, obj: ObjectLayer) -> bool:
        if not self.color:
            return True
        rgb = primary(obj)
        if self.color.startswith("#"):
            return rgb.casefold() == self.color[1:]
        if rgb.upper() == COLORS[self.color]:
            return True
        name = (
            family(COLORS[self.color])
            if self.color in {"copper", "cobalt", "indigo"}
            else self.color
        )
        return family(rgb) == name


class References:
    """Resolve named objects against one snapshot, retaining only explicit context."""

    def __init__(
        self,
        sheet: Sheet,
        prompt: str,
        selection: Sequence[str],
        clarifications: Mapping[str, str] | None = None,
    ):
        self.sheet = sheet
        self.known = sheet.objects
        self.selection = tuple(selection)
        self.focus: tuple[str, ...] | None = ()
        self.literals = Literals(prompt)
        self.answers = dict(clarifications or {})
        self._scope = blake2s(digest_size=10)
        self._scope.update(prompt.encode())
        for key in self.selection:
            self._scope.update(b"\0" + key.encode())

    def _ask(self, target: str, ids: tuple[str, ...]) -> tuple[str, ...]:
        # Bind each answer to the prompt, candidate set, and earlier choices.
        # Repeated wording in two clauses must not reuse an earlier choice.
        self._scope.update(b"\0?" + target.encode())
        for obj_id in ids:
            self._scope.update(b"\0" + obj_id.encode())
        key = "ref-" + self._scope.hexdigest()
        if key not in self.answers:
            raise Clarification(key, self.literals.display(target), ids)
        answer = self.answers.pop(key)
        if answer not in ids:
            raise EditError("Choose an ID from the current list of candidates.")
        self._scope.update(b"\0=" + answer.encode())
        return (answer,)

    def caption(self, token: str, old: str) -> tuple[str, int]:
        """A quoted replacement must name the actual text of one live mark."""
        matches = {
            obj.id: [i for i, mark in enumerate(obj.marks) if mark.text == old]
            for obj in self.known.values()
            if old and any(mark.text == old for mark in obj.marks)
        }
        if not matches:
            raise EditError("No text mark contains exactly that wording.")
        ids = tuple(matches)
        key = ids[0] if len(ids) == 1 else self._ask(token, ids)[0]
        if len(matches[key]) != 1:
            raise EditError(
                f"Several text marks in {key} match. Specify one text mark."
            )
        return key, matches[key][0]

    def _context(self, text: str) -> tuple[str, ...] | None:
        chosen = re.fullmatch(
            r"(?:当前)?(?:所选|选中|选择)(?:的)?(.*)|(?:currently )?(?:selected|selection)(?: (.+))?",
            text,
        )
        if chosen:
            ids = self.selection
            hint = (chosen[1] or chosen[2] or "").strip()
            if hint and hint not in _GENERIC | {"部分", "内容"}:
                if re.search(r"选中|选择|所选|selected|selection", hint):
                    raise EditError("Use a single selection.")
                if not set(ids) <= set(self._one("all " + hint)):
                    raise EditError(
                        "The selection does not match the requested objects."
                    )
        elif not text or text in _SINGULAR or text in _PLURAL:
            if self.focus is None:
                raise EditError("Name the next target after a copy or deletion.")
            ids = self.focus or self.selection
        else:
            return None
        if not ids or set(ids) - self.known.keys() or len(set(ids)) != len(ids):
            raise EditError("Select an object first or use its ID.")
        if len(ids) > 1 and text in _SINGULAR:
            scope = set(ids)
            return self._ask(text, tuple(k for k in self.known if k in scope))
        return ids

    def _one(self, target: str, deleting: bool = False) -> tuple[str, ...]:
        text = re.sub(
            r"^(?:the |of |把|请|将|只|给)+", "", target.strip().casefold()
        ).strip()
        many = bool(re.match(_MANY, text))
        query = re.sub(_MANY, "", text).strip()
        if not query or query in {
            "所有",
            "全部",
            "all",
            "everything",
            "every",
            "each",
            "everything else",
            "the rest",
            "所有对象",
            "一切",
        }:
            raise EditError("Specify an object type or ID.")
        if ids := self._context(query):
            return ids
        if (
            not deleting
            and self.focus
            and len(self.focus) > 1
            and (
                m := re.fullmatch(_ORD, query.removesuffix(" one").removeprefix("其中"))
            )
        ):
            return self._rank(target, self.focus, _Filter("", index=_ordinal(m)))
        literal = self.literals.quoted(
            re.sub(r"^(?:(?:object|layer) (?:named |called )?|label |名为)", "", query)
        )
        if literal is not None:
            if not literal.strip():
                raise EditError("Provide the full object name.")
            name = literal.casefold()
            hits = tuple(
                o.id
                for o in self.known.values()
                if name in (o.label.casefold(), o.id.casefold())
            )
        else:
            ids = tuple(
                key for key in self.known if key.casefold() == query.removeprefix("#")
            )
            if ids:
                return ids if len(ids) == 1 else self._ask(target, ids)
            spec = _Filter(query, many)
            # An explicit label is stronger than a spatial or ordinal prefix.
            if (
                query not in NAMES
                and query not in MOTIFS
                and any(o.label.casefold() == query for o in self.known.values())
            ):
                hits = tuple(
                    o.id for o in self.known.values() if o.label.casefold() == query
                )
            else:
                spec.read()
                if deleting and spec.name in _GENERIC:
                    raise EditError(
                        "To delete, name a specific object type or list its IDs."
                    )
                if spec.count and spec.place:
                    raise EditError(
                        "Use an ordinal with a position or name a group without a position."
                    )
                hits = tuple(
                    o.id
                    for o in self.known.values()
                    if spec.matches(o) and spec.tint(o)
                )
                if spec.end:
                    hits = (
                        hits[: spec.count]
                        if spec.end in {"first", "前"}
                        else hits[-spec.count :]
                    )
                if spec.count and len(hits) != spec.count:
                    raise EditError(
                        f"Expected {spec.count} objects matching {spec.name!r}, found {len(hits)}."
                    )
                if hits and (spec.place or spec.index):
                    hits = self._rank(target, hits, spec)
                many = many or bool(spec.count)
        if not hits:
            raise EditError(
                f"No matching object for “{self.literals.display(target)}”."
            )
        return hits if many or len(hits) == 1 else self._ask(target, hits)

    def _rank(
        self, target: str, ids: tuple[str, ...], spec: _Filter
    ) -> tuple[str, ...]:
        index = spec.index or 1
        if abs(index) > len(ids):
            raise EditError(
                f"Only {len(ids)} objects match “{self.literals.display(target)}”."
            )
        rank = index - 1 if index > 0 else index
        if not spec.place:
            return (ids[rank],)
        u, v = PLACES[spec.place]
        scores = {}
        for key in ids:
            box = bounds(self.known[key])
            x, y = box.cx / self.sheet.graph.w, box.cy / self.sheet.graph.h
            if v is None:
                scores[key] = -x if u else x
            elif u is None:
                scores[key] = -y if v else y
            else:
                scores[key] = (x - u) ** 2 + (y - v) ** 2
        score = sorted(scores.values())[rank]
        tied = tuple(key for key in ids if abs(scores[key] - score) < 0.0001)
        return tied if len(tied) == 1 else self._ask(target, tied)

    def _list(
        self, text: str, deleting: bool, within: tuple[str, ...] = ()
    ) -> tuple[str, ...]:
        parts = re.split(_LIST, text, flags=re.IGNORECASE)
        if len(parts) > 1:
            # Share a final noun only across otherwise complete ordinals.
            last = re.sub(r"^the ", "", parts[-1], flags=re.IGNORECASE)
            if m := re.match(_ORD, last, re.IGNORECASE):
                noun = last[m.end() :]
                if re.match(_COUNT, noun.strip(), re.IGNORECASE):
                    noun = ""
                parts = [
                    p + noun
                    if re.fullmatch(
                        _ORD,
                        re.sub(r"^the ", "", p, flags=re.IGNORECASE),
                        re.IGNORECASE,
                    )
                    else p
                    for p in parts[:-1]
                ] + [parts[-1]]
        ids = []
        for part in parts:
            short = re.sub(r"^the ", "", part.casefold())
            if within and (m := re.fullmatch(_ORD, short)):
                rank = _ordinal(m)
                if abs(rank) > len(within):
                    raise EditError("Exclusion is outside the named group.")
                ids.append(within[rank - 1 if rank > 0 else rank])
            else:
                ids.extend(self._one(part, deleting))
        if len(set(ids)) != len(ids):
            raise EditError("Name each target only once.")
        return tuple(ids)

    def targets(self, target: str, *, deleting: bool = False) -> tuple[str, ...]:
        text = re.sub(r"^(?:把|将|给|请|只|仅)+", "", target.strip()).strip()
        if not text:
            if deleting:
                raise EditError("Name the objects to delete.")
            return self._context("") or ()
        exclude = ""
        if m := re.fullmatch(
            r"(.+?) (?:except(?: for)?|excluding) (.+)", text, re.IGNORECASE
        ):
            text, exclude = m[1], m[2]
        elif m := re.fullmatch(r"除了?(.+?)(?:以外|之外|外)的?(.+)", text):
            exclude, text = m[1], m[2]
        if not exclude:
            return self._list(text, deleting)
        if (
            deleting
            or not re.match(_MANY, text, re.IGNORECASE)
            or re.search(_LIST, text, re.IGNORECASE)
        ):
            raise EditError(
                "Use exclusions with one explicit group and a non-delete action."
            )
        group = self._one(text)
        omit = set(self._list(exclude, False, within=group))
        if not omit < set(group):
            raise EditError("The exclusion must match part of the named group.")
        return tuple(key for key in group if key not in omit)


def resolve(
    sheet: Sheet, target: str, selection: Sequence[str] = ()
) -> tuple[str, ...]:
    refs = References(sheet, target, selection)
    return refs.targets(refs.literals.masked)
