"""Run one agent session for each cursor, with the user's own Codex or Claude Code.

Codex hosts every session in one local process. Claude Code runs every illustrator as
a subagent of one session. Shell, web, plugins and personal instructions stay off. The only tools
are the ones on the canvas.
"""

from __future__ import annotations

import asyncio
import atexit
import json
import os
import re
import subprocess
import threading
from contextlib import aclosing, suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from pydantic import ValidationError
from semantics.providers import _client
from semantics.task import ModelError

from .live import MAX_AGENTS, OVER, TOOLS, UNSEEN, Agent, Canvas, Plan
from .live_camera import launch
from .state import EditError

TIME_LIMIT = 1500
PLAN_LIMIT = 600
PERSONA = "You are a scientific illustrator who follows the brief exactly."
LEAD_MODEL = "haiku"
ARTIST_MODEL = os.environ.get("SCI_VECTOR_CLAUDE_ARTIST") or "sonnet"

CRAFT = """Craft
- This is a polished scientific illustration. Work like a painter in vector: large silhouettes first, then
  volume, then texture, then accents. Overlap shapes so nothing floats or leaves gaps.
- Every shape has one flat colour. Build volume with blend (many nested copies from edge to centre),
  a darker core shadow away from the light, reflected light near the shadow edge and small highlights.
- Trim shading and texture to a silhouette with inside=<mark id>. Keep the id of your silhouette.
- Use scatter for texture, with colours from shadow to light and light set to the plan's direction.
  Set focus to the centre of a rounded form. Combine two or three passes of different size.
- Hairs and microvilli grow outward from the outer silhouette only, fine and dense. Never put a row of them inside
  a cell. Surface texture inside a form stays small, soft and close in colour to what lies beneath.
- Cover a nucleus with a thin veil of translucent cytoplasm so that it sits inside the cell.
- Avoid black outlines, plain circles, evenly repeated shapes and rainbow colours. Follow the palette.
- Points are canvas units with y down. Use 8 to 30 points for an organic outline.
- Points on forms need natural irregularity. Never draw text unless your brief asks for it.
- No decorative squiggles, zigzags, arrows, dotted outlines or diagram symbols. Texture belongs to a form.
- Name each layer for what it shows, such as 'Nuclear envelope' or 'Microvilli', without numbers or your own name.
  Use the language of the user's brief for the title, layer names and notes."""

DIRECTOR = """You are the art director of a scientific illustration drawn by {count} illustrators at the same
time on one shared canvas, {w} by {h} units, x right and y down. Each illustrator is an independent agent that
only sees this plan and the canvas. Design one unified, striking picture that fills the whole canvas, with a clear
focal point, strong value contrast, depth from background to foreground, and accurate science.

Give exactly {count} parts. Every part needs a concrete subject with its own place, so that all {count}
can work at once from the first second. One or two parts cover the full background. The rest are separate cells,
structures or groups with a generous size. Let the regions of neighbours overlap slightly where forms touch, and
use z so that nearer forms cover farther ones. Do not leave important subjects without a part. Vary size, pose
and spacing for a natural rhythm. Avoid rows and grids.

For each brief say exactly what to draw, where (centre, size, silhouette and orientation in canvas units), how it is
lit, its colours as hex values, and how it meets its neighbours. Use guides for the outlines and contact lines that
two or more agents share, 16 at most. Keep each brief under 90 words and 700 characters, and the concept under 100 words. Scientific claims must be generally accepted. No measured data, no logos and no lettering
unless the brief asks for labels. Write everything in the language of the user's brief."""

