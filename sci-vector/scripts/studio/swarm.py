"""Four isolated illustration tasks. Only reviewed, typed inserts reach a project."""

from __future__ import annotations

import json
import re
from concurrent.futures import Future
from typing import Annotated, Literal

from harness.graph import Content, Record
from harness.motifs import catalog
from harness.scene import measure
from pydantic import Field, model_validator
from semantics import providers
from semantics.task import ModelError, Task, ask

from . import assist_local
from .author import Insert, insert
from .edit import Result
from .state import Sheet

AGENTS = ("Mira", "Kai", "Sol", "Iris")
ROLES = ("left", "centre", "right", "captions")
TOOLS = tuple(obj["id"] for obj in catalog())
Agent = Literal["Mira", "Kai", "Sol", "Iris"]
Provider = Literal["codex", "claude", "api", "local"]
Position = Annotated[float, Field(ge=0, le=100, strict=True)]


class Tool(Record):
    tool: str = Field(max_length=64)
    x: Position
    y: Position
    size: float = Field(ge=8, le=100, strict=True)

    @model_validator(mode="after")
    def available(self):
        if self.tool not in TOOLS:
            raise ValueError("Unknown vector tool.")
        return self


class Drawing(Record):
    draw: tuple[Tool, ...] = Field(max_length=5)

    @model_validator(mode="after")
    def distinct(self):
        if len({(d.x, d.y, d.size) for d in self.draw}) != len(self.draw):
            raise ValueError("Duplicate placement.")
        return self


class Captions(Record):
    labels: tuple[Annotated[Content, Field(max_length=48)], ...] = Field(max_length=3)

    @model_validator(mode="after")
    def checked(self):
        if len(self.labels) not in (0, 3) or any(
            not s.strip()
            or re.search(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", s)
            for s in self.labels
        ):
            raise ValueError("Expected three short labels.")
        return self


class Draft(Record):
    Mira: Drawing
    Kai: Drawing
    Sol: Drawing
    Iris: Captions


class Turn(Record):
    agent: Agent
    provider: Provider
    instruction: Content = Field(min_length=1, max_length=1600)
    draft: Draft | None = None


class Batch(Record):
    expected: int = Field(ge=1)
    items: tuple[Insert, ...] = Field(min_length=1, max_length=18)
    preview: bool


def connections():
    """Configuration hints only. Never probe the network or read login files."""
    info = {}
    for key, label in (("codex", "Codex"), ("claude", "Claude Code")):
        try:
            providers._client(key, "SCI_VECTOR_" + key.upper())
            info[key] = {
                "label": label,
                "detail": "Uses your signed-in " + label + " client.",
            }
        except ModelError:
            info[key] = {
                "label": label,
                "error": "Install and sign in to " + label + " first.",
            }
    try:
        url, model, _, _ = providers._configured()
        info["api"] = {"label": "Your API", "detail": model + " · " + url}
    except ModelError as error:
        info["api"] = {"label": "Your API", "error": str(error)}
    local = assist_local.model_status()
    info["local"] = {
        "label": "Local model",
        **(
            {"detail": str(local["model"]) + " · loopback only."}
            if local["configured"]
            else {"error": local["message"]}
        ),
    }
    return info


def task_for(body: Turn):
    i = AGENTS.index(body.agent)
    instruction = body.instruction.strip()
    if not instruction:
        raise ModelError("Describe a three-part figure.")
    parts = [s.strip() for s in re.split(r"[|｜]", instruction)]
    if len(parts) > 1 and (len(parts) != 3 or not all(parts)):
        raise ModelError("Separate three subjects with two | characters.")
    if i == 3:
        rules = (
            "Write three concise subject labels, left to right, in the user's language. "
            "Return labels as three strings of up to 48 characters each. No title or prefixes."
        )
        reply = Captions
    else:
        if len(parts) == 3:
            instruction = parts[i]
        rules = (
            f"Draw only the {ROLES[i]} panel. "
            "For a single subject use one native illustration at x=50, y=50, size=90. "
            "For an arrangement choose up to five. Use only these tool IDs: "
            + ", ".join(TOOLS)
            + ". Each tool draws a full vector object. Positions x,y are centres in your own "
            "100 by 100 square, y down. Size is its side length from 8 to 100. "
            "Keep the objects inside your panel. Another agent writes the captions."
        )
        reply = Drawing
    data = {"agent": body.agent, "assignment": ROLES[i], "instruction": instruction}
    if body.draft is not None:
        data["draft"] = body.draft.model_dump()
        rules += (
            " Check your work against the team draft. Return an empty list to keep it "
            "or a full replacement for your own contribution only."
        )
    else:
        rules += " If no tool matches, return an empty list under the requested key."
    return Task(
        "swarm." + body.agent,
        f"You are {body.agent}, a scientific illustrator. " + rules,
        data,
        reply,
    )


def generate(body: Turn, cancelled: Future | None = None):
    task = task_for(body)
    if body.provider == "local":
        key = "labels" if body.agent == "Iris" else "draw"
        item = (
            {"type": "string", "maxLength": 48}
            if key == "labels"
            else assist_local.record(
                tool={"type": "string", "enum": list(TOOLS)},
                x={"type": "number"},
                y={"type": "number"},
                size={"type": "number"},
            )
        )
        values = assist_local.ask(
            assist_local.configuration(),
            task.system,
            json.dumps(task.data, ensure_ascii=False),
            key,
            {"type": "array", "items": item, "maxItems": 3 if key == "labels" else 5},
            cancelled=cancelled,
        )
        return task.reply.model_validate({key: values})
    return ask(task, body.provider)


def placements(agent: Agent, plan: Drawing | Captions, w: int, h: int):
    """Map local coordinates to disjoint regions of a shared canvas."""

    def centre(i):
        return w * (0.19 + i * 0.31)

    if isinstance(plan, Captions):
        width = max([measure(s, 100) / 100 for s in plan.labels] + [1])
        size = min(h * 0.044, w * 0.263 / width)
        return [
            Insert(key="text", text=s.strip(), x=centre(i), y=h * 0.827, size=size)
            for i, s in enumerate(plan.labels)
        ]
    side = min(w * 0.285, h * 0.56)
    items = []
    for tool in plan.draw:
        half = tool.size / 2
        x = min(100 - half, max(half, tool.x))
        y = min(100 - half, max(half, tool.y))
        items.append(
            Insert(
                key=tool.tool,
                size=side * tool.size / 100,
                x=centre(AGENTS.index(agent)) + (x - 50) * side / 100,
                y=0.467 * h + (y - 50) * side / 100,
            )
        )
    return items


def compose(sheet: Sheet, items: tuple[Insert, ...]) -> Result:
    # Re-run the same native tools for preview and save. The client cannot
    # provide SVG, layer IDs or operations on existing objects.
    changed = []
    for item in items:
        result = insert(sheet, item)
        sheet = result.sheet
        changed.extend(result.changed)
    return Result(sheet, tuple(changed))
