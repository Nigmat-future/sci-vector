"""A sheet is an immutable snapshot. Durable graph data is kept separate from UI state."""

from __future__ import annotations

from typing import Annotated, Literal, Self

from harness.graph import Color, Content, Graph, Identifier, ObjectLayer, Paint, Record
from harness.scene import Scene
from pydantic import Field, model_validator


class EditError(ValueError):
    """A refused operation. No partial result should be retained."""


class Native(Record):
    """Only the named slide part is ever replaced in a native revision."""

    part: str = Field(pattern=r"^ppt/slides/slide[0-9]+\.xml$")
    slide: int = Field(ge=1, le=10000)
    page_emu: tuple[int, int]
    shape_ids: dict[Identifier, int]
    connectors: frozenset[Identifier] = frozenset()


class Drawing(Record):
    """How a structure was drawn, and which of its parts are in the spotlight.

    The spotlight only changes how the sheet is shown. Saved colours stay as
    they are, so switching it off brings them back.
    """

    look: Content
    page: Color
    lit: frozenset[Identifier] = frozenset()
    # Recoloured or added objects keep their own colours in the spotlight.
    own: frozenset[Identifier] = frozenset()


Alias = Annotated[str, Field(min_length=1, max_length=96)]
AliasList = Annotated[tuple[Alias, ...], Field(max_length=8)]


class Options(Record):
    reference: str = Field(default="", pattern=r"^(?:[0-9a-f]{16})?$")
    locked: frozenset[Identifier] = frozenset()
    hidden: frozenset[Identifier] = frozenset()
    native: Native | None = None
    warnings: tuple[Content, ...] = ()
    review: frozenset[Identifier] = frozenset()
    revised: frozenset[Identifier] = frozenset()
    aliases: dict[Identifier, AliasList] = Field(default_factory=dict)
    drawing: Drawing | None = None


class Sheet(Options):
    graph: Graph

    @property
    def connectors(self) -> frozenset[str]:
        return self.native.connectors if self.native else frozenset()

    @model_validator(mode="after")
    def targets_exist(self) -> Self:
        known = self.objects.keys()
        if self.aliases.keys() - known:
            raise EditError("An alias points to an object that no longer exists.")
        missing = (self.hidden | self.locked) - known
        if missing:
            raise EditError(
                f"Unknown hidden or locked object: {', '.join(sorted(missing))}"
            )
        return self

    @property
    def objects(self) -> dict[str, ObjectLayer]:
        return {o.id: o for o in self.graph.layers}

    @property
    def invisible(self) -> frozenset[str]:
        """Hiding a node also hides its edges, without changing explicit edge visibility."""
        return self.hidden.union(
            o.id
            for o in self.graph.layers
            if o.source in self.hidden or o.target in self.hidden
        )

    def in_focus(self, obj: ObjectLayer) -> bool | None:
        """Whether the spotlight colours or greys an object. None leaves it alone."""
        d = self.drawing
        if d is None or not d.lit or obj.role != "node":
            return None
        if obj.id not in d.lit:
            return False
        return None if obj.id in d.own else True

    def shown(self, obj: ObjectLayer) -> ObjectLayer:
        """An object in the colours that the reader sees and exports."""
        d, focus = self.drawing, self.in_focus(obj)
        if d is None or focus is None:
            return obj
        from structures.spotlight import pair

        def paint(m: Paint) -> Paint:
            fill, stroke = (
                c and pair(m.name, c.upper(), d.look, d.page)[focus]
                for c in (m.fill, m.stroke)
            )
            return m.model_copy(update={"fill": fill, "stroke": stroke})

        return obj.model_copy(update={"marks": tuple(map(paint, obj.marks))})

    def flat(self) -> Self:
        """The sheet with its shown colours saved, for a deck without the switch."""
        layers = tuple(map(self.shown, self.graph.layers))
        graph = self.graph.model_copy(update={"layers": layers})
        return self.model_copy(update={"graph": graph, "drawing": None})

    def visible(self, *, only: set[str] | None = None) -> Scene:
        g, hidden = self.graph, self.invisible
        return Scene(
            g.w,
            g.h,
            g.title,
            g.poster,
            [
                self.shown(o).layer()
                for o in g.layers
                if o.id not in hidden and (only is None or o.id in only)
            ],
        )


Operation = Literal[
    "move",
    "scale",
    "rotate",
    "recolor",
    "hide",
    "show",
    "lock",
    "unlock",
    "delete",
    "rename",
    "text",
    "duplicate",
    "front",
    "back",
    "opacity",
    "connect",
    "group",
    "spotlight",
    "spotlight-off",
]
Link = Literal["arrow", "inhibition", "line"]


class Step(Record):
    """A resolved edit, independent of the language used to request it."""

    op: Operation
    ids: tuple[Identifier, ...] = Field(min_length=1, max_length=20000)
    dx: float = Field(default=0, ge=-32768, le=32768)
    dy: float = Field(default=0, ge=-32768, le=32768)
    factor: float = Field(default=1, ge=0.02, le=25)
    degrees: float = Field(default=0, ge=-3600, le=3600)
    color: Color | None = None
    text: Content = Field(default="", max_length=1024)
    alpha: float = Field(default=1, ge=0, le=1)
    mark: int | None = Field(default=None, ge=0)
    link: Link = "arrow"

    @model_validator(mode="after")
    def fields(self) -> Self:
        if len(self.ids) != len(set(self.ids)):
            raise EditError("Duplicate target in one step.")
        if self.op == "recolor" and not self.color:
            raise EditError("Choose a six-digit HTML color.")
        if self.op in {"text", "rename"} and not self.text.strip():
            raise EditError("Provide the replacement text.")
        if self.op == "group" and (len(self.ids) < 2 or not self.text.strip()):
            raise EditError("Group two or more objects under one name.")
        if self.op == "connect" and len(self.ids) != 2:
            raise EditError("Connect one object to one other object.")
        allowed = {
            "move": {"dx", "dy"},
            "duplicate": {"dx", "dy"},
            "scale": {"factor"},
            "rotate": {"degrees"},
            "opacity": {"alpha"},
            "recolor": {"color"},
            "rename": {"text"},
            "text": {"text", "mark"},
            "connect": {"link", "text"},
            "group": {"text"},
        }
        for key, field in type(self).model_fields.items():
            if (
                key not in {"op", "ids"} | allowed.get(self.op, set())
                and getattr(self, key) != field.default
            ):
                raise EditError(f"{key} is not an option for {self.op}.")
        return self
