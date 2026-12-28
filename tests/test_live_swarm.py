"""Many live agents on one canvas, with stand-in clients. No model is ever called."""

import asyncio
import itertools
import json
import math
import subprocess
import sys
import time

import httpx
import pytest
import test_desktop_flow as desktop
from fastapi.testclient import TestClient
from harness.exports import write_powerpoint
from harness.graph import Graph
from studio import live, live_camera, live_session, live_team
from studio.author import blank
from studio.live import MAX_AGENTS, UNSEEN, Canvas, Plan
from studio.live_ink import DRAW, area, crop, distance, flatten, ink
from studio.service import application
from studio.state import EditError

desktop_page = desktop.page


def ring(x, y, r, n=14):
    return [
        [x + r * math.cos(i * 2 * math.pi / n), y + r * math.sin(i * 2 * math.pi / n)]
        for i in range(n)
    ]


def plan_for(count):
    part = {"region": [0, 0, 1600, 900], "z": [10, 60], "brief": "Draw a cell."}
    return Plan.model_validate(
        {
            "title": "Cells",
            "concept": "A test plate",
            "light": [-1, -1],
            "palette": ["cell: #113355, #88CCEE"],
            "parts": [part | {"role": f"Cell {i}"} for i in range(count)],
        }
    )


class Team:
    """Draws through the same MCP calls as a real client."""

    label, limit = "Test", MAX_AGENTS
    canvas = None
    hang = False

    def __init__(self, url="", effort=""):
        self.url = url
        type(self).last = self

    async def __aenter__(self):
        self.open = True
        return self

    async def __aexit__(self, *_):
        self.open = False

    async def run(self, text, *, token="", schema=None, effort=""):
        if schema:
            assert schema["additionalProperties"] is False
            count = int(text.split("drawn by ")[1].split()[0])
            return plan_for(count).model_dump_json()
        agent = self.canvas.by_token(token)
        assert text.startswith(f"You are {agent.name},")
        at = list(self.canvas.agents).index(agent.name)
        x, y = 160 + at % 6 * 250, 200 + at // 6 * 130
        if agent.name == "Kai" and self.hang:
            raise live_team.ModelError("Usage limit reached.")

        async def tool(name, **arguments):
            message = {
                "jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            }  # fmt: skip
            return (await self.canvas.rpc(agent, message))["result"]

        drawn = await tool("shape", layer="Body", points=ring(x, y, 60), fill="#2A6F97")
        assert "isError" not in drawn, drawn
        await tool("scatter", layer="Villi", z=30, kind="finger", along=ring(x, y, 60), count=30, length=16,
                   width=5, colors=["#0B3A4A", "#8FE3E0"], light=[-1, -1])  # fmt: skip
        while self.hang:
            await asyncio.sleep(0.02)
        await tool("look", region=[x - 100, y - 100, 200, 200])
        assert "Finished" in (await tool("done", summary="Cell drawn"))["content"][0]["text"]
        return "ok"


@pytest.fixture
def team(monkeypatch):
    monkeypatch.setattr(live_session, "CLIENTS", {"codex": Team, "claude": Team})
    original = Canvas.__init__

    def quick(self, *a, **k):
        original(self, *a, **k | {"pace": 25})
        Team.canvas = self

    monkeypatch.setattr(Canvas, "__init__", quick)
    monkeypatch.setattr(Team, "hang", False)
    return Team


def call(canvas, agent, name, **arguments):
    return canvas.call(canvas.agents[agent], name, arguments)


def said(result):
    return result["content"][-1]["text"]


def test_strokes_take_time_and_agents_overlap():
    async def run():
        canvas = Canvas(blank("x", 1600, 900), 4)
        began = time.monotonic()
        # A burst from one agent is drawn one stroke after another.
        burst = [
            call(canvas, "Mira", "stroke", layer="A", points=[[0, 0], [300, 0]], color="#000000")
            for _ in range(3)
        ]
        await asyncio.gather(
            *burst, call(canvas, "Kai", "stroke", layer="B", points=[[0, 90], [600, 90]], color="#112233")
        )
        took = time.monotonic() - began
        draws = [e for e in canvas.log if e["kind"] == "draw"]
        mine = [e for e in draws if e["agent"] == "Mira"]
        for a, b in itertools.pairwise(mine):
            assert b["t"] >= a["t"] + a["travel"] + a["seconds"] - 0.02
        assert took >= sum(e["travel"] + e["seconds"] for e in mine) - 0.05
        other = next(e for e in draws if e["agent"] == "Kai")
        assert other["t"] < mine[1]["t"]
        # The next stroke starts from where the pen stopped.
        assert canvas.agents["Mira"].tip == tuple(mine[-1]["pen"][-1])

    asyncio.run(run())


def test_agents_must_look_and_keep_to_their_own_work():
    async def run():
        canvas = Canvas(blank("x", 1600, 900), 2, budget=UNSEEN + 2, pace=100)
        canvas.begin(plan_for(2))
        for i in range(UNSEEN):
            assert "isError" not in await call(
                canvas, "Mira", "shape", layer="Cell", points=ring(300, 300, 20 + i), fill="#335577", z=99
            )
        blocked = await call(canvas, "Mira", "shape", layer="Cell", points=ring(9, 9, 5), fill="#335577")
        assert blocked["isError"] and "Look at the canvas" in said(blocked)
        assert next(iter(canvas.layers.values())).z == 60  # held to the planned range
        theirs = await call(canvas, "Kai", "change", action="delete", marks=["m1"])
        assert theirs["isError"] and "belongs to Mira" in said(theirs)
        # The other agent hears about nearby work and notes with its next reply.
        await call(canvas, "Mira", "say", text="My edge is at x 300.")
        heard = await call(canvas, "Kai", "stroke", layer="Edge", points=[[300, 0], [300, 600]], color="#AABBCC")
        assert "Mira drew Cell" in said(heard) and "Note from Mira: My edge" in said(heard)
        seen = await call(canvas, "Mira", "look")
        assert seen["content"][0]["mimeType"] == "image/jpeg" and "Cell (z 60)" in said(seen)
        for _ in range(2):
            await call(canvas, "Mira", "stroke", layer="Cell", points=[[0, 0], [9, 9]], color="#000000")
        spent = await call(canvas, "Mira", "stroke", layer="Cell", points=[[0, 0], [9, 9]], color="#000000")
        assert "used all your strokes" in said(spent)
        early = await call(canvas, "Mira", "done")
        assert "once more" in said(early)
        canvas.close()
        assert "ended" in said(await call(canvas, "Kai", "look"))

    asyncio.run(run())


@pytest.mark.parametrize(
    ("name", "bad"),
    [
        ("shape", {"points": [[0, 0]], "fill": "#FFFFFF"}),
        ("shape", {"points": [[0, 0], [1, 1]], "fill": "url(#x)"}),
        ("shape", {"d": "M0 0 <script>", "fill": "#FFFFFF"}),
        ("shape", {"points": [[0, 0], [float("nan"), 1]], "fill": "#FFFFFF"}),
        ("shape", {"points": [[0, 0], [5, 5]], "fill": "#FFFFFF", "inside": "m99"}),
        ("stroke", {"points": [[4, 4], [4, 4]], "color": "#FFFFFF"}),
        ("scatter", {"kind": "dot", "count": 9999, "length": 3, "width": 3, "colors": ["#FFFFFF"]}),
        ("text", {"text": "a\x00", "x": 0, "y": 0, "size": 20, "color": "#FFFFFF"}),
        ("open_file", {"path": "secret"}),
    ],
)
def test_refused_calls_leave_the_canvas_unchanged(name, bad):
    async def run():
        canvas = Canvas(blank("x", 800, 600), 1, pace=100)
        result = await call(canvas, "Mira", name, **({"layer": "L"} | bad))
        assert result["isError"]
        assert not any(e["kind"] == "draw" for e in canvas.log)
        with pytest.raises(EditError):
            canvas.result()

    asyncio.run(run())


def test_every_tool_exports_as_editable_paths(tmp_path):
    base = {"layer": "L"}
    marks = {}
    body = DRAW["shape"][0](**base, points=ring(300, 300, 120), fill="#225577")
    marks["m1"] = ink("shape", body, marks.__getitem__)[0][0]
    calls = {
        "stroke": {"points": [[100, 100], [300, 260], [500, 300]], "widths": [1, 20, 2], "color": "#FFFFFF", "inside": "m1"},
        "blend": {"mark": "m1", "focus": [260, 260], "colors": ["#112233", "#AADDEE"], "steps": 9},
        "scatter": {"kind": "fold", "inside": "m1", "focus": [300, 300], "count": 25, "length": 30, "width": 9, "colors": ["#000000", "#FFFFFF"], "light": [0, -1]},
        "text": {"text": "细胞 A", "x": 300, "y": 40, "size": 24, "color": "#000000"},
    }  # fmt: skip
    layers = []
    for name, extra in calls.items():
        made, pen = ink(name, DRAW[name][0](**base, **extra), marks.__getitem__)
        assert made and len(pen) > 1
        layers += made
    # Trimmed work stays within the silhouette.
    assert layers[0].box.x > 175 and layers[0].box.right < 425
    scene = blank("x", 600, 600).visible()
    scene.layer("art", "node", "Art").marks = layers
    write_powerpoint(scene, tmp_path / "art.pptx")
    assert (tmp_path / "art.pptx").stat().st_size > 9000


@pytest.fixture
def studio(tmp_path):
    with TestClient(application(tmp_path), base_url="http://127.0.0.1:8000") as client:
        page = client.get("/").text
        client.headers["x-sci-vector"] = page.split('name="sv-token" content="')[1].split('"')[0]
        yield client


def start(studio, count=12, **extra):
    doc = studio.post("/api/new", json={"kind": "blank", "title": "Swarm", "width": 1600, "height": 900}).json()
    url = f"/api/projects/{doc['key']}/live"
    body = {"expected": doc["revision"], "brief": "Some cells", "agents": count, **extra}
    return doc, url, studio.post(url, json=body)


def wait(studio, session, *, until=None):
    log = []
    for _ in range(200):
        data = studio.get(f"/api/live/{session['id']}?after={len(log)}").json()
        log += data["events"]
        if (until and until(log)) or (not data["running"] and not data["events"]):
            return log, data
    raise AssertionError("The session did not finish.")


def test_session_apply_replay_and_single_undo(studio, team):
    doc, url, reply = start(studio)
    session = reply.json()
    assert len(session["names"]) == 12 and "token" not in json.dumps(session)
    assert studio.post(url, json={"expected": 1, "brief": "again", "agents": 2}).status_code == 400
    log, data = wait(studio, session)
    assert not data["error"] and not team.last.open
    drew = {e["agent"] for e in log if e["kind"] == "draw"}
    assert drew == set(session["names"])
    assert [e["n"] for e in log] == list(range(1, len(log) + 1))
    # All twelve start before any of them has finished.
    begins = {}
    for e in log:
        if e["kind"] == "draw":
            begins.setdefault(e["agent"], e["t"])
    assert max(begins.values()) < min(e["t"] for e in log if e.get("state") == "done")
    assert studio.get(f"/api/projects/{doc['key']}").json()["revision"] == 1

    saved = studio.post(f"/api/live/{session['id']}/apply", json={}).json()
    assert saved["revision"] == 2 and len(saved["objects"]) == 1 + 24
    # A repeated click returns the same version and never adds the layers twice.
    again = studio.post(f"/api/live/{session['id']}/apply", json={}).json()
    assert again["revision"] == 2 and len(again["objects"]) == len(saved["objects"])
    recording = studio.get(f"/api/projects/{doc['key']}/recording").json()
    assert recording["events"] == log and recording["session"]["base"] == 1
    art = studio.get(f"/api/projects/{doc['key']}/art").text
    assert art.count("<path") == 1 + 12 * 31
    back = studio.post(f"/api/projects/{doc['key']}/jump", json={"target": "undo", "expected": 2}).json()
    assert back["revision"] == 1 and len(back["objects"]) == 1
    assert studio.get(f"/api/projects/{doc['key']}/recording").json() is None


def test_edits_made_meanwhile_are_kept(studio, team):
    doc, _, reply = start(studio, 3)
    key = doc["key"]
    items = [{"key": "nucleus", "x": 300, "y": 300, "size": 200}]
    now = studio.post(f"/api/projects/{key}/swarm", json={"expected": 1, "items": items, "preview": False}).json()
    assert now["revision"] == 2, now
    wait(studio, reply.json())
    saved = studio.post(f"/api/live/{reply.json()['id']}/apply", json={}).json()
    assert saved["revision"] == 3 and len(saved["objects"]) == len(now["objects"]) + 6


def test_discard_forgets_the_drawing(studio, team):
    _, url, reply = start(studio, 2)
    name = reply.json()["id"]
    wait(studio, reply.json())
    fresh = studio.post(url, json={"expected": 1, "brief": "Some more", "agents": 2})
    assert "Apply or discard" in fresh.json()["detail"]
    assert studio.post(f"/api/live/{name}/discard", json={}).status_code == 200
    assert studio.get(url).json() is None
    assert studio.post(f"/api/live/{name}/apply", json={}).status_code == 400


def test_discard_waits_for_apply(studio, team, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    _, _, reply = start(studio, 2)
    name = reply.json()["id"]
    wait(studio, reply.json())
    original, entered = live_session.replace_sheet, []

    def slow(*a, **k):
        entered.append(1)
        time.sleep(0.4)
        return original(*a, **k)

    monkeypatch.setattr(live_session, "replace_sheet", slow)
    with ThreadPoolExecutor(1) as pool:
        applying = pool.submit(studio.post, f"/api/live/{name}/apply", json={})
        while not entered:
            time.sleep(0.01)
        discarded = studio.post(f"/api/live/{name}/discard", json={})
        assert applying.result().json()["revision"] == 2
    assert discarded.status_code == 400 and "already in the figure" in discarded.json()["detail"]


def test_recording_is_written_on_a_second_try(studio, team, monkeypatch):
    _, url, reply = start(studio, 2)
    wait(studio, reply.json())
    original = live_session.save_log

    def broken(canvas):
        monkeypatch.setattr(live_session, "save_log", original)
        raise EditError("The disk is busy.")

    monkeypatch.setattr(live_session, "save_log", broken)
    apply = f"/api/live/{reply.json()['id']}/apply"
    assert studio.post(apply, json={}).status_code == 400
    assert studio.post(apply, json={}).json()["revision"] == 2
    recorded = studio.get(url.replace("/live", "/recording")).json()
    assert recorded["events"][-1]["kind"] == "end" and recorded["session"]["base"] == 1


def test_a_team_that_never_draws_says_why(team):
    class Refused(Team):
        async def run(self, text, *, schema=None, **options):
            if schema:
                return plan_for(3).model_dump_json()
            raise live_team.ModelError("Usage limit reached.")

    class Crew(Refused):
        async def crew(self, jobs, note):
            raise live_team.ModelError("Usage limit reached.")

    for client in (Refused, Crew):
        with pytest.raises(live_team.ModelError, match="Usage limit reached"):
            asyncio.run(live_team.perform(Canvas(blank("x", 1600, 900), 3), "Cells", client()))


def test_a_retired_agent_cannot_finish_a_stroke(team, monkeypatch):
    original = live.ink

    def slow(*a):
        time.sleep(0.2)
        return original(*a)

    monkeypatch.setattr(live, "ink", slow)

    async def run():
        canvas = Canvas(blank("x", 1600, 900), 2)
        canvas.begin(plan_for(2))
        lines = [
            asyncio.create_task(call(canvas, "Mira", "stroke", layer="A", points=[[0, 0], [90, 0]], color="#000000"))
            for _ in range(2)
        ]
        await asyncio.sleep(0.05)
        canvas.retire(canvas.agents["Mira"], "Time limit reached.")
        assert all(r["isError"] and "ended" in said(r) for r in await asyncio.gather(*lines))
        assert canvas.agents["Mira"].state == "stopped" and not canvas.stack()

    asyncio.run(run())


def test_outlines_do_not_follow_the_edge_they_are_cut_at():
    triangle = [[-100, 100], [200, 50], [200, 300]]
    round_trip = sum(math.dist(a, b) for a, b in zip(triangle, [*triangle[1:], triangle[0]]))

    def shape(**look):
        tool = DRAW["shape"][0](layer="A", points=triangle, smooth=False, **look)
        return ink("shape", tool, lambda _: None)[0][0]

    def outline(mark):
        return [p for p, _ in flatten(mark.ops, 5)]

    # The closing side survives, whether or not the page cuts the shape.
    whole, = crop(shape(stroke="#000000", d=None), 1000, 1000)
    tool = DRAW["shape"][0](layer="B", points=triangle, smooth=False, stroke="#000000", inside="m1")
    page = shape(fill="#FFFFFF")
    page.ops = [("M", (-500, -500)), ("L", (900, -500)), ("L", (900, 900)), ("L", (-500, 900)), ("Z",)]
    inside, = ink("shape", tool, lambda _: page)[0]
    assert sum(map(distance, outline(inside))) == pytest.approx(round_trip, abs=1)

    filled, line = crop(shape(fill="#336699", stroke="#000000", width=4), 1000, 1000)
    assert filled.fill and not filled.stroke and line.stroke and not line.fill and line.width == 4
    assert min(p[0] for poly in area(filled) for p in poly) == 0
    for path in [*outline(line), *outline(whole)]:
        assert not any(a[0] == b[0] == 0 for a, b in itertools.pairwise(path))


def test_a_cancelled_start_leaves_no_process():
    made = []

    def begin():
        time.sleep(0.2)
        made.append(subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"]))
        return made[-1]

    async def run():
        for pause in (0.05, 0.2, 0.21, 0.22):
            task = asyncio.create_task(live_camera.launch(begin, live_camera.end))
            await asyncio.sleep(pause)
            task.cancel()
            try:
                live_camera.end(await task)  # It was ready first, so the caller owns it.
            except asyncio.CancelledError:
                pass

    asyncio.run(run())
    assert made and all(w.poll() is not None for w in made)


def test_closing_the_camera_starts_nothing_new(monkeypatch):
    started, original = [], live_camera.Camera.start
    monkeypatch.setattr(live_camera.Camera, "start", staticmethod(lambda: started.append(original()) or started[-1]))
    monkeypatch.setattr(live_camera.Camera, "exchange", staticmethod(lambda w, *_: live_camera.receive(w.stdout)))
    monkeypatch.setattr(live_camera, "photo", lambda *_: pytest.fail("drew after closing"))

    async def run():
        camera = live_camera.Camera(1)
        waiting = [asyncio.create_task(camera.shoot(lambda: "", [0, 0, 9, 9])) for _ in range(3)]
        while not camera.busy:
            await asyncio.sleep(0.01)
        camera.close()
        ended = await asyncio.gather(*waiting, return_exceptions=True)
        assert [str(e) for e in ended] == ["The session has ended. Stop now."] * 3

    asyncio.run(run())
    assert len(started) == 1 and started[0].poll() is not None


def test_plan_is_shortened_or_asked_for_again(team):
    plan = plan_for(3).model_dump()
    plan["concept"] = "x" * 2000
    plan["parts"][1]["brief"] = "y" * 2000
    fixed = live_team.read_plan("Plan: " + json.dumps(plan), 3)
    assert len(fixed.concept) == len(fixed.parts[1].brief) == 900
    asked = []

    class Director(Team):
        async def run(self, text, **options):
            if options.get("schema"):
                asked.append(text)
                if len(asked) == 1:
                    return plan_for(2).model_dump_json()
            return await super().run(text, **options)

    async def run(director):
        canvas = Canvas(blank("x", 1600, 900), 3)
        await live_team.perform(canvas, "Cells", director())
        assert {a.state for a in canvas.agents.values()} == {"done"}

    asyncio.run(run(Director))
    assert len(asked) == 2 and "needs exactly 3" in asked[1]

    class Hopeless(Team):
        async def run(self, text, **options):
            return "I would rather not."

    with pytest.raises(live_team.ModelError, match="unexpected form"):
        asyncio.run(run(Hopeless))


def test_two_starts_make_one_team(studio, team, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    original = live_session.read

    def slow(*a):
        time.sleep(0.3)
        return original(*a)

    monkeypatch.setattr(live_session, "read", slow)
    doc = studio.post("/api/new", json={"kind": "blank", "title": "Two", "width": 1600, "height": 900}).json()
    body = {"expected": 1, "brief": "Some cells", "agents": 2}
    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(lambda _: studio.post(f"/api/projects/{doc['key']}/live", json=body).status_code, "ab"))
    assert sorted(codes) == [200, 400]


def test_apply_survives_a_failure_after_saving(studio, team, monkeypatch):
    _, _, reply = start(studio, 2)
    url = f"/api/live/{reply.json()['id']}/apply"
    wait(studio, reply.json())
    original = live_session.snapshot

    def broken(folder):
        monkeypatch.setattr(live_session, "snapshot", original)
        raise EditError("The disk is busy.")

    monkeypatch.setattr(live_session, "snapshot", broken)
    assert studio.post(url, json={}).status_code == 400
    saved = studio.post(url, json={}).json()
    assert saved["revision"] == 2 and len(saved["objects"]) == 1 + 4


def test_time_limits_end_the_client(team, monkeypatch):
    monkeypatch.setattr(live_team, "PLAN_LIMIT", 0.05)
    monkeypatch.setattr(live_team, "TIME_LIMIT", 0.4)

    class Stuck(Team):
        ended = 0

        async def run(self, text, *, schema=None, **options):
            if schema and self.ended is None:
                return plan_for(2).model_dump_json()
            try:
                await asyncio.sleep(30)
            finally:
                Stuck.ended = (Stuck.ended or 0) + 1

    async def run(plan):
        canvas = Canvas(blank("x", 1600, 900), 2)
        tokens = [a.token for a in canvas.agents.values()]
        with pytest.raises(live_team.ModelError, match="too long" if plan is None else "Time limit"):
            await live_team.perform(canvas, "Cells", Stuck(), plan=plan)
        assert {a.state for a in canvas.agents.values()} == {"stopped"}
        assert plan is None or not any(canvas.by_token(t) for t in tokens)

    asyncio.run(run(None))
    asyncio.run(run(plan_for(2)))
    assert Stuck.ended == 3


def test_looking_never_freezes_the_canvas(monkeypatch):
    art = '<rect width="60" height="60" fill="#c03020"/>'
    started, original = [], live_camera.Camera.start

    def start():
        started.append(original())
        return started[-1]

    monkeypatch.setattr(live_camera.Camera, "start", staticmethod(start))

    async def run():
        camera = live_camera.Camera(2)
        pictures = await asyncio.gather(*(camera.shoot(lambda: art, [0, 0, 100, 60]) for _ in range(6)))
        assert len(started) == 2 and len(set(pictures)) == 1 and pictures[0][:2] == b"\xff\xd8"
        # A worker that died is replaced by a slower drawing in this process.
        for worker in started:
            worker.kill()
            worker.wait()
        assert await camera.shoot(lambda: art, [0, 0, 100, 60]) == pictures[0]
        assert await camera.shoot(lambda: art, [0, 0, 100, 60]) == pictures[0]
        assert await camera.shoot(lambda: art, [0, 0, 100, 60]) == pictures[0]
        camera.close()
        assert len(started) == 3 and all(w.poll() is not None for w in started)

    asyncio.run(run())


def test_line_cannot_trim_other_marks():
    async def run():
        canvas = Canvas(blank("x", 1600, 900), 1, pace=100)
        canvas.begin(plan_for(1))
        await call(canvas, "Mira", "stroke", layer="Line", points=[[10, 10], [300, 10]], color="#000000")
        line = DRAW["shape"][0](layer="Line", points=[[10, 10], [300, 10]], stroke="#000000", closed=False, smooth=False)
        marks, _ = ink("shape", line, lambda _: None)
        disc = DRAW["shape"][0](layer="Disc", points=ring(100, 100, 40), fill="#336699", inside="m1")
        assert ink("shape", disc, lambda _: marks[0])[0] == []

    asyncio.run(run())


def test_unusual_line_breaks_survive_recording(team):
    from figure_tools.swarm import recording_page

    log = json.dumps({"n": 1, "t": 0, "kind": "say", "agent": "Mira", "text": "a\u2028b"}, ensure_ascii=False) + "\n"
    html = recording_page({"names": ["Mira"], "budget": 1, "width": 10, "height": 10}, log)
    data = html.split('id="recording">')[1].split("</script>")[0]
    assert json.loads(data)["events"][0]["text"] == "a\u2028b"


CLAUDE = """
import json, os, sys, urllib.request
args, text = sys.argv[1:], sys.stdin.read()
def out(**data): print(json.dumps(data), flush=True)
assert os.environ["CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS"] == "0" and "CLAUDECODE" not in os.environ
if "--agents" not in args:
    out(type="result", result=open(sys.argv[0] + ".plan").read())
    sys.exit()
with open(args[args.index("--agents") + 1]) as f: team = json.load(f)
if len(team) > 1: del team["kai"]  # The lead forgets one name the first time.
for key in team:
    out(type="assistant", message={"content": [{"type": "tool_use", "id": "u" + key, "input": {"subagent_type": key}}]})
    out(type="system", subtype="task_started", tool_use_id="u" + key, task_id="t" + key)
for key, agent in team.items():
    server = agent["mcpServers"][0]["canvas-" + key]
    assert all(t.startswith("mcp__canvas-" + key + "__") for t in agent["tools"])
    def call(tool, **arguments):
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}
        head = server["headers"] | {"Content-Type": "application/json"}
        urllib.request.urlopen(urllib.request.Request(server["url"], json.dumps(body).encode(), head)).read()
    if key != "sol":
        call("shape", layer="Body", points=[[10, 10], [90, 10], [50, 90]], fill="#336699")
        call("look")
        call("done", summary="Drawn")
    out(type="system", subtype="task_notification", task_id="t" + key, status="completed", summary="Nothing to draw.")
out(type="result", result="done", modelUsage={})
"""


def test_claude_runs_every_cursor_in_one_session(tmp_path, monkeypatch):
    from argparse import ArgumentParser

    from figure_tools import swarm as cli

    fake = tmp_path / "fake.py"
    fake.write_text(CLAUDE, "utf8")
    fake.with_name("fake.py.plan").write_text(plan_for(12).model_dump_json(), "utf8")
    starts, original = [], live_team.spawn

    def spawn(command, folder, extra=None):
        starts.append("--agents" in command)
        assert "Bearer" not in " ".join(command)
        return original([sys.executable, str(fake), *command[1:]], folder, extra)

    monkeypatch.setattr(live_team, "spawn", spawn)
    monkeypatch.setattr(live_team, "_client", lambda *_: "claude")
    monkeypatch.setenv("CLAUDECODE", "1")
    parser = ArgumentParser()
    cli.register(parser.add_subparsers())
    args = ["swarm", "Cells", "--agents", "12", "--model", "claude", "-o", str(tmp_path / "out")]
    assert cli.run(parser.parse_args(args)) == 1
    agents = json.loads((tmp_path / "out/agents.json").read_text("utf8"))["agents"]
    assert agents.pop("Sol")["state"] == "failed"
    assert len(agents) == 11 and {a["state"] for a in agents.values()} == {"done"}
    assert starts == [False, True, True]  # The plan, the team and the forgotten agent.


def test_command_line_draws_and_records(team, tmp_path, monkeypatch):
    from argparse import ArgumentParser

    from figure_tools import swarm as cli

    codes = []

    class Online(Team):
        """Reach the canvas over HTTP first, as the real clients do."""

        async def run(self, text, *, token="", **options):
            for key in (token, "wrong") if token else ():
                body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
                async with httpx.AsyncClient(trust_env=False) as http:
                    reply = await http.post(self.url, json=body, headers={"authorization": f"Bearer {key}"})
                codes.append(reply.status_code)
                assert key == "wrong" or len(reply.json()["result"]["tools"]) == 9
            return await super().run(text, token=token, **options)

    monkeypatch.setattr(live_team, "CLIENTS", {"codex": Online, "claude": Online})
    parser = ArgumentParser()
    cli.register(parser.add_subparsers())
    out = tmp_path / "out"
    assert cli.run(parser.parse_args(["swarm", "Cells", "--agents", "5", "-o", str(out)])) == 0
    assert not Online.last.open and Online.last.url.startswith("http://127.0.0.1:")
    assert sorted(codes) == [200] * 5 + [401] * 5
    about = json.loads((out / "agents.json").read_text("utf8"))
    assert len(about["agents"]) == 5 and {a["state"] for a in about["agents"].values()} == {"done"}
    assert len(Graph.model_validate_json((out / "graph.json").read_bytes()).layers) == 1 + 10
    assert {p.name for p in out.iterdir()} >= {"figure.pptx", "figure.png", "figure.svg", "session.jsonl"}
    assert "showRecording(" in (out / "swarm.html").read_text("utf8")
    with pytest.raises(ValueError, match="2 to"):
        cli.run(parser.parse_args(["swarm", "Cells", "--agents", "99", "-o", str(tmp_path / "b")]))


def test_stop_keeps_finished_work_and_revokes_tools(studio, team, monkeypatch):
    monkeypatch.setattr(team, "hang", True)
    _, url, reply = start(studio, 5)
    session = reply.json()
    wait(studio, session, until=lambda log: sum(e["kind"] == "draw" for e in log) == 8)
    token = team.canvas.agents["Mira"].token
    ping = {"jsonrpc": "2.0", "id": 4, "method": "tools/list"}
    ok = studio.post("/mcp", json=ping, headers={"authorization": f"Bearer {token}"})
    assert {t["name"] for t in ok.json()["result"]["tools"]} >= {"shape", "scatter", "look", "say"}
    assert studio.post("/mcp", json=ping, headers={"authorization": "Bearer x"}).status_code == 401
    assert studio.get(url).json()["id"] == session["id"]
    assert studio.post(f"/api/live/{session['id']}/apply", json={}).status_code == 400
    assert studio.post(f"/api/live/{session['id']}/stop", json={}).json()["running"] is False
    assert not team.last.open
    late = studio.post("/mcp", json=ping, headers={"authorization": f"Bearer {token}"})
    assert late.status_code == 401
    log, _ = wait(studio, session)
    final = {e["agent"]: e for e in log if e["kind"] == "state"}
    assert final["Kai"]["state"] == "failed" and "Usage limit" in final["Kai"]["summary"]
    assert final["Sol"]["state"] == "stopped" and log[-1]["kind"] == "end"
    saved = studio.post(f"/api/live/{session['id']}/apply", json={}).json()
    assert len(saved["objects"]) == 1 + 8


def test_limits(studio, team, monkeypatch):
    assert start(studio, MAX_AGENTS + 1)[2].status_code == 422
    monkeypatch.setattr(team, "limit", 8)
    assert "up to 8" in start(studio, 9)[2].json()["detail"]
    with pytest.raises(EditError):
        Canvas(blank(), 3).begin(plan_for(2))
    schema = live_team.strict(Plan.model_json_schema())
    part = schema["$defs"]["Part"]
    assert set(part["required"]) == set(part["properties"]) and "default" not in json.dumps(schema)


def test_largest_team_fits_one_graph(team):
    async def run():
        canvas = Canvas(blank("x", 1600, 900), MAX_AGENTS)
        await live_team.perform(canvas, "Cells", Team())
        result = canvas.result()
        Graph.model_validate_json(result.sheet.graph.model_dump_json())
        assert len(set(canvas.authors().values())) == MAX_AGENTS

    asyncio.run(run())


@desktop.pytestmark
def test_window_shows_every_cursor_and_applies_once(request, team, tmp_path, monkeypatch):
    from playwright.sync_api import expect
    from semantics import providers

    # Match the fake team during client discovery on machines without either CLI.
    monkeypatch.setattr(providers, "_client", lambda name, _: name)
    page = request.getfixturevalue("desktop_page")
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    layers = page.locator("#art > svg > g[ph-role]")
    before = layers.count()
    page.click("#agent-draw")
    window = page.locator("dialog.live")
    window.get_by_role("slider").fill("9")
    window.locator("textarea").fill("Nine cells")
    assert team.canvas is None or team.canvas.closed  # opening the window sends nothing
    window.get_by_role("button", name="Start 9 cursors").click()
    expect(window.locator(".live-roster li")).to_have_count(9)
    window.get_by_role("button", name="Apply layers").click(timeout=20000)
    expect(window).to_have_count(0)
    expect(layers).to_have_count(before + 18)
    assert page.evaluate("async () => (await import('/assets/ui.js')).S.selected.length") == 0
    page.click("#undo")
    expect(layers).to_have_count(before)
    page.click("#redo")
    expect(layers).to_have_count(before + 18)

    # A note names its writer, because it often opens with the reader's name.
    assert page.evaluate("""async () => {
        const { Board } = await import('/assets/live-board.js');
        const stage = document.createElement('div');
        const board = new Board(stage, { w: 100, h: 100, names: ['Milo', 'Ada'] });
        const said = [{ t: 1, kind: 'say', agent: 'Milo', text: 'Ada: softer, please.' }];
        const text = () => board.pens.get('Milo').el.innerText || board.pens.get('Milo').el.textContent;
        board.advance(said, 1.1);
        const during = text();
        board.advance(said, 9);
        return [during, text()];
    }""") == ["MiloAda: softer, please.", "Milo"]

    # The same recording plays from the Motion panel and from an exported page.
    page.click("[data-panel=motion]")
    page.get_by_role("button", name="Cursor swarm").click()
    expect(window.locator(".live-info")).to_contain_text("Replay 8")
    window.get_by_role("button", name="Close").click()

    from figure_tools.swarm import recording_page
    from studio.live import save_log

    canvas = team.canvas
    session = {"names": list(canvas.agents), "budget": canvas.budget, "width": canvas.w, "height": canvas.h}
    saved = tmp_path / "swarm.html"
    saved.write_text(recording_page(session, save_log(canvas)), "utf8")
    page.goto(saved.as_uri())
    expect(page.locator(".live-roster li")).to_have_count(9)
    expect(page.locator(".live-roster li[data-state=done]")).to_have_count(9, timeout=15000)
    page.keyboard.press("Escape")
    expect(page.locator("dialog.live")).to_be_visible()
    assert not errors