ARTIST = """You are {name}, one of {count} illustrators drawing one scientific picture together, live, on a shared
canvas of {w} by {h} units. The others are drawing right now. Your cursor is visible and moves with each stroke.

You work only through the canvas tools. Never answer with drawings or code. Each call draws one stroke and returns
once your pen has finished. Make one call at a time and react to what comes back. You must call look at least
once every {unseen} strokes. You have {budget} strokes and {share} small marks in total. Use most of the strokes.

How to work
1. Block in your main silhouettes immediately, in at most 4 strokes. Do not look first, since the canvas starts empty.
2. Call look with your own region. Check position, overlap and proportion against your neighbours. Fix with change.
   If your form meets another agent's form, send that agent one short, specific note about the shared edge.
3. Build volume and texture. Look at your region again and correct what reads badly.
4. Look at the whole canvas. Unite edges, light and colour with your neighbours. Add your final accents.
5. Look once more, then call done.
Use say to settle something specific with another agent by name, at most three times. Draw inside your own region and layers.

{craft}

The shared plan
Title: {title}
Concept: {concept}
Light comes from direction {light} (toward the light).
Palette:
{palette}
Guides:
{guides}
Everyone's parts:
{parts}

Your part, {name}: {role}
Region x, y, width, height: {region}. Stacking z from {low} to {high}.
{brief}"""


def direction(canvas: Canvas, subject: str) -> str:
    rules = DIRECTOR.format(count=len(canvas.agents), w=canvas.w, h=canvas.h)
    layers = len(canvas.base.layers) - 1
    if layers > 0:
        rules += "\nThe canvas already holds artwork, which stays behind the new drawing."
    return f"{rules}\n\n{CRAFT}\n\nThe user's brief:\n{subject}"


def assignment(canvas: Canvas, agent: Agent) -> str:
    plan, part = canvas.plan, agent.part
    if plan is None or part is None:
        raise EditError("The drawing has no plan yet.")
    guides = "\n".join(
        f"- {g.name}: {json.dumps([[round(v) for v in p] for p in g.points])} {g.note}" for g in plan.guides
    )
    return ARTIST.format(
        name=agent.name, count=len(canvas.agents), w=canvas.w, h=canvas.h, budget=canvas.budget, share=canvas.share,
        unseen=UNSEEN, craft=CRAFT, title=plan.title, concept=plan.concept, light=list(plan.light),
        palette="\n".join("- " + p for p in plan.palette), guides=guides or "- none",
        parts="\n".join(f"- {n}: {a.part.role} at {[round(v) for v in a.part.region]}, z {a.part.z[0]}-{a.part.z[1]}"
                        for n, a in canvas.agents.items() if a.part),
        role=part.role, region=[round(v) for v in part.region], low=part.z[0], high=part.z[1], brief=part.brief,
    )  # fmt: skip


def strict(node: Any) -> Any:
    """The subset of JSON Schema that structured replies accept."""
    if isinstance(node, list):
        return [strict(v) for v in node]
    if not isinstance(node, dict):
        return node
    out = {k: strict(v) for k, v in node.items() if k not in {"default", "title", "maxLength", "minLength", "pattern"}}
    if isinstance(node.get("properties"), dict):
        out["properties"] = {k: strict(v) for k, v in node["properties"].items()}
        out["required"] = list(node["properties"])
        out["additionalProperties"] = False
    return out


class PlanError(ModelError):
    """The director's reply is not a usable plan."""


