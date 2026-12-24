"""A model can suggest an edit. Only a separate reviewed command can apply it."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from harness.graph import Record
from pydantic import ConfigDict, Field, model_validator
from semantics.task import Task

from ._inventory import inventory, scope
from .edit import apply
from .state import EditError, Sheet, Step
from .targets import bounds


class Proposal(Step):
    model_config = ConfigDict(strict=True)
    op: Literal[
        "move", "scale", "rotate", "recolor", "opacity", "connect", "group", "rename"
    ]

    @model_validator(mode="after")
    def arguments(self):
        valid = {
            "move": {"dx", "dy"},
            "scale": {"factor"},
            "rotate": {"degrees"},
            "recolor": {"color"},
            "opacity": {"alpha"},
            "connect": {"link"},
            "group": {"text"},
            "rename": {"text"},
        }[self.op]
        supplied = self.model_fields_set - {"op", "ids"}
        if supplied - valid or (not supplied and self.op != "connect"):
            raise ValueError(f"Check the arguments for {self.op}.")
        return self


class EditReply(Record):
    steps: tuple[Proposal, ...] = Field(max_length=64)


_RULES = """
Propose only the requested edits to existing layer IDs. Never assume a missing
object. If anything is unclear, ambiguous or unsupported, return {"steps":[]}.
Use only op, ids and the relevant arguments. Boxes are [left, top, width, height].
Move uses relative dx and dy in canvas units, right and down positive. Scale
uses a factor between 0.25 and 4. Rotate uses degrees clockwise between -360
and 360. Recolor uses a six-digit RGB color without #. Opacity uses alpha
from 0.1 to 1. Group or rename uses text. Connect takes two IDs in source,
target order and a link of arrow, line or inhibition. On a connected pair it
redirects or restyles that connector. Do not invent wording.
"""


def edit_task(
    sheet: Sheet, prompt: str, selection: Sequence[str] = ()
) -> Task[EditReply]:
    return Task("studio.edit", _RULES, inventory(sheet, prompt, selection), EditReply)


def edit_steps(
    sheet: Sheet, reply: EditReply, selection: Sequence[str] = ()
) -> tuple[Step, ...]:
    """Validate both the proposal and its effects on the current immutable sheet."""
    layers = scope(sheet, selection)
    if not reply.steps:
        raise EditError("No clear edit was proposed. Name the targets and changes.")
    steps = []
    for proposed in reply.steps:
        fields = proposed.model_dump(exclude_unset=True)
        step = Step.model_validate(fields, strict=True)
        if set(step.ids) - layers.keys():
            raise EditError("Unknown, hidden, locked or unselected target in proposal.")
        if not (
            0.25 <= step.factor <= 4 and abs(step.degrees) <= 360 and step.alpha >= 0.1
        ):
            raise EditError(
                "The proposal exceeds the size, rotation or opacity limits."
            )
        steps.append(step)
    result = apply(sheet, steps)
    objects = result.sheet.objects
    for key in {k for s in steps if s.op == "move" for k in s.ids} & objects.keys():
        box = bounds(objects[key])
        if not (0 <= box.cx <= sheet.graph.w and 0 <= box.cy <= sheet.graph.h):
            raise EditError("The proposal would move an object off the canvas.")
    return tuple(steps)
