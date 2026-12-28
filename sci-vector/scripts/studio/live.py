"""One shared canvas for many agents. Each cursor is one agent session.

Agents draw through a small MCP endpoint on the loopback server. A call is held
until its stroke has been drawn, so a cursor only ever moves for real work and an
agent cannot send a whole picture in one burst. The figure is saved once, on Apply.
"""

from __future__ import annotations

import asyncio
import base64
import json
import re
import secrets
import time
from collections import deque
from dataclasses import dataclass, field, replace
from typing import Annotated, Any, Literal
from xml.sax.saxutils import escape, quoteattr

from harness.graph import Content, Graph, Identifier, ObjectLayer, Record
from harness.scene import Box, Layer, Mark, Scene, d_path, typeface, union
from pydantic import Field, ValidationError

from .edit import Result
from .live_camera import Camera
from .live_ink import (
    DRAW,
    MarkId,
    Number,
    Spot,
    Spots,
    Tint,
    crop,
    distance,
    ink,
    resample,
    tint,
    wire,
)
from .state import EditError, Sheet

NAMES = (
    "Mira", "Kai", "Sol", "Iris", "Noa", "Remy", "Juno", "Theo",
    "Ada", "Lin", "Otto", "Vera", "Milo", "Yuna", "Ezra", "Cleo",
    "Hugo", "Lena", "Arlo", "Suki", "Finn", "Nora", "Idris", "Wren",
    "Leo", "Maya", "Rafa", "Elin", "Bo", "Tess", "Zane", "Pia",
)  # fmt: skip
MAX_AGENTS = len(NAMES)
MAX_MARKS = 24000
OVER = frozenset({"done", "failed", "stopped"})
UNSEEN = 9  # strokes an agent may make before it has to look again
SPEED = 760  # figure units per second on a canvas 1600 wide


class Look(Record):
    """See the shared canvas as it is now, including everybody's work. Give a region to zoom in."""

    region: Annotated[list[Number], Field(min_length=4, max_length=4)] | None = Field(
        default=None, description="[x, y, width, height] in canvas units."
    )


class Change(Record):
    """Change your own earlier work. Name a layer of yours, or list your mark IDs."""

    action: Literal["delete", "move", "recolor", "opacity", "stack"]
    layer: str | None = Field(default=None, max_length=60)
    marks: Annotated[list[MarkId], Field(max_length=300)] | None = None
    dx: Number = 0
    dy: Number = 0
    color: Tint | None = None
    opacity: float | None = Field(default=None, gt=0, le=1)
    z: int | None = Field(default=None, ge=0, le=100, description="New stacking for a layer.")


class Say(Record):
    """Send the other agents one short note, for example to agree where two forms meet."""

    text: Annotated[Content, Field(min_length=1, max_length=140)]


class Done(Record):
    """Finish. Call this once you have checked your work on the canvas."""

    summary: Annotated[Content, Field(max_length=200)] = ""


OTHER = {"look": Look, "change": Change, "say": Say, "done": Done}
MODELS = {name: model for name, (model, _) in DRAW.items()} | OTHER


class Guide(Record):
    name: Annotated[Content, Field(max_length=60)]
    points: Spots
    note: Annotated[Content, Field(max_length=200)] = ""


class Part(Record):
    role: Annotated[Content, Field(max_length=80)] = Field(description="What this agent draws.")
    region: Annotated[list[Number], Field(min_length=4, max_length=4)] = Field(
        description="[x, y, width, height]"
    )
    z: Annotated[list[int], Field(min_length=2, max_length=2)] = Field(
        description="Lowest and highest stacking this agent may use, 0 to 100."
    )
    brief: Annotated[Content, Field(max_length=900)]


class Plan(Record):
    """The drawing that every agent agrees on before the first stroke."""

    title: Annotated[Content, Field(max_length=100)]
    concept: Annotated[Content, Field(max_length=900)]
    light: Spot = Field(description="Direction toward the main light, such as [-0.7,-0.7].")
    palette: Annotated[list[Annotated[Content, Field(max_length=80)]], Field(max_length=20)] = Field(
        description="Each entry is 'use: #RRGGBB, #RRGGBB, ...' from shadow to light."
    )
    guides: Annotated[list[Guide], Field(max_length=16, default_factory=list)]
    parts: Annotated[list[Part], Field(min_length=1, max_length=MAX_AGENTS)]


@dataclass
class Sketch:
    """A named layer that belongs to one agent."""

    id: str
    agent: str
    label: str
    z: int
    order: int
    marks: dict[str, Mark] = field(default_factory=dict)
    svg: dict[str, str] = field(default_factory=dict)

    def put(self, key: str, mark: Mark) -> None:
        self.marks[key] = mark
        self.svg[key] = element(mark)

    def drop(self, key: str) -> None:
        del self.marks[key], self.svg[key]


