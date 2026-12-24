"""Find what a relation refers to, then test each candidate against the drawing."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from semantics.lexicon import ancestry, mentions

from . import _kinds as kinds
from ._relations import Relation
from ._space import Unsure
from .state import EditError

if TYPE_CHECKING:
    from .targets import References, Unit

_SURROUND = {"inside", "in", "outside", "on"}
_BODIES = ("vesicle", "cell", "organelle", "organism")


def _membranes(refs: References) -> list[Unit]:
    keys = [
        k
        for k, o in refs.known.items()
        if not kinds.lettering(o) and kinds.is_a(o, "membrane")
    ]
    return refs.space.clusters(keys) if keys else []


def _by_membrane(refs: References, phrase: str) -> list[Unit]:
    """A cell or vesicle is often drawn only as its membrane. Use that outline."""
    key = kinds.concept(phrase)
    if not any(k in ancestry(key) for k in _BODIES if key):
        return []
    shells = [u for u in _membranes(refs) if not refs.space.band(u)]
    named = [
        u
        for u in shells
        if any(key in {c for _, _, c in mentions(refs.known[k].label)} for k in u)
    ]
    if named:
        return named
    title = kinds.head(refs.sheet.graph.title)
    return shells if title and key in ancestry(title) and len(shells) == 1 else []


def _find(refs: References, phrase: str, name: str) -> list[Unit] | None:
    """Every object the anchor may mean. The relation decides whether it matters."""
    from ._nouns import Filter
    from .targets import Clarification

    text = phrase.strip().casefold().removeprefix("the ")
    spec = Filter(text)
    try:
        spec.read()
    except EditError:
        return None
    if spec.kind and not (
        spec.index or spec.place or spec.size or spec.color or spec.count
    ):
        units = refs._units(spec)
        if (
            name in _SURROUND
            and len(units) > 1
            and spec.kind
            in ancestry("membrane")
            | {
                "plasma-membrane",
                "lipid-bilayer",
            }
        ):
            units = refs.space.clusters(k for u in units for k in u)
        if units:
            return units
        return _by_membrane(refs, text) or None
    try:
        return [refs.targets(phrase)]
    except Clarification:
        raise
    except EditError:
        return None


def anchors(refs: References, link: Relation) -> list[list[Unit]] | None:
    """One or two anchor phrases, each with its possible objects."""
    rows = []
    for phrase in filter(None, (link.anchor, link.other)):
        units = _find(refs, phrase, link.name)
        if units is None:
            return None
        rows.append(units)
    return rows


def _wired(
    refs: References, unit: Unit, a: set[str], b: set[str] | None, name: str
) -> bool:
    """Read connectors from their recorded endpoints."""
    ends = [(refs.known[k].source, refs.known[k].target) for k in unit]
    if name == "from-to":
        return any(s in a and t in (b or ()) for s, t in ends)
    if name == "between":
        return any(
            s in a and t in (b or ()) or t in a and s in (b or ()) for s, t in ends
        )
    if name == "to":
        return any(t in a for _, t in ends)
    if name == "from":
        return any(s in a for s, _ in ends)
    if any(s in a or t in a for s, t in ends):
        return True
    return any(
        o.source in unit and o.target in a or o.target in unit and o.source in a
        for o in refs.known.values()
    )


def _test(refs: References, name: str, unit: Unit, anchor: Unit) -> bool:
    space = refs.space
    if name in {"above", "below", "left", "right"}:
        return space.beyond(unit, anchor, name)
    membrane = all(kinds.is_a(refs.known[k], "membrane") for k in anchor)
    if name == "on" or name == "in" and membrane or name == "attached":
        return space.on(unit, anchor)
    if name == "outside":
        return space.outside(unit, anchor)
    return space.inside(unit, anchor)


def _beside(
    refs: References, units: Sequence[Unit], anchor: Unit, single: bool
) -> tuple[list[Unit], list[Unit]]:
    """Near means close for the size of the anchor. The nearest of several is one object."""
    gaps = {u: refs.space.gap(u, anchor) for u in units}
    if single and len(units) > 1:
        a, b, *_ = sorted(units, key=gaps.__getitem__)
        box = refs.space.box(anchor)
        if gaps[a] <= 0.5 * min(box.w, box.h) and gaps[b] - gaps[a] > max(
            0.5 * gaps[a], 0.08 * min(box.w, box.h)
        ):
            return [a], []
    box = refs.space.box(anchor)
    reach = 0.5 * min(box.w, box.h)
    near = [u for u in units if gaps[u] <= reach]
    return near, [u for u in units if reach < gaps[u] <= 1.25 * reach]


def select(
    refs: References,
    link: Relation,
    units: Sequence[Unit],
    found: list[list[Unit]],
    broad: bool,
) -> tuple[list[Unit], list[Unit]]:
    """Return the clear matches and the ones the drawing leaves open."""
    name = link.name
    phrase = link.anchor.casefold()
    from ._nouns import Filter

    spec = Filter(phrase.strip().removeprefix("the "))
    spec.read()
    plural = spec.plural or spec.many or spec.count > 1

    def judge(anchor: Unit) -> tuple[list[Unit], list[Unit]]:
        pool = [u for u in units if not set(u) & set(anchor)]
        if name in {"connected", "to", "from", "between", "from-to"} or (
            name == "attached"
            and any(_wired(refs, u, set(anchor), None, name) for u in pool)
        ):
            other = {k for u in found[1] for k in u} if len(found) > 1 else None
            return [u for u in pool if _wired(refs, u, set(anchor), other, name)], []
        if name == "near":
            single = not (broad or plural_subject(link))
            return _beside(refs, pool, anchor, single)
        yes, unsure = [], []
        for unit in pool:
            try:
                if _test(refs, name, unit, anchor):
                    yes.append(unit)
            except Unsure:
                unsure.append(unit)
        return yes, unsure

    choices = found[0]
    results = [judge(anchor) for anchor in choices]
    if len(choices) > 1 and not plural and any(r != results[0] for r in results):
        chosen = refs._choose(link.anchor, choices)
        return judge(next(u for u in choices if set(u) == set(chosen)))
    kept = [u for u in units if any(u in yes for yes, _ in results)]
    doubtful = [u for u in units if u not in kept and any(u in no for _, no in results)]
    return kept, doubtful


def plural_subject(link: Relation) -> bool:
    from ._nouns import Filter

    spec = Filter(link.subject)
    spec.read()
    return spec.many or spec.plural or spec.count > 1
