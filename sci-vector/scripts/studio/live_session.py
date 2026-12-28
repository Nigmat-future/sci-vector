"""Loopback routes for a live drawing session. One session per project at a time."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Request, Response
from harness.graph import Content, Record
from harness.pack import transaction
from pydantic import Field
from semantics.task import ModelError

from .history import index, read, replace_sheet
from .library import Key, inside, project, snapshot
from .live import MAX_AGENTS, NAMES, Canvas, save_log
from .live_team import CLIENTS, perform
from .state import EditError

WAIT = 4.0


class Begin(Record):
    expected: int = Field(ge=1)
    brief: Content = Field(min_length=3, max_length=4000)
    agents: int = Field(default=8, ge=2, le=MAX_AGENTS)
    provider: Literal["codex", "claude"] = "codex"


class Session:
    def __init__(self, key: str, body: Begin, canvas: Canvas):
        self.id = uuid4().hex
        self.key, self.body, self.canvas = key, body, canvas
        self.error = ""
        self.applied = 0  # The revision that holds the drawing.
        self.recorded = False
        self.saving = asyncio.Lock()
        self.task: asyncio.Task | None = None

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done()

    async def run(self, url: str) -> None:
        try:
            team = CLIENTS[self.body.provider](url)
            await perform(self.canvas, self.body.brief, team)
        except (ModelError, EditError, OSError) as exc:
            self.error = str(exc)[:400]

    async def stop(self) -> None:
        self.canvas.close()
        if self.running:
            self.task.cancel()
            await asyncio.wait([self.task], timeout=20)

    def describe(self) -> dict:
        return {
            "id": self.id,
            "running": self.running,
            "error": self.error,
            "applied": bool(self.applied),
            "brief": self.body.brief,
            "provider": self.body.provider,
            "names": list(self.canvas.agents),
            "budget": self.canvas.budget,
            "width": self.canvas.w,
            "height": self.canvas.h,
        }


def register(router: APIRouter, tools: APIRouter, root: Path):
    sessions: dict[str, Session] = {}
    starting: set[str] = set()

    def find(name: str) -> Session:
        if name not in sessions:
            raise EditError("This drawing session has ended.")
        return sessions[name]

    @tools.post("/mcp")
    async def canvas_tools(request: Request):
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        for session in sessions.values():
            agent = session.canvas.by_token(token)
            if agent and session.running:
                try:
                    message = json.loads(await request.body())
                except ValueError:
                    return Response(status_code=400)
                answer = await session.canvas.rpc(agent, message)
                return answer if answer is not None else Response(status_code=202)
        return Response(status_code=401)

    @router.post("/projects/{key}/live")
    async def begin(request: Request, key: Key, body: Begin):
        folder = project(root, key)
        if key in starting or any(s.key == key and s.running for s in sessions.values()):
            raise EditError("Agents are already drawing on this figure.")
        if any(s.key == key and not s.applied and s.canvas.stack() for s in sessions.values()):
            raise EditError("Apply or discard the finished drawing first.")
        limit = CLIENTS[body.provider].limit
        if body.agents > limit:
            raise EditError(f"Choose up to {limit} cursors for this client.")
        journal = index(folder)
        if journal.head != body.expected:
            raise EditError("The figure changed. Reload before drawing.")
        starting.add(key)
        try:
            sheet = await asyncio.to_thread(read, folder, journal, body.expected)
        finally:
            starting.discard(key)
        for name in [n for n, s in sessions.items() if s.key == key]:
            del sessions[name]
        session = Session(key, body, Canvas(sheet, body.agents, budget=budget(body.agents)))
        sessions[session.id] = session
        url = f"http://127.0.0.1:{request.url.port or 80}/mcp"
        session.task = asyncio.create_task(session.run(url))
        return session.describe()

    @router.get("/projects/{key}/live")
    async def current(key: Key):
        found = [s for s in sessions.values() if s.key == key and not s.applied]
        return found[-1].describe() if found else None

    @router.get("/live/{name}")
    async def events(name: str, after: int = 0):
        session = find(name)
        log = session.canvas.log
        until = time.monotonic() + WAIT
        while len(log) <= after and session.running and time.monotonic() < until:
            await asyncio.sleep(0.04)
        body = {
            "now": session.canvas.clock(), "running": session.running, "error": session.error,
            "events": log[max(0, after) : after + 60],
        }  # fmt: skip
        text = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
        return Response(text, media_type="application/json")

    @router.post("/live/{name}/stop")
    async def halt(name: str):
        session = find(name)
        await session.stop()
        return session.describe()

    @router.post("/live/{name}/discard")
    async def discard(name: str):
        session = find(name)
        await session.stop()
        async with session.saving:
            if session.applied:
                raise EditError("This drawing is already in the figure. Use Undo to remove it.")
            sessions.pop(name, None)
        return {}

    @router.post("/live/{name}/apply")
    async def apply(name: str):
        session = find(name)
        if session.running:
            raise EditError("Stop the agents or wait until they finish.")
        folder = project(root, session.key)

        def save():
            # Each step runs once, so a retry never adds the layers twice or loses the recording.
            if not session.applied:
                journal = index(folder)
                head = journal.head
                result = session.canvas.result(None if head == session.body.expected else read(folder, journal, head))
                count = len({s.agent for s in session.canvas.stack()})
                journal = replace_sheet(
                    folder, result, title=f"Cursor swarm · {count} agents", expected=head
                )
                session.applied = journal.head
            if not session.recorded:
                with transaction(folder):
                    path = inside(folder, "swarm", f"{session.applied}.jsonl")
                    path.parent.mkdir(exist_ok=True)
                    about = {"session": session.describe(), "authors": session.canvas.authors()}
                    path.write_text(json.dumps(about, ensure_ascii=False) + "\n" + save_log(session.canvas), "utf8")
                session.recorded = True
            return snapshot(folder)

        async with session.saving:
            find(name)  # Discard may have come first.
            return await asyncio.to_thread(save)

    @router.get("/projects/{key}/recording")
    def recording(key: Key):
        """The recorded session behind the current version, for an exact replay."""
        folder = project(root, key)
        journal = index(folder)
        path = inside(folder, "swarm", f"{journal.head}.jsonl")
        if not path.is_file():
            return None
        head, *lines = path.read_text(encoding="utf8").strip("\n").split("\n")
        about = json.loads(head)["session"] | {"base": journal.current.parent}
        text = f'{{"session":{json.dumps(about)},"events":[{",".join(lines)}]}}'
        return Response(text, media_type="application/json")

    def active():
        return bool(starting) or any(s.running or (not s.applied and s.canvas.stack())
                                     for s in sessions.values())

    return active


def budget(count: int) -> int:
    """Strokes for each agent. A small team has more to cover."""
    return 34 if count <= 6 else 26 if count <= 16 else 20


__all__ = ["NAMES", "register"]