@dataclass
class Agent:
    name: str
    token: str
    part: Part | None = None
    state: str = "waiting"
    strokes: int = 0
    marks: int = 0
    unseen: int = 0
    seen: int = 0
    calls: int = 0
    tip: tuple[float, float] | None = None
    notes: deque = field(default_factory=lambda: deque(maxlen=6))
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


def schema(model) -> dict[str, Any]:
    data = model.model_json_schema()
    data.pop("description", None)
    data.pop("title", None)
    return data


TOOLS = [
    {
        "name": name,
        "description": " ".join((model.__doc__ or "").split()),
        "inputSchema": schema(model),
        "annotations": {
            "readOnlyHint": name == "look",
            "destructiveHint": False,
            "openWorldHint": False,
        },
    }
    for name, model in MODELS.items()
]


class Canvas:
    """The figure while agents draw on it. All state changes run on one event loop."""

    def __init__(self, sheet: Sheet, count: int, *, budget: int = 45, pace: float = 1):
        if not 1 <= count <= MAX_AGENTS:
            raise EditError(f"Choose 1 to {MAX_AGENTS} agents.")
        self.sheet = sheet
        self.w, self.h = sheet.graph.w, sheet.graph.h
        self.base = sheet.visible()
        self.under = "".join(element(m) for layer in self.base.layers for m in layer.marks)
        self.budget = budget
        self.pace = pace
        self.plan: Plan | None = None
        self.agents = {n: Agent(n, secrets.token_urlsafe(24)) for n in NAMES[:count]}
        self.layers: dict[str, Sketch] = {}
        self.owner: dict[str, Sketch] = {}
        self.log: list[dict[str, Any]] = []
        self.began = time.monotonic()
        self.closed = False
        self.made = 0
        self.share = min(3200, MAX_MARKS // count)
        self.camera = Camera()

    # Events

    def clock(self) -> float:
        return round(time.monotonic() - self.began, 3)

    def emit(self, kind: str, agent: str = "", **data) -> dict[str, Any]:
        event = {"n": len(self.log) + 1, "t": self.clock(), "kind": kind, "agent": agent, **data}
        self.log.append(event)
        return event

    def status(self, agent: Agent, state: str, **data) -> None:
        if agent.state != state:
            agent.state = state
            self.emit("state", agent.name, state=state, **data)

    def begin(self, plan: Plan) -> None:
        if len(plan.parts) != len(self.agents):
            raise EditError("The plan needs one part for each agent.")
        self.plan = plan
        for agent, part in zip(self.agents.values(), plan.parts):
            agent.part = part
        self.emit(
            "plan", title=plan.title, concept=plan.concept,
            parts=[{"agent": n, "role": a.part.role, "region": a.part.region} for n, a in self.agents.items()],
        )  # fmt: skip

    def close(self) -> None:
        self.closed = True
        self.camera.close()

    def retire(self, agent: Agent, summary: str) -> None:
        """End one agent early. Its access key stops working at once."""
        agent.token = secrets.token_urlsafe(24)
        self.status(agent, "stopped", summary=summary)

    def by_token(self, token: str) -> Agent | None:
        return next(
            (a for a in self.agents.values() if secrets.compare_digest(a.token, token)), None
        )

    # Figure

    def stack(self) -> list[Sketch]:
        return sorted((s for s in self.layers.values() if s.marks), key=lambda s: (s.z, s.order))

    def scene(self) -> Scene:
        layers = [
            Layer(s.id, "node", s.label, union(m.box for m in s.marks.values()), marks=list(s.marks.values()))
            for s in self.stack()
        ]
        return Scene(self.w, self.h, self.sheet.graph.title, layers=[*self.base.layers, *layers])

    def view(self, region=None) -> str:
        """The artwork in one region as SVG. Marks outside it are left out."""
        if region:
            x, y, w, h = region
            near = Box(x, y, w, h).grow(40)
        parts = [self.under]
        for s in self.stack():
            parts += (
                s.svg.values()
                if not region
                else [s.svg[k] for k, m in s.marks.items() if touches(m.box, near)]
            )
        return "".join(parts)

    def result(self, sheet: Sheet | None = None) -> Result:
        """The finished drawing as ordinary layers above the existing figure.

        Pass a later version of the figure to keep edits made while the agents drew.
        """
        sheet = sheet or self.sheet
        g = sheet.graph
        if (g.w, g.h) != (self.w, self.h):
            raise EditError("The page size changed while the agents drew. Undo that change first.")
        used = set(sheet.objects)
        added = []
        for s in self.stack():
            marks = [part for m in s.marks.values() for part in crop(m, g.w, g.h)]
            if not marks:
                continue
            name, n = s.id, 2
            while name in used:
                name, n = f"{s.id}-{n}", n + 1
            used.add(name)
            layer = Layer(name, "node", s.label, union(m.box for m in marks), marks=marks)
            added.append(ObjectLayer.model_validate(layer))
        if not added:
            raise EditError("The agents have not drawn anything yet.")
        graph = Graph(w=g.w, h=g.h, poster=g.poster, title=g.title, layers=(*g.layers, *added))
        names = tuple(o.id for o in added)
        update: dict[str, Any] = {"graph": graph, "review": sheet.review.union(names)}
        if d := sheet.drawing:
            update["drawing"] = d.model_copy(update={"own": d.own | set(names)})
        return Result(sheet.model_copy(update=update), names)

    def authors(self) -> dict[Identifier, str]:
        return {s.id: s.agent for s in self.stack()}

    def find(self, key: str) -> Mark:
        if key not in self.owner:
            raise EditError(f"There is no mark {key}.")
        return self.owner[key].marks[key]

    # Tools

    async def call(self, agent: Agent, name: str, arguments: Any) -> dict[str, Any]:
        """Run one tool call. The reply waits until the pen has finished."""
        async with agent.lock:
            if self.closed or agent.state in OVER:
                return reply("The session has ended. Stop now.", error=True)
            model = MODELS.get(name)
            if model is None:
                return reply("Unknown tool.", error=True)
            agent.calls += 1
            try:
                request = model.model_validate(arguments or {})
                if name in DRAW:
                    return await self.draw(agent, name, request)
                return await getattr(self, name)(agent, request)
            except ValidationError as exc:
                return reply(explain(exc), error=True)
            except (EditError, ValueError) as exc:
                return reply(str(exc)[:400], error=True)

    async def draw(self, agent: Agent, name: str, tool) -> dict[str, Any]:
        if agent.strokes >= self.budget:
            raise EditError("You have used all your strokes. Look once more, then call done.")
        if agent.unseen >= UNSEEN:
            raise EditError(f"Look at the canvas first. You made {agent.unseen} strokes without looking.")
        marks, pen = await asyncio.to_thread(ink, name, tool, self.find)
        if not marks:
            raise EditError("Nothing was drawn. The shape lies outside the area you trimmed it to.")
        if agent.marks + len(marks) > self.share:
            left = self.share - agent.marks
            raise EditError(f"Only {left} small marks are left for you. Use a lower count or larger shapes.")
        if self.closed or agent.state in OVER:
            raise EditError("The session has ended. Stop now.")
        layer = self.layer(agent, tool)
        sent = []
        for m in marks:
            self.made += 1
            key = f"m{self.made}"
            layer.put(key, m)
            self.owner[key] = layer
            sent.append(wire(key, m))
        travel, seconds, line = self.motion(agent, pen, len(marks))
        self.emit(
            "draw", agent.name, tool=name, layer=layer.id, label=layer.label, z=layer.z,
            order=layer.order, travel=travel, seconds=seconds, pen=line, marks=sent,
        )  # fmt: skip
        agent.strokes += 1
        agent.unseen += 1
        agent.marks += len(marks)
        self.status(agent, "drawing")
        await asyncio.sleep(travel + seconds)
        keys = [m["id"] for m in sent]
        span = keys[0] if len(keys) == 1 else f"{keys[0]} to {keys[-1]}"
        text = f"Drawn as {span} in '{layer.label}'. {self.budget - agent.strokes} strokes left."
        return reply(text + self.news(agent))

    def layer(self, agent: Agent, tool) -> Sketch:
        for s in self.layers.values():
            if s.agent == agent.name and s.label == tool.layer:
                return s
        if sum(s.agent == agent.name for s in self.layers.values()) >= 24:
            raise EditError("Use fewer layers. Add to one of your existing layers.")
        low, high = agent.part.z if agent.part else (0, 100)
        z = low if tool.z is None else max(low, min(high, tool.z))
        slug = re.sub(r"[^a-z0-9]+", "-", tool.layer.lower()).strip("-")[:48]
        order = len(self.layers) + 1
        name = f"{agent.name.lower()}-{slug or 'layer'}-{order}"
        self.layers[name] = Sketch(name, agent.name, tool.layer, z, order)
        return self.layers[name]

    def motion(self, agent: Agent, pen, count: int):
        """Time a stroke by its length. The first point is reached from the last one."""
        unit = self.w / 1600
        inside = [(min(self.w, max(0, x)), min(self.h, max(0, y))) for x, y in pen] or [(0, 0)]
        line = [(round(x, 1), round(y, 1)) for x, y in resample(inside, min(64, max(2, len(inside))))]
        if len(inside) == 1:
            line = [line[0]] * 2
        start = agent.tip or line[0]
        travel = min(0.55, 0.12 + ((start[0] - line[0][0]) ** 2 + (start[1] - line[0][1]) ** 2) ** 0.5 / (2600 * unit))
        seconds = min(3.4, max(0.45, distance(line) / (SPEED * unit)))
        if count > 12:
            seconds = max(seconds, min(3.4, 0.8 + count * 0.016))
        agent.tip = line[-1]
        return round(travel / self.pace, 3), round(seconds / self.pace, 3), line

    def news(self, agent: Agent) -> str:
        """What the others did since this agent last heard, in one line each."""
        fresh: dict[str, list] = {}
        for event in self.log[agent.seen :]:
            if event["kind"] == "draw" and event["agent"] != agent.name:
                xs = [p[0] for p in event["pen"]]
                ys = [p[1] for p in event["pen"]]
                item = fresh.setdefault(event["agent"], [set(), min(xs), min(ys), max(xs), max(ys)])
                item[0].add(event["label"])
                item[1:] = [min(item[1], *xs), min(item[2], *ys), max(item[3], *xs), max(item[4], *ys)]
        agent.seen = len(self.log)
        lines = []
        if agent.part:
            x, y, w, h = agent.part.region
            near = [
                (n, v) for n, v in fresh.items()
                if v[1] < x + w and v[3] > x and v[2] < y + h and v[4] > y
            ]  # fmt: skip
            lines = [
                f"{n} drew {', '.join(sorted(v[0])[:3])} within x {v[1]:.0f}-{v[3]:.0f}, y {v[2]:.0f}-{v[4]:.0f}."
                for n, v in near[:5]
            ]
        lines += [f"Note from {n}: {t}" for n, t in agent.notes]
        agent.notes.clear()
        return ("\nNear you since your last call:\n" + "\n".join(lines)) if lines else ""

    async def look(self, agent: Agent, tool: Look) -> dict[str, Any]:
        region = tool.region
        if region:
            x, y, w, h = region
            w, h = max(60, min(self.w, w)), max(60, min(self.h, h))
            x, y = max(0, min(self.w - w, x)), max(0, min(self.h - h, y))
            region = [x, y, w, h]
        self.emit("look", agent.name, region=region)
        self.status(agent, "looking")
        latest = len(self.log)
        image = await self.camera.shoot(lambda: self.view(region), region or [0, 0, self.w, self.h])
        agent.unseen = 0
        mine = [
            f"{s.label} (z {s.z}): {len(s.marks)} marks, {next(iter(s.marks))} to {next(reversed(s.marks))}"
            for s in self.stack() if s.agent == agent.name
        ]  # fmt: skip
        news = self.news(agent)
        agent.seen = max(agent.seen, latest)
        text = "Your layers: " + ("; ".join(mine) or "none yet") + "." + news
        return {
            "content": [
                {"type": "image", "data": base64.b64encode(image).decode("ascii"), "mimeType": "image/jpeg"},
                {"type": "text", "text": text},
            ]
        }

    def targets(self, agent: Agent, tool: Change) -> dict[str, Sketch]:
        found = {}
        if tool.layer:
            for s in self.layers.values():
                if s.agent == agent.name and s.label == tool.layer:
                    found |= dict.fromkeys(s.marks, s)
        for key in tool.marks or ():
            s = self.owner.get(key)
            if s is None:
                raise EditError(f"There is no mark {key}.")
            if s.agent != agent.name:
                raise EditError(f"{key} belongs to {s.agent}. Send them a note instead.")
            found[key] = s
        if not found:
            raise EditError("Name one of your own layers or marks.")
        return found

    async def change(self, agent: Agent, tool: Change) -> dict[str, Any]:
        found = self.targets(agent, tool)
        boxes = union(s.marks[k].box for k, s in found.items())
        data: dict[str, Any] = {"action": tool.action}
        if tool.action == "delete":
            for key, s in found.items():
                s.drop(key)
                del self.owner[key]
            data["removed"] = list(found)
        elif tool.action == "stack":
            if tool.z is None:
                raise EditError("Give z.")
            low, high = agent.part.z if agent.part else (0, 100)
            layers = {s.id: s for s in found.values()}
            for s in layers.values():
                s.z = max(low, min(high, tool.z))
            data["layers"] = {k: s.z for k, s in layers.items()}
        else:
            if tool.action == "recolor" and not tool.color or tool.action == "opacity" and not tool.opacity:
                raise EditError("Give the new value.")
            for key, s in found.items():
                s.put(key, changed(s.marks[key], tool))
            data["marks"] = [wire(k, s.marks[k]) for k, s in found.items()]
        line = [(boxes.x, boxes.y), (boxes.cx, boxes.cy)]
        if tool.action == "move":
            line = [(boxes.cx, boxes.cy), (boxes.cx + tool.dx, boxes.cy + tool.dy)]
        travel, seconds, pen = self.motion(agent, line, 1)
        self.emit("change", agent.name, travel=travel, seconds=seconds, pen=pen, **data)
        self.status(agent, "drawing")
        await asyncio.sleep(travel + seconds)
        return reply(f"Changed {len(found)} marks." + self.news(agent))

    async def say(self, agent: Agent, tool: Say) -> dict[str, Any]:
        self.emit("say", agent.name, text=tool.text)
        for other in self.agents.values():
            if other is not agent:
                other.notes.append((agent.name, tool.text))
        return reply("Sent." + self.news(agent))

    async def done(self, agent: Agent, tool: Done) -> dict[str, Any]:
        if not agent.strokes:
            raise EditError("Draw your part first.")
        if agent.unseen:
            raise EditError("Look at the canvas once more before you finish.")
        self.status(agent, "done", summary=tool.summary)
        return reply("Finished. Stop now.")

    async def rpc(self, agent: Agent, message: Any) -> dict[str, Any] | None:
        """Answer one MCP message. Notifications have no reply."""
        if not isinstance(message, dict) or "id" not in message:
            return None
        params = message.get("params") or {}
        method = message.get("method")
        body: dict[str, Any] = {"jsonrpc": "2.0", "id": message["id"]}
        if method == "initialize":
            body["result"] = {
                "protocolVersion": params.get("protocolVersion", "2025-06-18"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "sci-vector-canvas", "version": "1"},
            }
        elif method == "tools/list":
            body["result"] = {"tools": TOOLS}
        elif method == "tools/call":
            body["result"] = await self.call(agent, str(params.get("name")), params.get("arguments"))
        elif method == "ping":
            body["result"] = {}
        else:
            body["error"] = {"code": -32601, "message": "Not available."}
        return body


def changed(mark: Mark, tool: Change) -> Mark:
    if tool.action == "move":
        b = mark.box
        return replace(
            mark,
            box=replace(b, x=b.x + tool.dx, y=b.y + tool.dy),
            ops=[(op[0], *((x + tool.dx, y + tool.dy) for x, y in op[1:])) for op in mark.ops],
        )
    if tool.action == "opacity":
        return replace(mark, opacity=tool.opacity)
    color = tint(tool.color)
    return replace(mark, fill=color if mark.fill else None, stroke=color if mark.stroke else None)


def explain(exc: ValidationError) -> str:
    parts = []
    for e in exc.errors()[:4]:
        where = ".".join(map(str, e["loc"]))
        parts.append(f"{where}: {e['msg']}" if where else e["msg"])
    return "Not drawn. " + "; ".join(parts)[:500]


def reply(text: str, *, error: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {"content": [{"type": "text", "text": text}]}
    if error:
        data["isError"] = True
    return data


def element(m: Mark) -> str:
    """One mark as SVG, matching the Studio renderer."""
    look = f'fill="{"#" + m.fill if m.fill else "none"}"' + (f' opacity="{m.opacity:.3g}"' if m.opacity < 1 else "")
    if m.text:
        return (
            f'<text x="{m.box.cx:.2f}" y="{m.box.cy + m.size * 0.348:.2f}" text-anchor="middle" {look} '
            f'font-family={quoteattr(typeface(m.family, m.bold)[1])} font-size="{m.size:.2f}" '
            f'font-weight="{700 if m.bold else 400}">{escape(m.text)}</text>'
        )
    if m.stroke:
        look += f' stroke="#{m.stroke}" stroke-width="{m.width:.2f}" stroke-linecap="round" stroke-linejoin="round"'
    return f'<path d="{d_path(m.ops)}" {look}/>'


def touches(a: Box, b: Box) -> bool:
    return a.x < b.right and a.right > b.x and a.y < b.bottom and a.bottom > b.y


def save_log(canvas: Canvas) -> str:
    return "\n".join(json.dumps(e, ensure_ascii=False, separators=(",", ":")) for e in canvas.log) + "\n"
