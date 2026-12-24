"""Conservative bilingual object resolution. Never guess between like objects."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Final

from harness.graph import ObjectLayer
from harness.motifs import catalog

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
}
POSITION: Final = {
    "右上角": (1, 0),
    "左上角": (0, 0),
    "右下角": (1, 1),
    "左下角": (0, 1),
    "最左边": (0, None),
    "最右边": (1, None),
    "左侧": (0, None),
    "右侧": (1, None),
    "左边": (0, None),
    "右边": (1, None),
    "上方": (None, 0),
    "下方": (None, 1),
    "rightmost": (1, None),
    "leftmost": (0, None),
    "top right": (1, 0),
    "top left": (0, 0),
    "bottom left": (0, 1),
    "bottom right": (1, 1),
}


def _count(value: str) -> int:
    return NUM[value] if value in NUM else int(value)


def _query(text: str) -> str:
    key = re.sub(
        r"^(?:the |of |把|请|将|只|给|请把|请将|所有的|所有|全部|每个|all |each )+",
        "",
        text.strip(),
    )
    return key.strip(" \"'“”")


def resolve(
    sheet: Sheet, target: str, selection: Sequence[str] = ()
) -> tuple[str, ...]:
    text = target.strip().casefold()
    query = _query(text)
    known = sheet.objects
    chosen = re.fullmatch(
        r"(?:当前)?(?:所选|选中|选择)(?:的)?(.*)|(?:selected|selection)(?:\s+(.+))?",
        query,
    )
    if not text or chosen:
        if not selection or set(selection) - known.keys():
            raise EditError("Select an object first or use its ID.")
        hint = (chosen[1] or chosen[2] or "").strip() if chosen else ""
        if hint not in {
            "",
            "对象",
            "图层",
            "部分",
            "内容",
            "object",
            "objects",
            "layer",
            "layers",
        }:
            if re.search(r"选中|选择|所选|selected|selection", hint):
                raise EditError("Use a single selection.")
            if not set(selection) <= set(resolve(sheet, "all " + hint)):
                raise EditError("The selection does not match the requested objects.")
        return tuple(selection)
    if not query or query in {"all", "everything"}:
        raise EditError("Specify an object type or ID.")
    exact = tuple(k for k in known if k.casefold() == query)
    if exact:
        return exact
    many = bool(re.search(r"所有|全部|每个|\b(?:all|each)\b", text))
    labels = tuple(o.id for o in known.values() if o.label.casefold() == query)
    if labels and (len(labels) == 1 or many):
        return labels
    query = query.replace("的", "")
    place = next((p for p in POSITION if query.startswith(p)), None)
    if place:
        query = query[len(place) :].strip()
    ordinal = re.match(
        r"第([一二两三四五六七八九]|\d+)(?:个|条|只)?|(\d+)(?:st|nd|rd|th)\s+|("
        + "|".join(ORDINAL)
        + r")\s+",
        query,
    )
    amount = (
        None
        if ordinal
        else re.match(r"([一二两三四五六七八九]|\d+)(?:个|条|只)", query)
    )
    if prefix := ordinal or amount:
        query = query[prefix.end() :].strip()
    color = None
    for k in sorted([*ALIASES, *COLORS], key=len, reverse=True):
        if query.startswith((k + "色", k + " ")):
            color = ALIASES.get(k, k)
            if color in {"copper", "cobalt", "indigo"}:
                color = family(COLORS[color])
            query = query[len(k) + 1 :].strip()
            break
    if query.endswith("s") and (query[:-1] in NAMES or query[:-1] in MOTIFS):
        query = query[:-1]
    query = {
        "antibodies": "antibody",
        "antennae": "antenna",
        "mitochondria": "mitochondrion",
        "nuclei": "nucleus",
        "stomata": "stoma",
        "rna链": "rna",
        "单链rna": "rna",
    }.get(query, query)
    token = NAMES.get(query)
    motif = MOTIFS.get(query)

    def matches(o: ObjectLayer) -> bool:
        if motif and (
            MOTIFS.get(o.label.casefold()) == motif
            or re.fullmatch(re.escape(motif) + r"-\d+(?:-copy-\d+)*", o.id)
        ):
            return True
        if token:
            if query in {"文字", "文本", "text"}:
                return bool(o.marks) and all(m.text for m in o.marks)
            return bool(re.search(token, f"{o.role} {o.label} {o.id}", re.IGNORECASE))
        if query in {"对象", "图层", "objects", "layers"} and many:
            return True
        return bool(query and (o.label.casefold() == query or o.id.casefold() == query))

    hits = [
        o
        for o in sheet.graph.layers
        if matches(o) and (not color or family(primary(o)) == color)
    ]
    if amount and len(hits) != _count(amount[1]):
        raise EditError(f"Count mismatch for {query!r}: found {len(hits)}.")
    if place:
        u, v = POSITION[place]

        def distance(o: ObjectLayer) -> float:
            box = o.layer().bounds
            return (0 if u is None else (box.cx / sheet.graph.w - u) ** 2) + (
                0 if v is None else (box.cy / sheet.graph.h - v) ** 2
            )

        hits.sort(key=distance)
        if len(hits) > 1 and abs(distance(hits[0]) - distance(hits[1])) < 0.0001:
            raise EditError("Two objects are equally close. Please use an ID.")
        hits = hits[:1]
    if ordinal:
        n = ORDINAL[ordinal[3]] if ordinal[3] else _count(ordinal[1] or ordinal[2])
        hits = hits[n - 1 : n]
    if not hits:
        raise EditError(f"No matching object for “{target}”.")
    if len(hits) > 1 and not (many or amount):
        raise EditError(
            f"Multiple objects match. Use “all” or one of these IDs: {', '.join(o.id for o in hits[:8])}"
        )
    return tuple(o.id for o in hits)
