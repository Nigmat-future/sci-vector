"""What a layer is, read strictly from its name. A cell-state map is not a cell."""

from __future__ import annotations

import re
from functools import lru_cache

from harness.graph import ObjectLayer
from semantics.lexicon import CONCEPTS, mentions
from semantics.lexicon import is_a as named_as

# "T cell 3", "Receptor 2 (copy)" and "Neuron b" keep their kind.
_TAIL = re.compile(
    r"[\s_-]*(?:#?\d{1,4}|[a-z])?(?:\s*\((?:copy|\d+)\))*\s*", re.IGNORECASE
)
_CUT = re.compile(r"[(（,，:：]|\s(?:of|in|on|with|from|at|for|to|by|and)\s")
# Names a tracer gives to shapes it cannot identify.
_TRACED = re.compile(
    r"(?:(?:compound )?contour|ellipse|circle|ring|line|triangle|diamond|polygon|"
    r"(?:rounded )?rectangle|shape|path|group|freeform|arrow candidate)[ _-]*\d*",
    re.IGNORECASE,
)


@lru_cache(maxsize=1)
def _acronyms() -> dict[str, str]:
    """Commands are read in lower case, while the vocabulary keeps "RNA" in capitals."""
    return {
        name.casefold(): c.id
        for c in CONCEPTS.values()
        for name in (c.label, c.zh, *c.aliases)
        if name != name.casefold()
    }


def _spell(text: str) -> str:
    names = _acronyms()
    return (
        re.sub(
            r"[a-z][a-z0-9+-]*",
            lambda m: (
                m[0].upper()
                if m[0] in names or m[0].endswith("s") and m[0][:-1] in names
                else m[0]
            ),
            text,
        )
        .replace("RNAS", "RNAs")
        .replace("MRNA", "mRNA")
    )


@lru_cache(maxsize=4096)
def signature(text: str) -> tuple[str, ...]:
    """Every word as a concept, or nothing. "组织样本" and "Tissue sample" agree."""
    for value in dict.fromkeys((text, _spell(text))):
        found = mentions(value)
        rest = list(value)
        for a, b, _ in found:
            rest[a:b] = " " * (b - a)
        if found and not "".join(rest).strip(" -"):
            return tuple(key for _, _, key in found)
    return ()


def concept(text: str) -> str:
    """The one concept a whole phrase names, such as "mitochondria" or "t细胞"."""
    found = signature(text.strip())
    return found[0] if len(found) == 1 else ""


@lru_cache(maxsize=4096)
def head(name: str) -> str:
    """The concept a name ends on. Empty when another word follows it."""
    phrase = _CUT.split(name, maxsplit=1)[0]
    found = mentions(phrase)
    if not found or not _TAIL.fullmatch(phrase[found[-1][1] :]):
        return ""
    return found[-1][2]


def kind(obj: ObjectLayer) -> str:
    """A clear label decides. An ID such as receptor-2 speaks for an unclear one."""
    if found := head(obj.label):
        return found
    words = re.sub(r"[_-]+", " ", re.sub(r"-copy-\d+", "", obj.id))
    return head(words) or head(_spell(words.casefold()))


def is_a(obj: ObjectLayer, wanted: str) -> bool:
    key = kind(obj)
    return bool(key) and named_as(CONCEPTS[key].label, wanted)


def traced(obj: ObjectLayer) -> bool:
    """Whether the name only counts a shape, as in "Contour 012"."""
    return bool(_TRACED.fullmatch(obj.label.strip()))


def lettering(obj: ObjectLayer) -> bool:
    return bool(obj.marks) and all(m.text for m in obj.marks)


@lru_cache(maxsize=4096)
def stem(label: str) -> str:
    """The name without its number, plural or copy suffix, for "the infected cells"."""
    text = re.sub(r"(?:\s*\(copy\))+$", "", label.casefold().strip())
    text = re.sub(r"[\s_-]*#?\d+$", "", text).strip()
    return (
        text[:-1]
        if re.search(r"[a-z]{3,}s$", text) and not text.endswith("ss")
        else text
    )


@lru_cache(maxsize=4096)
def number(label: str) -> int | None:
    match = re.search(r"(?:^|\D)(\d{1,4})(?:\s*\(copy\))*$", label.strip())
    return int(match[1]) if match else None