def read_plan(text: str, count: int) -> Plan:
    """Read the director's reply. Text or lists over a limit are shortened, never refused."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    try:
        data = json.loads(match.group() if match else text)
    except ValueError:
        raise PlanError("the reply was not one JSON object") from None
    problems = "the reply was not one JSON object"
    for _ in range(3):
        try:
            plan = Plan.model_validate(data)
        except ValidationError as exc:
            errors = exc.errors(include_url=False, include_input=False)
            problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in errors[:8])
            long = [e for e in errors if e["type"] in {"string_too_long", "too_long"} and e["loc"]]
            if not long:
                break
            for e in long:
                *path, last = e["loc"]
                holder = data
                for step in path:
                    holder = holder[step]
                holder[last] = holder[last][: e["ctx"]["max_length"]]
            continue
        if len(plan.parts) == count:
            return plan
        problems = f"parts has {len(plan.parts)} entries and needs exactly {count}"
        break
    raise PlanError(problems)


async def direct(canvas: Canvas, subject: str, team) -> Plan:
    """Ask the art director for the plan, and once more if it cannot be used."""
    task, form = direction(canvas, subject), strict(Plan.model_json_schema())
    try:
        return read_plan(await team.run(task, schema=form, effort="medium"), len(canvas.agents))
    except PlanError as exc:
        task += f"\n\nAn earlier reply could not be used: {exc}. Send the complete corrected plan."
    try:
        return read_plan(await team.run(task, schema=form, effort="medium"), len(canvas.agents))
    except PlanError as exc:
        raise ModelError("The plan came back in an unexpected form. Start again.") from exc


def environment() -> dict[str, str]:
    # A client started by another agent session would otherwise join that session.
    return {
        k: v
        for k, v in os.environ.items()
        if not re.match(r"CLAUDECODE$|CLAUDE_(CODE_|PID$|AGENT_)|CODEX_(THREAD|SANDBOX|INTERNAL)", k)
    }


_children: set[subprocess.Popen] = set()


@atexit.register
def _end_all() -> None:
    for child in tuple(_children):
        stop(child)


def spawn(command: list[str], folder: Path, extra: dict[str, str] | None = None) -> subprocess.Popen:
    options: dict[str, Any] = (
        {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    )
    try:
        child = subprocess.Popen(
            command, cwd=folder, env=environment() | (extra or {}), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, encoding="utf-8", errors="replace", bufsize=1, **options,
        )  # fmt: skip
    except OSError:
        raise ModelError("The client could not start.") from None
    _children.add(child)
    return child


def stop(child: subprocess.Popen) -> None:
    """End the client and everything it started. npm installs wrap the real program."""
    _children.discard(child)
    if child.poll() is None:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(child.pid)], capture_output=True, check=False,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )  # fmt: skip
        else:
            import signal

            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    try:
        child.wait(timeout=10)
    except subprocess.TimeoutExpired:
        child.kill()


class Lines:
    """Read a client's output on a thread and hand each JSON line to the event loop."""

    def __init__(self, child: subprocess.Popen):
        self.child = child
        self.queue: asyncio.Queue = asyncio.Queue()
        loop = asyncio.get_running_loop()

        def pump():
            for line in child.stdout or ():
                try:
                    data = json.loads(line)
                except ValueError:
                    continue
                if isinstance(data, dict):
                    try:
                        loop.call_soon_threadsafe(self.queue.put_nowait, data)
                    except RuntimeError:
                        return
            try:
                loop.call_soon_threadsafe(self.queue.put_nowait, None)
            except RuntimeError:
                pass

        threading.Thread(target=pump, daemon=True).start()


