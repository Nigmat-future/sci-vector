"""Conservative bilingual object resolution. Never guess between like objects."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from functools import cached_property
from hashlib import blake2s

from harness.graph import ObjectLayer
from harness.scene import Box, union
from semantics.lexicon import mentions

from . import _kinds as kinds
from ._evidence import Evidence
from ._nouns import (
    _COUNT,
    _MANY,
    _ORD,
    GENERIC,
    MOTIFS,
    NAMES,
    ORDINAL,
    PLACES,
    TEXT,
    Filter,
    ordinal,
)
from ._phrases import Literals
from ._relations import AND, Relation, protect, readings
from ._space import Space
from ._text import blocks
from .state import AliasList, EditError, Sheet

__all__ = ["NAMES", "ORDINAL", "Clarification", "References", "bounds", "resolve"]

Unit = tuple[str, ...]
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
_BLANKET = {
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
}


class Clarification(EditError):
    """A list answer and a deliberate new point selection are distinct choices."""

    def __init__(
        self,
        key: str,
        target: str,
        candidates: tuple[str, ...],
        *,
        guessed: bool = False,
        direction: bool = False,
        pick_key: str = "",
    ):
        self.key = key
        self.target = target
        self.candidates = candidates
        self.guessed = guessed
        self.direction = direction
        self.pick_key = pick_key
        phrase = target if target.startswith("“") else f"“{target}”"
        if direction:
            super().__init__(
                f"Check the position of {phrase}. Select the intended object first."
            )
            return
        if guessed:
            super().__init__(
                f"The drawing suggests the name {phrase} for this shape. "
                f"Confirm {', '.join(candidates)}, or rename it first."
            )
            return
        super().__init__(
            f"Which object do you mean by {phrase}? Choose one of "
            + ", ".join(candidates[:8])
            + ("…" if len(candidates) > 8 else ".")
        )


def bounds(obj: ObjectLayer) -> Box:
    """Ink bounds without recreating the object's paths."""
    return union(m.box.box() for m in obj.marks) if obj.marks else obj.frame.box()


def _flat(units: Sequence[Unit]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(key for unit in units for key in unit))


def _bare(target: str) -> str:
    """The name without the words that introduce it."""
    return re.sub(
        r"^(?:the |of |把|请|将|只|给|让|使)+", "", target.strip().casefold()
    ).strip()


def _alias_name(text: str) -> str:
    return " ".join(text.split()).casefold()


def with_aliases(sheet: Sheet, key: str, names: AliasList) -> Sheet:
    """Bind explicit local names to one layer, without touching its printed text."""
    objects = sheet.objects
    if key not in objects:
        raise EditError("Choose an existing layer.")
    if key in sheet.locked:
        raise EditError("Unlock the layer before editing its aliases.")
    occupied = {_alias_name(k) for k in objects}
    occupied.update(_alias_name(o.label) for o in objects.values() if o.id != key)
    occupied.update(
        _alias_name(name)
        for other, aliases in sheet.aliases.items()
        if other != key
        for name in aliases
    )
    clean = []
    for raw in names:
        name = " ".join(raw.split())
        if not name or not raw.isprintable() or '"' in name:
            raise EditError("Use a printable alias without double quotes.")
        token = _alias_name(name)
        if token in occupied or token.removeprefix("#") in occupied:
            raise EditError(f"“{name}” is already a name, ID or alias in this project.")
        occupied.add(token)
        clean.append(name)
    if tuple(clean) == sheet.aliases.get(key, ()):
        raise EditError("No aliases changed.")
    aliases = sheet.aliases.copy()
    if clean:
        aliases[key] = tuple(clean)
    else:
        aliases.pop(key, None)
    return sheet.model_copy(update={"aliases": aliases})


