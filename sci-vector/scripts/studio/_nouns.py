"""The words that choose an object: kind, order, place, size, colour and count."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

from harness.graph import ObjectLayer
from harness.motifs import catalog

from . import _kinds as kinds
from .pigment import ALIASES, COLORS, family, primary
from .state import EditError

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
    "矩阵": r"matrix|矩阵",
    "matrix": r"matrix|矩阵",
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
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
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
    (0, None): "leftmost|left|最左边|最左侧|最左端|最左|左侧|左边",
    (1, None): "rightmost|right|最右边|最右侧|最右端|最右|右侧|右边",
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
    r"([一二两三四五六七八九十]|\d+)(?:个|条|只|颗|枚|根|段|行)|"
    r"(both|two|three|four|five|six|seven|eight|nine|ten|\d+) (?:of (?:the )?)?"
)
_RANGE = r"(first|last) (two|three|four|five|\d+) |最?([前后])([一二两三四五六七八九十]|\d+)(?:个|条|只|颗|枚)"
_COLOR = (
    r"(#[a-f0-9]{6}|"
    + "|".join(sorted([*COLORS, *ALIASES], key=len, reverse=True))
    + r")(?:色| )"
)
_SIZE = r"(largest|biggest|smallest)(?= )|(最大|最小)的?"
_PAGE = (
    r"(?:figure|page|canvas|image|slide|picture|drawing|"
    r"画面|页面|图片|画布|整张图|图)"
)
_MANY = (
    r"^(?:所有的?|全部的?|每(?:一)?(?:个|条|只|颗|根)|各个|"
    r"all (?:of )?(?:the )?|each (?:of the )?|every )"
)
GENERIC = {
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
# Only a relation such as "inside the lumen" gives these a definite extent.
BROAD = {
    "everything",
    "anything",
    "all",
    "things",
    "东西",
    "内容",
    "物体",
    "所有",
    "一切",
    "部分",
}
TEXT = {
    "文字",
    "文本",
    "text",
    "label",
    "标签",
    "段落",
    "说明文字",
    "paragraph",
    "caption",
    "lettering",
}
_HEADINGS = {"title", "标题", "heading"}


def _number(text: str) -> int:
    return NUM[text] if text in NUM else int(text)


def ordinal(m: re.Match[str]) -> int:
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


def is_place(text: str) -> bool:
    """Whether "on the right" points to the page and not to another object."""
    text = re.sub(r"^(?:the |far )+", "", text)
    text = re.sub(rf" of (?:the )?{_PAGE}$", "", text)
    text = re.sub(r"(?:[- ]hand)?(?: (?:corner|side|part|half|edge))?$", "", text)
    text = re.sub(r"\b(top|bottom|lower|upper)-(left|right)\b", r"\1 \2", text)
    return text in PLACES or bool(re.fullmatch(_PAGE, text))


@dataclass
class Filter:
    name: str
    many: bool = False
    color: str = ""
    place: str = ""
    index: int = 0
    count: int = 0
    end: str = ""
    size: str = ""
    kind: str = ""
    plural: bool = False
    broad: bool = False

    def read(self) -> None:
        """Consume each modifier once. Colour always filters before ranking."""
        text = re.sub(r"\b(top|bottom|lower|upper)-(left|right)\b", r"\1 \2", self.name)
        text = re.sub(r"\b(left|right|top|bottom)-most\b", r"\1most", text)
        text = re.sub(r"\bsecond(?:-| )to(?:-| )last\b", "penultimate", text)
        text = re.sub(r"\b(left|right)[- ]hand\b", r"\1", text)
        text = re.sub(
            rf"^(?:在)?{_PAGE}(?:中|里|上|内)?的?(?=[最左右上下中正所每全第])", "", text
        )
        text = re.sub(rf" (?:on|in|of) (?:the |this ){_PAGE}$", "", text)
        if m := re.search(
            rf" (?:on|at|in|from) (?:the )?(?:far )?({_PLACE})(?: corner| side| part| half)?$",
            text,
        ):
            self.place = m[1]
            text = text[: m.start()]
        elif m := re.match(r"从([左右上下])(?:往[左右上下])?数(?:起)?的?", text):
            self.place = {"左": "left", "右": "right", "上": "top", "下": "bottom"}[
                m[1]
            ]
            text = text[m.end() :]
        if m := re.match(_MANY, text):
            self.many = True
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
            if m := re.match(r"(?:the |这个|那个|该|this |that )", text):
                pass
            elif m := re.match(r"(?:these |those |这些|那些)", text):
                self.plural = True
            elif not self.place and (
                m := re.match(
                    rf"(?:from (?:the )?)?({_PLACE})(?: corner)?(?= |[^\x00-\x7f])",
                    text,
                )
            ):
                self.place = m[1]
            elif not self.size and (m := re.match(_SIZE, text)):
                self.size = "small" if "small" in m[0] or "小" in m[0] else "large"
            elif not self.index and not self.count and (m := re.match(_ORD, text)):
                self.index = ordinal(m)
            elif not self.index and not self.count and (m := re.match(_COUNT, text)):
                self.count = _number(m[1] or m[2])
                if not self.count:
                    raise EditError("Specify a positive object count.")
            elif not self.many and (m := re.match(_MANY, text)):
                self.many = True
            elif not self.color and (m := re.match(_COLOR, text)):
                self.color = ALIASES.get(m[1], m[1])
            else:
                break
            text = text[m.end() :].lstrip(" 的")
        self._noun(text)

    def _noun(self, text: str) -> None:
        query = {
            "antibodies": "antibody",
            "antennae": "antenna",
            "mitochondria": "mitochondrion",
            "nuclei": "nucleus",
            "stomata": "stoma",
            "bacteria": "bacterium",
            "rna链": "rna",
            "单链rna": "rna",
        }.get(text, text)
        self.broad = query in BROAD
        self.plural |= (
            query != text and text.isascii() or query in {"objects", "layers"}
        )
        single = query[:-1] if query.endswith("s") else ""
        if single and (single in NAMES or single in MOTIFS or single in TEXT):
            query, self.plural = single, True
        self.kind = kinds.concept(query)
        if self.kind and single and self.kind == kinds.concept(single):
            self.plural = True
        self.plural |= bool(single) and not self.kind and len(single) > 2
        self.name = query

    def matches(self, obj: ObjectLayer) -> bool:
        query = self.name
        if query in TEXT:
            return kinds.lettering(obj)
        if query in {"matrix", "矩阵"} and (
            kinds.lettering(obj) or obj.role in {"legend", "title"}
        ):
            return False
        if query in GENERIC:
            return self.many or bool(self.color)
        if self.broad:
            return obj.role != "ground"
        # Printed text that repeats a catalogue name is a caption, not that object.
        if (
            (motif := MOTIFS.get(query))
            and not kinds.lettering(obj)
            and (
                MOTIFS.get(obj.label.casefold()) == motif
                or re.fullmatch(re.escape(motif) + r"-\d+(?:-copy-\d+)*", obj.id)
            )
        ):
            return True
        named = bool(query) and query in (obj.label.casefold(), obj.id.casefold())
        token = NAMES.get(query)
        if self.kind and query not in _HEADINGS and self.kind != "arrow":
            # The word "cells" in a caption is lettering, not a cell.
            if kinds.lettering(obj):
                return False
            if kinds.kind(obj):
                return kinds.is_a(obj, self.kind) or named
            if kinds.mentions(obj.label):
                # A label such as "cell-state map" describes a map.
                return named
        if token:
            return bool(
                re.search(
                    r"(?<![a-z])(?:" + token + r")(?![a-z])",
                    f"{obj.role} {obj.label} {obj.id}",
                    re.IGNORECASE,
                )
            )
        if self.kind == "arrow":
            return obj.role in {"edge", "arrow"} or kinds.is_a(obj, "arrow")
        return named or self._same_name(obj)

    def _same_name(self, obj: ObjectLayer) -> bool:
        """Match "the infected cells" to its numbered layers, and T细胞3 to T cell 3."""
        if not self.name or kinds.lettering(obj):
            return False
        n = kinds.number(self.name)
        if n is None:
            words = kinds.signature(self.name)
            return kinds.stem(obj.label) == kinds.stem(self.name) or (
                len(words) > 1 and words == kinds.signature(kinds.stem(obj.label))
            )
        label = kinds.number(obj.label)
        if (kinds.number(obj.id) if label is None else label) != n:
            return False
        base = re.sub(r"[\s#-]*\d+$", "", self.name)
        if base == kinds.stem(obj.label):
            return True
        key = kinds.concept(base)
        return bool(key) and kinds.is_a(obj, key)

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