class Codex:
    """One app server with a separate thread for each agent."""

    label = "Codex"
    limit = MAX_AGENTS

    def __init__(self, url: str, effort: str = "low"):
        self.url, self.effort = url, effort
        self.waiting: dict[int, asyncio.Future] = {}
        self.turns: dict[str, asyncio.Future] = {}
        self.text: dict[str, str] = {}
        self.usage: dict[str, Any] = {}
        self.number = 0

    async def __aenter__(self):
        self.tmp = TemporaryDirectory(prefix="sci-vector-", ignore_cleanup_errors=True)
        command = [_client("codex", "SCI_VECTOR_CODEX"), "app-server"]
        for name in ("shell_tool", "apps", "hooks", "plugins", "goals", "multi_agent"):
            command += ["--disable", name]
        self.child = spawn(command, Path(self.tmp.name))
        self.lines = Lines(self.child)
        self.reader = asyncio.create_task(self.listen())
        try:
            await self.request(
                "initialize",
                {"clientInfo": {"name": "sci-vector", "title": "Sci Vector", "version": "1"}, "capabilities": None},
            )
            self.send({"method": "initialized"})
            found = await self.request("config/read", {"includeLayers": False})
            self.others = list((found.get("config") or {}).get("mcp_servers") or {})
        except BaseException:
            await self.__aexit__()
            raise
        return self

    async def __aexit__(self, *_):
        self.reader.cancel()
        await asyncio.to_thread(stop, self.child)
        await asyncio.to_thread(self.tmp.cleanup)

    def send(self, message: dict[str, Any]) -> None:
        try:
            self.child.stdin.write(json.dumps(message) + "\n")
            self.child.stdin.flush()
        except (OSError, ValueError):
            raise ModelError("Codex stopped. Check that it is signed in.") from None

    async def request(self, method: str, params: dict[str, Any], timeout: float = 90) -> dict[str, Any]:
        self.number += 1
        future = asyncio.get_running_loop().create_future()
        self.waiting[self.number] = future
        self.send({"id": self.number, "method": method, "params": params})
        try:
            return await asyncio.wait_for(future, timeout)
        except TimeoutError:
            raise ModelError("Codex did not answer in time.") from None

    async def listen(self) -> None:
        while (data := await self.lines.queue.get()) is not None:
            method, params = data.get("method"), data.get("params") or {}
            if method is None:
                future = self.waiting.pop(data.get("id"), None)
                if future and not future.done():
                    if "error" in data:
                        message = str((data["error"] or {}).get("message", ""))[:200]
                        future.set_exception(ModelError("Codex: " + message))
                    else:
                        future.set_result(data.get("result") or {})
            elif "id" in data:
                # Nothing beyond the canvas is ever approved.
                self.send({"id": data["id"], "error": {"code": -32000, "message": "Not available."}})
            elif method == "item/completed" and (params.get("item") or {}).get("type") == "agentMessage":
                self.text[params["threadId"]] = params["item"].get("text", "")
            elif method == "thread/tokenUsage/updated":
                self.usage[params["threadId"]] = (params.get("tokenUsage") or {}).get("total")
            elif method == "turn/completed":
                future = self.turns.pop(params.get("threadId"), None)
                turn = params.get("turn") or {}
                if future and not future.done():
                    if turn.get("status") == "completed":
                        future.set_result(self.text.get(params["threadId"], ""))
                    else:
                        reason = str((turn.get("error") or {}).get("message") or "The session ended early.")
                        future.set_exception(ModelError(reason[:300]))
        for future in [*self.waiting.values(), *self.turns.values()]:
            if not future.done():
                future.set_exception(ModelError("Codex stopped. Check that it is signed in."))

    async def run(self, text: str, *, token: str = "", schema: Any = None, effort: str = "") -> str:
        servers: dict[str, Any] = {name: {"enabled": False} for name in self.others}
        if token:
            servers["canvas"] = {
                "url": self.url,
                "http_headers": {"Authorization": "Bearer " + token},
                "default_tools_approval_mode": "approve",
                "tool_timeout_sec": 180,
            }
        thread = await self.request(
            "thread/start",
            {
                "cwd": self.tmp.name, "ephemeral": True, "approvalPolicy": "never", "sandbox": "read-only",
                "baseInstructions": PERSONA,
                "config": {"web_search": "disabled", "mcp_servers": servers, "project_doc_max_bytes": 0},
            },
        )  # fmt: skip
        key = thread["thread"]["id"]
        future = self.turns[key] = asyncio.get_running_loop().create_future()
        turn: dict[str, Any] = {
            "threadId": key, "effort": effort or self.effort,
            "input": [{"type": "text", "text": text, "text_elements": []}],
        }  # fmt: skip
        if schema:
            turn["outputSchema"] = schema
        started = await self.request("turn/start", turn)
        try:
            return await future
        except asyncio.CancelledError:
            self.interrupt(key, (started.get("turn") or {}).get("id"))
            raise

    def interrupt(self, thread: str, turn: str | None) -> None:
        self.turns.pop(thread, None)
        if turn:
            self.number += 1
            with suppress(ModelError):
                self.send(
                    {"id": self.number, "method": "turn/interrupt", "params": {"threadId": thread, "turnId": turn}}
                )


