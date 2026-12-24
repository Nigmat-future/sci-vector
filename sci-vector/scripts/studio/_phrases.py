"""Keep quoted names and replacement text opaque while reading commands."""

from __future__ import annotations

import re

from .state import EditError

_QUOTES = {'"': '"', "'": "'", "“": "”", "‘": "’", "「": "」", "『": "』"}
_TOKEN = re.compile("\ue000([0-9]+)\ue001")


class Literals:
    def __init__(self, text: str):
        if "\ue000" in text or "\ue001" in text:
            raise EditError("Reserved characters in command.")
        self.values: list[str] = []
        parts = []
        i = 0
        while i < len(text):
            char = text[i]
            if char in _QUOTES and not (
                char == "'" and i and text[i - 1].isascii() and text[i - 1].isalnum()
            ):
                end = text.find(_QUOTES[char], i + 1)
                if end < 0:
                    raise EditError("Close the quoted name or replacement text.")
                parts.append(f"\ue000{len(self.values)}\ue001")
                self.values.append(text[i + 1 : end])
                i = end
            else:
                parts.append(char)
            i += 1
        self.masked = "".join(parts)

    def display(self, text: str) -> str:
        return _TOKEN.sub(lambda m: f"“{self.values[int(m[1])]}”", text)

    def quoted(self, text: str) -> str | None:
        match = _TOKEN.fullmatch(text)
        return self.values[int(match[1])] if match else None

    def replacement(self, text: str) -> str:
        literal = self.quoted(text)
        if literal is not None:
            return literal
        if _TOKEN.search(text) or re.search(
            r"\b(?:and|except|excluding)\b|[“”「」『』]", text, re.IGNORECASE
        ):
            raise EditError("Quote the entire replacement text.")
        return text


# Only split "and" before an action. In "the first and third receptors" it
# belongs to the target. A full stop inside a measurement is not a boundary.
_ACTION = (
    r"please|also|then|hide|show|unhide|reveal|lock|unlock|remove|delete|duplicate|copy|"
    r"bring|send|put|rename|change|replace|edit|set|adjust|make|recolou?r|colou?r|"
    r"paint|turn|move|shift|nudge|slide|translate|enlarge|grow|increase|reduce|"
    r"shrink|decrease|scale|resize|rotate|spin|align|left-align|right-align|"
    r"cent(?:er|re)|distribute|space|keep|leave|preserve|finally|"
    r"group|combine|merge|connect|join|draw|add|swap|exchange|interchange|match|"
    r"extract|isolate|separate|spread|place|give"
)
_BREAK = re.compile(
    r"[，,;；。！!\n]|\.(?=\s|$)|\s+(?:and\s+)?then\s+|"
    rf"\s+and\s+(?=(?:{_ACTION})(?:\s|$))|"
    r"\s+and\s+(?=\d+(?:\.\d+)? *% (?:bigger|larger|smaller|transparent|opaque)\b)|"
    r"然后|接着|随后|并且|再|(?:并|最后)(?=把|将|向|往|朝|[上下左右]移|移|放|缩|旋|顺|逆|调|改|设|变|染|涂|锁|解|隐|显|删|复|置|保|水平|垂直|用|让|连|交换|对调|编|组合|提取)",
    re.IGNORECASE,
)
_REST = re.compile(
    r"(?:keep|leave|preserve) (?:everything else|the rest|all (?:the )?other (?:objects|layers)|"
    r"(?:the )?other (?:objects|layers))(?: unchanged| untouched| as is| as they are| alone)?|"
    r"(?:保持)?(?:其他|其它|其余|剩余)(?:的)?(?:所有)?(?:内容|对象|元素|图层|部分|东西)?"
    r"(?:都)?(?:完全)?(?:保持)?(?:不变|不动|原样)",
    re.IGNORECASE,
)
_NEGATED = re.compile(
    r"不要|不得|不能|(?<![分区类特级])别(?!名)|不许|勿|禁止|避免|无需|不再|不想|莫要|不必|"
    r"\b(?:never|no|don['’]?t|can['’]?t|cannot|won['’]?t|shouldn['’]?t|"
    r"not|avoid|without|unless|neither|nor|instead)\b",
    re.IGNORECASE,
)
# "A, B and C" is one list. A comma before a new action still ends the clause.
_SERIES = re.compile(
    rf",\s+(?!(?:{_ACTION}|and)\b)"
    rf"(?=[^,.;，。；]*(?:,\s+(?!(?:{_ACTION})\b)[^,.;，。；]*)*\s+and\s+(?!(?:{_ACTION})\b))",
    re.IGNORECASE,
)
_NAMING = re.compile(
    r"[，,]\s*并?(?=命名|取名|起名|叫做|叫作|称为|名为|(?:and )?(?:named|called)\b)"
)


def clauses(text: str) -> list[str]:
    if _NEGATED.search(text):
        raise EditError("Use a direct positive command.")
    text = _NAMING.sub(" ", re.sub(r"分别|各自", "", text))
    text = re.sub(rf",\s+and\s+(?!(?:{_ACTION})\b)", " and ", text, flags=re.IGNORECASE)
    text = _SERIES.sub(" and ", text)
    text = re.sub(r", *(?=(?:except|excluding)\b)", " ", text, flags=re.IGNORECASE)
    result = []
    for part in _BREAK.split(text.strip().replace("％", "%")):
        value = re.sub(r"\s+", " ", part).strip()
        value = re.sub(
            r"^(?:(?:and|then|also|finally|please|only|kindly) |请|只|仅|帮我|麻烦|先)+",
            "",
            value,
            flags=re.IGNORECASE,
        )
        value = value.strip()
        if value and not _REST.fullmatch(value):
            result.append(value)
    if not 1 <= len(result) <= 16:
        raise EditError("Provide 1 to 16 edit instructions.")
    return result
