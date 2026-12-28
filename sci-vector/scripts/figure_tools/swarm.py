"""Run a Cursor swarm from a Skill, a terminal or local Studio.

With Codex or Claude Code every cursor is one agent session on a shared canvas.
The three-panel mode places catalogue artwork with a single request per agent.
"""

from __future__ import annotations

import asyncio
import json
import os
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor, as_completed
from html import escape
from pathlib import Path

from harness.exports import svg_text, write_set
from harness.graph import save_graph
from harness.pack import fresh
from semantics.task import add_arguments, collect, export
from studio.author import blank
from studio.swarm import AGENTS, Turn, compose, generate, placements, task_for

LIVE_SIZE = (2400, 1350)


def register(sub):
    parser = sub.add_parser("swarm", help="Let many agents draw one figure together")
    parser.add_argument(
        "brief", nargs="?", help="What to draw. Omit to open local Studio."
    )
    parser.add_argument(
        "--agents", type=int, default=8, help="Cursors that draw at the same time, 2 to 32"
    )
    parser.add_argument(
        "--panels", action="store_true",
        help="Quick 'left | centre | right' comparison from catalogue artwork",
    )  # fmt: skip
    parser.add_argument(
        "-o", "--out", type=Path, help="A new folder for the editable figure"
    )
    parser.add_argument("--workspace", type=Path, help="Library for interactive Studio")
    add_arguments(parser)


def replay(graph, owners, label: str) -> str:
    """A self-contained replay with the authors of the actual returned layers."""
    assets = Path(__file__).resolve().parents[1] / "studio/web"
    css = (assets / "swarm.css").read_text(encoding="utf-8")
    player = (assets / "swarm.js").read_text(encoding="utf-8")
    image = svg_text(graph.scene())
    # Only generated identifiers and the four fixed agent names reach this map.
    authors = json.dumps(owners).replace("<", "\\u003c")
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Cursor swarm · Sci Vector</title><style>
:root{{--ink:#18253a;--soft:#54647b;--paper:#fcfcfa;--pale:#d7dfe6;--blue:#244bb8;
--sans:system-ui,sans-serif;--serif:Georgia,serif}}
body{{background:var(--paper);color:var(--ink);margin:0 auto;max-width:1120px}}
.swarm-stage{{width:min(100%,calc((100dvh - 216px)*var(--aspect)))}}
header{{padding:16px 18px;display:flex;align-items:baseline;justify-content:space-between;gap:12px;
border-bottom:1px solid var(--ink);font:14px var(--sans)}} strong{{font:600 24px var(--serif)}}
{css}
</style><header><strong>Sci Vector</strong><span>{escape(label)} · Cursor swarm replay</span></header>
<main></main><template>{image}</template><script type="module">
{player}
const source = document.querySelector('template').content.querySelector('svg');
const authors = {authors};
for (const layer of source.children) if (authors[layer.id]) layer.dataset.artist = authors[layer.id];
swarmPlayer(document.querySelector('main'), source, matchMedia('(prefers-reduced-motion: no-preference)').matches);
</script></html>"""


def recording_page(session, log: str) -> str:
    """A self-contained page that replays a live session exactly as it was recorded."""
    assets = Path(__file__).resolve().parents[1] / "studio/web"

    def read(name):
        return (assets / name).read_text(encoding="utf-8")

    board = read("live-board.js").replace("export ", "")
    player = read("live-swarm.js").replace("export ", "")
    player = player[player.index("const states") :]
    mark = "data:image/svg+xml;base64," + b64encode(read("wordmark.svg").encode()).decode()
    player = player.replace("new URL('./wordmark.svg', import.meta.url).href", json.dumps(mark))
    events = ",".join(log.strip("\n").split("\n"))
    data = f'{{"session":{json.dumps(session)},"events":[{events}]}}'.replace("<", "\\u003c")
    return f"""<!doctype html>