class Claude:
    """One Claude Code process. A short lead session starts a subagent for each cursor.

    Every subagent has its own connection to the canvas with its own access key,
    so it can only act as itself.
    """

    label = "Claude Code"
    limit = MAX_AGENTS

    def __init__(self, url: str, effort: str = ""):
        self.url = url
        self.children: list[subprocess.Popen] = []
        self.usage: dict[str, Any] = {}

    async def __aenter__(self):
        self.tmp = TemporaryDirectory(prefix="sci-vector-", ignore_cleanup_errors=True)
        self.path = _client("claude", "SCI_VECTOR_CLAUDE")
        (Path(self.tmp.name) / "none.json").write_text('{"mcpServers": {}}', encoding="utf-8")
        return self

    async def __aexit__(self, *_):
        for child in self.children:
            await asyncio.to_thread(stop, child)
        await asyncio.to_thread(self.tmp.cleanup)

    async def stream(self, options: list[str], text: str):
        """Run one headless session and yield what it reports."""
        folder = Path(self.tmp.name)
        command = [
            self.path, "-p", "--strict-mcp-config", "--mcp-config", str(folder / "none.json"),
            "--setting-sources", "", "--no-session-persistence", "--output-format", "stream-json", "--verbose",
            *options,
        ]  # fmt: skip
        # Claude Code otherwise gives up on background agents after ten minutes.
        limits = {
            "CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS": "0",
            "CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS": str(MAX_AGENTS + 8),
            "MCP_TOOL_TIMEOUT": "180000",
        }
        child = await launch(lambda: spawn(command, folder, limits), stop)
        self.children.append(child)
        lines = Lines(child)
        try:
            await asyncio.to_thread(self.feed, child, text)
            while (data := await lines.queue.get()) is not None:
                yield data
        finally:
            await asyncio.to_thread(stop, child)

    @staticmethod
    def answer(data: dict[str, Any]) -> str:
        if data.get("is_error") or not isinstance(data.get("result"), str):
            raise ModelError(str(data.get("result") or "Claude Code ended early.")[:300])
        return data["result"]

    async def run(self, text: str, *, schema: Any = None, effort: str = "", token: str = "") -> str:
        """One plain request, used for the plan."""
        if schema:
            text += "\n\nAnswer with one JSON object only, matching this schema:\n" + json.dumps(schema)
        options = ["--tools", "", "--system-prompt", PERSONA]
        async with aclosing(self.stream(options, text)) as events:
            async for data in events:
                if data.get("type") == "result":
                    return self.answer(data)
        raise ModelError("Claude Code stopped. Check that it is signed in.")

    async def crew(self, jobs: dict[str, tuple[str, str]], note) -> None:
        """Run all illustrators at once. note(name, state, summary) reports each one."""
        waiting = dict(jobs)
        for _ in range(2):  # The lead session may miss a name in a long list.
            await self.cast(waiting, note)
            if not waiting:
                return
        for name in waiting:
            note(name, "failed", "The session did not start.")

    async def cast(self, waiting: dict[str, tuple[str, str]], note) -> None:
        names = {name.lower(): name for name in waiting}
        team = {}
        for key, name in names.items():
            token, text = waiting[name]
            server = {"type": "http", "url": self.url, "headers": {"Authorization": "Bearer " + token}}
            team[key] = {
                "description": f"Illustrator {name}", "prompt": text, "model": ARTIST_MODEL,
                "mcpServers": [{f"canvas-{key}": server}],
                "tools": [f"mcp__canvas-{key}__{t['name']}" for t in TOOLS],
            }  # fmt: skip
        file = Path(self.tmp.name) / f"team-{len(self.children)}.json"
        file.write_text(json.dumps(team), encoding="utf-8")
        options = [
            "--agents", str(file), "--tools", "Agent", "--model", LEAD_MODEL, "--allowedTools",
            ",".join(["Agent", *(f"mcp__canvas-{key}" for key in team)]),
            "--system-prompt", "You start illustrators and wait for them. You never draw or comment.",
        ]  # fmt: skip
        text = (
            "In one message, start every one of these agents in the background, with one Agent call each and "
            f"the prompt 'Begin.': {', '.join(team)}. Do nothing else. After all have finished, answer 'done'."
        )
        calls: dict[str, str] = {}
        tasks: dict[str, str] = {}
        async with aclosing(self.stream(options, text)) as events:
            async for data in events:
                kind = data.get("subtype") if data.get("type") == "system" else data.get("type")
                if kind == "assistant" and not data.get("parent_tool_use_id"):
                    for block in data["message"]["content"]:
                        if block.get("type") == "tool_use":
                            calls[block["id"]] = str(block["input"].get("subagent_type", ""))
                elif kind == "task_started":
                    name = names.get(calls.get(data.get("tool_use_id", ""), ""))
                    if name in waiting:
                        del waiting[name]
                        tasks[data["task_id"]] = name
                        note(name, "thinking", "")
                elif kind == "task_notification" and data.get("task_id") in tasks:
                    good = data.get("status") == "completed"
                    note(tasks.pop(data["task_id"]), "done" if good else "failed", str(data.get("summary") or ""))
                elif kind == "result":
                    self.usage = data.get("modelUsage") or {}
                    if data.get("is_error"):
                        self.answer(data)
                    if not tasks:
                        return
        if tasks or len(waiting) == len(names):
            raise ModelError("Claude Code stopped. Check that it is signed in.")

    @staticmethod
    def feed(child, text):
        try:
            child.stdin.write(text)
            child.stdin.close()
        except (OSError, ValueError):
            pass