class References:
    """Resolve named objects against one snapshot, retaining only explicit context."""

    def __init__(
        self,
        sheet: Sheet,
        prompt: str,
        selection: Sequence[str],
        clarifications: Mapping[str, str] | None = None,
        evidence: Evidence | None = None,
        scope: str = "",
    ):
        self.sheet = sheet
        self.evidence = evidence or Evidence()
        # Whether the reader pointed at the object rather than naming it.
        self._pointed = False
        self.known = sheet.objects
        self.selection = tuple(selection)
        self.focus: tuple[str, ...] | None = ()
        # A paragraph of four text layers is still one "it".
        self.whole: Unit = ()
        self._named: list[tuple[tuple[str, ...], Unit]] = []
        self.literals = Literals(prompt)
        self.answers = dict(clarifications or {})
        self._scope = blake2s(digest_size=10)
        if scope:
            self._scope.update(scope.encode() + b"\0")
        self._scope.update(prompt.encode())
        for key in self.selection:
            self._scope.update(b"\0" + key.encode())

    @cached_property
    def space(self) -> Space:
        return Space(self.sheet)

    def _ask(
        self,
        target: str,
        ids: tuple[str, ...],
        *,
        guessed: bool = False,
        direction: bool = False,
        repick: bool = False,
    ) -> tuple[str, ...]:
        # Bind each answer to the prompt, candidate set, and earlier choices.
        # Repeated wording in two clauses must not reuse an earlier choice.
        self._scope.update(b"\0?" + target.encode())
        for obj_id in ids:
            self._scope.update(b"\0" + obj_id.encode())
        key = "ref-" + self._scope.hexdigest()
        pick_key = "pick-" + self._scope.hexdigest() if repick else ""
        if pick_key and pick_key in self.answers:
            answer = self.answers.pop(pick_key)
            obj = self.known.get(answer)
            if (
                not obj
                or obj.role in {"ground", "background"}
                or answer in self.sheet.invisible
                or answer in self.sheet.locked
                or not obj.marks
            ):
                raise EditError("Point to a visible, unlocked object in this drawing.")
            self._scope.update(b"\0pick")
        elif key in self.answers:
            answer = self.answers.pop(key)
            if answer not in ids:
                raise EditError("Choose an ID from the current list of candidates.")
        else:
            raise Clarification(
                key,
                self._show(target),
                ids,
                guessed=guessed,
                direction=direction,
                pick_key=pick_key,
            )
        self._pointed = True
        self._scope.update(b"\0=" + answer.encode())
        return (answer,)

    def _show(self, text: str) -> str:
        return self.literals.display(
            text.replace(f" {AND} ", " and ").replace(AND, "与")
        )

    def _choose(
        self, target: str, units: Sequence[Unit], count: int = 1
    ) -> tuple[str, ...]:
        """Ask once per object. One ID stands for every layer of its unit."""
        left = {unit[0]: unit for unit in units}
        chosen: list[Unit] = []
        for i in range(count):
            label = f"{target} ({i + 1} of {count})" if count > 1 else target
            (answer,) = self._ask(label, tuple(left))
            chosen.append(left.pop(answer))
        order = {k: i for i, k in enumerate(self.known)}
        chosen.sort(key=lambda unit: order[unit[0]])
        if count == 1:
            self.whole = chosen[0]
        return _flat(chosen)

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
            if hint and hint not in GENERIC | {"部分", "内容"}:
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
        if len(ids) > 1 and text in _SINGULAR and set(ids) != set(self.whole):
            scope = set(ids)
            return self._ask(text, tuple(k for k in self.known if k in scope))
        return ids

    def _one(self, target: str, deleting: bool = False) -> tuple[str, ...]:
        outer, self._pointed = self._pointed, False
        try:
            ids = self._find(target, deleting)
            return ids if self._pointed else self._confirm(target, ids)
        finally:
            self._pointed = outer

    def _confirm(self, target: str, ids: tuple[str, ...]) -> tuple[str, ...]:
        """Put a name that was only guessed from the page to the reader."""
        doubtful = [k for k in ids if k in self.evidence.guessed]
        if len(doubtful) > 4:
            raise EditError(
                f"{len(doubtful)} of these names are uncertain. "
                "Select the shapes instead."
            )
        for i, key in enumerate(doubtful, 1):
            label = f"{target} ({i} of {len(doubtful)})" if doubtful[1:] else target
            if len(ids) == 1:
                return self._ask(label, ids, guessed=True, repick=True)
            self._ask(label, (key,), guessed=True)
        return ids

    @cached_property
    def _aliases(self) -> dict[str, list[str]]:
        names: dict[str, list[str]] = {}
        for key, aliases in self.sheet.aliases.items():
            for name in aliases:
                names.setdefault(_alias_name(name), []).append(key)
        return names

    def _alias(self, text: str) -> tuple[str, ...] | None:
        if not self.sheet.aliases:
            return None
        name = _alias_name(text)
        hits = self._aliases.get(name)
        if not hits:
            return None
        # A later rename or import may have made a once-unique name ambiguous.
        if len(hits) != 1 or any(
            o.id != hits[0] and name in (_alias_name(o.label), o.id.casefold())
            for o in self.known.values()
        ):
            raise EditError(
                "This alias conflicts with another layer. Choose an ID or edit the alias."
            )
        self._pointed = True
        return (hits[0],)

    def _complete(self, target: str, units: Sequence[Unit]) -> tuple[str, ...]:
        """Refuse "all" when unnamed shapes look the same as the few that are named."""
        ids = _flat(units)
        twins = {k for key in ids for k in self.evidence.alike.get(key, ())}
        missed = twins & self.known.keys() - self.sheet.invisible - set(ids)
        if missed:
            raise EditError(
                f"“{self._show(target)}” names {len(ids)} of {len(ids) + len(missed)} "
                "shapes that look alike. Select every one you mean, or rename the rest first."
            )
        return ids

    def _find(self, target: str, deleting: bool) -> tuple[str, ...]:
        text = _bare(target)
        many = bool(re.match(_MANY, text)) or bool(
            re.search(r".(?:全都|全部|都)$", text)
        )
        if (
            self.sheet.aliases
            and text in self._aliases
            and (
                many
                or text in NAMES
                or text in MOTIFS
                or text in TEXT
                or text in GENERIC | _SINGULAR | _PLURAL | _BLANKET
                or re.match(
                    r"(?:currently )?(?:selected|selection)\b|(?:当前)?(?:所选|选中|选择)",
                    text,
                )
            )
        ):
            raise EditError("Quote this alias or use the object's ID.")
        query = re.sub(r"(?<=.)(?:全都|全部|都)$", "", re.sub(_MANY, "", text)).strip()
        if not query or query in _BLANKET:
            raise EditError("Specify an object type or ID.")
        if ids := self._context(query):
            self._pointed = True
            return ids
        if not deleting and re.fullmatch(
            r"(?:largest|smallest|biggest) one|(?:其中)?最[大小]的(?:那个|一个)?", query
        ):
            members = self._context("") or ()
            spec = Filter(
                query, size="small" if re.search("小|small", query) else "large"
            )
            return self._largest(target, [(k,) for k in members], spec)
        if (
            not deleting
            and self.focus
            and len(self.focus) > 1
            and (
                m := re.fullmatch(_ORD, query.removesuffix(" one").removeprefix("其中"))
            )
        ):
            return self._rank(target, [(k,) for k in self.focus], "", ordinal(m))
        literal = self.literals.quoted(
            re.sub(
                r"^(?:(?:object|layer|text|label|caption) (?:named |called )?|label |名为|文字|标签)",
                "",
                query,
            )
        )
        if literal is not None:
            if not literal.strip():
                raise EditError("Provide the full object name.")
            name = literal.casefold()
            if alias := self._alias(name):
                return alias
            hits = [
                (o.id,)
                for o in self.known.values()
                if name in (o.label.casefold(), o.id.casefold())
            ]
            if self.evidence.traced:
                lettering = [
                    unit for unit in hits if kinds.lettering(self.known[unit[0]])
                ]
                if lettering and not query.startswith(("object ", "layer ", "名为")):
                    hits = lettering
            return self._settle(target, hits, Filter("", many), deleting)
        ids = tuple(
            key for key in self.known if key.casefold() == query.removeprefix("#")
        )
        if ids:
            self._pointed = True
            return ids if len(ids) == 1 else self._ask(target, ids)
        if not many and (alias := self._alias(query)):
            return alias
        # A labelled catalogue entry has a matching key and printed legend.
        # Keep that exact lookup separate from class searches such as "all receptors".
        if not many and (motif := MOTIFS.get(query)):
            entry = self.known.get("node-" + motif)
            if (
                entry
                and MOTIFS.get(entry.label.casefold()) == motif
                and any(m.text == entry.label for m in entry.marks)
            ):
                return (entry.id,)
        # An explicit label is stronger than a spatial or ordinal prefix.
        if query not in NAMES and query not in MOTIFS and query not in TEXT:
            kind = kinds.concept(query)
            hits = [
                (o.id,)
                for o in self.known.values()
                if o.label.casefold() == query
                and not ((kind or self.evidence.traced) and kinds.lettering(o))
            ]
            if hits and not (many and kind):
                return self._settle(target, hits, Filter("", many), deleting)
        return self._noun(target, query, many, deleting)

    def _noun(
        self, target: str, query: str, many: bool, deleting: bool
    ) -> tuple[str, ...]:
        spec = Filter(query, many)
        spec.read()
        if deleting and spec.name in GENERIC:
            raise EditError("To delete, name a specific object type or list its IDs.")
        units = [] if spec.broad else self._units(spec)
        if not units and not (spec.kind or spec.name in NAMES or spec.name in MOTIFS):
            for option in readings(query):
                if found := self._related(target, option, many, deleting):
                    return self._select(target, *found, deleting)
        if spec.broad:
            raise EditError("Specify an object type or ID.")
        return self._select(target, units, spec, deleting)

    def _units(self, spec: Filter) -> list[Unit]:
        """Gather matches. Touching fragments that share one plain name are one object."""
        hits = [o for o in self.known.values() if spec.matches(o) and spec.tint(o)]
        if spec.name in TEXT:
            return blocks(hits)
        if spec.name in GENERIC:
            return [(o.id,) for o in hits]
        if self.evidence.traced and spec.name not in NAMES:
            hits = [
                o
                for o in hits
                if not (kinds.lettering(o) and o.label.casefold() == spec.name)
            ]
        order = {k: i for i, k in enumerate(self.known)}
        ids = tuple(o.id for o in hits)
        return sorted(self._parts(ids), key=lambda u: order[u[0]]) if ids else []

    def _select(
        self, target: str, units: list[Unit], spec: Filter, deleting: bool
    ) -> tuple[str, ...]:
        """Apply colour and relation first, then order, place, size and count."""
        everything = spec.many or spec.plural and not spec.index
        if len(units) == 1 and spec.place and not spec.index and spec.count <= 1:
            # A lone matching name always wins a relative ranking, even on
            # the opposite side. Ignore attached captions when judging it.
            u, v = PLACES[spec.place]
            if (u is None) != (v is None):
                unit = units[0]
                marks = [
                    m.box.box() for k in unit for m in self.known[k].marks if not m.text
                ]
                box = union(marks or [bounds(self.known[k]) for k in unit])
                page = self.sheet.graph
                at = box.cy / page.h if u is None else box.cx / page.w
                want = v if u is None else u
                if abs(at - 0.5) < 0.02 or (at > 0.5) != bool(want):
                    if len(unit) != 1 or everything:
                        raise EditError(
                            "Check the requested side and select the intended objects."
                        )
                    return self._ask(target, unit, direction=True, repick=True)
        if spec.size and units:
            if spec.place:
                units = self._half(units, spec.place)
            return self._largest(target, units, spec)
        if spec.place and everything and not spec.count and len(units) > 1:
            units = self._half(units, spec.place)
            return self._settle(target, units, spec, deleting)
        if spec.end:
            units = (
                units[: spec.count]
                if spec.end in {"first", "前"}
                else units[-spec.count :]
            )
            if len(units) != spec.count:
                raise self._miscount(spec, len(units))
            return _flat(units)
        if spec.count:
            if len(units) < spec.count or spec.many and len(units) != spec.count:
                raise self._miscount(spec, len(units))
            if len(units) == spec.count:
                return _flat(units)
            if spec.place:
                return self._nearest(target, units, spec)
            return self._choose(target, units, spec.count)
        if units and (spec.place or spec.index):
            return self._rank(target, units, spec.place, spec.index, spec)
        return self._settle(target, units, spec, deleting)

    @staticmethod
    def _miscount(spec: Filter, found: int) -> EditError:
        return EditError(
            f"Expected {spec.count} objects matching {spec.name!r}, found {found}."
        )

    def _settle(
        self, target: str, units: Sequence[Unit], spec: Filter, deleting: bool
    ) -> tuple[str, ...]:
        if not units:
            raise EditError(self._missing(target, spec))
        if (spec.many or spec.plural) and not spec.count:
            ids = self._complete(target, units)
        if len(units) == 1:
            self.whole = units[0]
            return units[0]
        if spec.many:
            return ids
        if spec.plural:
            if deleting:
                raise EditError(
                    f"{len(units)} objects match “{self._show(target)}”. Say “all” to delete every one."
                )
            return _flat(units)
        return self._choose(target, units)

    def _missing(self, target: str, spec: Filter) -> str:
        message = f"No matching object for “{self._show(target)}”."
        printed = _bare(target) if self.evidence.traced else ""
        if any(
            kinds.lettering(o)
            and (
                o.label.casefold() == printed
                or spec.kind
                and spec.kind in {k for _, _, k in mentions(o.label)}
            )
            for o in self.known.values()
        ):
            message += " Only the lettering uses that word. Quote it to edit the text."
        if spec.kind and any(map(kinds.traced, self.known.values())):
            message += (
                " Traced shapes have no names yet. Rename them or select them first."
            )
        return message

    def _place(
        self, unit: Unit, corner: tuple[float, float] | None = None
    ) -> tuple[float, float]:
        box = union(bounds(self.known[k]) for k in unit)
        x, y = box.center
        if corner and all(kinds.lettering(self.known[k]) for k in unit):
            # A wide paragraph reaches into a corner long before its centre does.
            x = box.right if corner[0] else box.x
            y = box.bottom if corner[1] else box.y
        return x / self.sheet.graph.w, y / self.sheet.graph.h

    def _half(self, units: list[Unit], place: str) -> list[Unit]:
        """ "All cells on the left" is a side of the page, not the leftmost cell."""
        u, v = PLACES[place]
        if u == 0.5:
            raise EditError("Name the objects in the middle individually.")
        kept = []
        for unit in units:
            sides = []
            for want, at in zip((u, v), self._place(unit), strict=True):
                if want is not None and abs(at - 0.5) < 0.02:
                    raise EditError(
                        f"{unit[0]} sits on the dividing line. Name the objects by ID."
                    )
                sides.append(want is None or (at > 0.5) == bool(want))
            if all(sides):
                kept.append(unit)
        return kept

    def _scores(self, units: Sequence[Unit], place: str) -> dict[Unit, float]:
        u, v = PLACES[place]
        scores = {}
        for unit in units:
            corner = (u, v) if u is not None and v is not None and u != 0.5 else None
            x, y = self._place(unit, corner)
            if v is None:
                scores[unit] = -x if u else x
            elif u is None:
                scores[unit] = -y if v else y
            else:
                scores[unit] = (x - u) ** 2 + (y - v) ** 2
        return scores

    def _in_corner(self, target: str, units: Sequence[Unit], place: str) -> list[Unit]:
        """A banner across the page is in no corner, and neither is a far object."""
        u, v = PLACES[place]
        if u is None or v is None or u == 0.5:
            return list(units)
        kept = []
        for unit in units:
            box = union(bounds(self.known[k]) for k in unit)
            x, y = self._place(unit, (u, v))
            banner = (
                box.w > 0.75 * self.sheet.graph.w or box.h > 0.75 * self.sheet.graph.h
            )
            if not banner and abs(x - u) < 0.5 and abs(y - v) < 0.5:
                kept.append(unit)
        if not kept:
            raise EditError(
                f"Nothing matching “{self._show(target)}” is in that corner."
            )
        return kept

    def _rank(
        self,
        target: str,
        units: Sequence[Unit],
        place: str,
        position: int,
        spec: Filter | None = None,
    ) -> tuple[str, ...]:
        if place:
            units = self._in_corner(target, units, place)
        index = position or 1
        if abs(index) > len(units):
            raise EditError(f"Only {len(units)} objects match “{self._show(target)}”.")
        rank = index - 1 if index > 0 else index
        if not place:
            chosen = units[rank]
            # A complete numbered series keeps its identity when paint order changes.
            if index > 0 and spec and spec.kind and not spec.color:
                labels = [self.known[u[0]].label for u in units]
                stems = {kinds.stem(label) for label in labels}
                if len(stems) == 1 or all(kinds.concept(s) == spec.kind for s in stems):
                    numbers = [kinds.number(label) for label in labels]
                    named = [u for u, n in zip(units, numbers) if n == index]
                    if len(named) > 1:
                        return self._choose(target, named)
                    if set(numbers) == set(range(1, len(units) + 1)):
                        chosen = named[0]
                    elif named and chosen != named[0]:
                        return self._choose(
                            target, [u for u in units if u in (chosen, named[0])]
                        )
            self.whole = chosen
            return chosen
        scores = self._scores(units, place)
        score = sorted(scores.values())[rank]
        tied = [unit for unit in units if abs(scores[unit] - score) < 0.0001]
        if len(tied) == 1:
            self.whole = tied[0]
            return tied[0]
        return self._choose(target, tied)

    def _nearest(self, target: str, units: list[Unit], spec: Filter) -> tuple[str, ...]:
        """Take a counted group from one side only when a clear gap separates it."""
        scores = self._scores(units, spec.place)
        ranked = sorted(units, key=scores.__getitem__)
        a, b = scores[ranked[spec.count - 1]], scores[ranked[spec.count]]
        if b - a < 0.02:
            return self._choose(target, units, spec.count)
        return _flat([unit for unit in units if unit in ranked[: spec.count]])

    def _largest(self, target: str, units: list[Unit], spec: Filter) -> tuple[str, ...]:
        """Compare drawn area. A turned copy of the same shape is not larger."""
        n = spec.count or 1
        if len(units) < n or not units:
            raise EditError(self._missing(target, spec))
        sizes = {unit: self.space.size(unit) for unit in units}
        ranked = sorted(units, key=sizes.__getitem__, reverse=spec.size == "large")
        if len(ranked) > n:
            a, b = sizes[ranked[n - 1]], sizes[ranked[n]]
            if abs(a - b) < 0.08 * max(a, b):
                close = [
                    u for u in units if abs(sizes[u] - a) < 0.08 * max(a, sizes[u])
                ]
                clear = [u for u in ranked[:n] if u not in close]
                return _flat([*clear, self._choose(target, close, n - len(clear))])
        if n == 1:
            self.whole = ranked[0]
        return _flat(ranked[:n])

    def _related(
        self, target: str, link: Relation, many: bool, deleting: bool
    ) -> tuple[list[Unit], Filter] | None:
        """Keep the subjects that stand in this relation. None if the words do not fit."""
        spec = Filter(link.subject, many)
        spec.read()
        if spec.broad:
            if deleting:
                raise EditError(
                    "To delete, name a specific object type or list its IDs."
                )
            spec.many = True
        units = self._units(spec)
        if not units:
            return None
        from ._anchors import anchors, select

        found = anchors(self, link)
        if found is None:
            raise EditError(f"Nothing is named “{self._show(link.anchor)}”.")
        kept, doubtful = select(self, link, units, found, spec.broad)
        if doubtful:
            if many or spec.many or spec.plural or spec.count:
                raise EditError(
                    f"The drawing does not settle whether {doubtful[0][0]} is meant by "
                    f"“{self._show(target)}”. Name the objects by ID."
                )
            return [self._choose(target, [*kept, *doubtful])], Filter("", False)
        if not kept:
            raise EditError(f"No matching object for “{self._show(target)}”.")
        return kept, spec

    def _list(
        self, text: str, deleting: bool, within: tuple[str, ...] = ()
    ) -> tuple[str, ...]:
        parts = re.split(_LIST, protect(text), flags=re.IGNORECASE)
        if len(parts) > 1:
            if self.sheet.aliases and _bare(text) in self._aliases:
                raise EditError(
                    "Quote this alias to distinguish it from a list of objects."
                )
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
        named = []
        for part in parts:
            short = re.sub(r"^the ", "", part.casefold())
            if within and (m := re.fullmatch(_ORD, short)):
                rank = ordinal(m)
                if abs(rank) > len(within):
                    raise EditError("Exclusion is outside the named group.")
                ids.append(within[rank - 1 if rank > 0 else rank])
            else:
                hits = self._one(part, deleting)
                ids.extend(hits)
                if not within:
                    named.append((hits, self.whole))
        if not within:
            self._named = named
        if len(set(ids)) != len(ids):
            raise EditError("Name each target only once.")
        if len(parts) > 1:
            self.whole = ()
        return tuple(ids)

    def targets(self, target: str, *, deleting: bool = False) -> tuple[str, ...]:
        text = re.sub(r"^(?:把|将|给|请|只|仅|让|使)+", "", target.strip()).strip()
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
            or re.search(_LIST, protect(text), re.IGNORECASE)
        ):
            raise EditError(
                "Use exclusions with one explicit group and a non-delete action."
            )
        group = self._one(text)
        omit = set(self._list(exclude, False, within=group))
        if not omit < set(group):
            raise EditError("The exclusion must match part of the named group.")
        return tuple(key for key in group if key not in omit)

    def units(self, text: str) -> list[Unit]:
        """The separate objects a phrase names, for verbs that treat each on its own."""
        kept = set(self.targets(text))
        rows: list[Unit] = []
        for ids, whole in self._named or [(tuple(kept), self.whole)]:
            if set(ids) == set(whole):
                rows.append(ids)
            else:
                rows.extend(self._parts(ids))
        return [unit for unit in rows if set(unit) <= kept]

    def _parts(self, ids: tuple[str, ...]) -> list[Unit]:
        if all(kinds.lettering(self.known[k]) for k in ids):
            return blocks(self.known[k] for k in ids)
        groups: dict[str, list[str]] = {}
        for key in ids:
            label = self.known[key].label
            # Two complete library objects may touch and share a name. Only
            # reconstruction fragments can stand for one drawn object.
            plain = (
                self.sheet.reference
                and re.fullmatch(r"obj_\d+", key)
                and label.strip()
                and kinds.number(label) is None
            )
            groups.setdefault(label if plain else key, []).append(key)
        if len(groups) == len(ids):
            return [(k,) for k in ids]
        return [u for g in groups.values() for u in self.space.clusters(g)]


def resolve(
    sheet: Sheet, target: str, selection: Sequence[str] = ()
) -> tuple[str, ...]:
    refs = References(sheet, target, selection)
    return refs.targets(refs.literals.masked)