<html lang="en" data-theme="dark"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
<title>Cursor swarm · Sci Vector</title><style>
*{{box-sizing:border-box}}
:root{{color-scheme:dark;--ink:#e8e9ed;--muted:#aeb8cb;--rule:#667288;--hair:#3c4759;--accent:#a5beff;--link:#abc5ff;
--sheet:#1c2330;--bed:#111823;--white:#121b29;--danger:#ffad97;--clear:transparent;--hairline:1px solid var(--hair);
--serif:Newsreader,Georgia,serif;--sans:Plex,"IBM Plex Sans",system-ui,sans-serif}}
body{{margin:0;background:var(--bed);color:var(--ink);font:15px/1.5 var(--sans)}}
button,select{{font:inherit;color:inherit;border:0;background:none;cursor:pointer}}
{read("live-swarm.css")}
</style><script type="application/json" id="recording">{data}</script><script type="module">
{board}
{player}
showRecording(JSON.parse(document.getElementById('recording').textContent), null, true);
</script></html>"""


async def draw_live(brief: str, provider: str, count: int):
    """Host the canvas on a private loopback port until every agent has finished."""
    import socket

    import uvicorn
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse, Response
    from starlette.routing import Route
    from studio.live import Canvas
    from studio.live_session import budget
    from studio.live_team import CLIENTS, perform

    canvas = Canvas(blank("Agent drawing", *LIVE_SIZE), count, budget=budget(count))

    async def tools(request):
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        agent = canvas.by_token(token)
        if agent is None:
            return Response(status_code=401)
        answer = await canvas.rpc(agent, await request.json())
        return JSONResponse(answer) if answer is not None else Response(status_code=202)

    app = Starlette(routes=[Route("/mcp", tools, methods=["POST"])])

    async def report():
        seen = 0
        while True:
            for event in canvas.log[seen:]:
                if event["kind"] == "plan":
                    print(f"Plan · {event['title']} · {count} agents drawing", flush=True)
                elif event["kind"] == "state" and event["state"] in {"done", "failed", "stopped"}:
                    print(f"{event['agent']} · {event['state']} · {event.get('summary', '')}", flush=True)
            seen = len(canvas.log)
            await asyncio.sleep(0.5)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(128)
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/mcp"
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False, ws="none"))
        serving = asyncio.create_task(server.serve(sockets=[sock]))
        progress = asyncio.create_task(report())
        try:
            await perform(canvas, brief, CLIENTS[provider](url))
            await asyncio.sleep(0.6)
        finally:
            progress.cancel()
            server.should_exit = True
            await serving
    return canvas


def run_live(args, provider: str) -> int:
    from studio.live import save_log
    from studio.live_team import CLIENTS

    limit = CLIENTS[provider].limit
    if not 2 <= args.agents <= limit:
        raise ValueError(f"Choose 2 to {limit} agents for {CLIENTS[provider].label}.")
    if not args.out:
        raise ValueError("Choose a new output folder with -o.")
    fresh(args.out)
    print(f"{CLIENTS[provider].label} · planning for {args.agents} agents", flush=True)
    canvas = asyncio.run(draw_live(args.brief, provider, args.agents))
    states = {a.name: a.state for a in canvas.agents.values()}
    log = save_log(canvas)
    (args.out / "session.jsonl").write_text(log, encoding="utf-8")
    summary = {
        "connection": provider,
        "agents": {
            a.name: {"role": a.part.role if a.part else "", "state": a.state, "strokes": a.strokes}
            for a in canvas.agents.values()
        },
        "authors": canvas.authors(),
    }
    (args.out / "agents.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    graph = canvas.result().sheet.graph
    save_graph(graph, args.out / "graph.json")
    write_set(graph.scene(), args.out)
    session = {"names": list(canvas.agents), "budget": canvas.budget, "width": canvas.w, "height": canvas.h}
    (args.out / "swarm.html").write_text(recording_page(session, log), encoding="utf-8")
    print(args.out, flush=True)
    return 0 if set(states.values()) == {"done"} else 1


def run(args):
    if not args.brief:
        if args.brief is not None or args.out or args.model or args.ask or args.reply:
            raise ValueError(
                "Supply a drawing brief, or use swarm alone to open local Studio."
            )
        from studio.library import Create, create, library
        from studio.service import serve

        workspace = args.workspace or Path.home() / "Sci Vector" / "Swarm"
        workspace.mkdir(parents=True, exist_ok=True)
        if not library(workspace):
            create(
                workspace,
                Create(
                    kind="blank", title="Agent drawing", width=LIVE_SIZE[0], height=LIVE_SIZE[1]
                ),
            )
        return serve(workspace, swarm=True)
    if args.workspace:
        raise ValueError("Use --workspace only with interactive Studio.")
    provider = args.model or os.environ.get("SCI_VECTOR_MODEL") or "codex"
    if provider in {"codex", "claude"} and not (args.panels or args.ask or args.reply):
        return run_live(args, provider)
    turns = {
        name: Turn(agent=name, provider=provider, instruction=args.brief)
        for name in AGENTS
    }
    tasks = {name: task_for(turn) for name, turn in turns.items()}
    if args.ask:
        if args.out:
            raise ValueError("Use --ask DIR by itself, then --reply DIR -o OUTPUT.")
        args.ask.mkdir(parents=True)
        for name, task in tasks.items():
            print(export(task, args.ask / name))
        return 0
    if not args.out:
        raise ValueError("Choose a new output folder with -o.")
    fresh(args.out)
    source = "Agent replies" if args.reply else provider
    results, failures = {}, {}
    with ThreadPoolExecutor(max_workers=len(AGENTS)) as team:
        pending = {}
        for name, turn in turns.items():
            job = (
                team.submit(collect, tasks[name], args.reply / name)
                if args.reply
                else team.submit(generate, turn)
            )
            pending[job] = name
            print(f"{name} · {source} · started", flush=True)
        for job in as_completed(pending):
            name = pending[job]
            try:
                plan = job.result()
                items = placements(name, plan, 1600, 900)
                if not items:
                    raise ValueError("No matching illustration proposed.")
                results[name] = items
                (args.out / (name + ".json")).write_text(
                    plan.model_dump_json(indent=2), encoding="utf-8"
                )
                print(f"{name} · {len(items)} layers ready", flush=True)
            except (ValueError, OSError) as exc:
                failures[name] = str(exc)
                print(f"{name} · {exc}", flush=True)

    sheet = blank("Agent drawing", 1600, 900)
    owners = {}
    for name in AGENTS:
        if name in results:
            batch = compose(sheet, tuple(results[name]))
            owners.update(dict.fromkeys(batch.changed, name))
            sheet = batch.sheet
    summary = {"connection": source, "authors": owners, "failures": failures}
    (args.out / "agents.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    if not owners:
        raise ValueError("No agent returned a drawing. See agents.json.")
    save_graph(sheet.graph, args.out / "graph.json")
    write_set(sheet.graph.scene(), args.out)
    (args.out / "swarm.html").write_text(
        replay(sheet.graph, owners, source), encoding="utf-8"
    )
    print(args.out, flush=True)
    return 1 if failures else 0