CLIENTS = {"codex": Codex, "claude": Claude}


async def perform(canvas: Canvas, subject: str, team, *, plan: Plan | None = None) -> None:
    """Plan once, then let every agent draw at the same time. One failure never stops the others."""
    if len(canvas.agents) > team.limit:
        raise EditError(f"{team.label} can run up to {team.limit} cursors here.")
    try:
        async with team:
            if plan is None:
                canvas.emit("planning")
                try:
                    async with asyncio.timeout(PLAN_LIMIT):
                        plan = await direct(canvas, subject, team)
                except TimeoutError:
                    raise ModelError("Planning took too long. Start again.") from None
            canvas.begin(plan)
            reasons: list[str] = []

            def note(name: str, state: str, summary: str) -> None:
                """Record what the client reports. The canvas itself knows who has finished."""
                agent = canvas.agents[name]
                if agent.state in OVER:
                    return
                if state == "done" and not agent.strokes:
                    state, summary = "failed", summary or "The session ended without drawing."
                if state == "failed":
                    reasons.append(summary)
                canvas.status(agent, state, summary="" if state == "done" else " ".join(summary.split())[:200])

            async def work(agent: Agent):
                note(agent.name, "thinking", "")
                try:
                    async with asyncio.timeout(TIME_LIMIT):
                        reply = await team.run(assignment(canvas, agent), token=agent.token)
                    note(agent.name, "done", reply)
                except TimeoutError:
                    reasons.append("Time limit reached.")
                    canvas.retire(agent, reasons[-1])
                except ModelError as exc:
                    note(agent.name, "failed", str(exc))

            if hasattr(team, "crew"):
                jobs = {a.name: (a.token, assignment(canvas, a)) for a in canvas.agents.values()}
                try:
                    async with asyncio.timeout(TIME_LIMIT):
                        await team.crew(jobs, note)
                except (TimeoutError, ModelError) as exc:
                    for agent in canvas.agents.values():
                        note(agent.name, "failed", str(exc) or "Time limit reached.")
            else:
                await asyncio.gather(*(work(a) for a in canvas.agents.values()))
            if reasons and not canvas.stack():
                raise ModelError(reasons[0])  # Nothing to keep, so say why.
    finally:
        canvas.close()
        for agent in canvas.agents.values():
            if agent.state not in OVER:
                canvas.status(agent, "stopped", summary="")
        canvas.emit("end")
