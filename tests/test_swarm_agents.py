"""Exercise the four independent model turns without sending credentials or calling paid services."""

import json
from argparse import ArgumentParser
from threading import Barrier
from zipfile import ZipFile

import pytest
import test_desktop_flow as desktop
import test_play as web
import test_providers as transport
from figure_tools import swarm as cli
from harness.graph import Graph
from semantics import providers
from studio import swarm
from test_play_import import download

page = web.page
desktop_page = desktop.page
server = transport.server

BRIEF = "Mitochondrion | Chloroplast | Nucleus"
ART = dict(zip(swarm.AGENTS, ("mitochondrion", "chloroplast", "nucleus")))


def plan(name):
    if name == "Iris":
        return {"labels": ["Mitochondrion", "Chloroplast", "Nucleus"]}
    return {"draw": [{"tool": ART[name], "x": 50, "y": 50, "size": 90}]}


@pytest.mark.parametrize("provider", ["api", "local"])
def test_swarm_server_connections(server, monkeypatch, provider):
    port = str(server.server_port)
    monkeypatch.setenv("SCI_VECTOR_API_URL", f"http://127.0.0.1:{port}/v1")
    monkeypatch.setenv("SCI_VECTOR_API_FORMAT", "chat")
    monkeypatch.setenv("SCI_VECTOR_API_MODEL", "drawing-api")
    monkeypatch.setenv("SCI_VECTOR_API_KEY", "example-only")
    monkeypatch.setenv("SCI_VECTOR_MODEL_PORT", port)
    monkeypatch.setenv("SCI_VECTOR_MODEL_ID", "local-test")
    assert "example-only" not in json.dumps(swarm.connections())
    assert not server.seen
    for agent in swarm.AGENTS:
        response = {"message": {"content": json.dumps(plan(agent))}}
        server.play = (200, {"choices": [response]}, {})
        turn = swarm.Turn(agent=agent, provider=provider, instruction=BRIEF)
        assert swarm.generate(turn).model_dump(mode="json") == plan(agent)
        path, headers, body = server.seen[-1]
        assert path == "/v1/chat/completions"
        assert body["model"] == ("local-test" if provider == "local" else "drawing-api")
        assert ("Authorization" in headers) == (provider == "api")
        assert "example-only" not in json.dumps(body)
        assert agent in json.dumps(body["messages"])
    assert len(server.seen) == 4


def test_swarm_cli_parallel_and_portable(tmp_path, monkeypatch):
    parser = ArgumentParser()
    cli.register(parser.add_subparsers())
    output = tmp_path / "out"
    barrier = Barrier(4, timeout=6)
    profiles = []

    def send(task, provider):
        profiles.append(provider)
        barrier.wait()
        return json.dumps(plan(task.data["agent"]))

    monkeypatch.setattr(providers, "send", send)
    args = parser.parse_args(["swarm", BRIEF, "--panels", "--model", "codex", "-o", str(output)])
    assert cli.run(args) == 0
    assert profiles == ["codex"] * 4
    layers = Graph.model_validate_json((output / "graph.json").read_bytes()).layers
    assert [l.label.lower() for l in layers[1:4]] == list(ART.values())
    assert all(l.marks[0].text for l in layers[-3:])
    assert ZipFile(output / "figure.pptx").testzip() is None
    assert "swarmPlayer" in (output / "swarm.html").read_text("utf8")
    with pytest.raises(ValueError):
        cli.run(args)

    exchange = tmp_path / "exchange"
    assert cli.run(parser.parse_args(["swarm", BRIEF, "--ask", str(exchange)])) == 0
    for name in swarm.AGENTS:
        reply = exchange / name / "reply.json"
        payload = {"draw": [{"tool": "file://secret"}]} if name == "Sol" else plan(name)
        reply.write_text(json.dumps(payload), "utf8")
    partial = tmp_path / "partial"
    args = parser.parse_args(
        ["swarm", BRIEF, "--reply", str(exchange), "-o", str(partial)]
    )
    assert cli.run(args) == 1
    report = json.loads((partial / "agents.json").read_text("utf8"))
    assert set(report["authors"].values()) == {"Mira", "Kai", "Iris"}
    assert set(report["failures"]) == {"Sol"}


@pytest.mark.parametrize(
    "bad",
    [
        {"tool": "https://bad"},
        {"x": -1},
        {"y": 101},
        {"size": 0},
        {"x": True},
        {"html": "extra"},
    ],
)
def test_reject_unsafe_tool_arguments(bad):
    with pytest.raises(ValueError):
        swarm.Drawing(draw=[plan("Mira")["draw"][0] | bad])


@web.pytestmark
def test_cli_replay_uses_recorded_authors_offline(page):
    from playwright.sync_api import expect
    from studio.author import blank

    sheet = blank("Agent drawing", 1600, 900)
    owners = {}
    for name in swarm.AGENTS:
        schema = swarm.Captions if name == "Iris" else swarm.Drawing
        items = swarm.placements(name, schema(**plan(name)), 1600, 900)
        batch = swarm.compose(sheet, tuple(items))
        sheet = batch.sheet
        owners.update(dict.fromkeys(batch.changed, name))
    page.set_content(cli.replay(sheet.graph, owners, "Codex"))
    expect(page.locator(".swarm-job b")).to_have_text(list(swarm.AGENTS))
    expect(page.locator(".swarm-stage [data-artist=Iris]")).to_have_count(3)
    page.get_by_role("slider").fill("1000")
    expect(page.locator(".swarm-play")).to_have_text("Replay")
    expect(page.locator(".swarm-stage svg text")).to_have_count(3)


@desktop.pytestmark
def test_signed_in_clients(monkeypatch, request):
    from playwright.sync_api import expect

    sent = []
    barrier = Barrier(4, timeout=7)
    monkeypatch.setattr(providers, "_client", lambda name, _: name)

    def execute(command, text, folder):
        name = next(n for n in swarm.AGENTS if n in text)
        sent.append((command[0], name, folder))
        assert name not in command and "Vesicle" not in text
        barrier.wait()
        if command[0] == "codex":
            assert "--ignore-user-config" not in command and "--no-subagents" in command
            assert command[command.index("-s") + 1] == "read-only"
            (folder / "reply.txt").write_text(json.dumps(plan(name)), "utf8")
            return ""
        assert "--safe-mode" in command and command[command.index("--tools") + 1] == ""
        return json.dumps({"type": "result", "result": json.dumps(plan(name))})

    monkeypatch.setattr(providers, "_run", execute)
    page = request.getfixturevalue("desktop_page")
    page.emulate_media(reduced_motion="reduce")
    before = page.locator("#art > svg > g[ph-role]").count()
    page.goto(page.url + "?swarm=1")
    for i, provider in enumerate(("codex", "claude")):
        if i:
            page.click("#agent-draw")
        page.locator("dialog.live").get_by_text("simple three-part figure").click()
        dialog = page.locator("dialog.agents")
        dialog.locator(f"[data-provider={provider}]").click()
        assert len(sent) == 4 * i
        dialog.get_by_text("Start 4 agents").click()
        expect(dialog.get_by_text("Apply 6 layers")).to_be_enabled(timeout=12000)
        assert {m for m, n, p in sent[-4:]} == {provider}
        assert len({p for m, n, p in sent[-4:]}) == 4
        assert page.locator("#art > svg > g[ph-role]").count() == before
        dialog.get_by_text("Apply 6 layers").click()
        expect(dialog).to_have_count(0)
        expect(page.locator("#art > svg > g[ph-role]")).to_have_count(before + 6)
        page.click("#undo")
        expect(page.locator("#art > svg > g[ph-role]")).to_have_count(before)


def open_web(page):
    from playwright.sync_api import expect

    page.goto(web.ORIGIN + "connected.html?agents=1")
    expect(page.locator("#ai-title")).to_have_text("Draw with agents", timeout=15000)
    expect(page.locator("#include-image")).to_be_hidden()
    page.fill("#api-base", web.ENDPOINT)
    page.fill("#api-key", web.TEST_KEY)
    page.fill("#api-model", "trial")
    page.click("#brief-detail summary")
    expect(page.locator("#brief-text")).to_contain_text("Mira")
    assert "Figure title" not in page.locator("#brief-text").inner_text()
    page.click("#propose")
    return page.locator("dialog.agents")


@web.pytestmark
def test_connected_out_of_order_retry_review_apply_and_undo(page, tmp_path):
    from playwright.sync_api import expect

    pending, sent = {}, []

    def capture(route):
        data = json.loads(route.request.post_data_json["messages"][1]["content"])
        sent.append(data)
        pending[data["agent"]] = route

    page.route(web.ENDPOINT + "/**", capture)
    dialog = open_web(page)
    expect(dialog.locator(".swarm-pen:not([hidden])")).to_have_count(4)
    page.wait_for_function("() => document.querySelector('.agents') !== null")

    def finish(name, payload):
        pending.pop(name).fulfill(
            json={"choices": [{"message": {"content": json.dumps(payload)}}]}
        )

    assert set(pending) == set(swarm.AGENTS)
    assert all("Figure title" not in r.request.post_data for r in pending.values())
    finish("Sol", plan("Sol"))
    expect(dialog.locator("[data-agent=Sol] path").first).to_be_visible()
    expect(dialog.locator("[data-agent=Mira] path")).to_have_count(0)
    finish("Iris", plan("Iris"))
    finish("Kai", {"draw": [{"tool": "<script>"}]})
    finish("Mira", plan("Mira"))
    expect(dialog.get_by_text("Apply 5 layers")).to_be_enabled()
    dialog.get_by_role("button", name="Retry Kai").click()
    expect(dialog.locator(".agent-row span").nth(1)).to_contain_text("Waiting")
    assert list(pending) == ["Kai"]
    finish("Kai", plan("Kai"))
    expect(dialog.get_by_text("Apply 6 layers")).to_be_enabled()
    dialog.get_by_role("button", name="Check together").click()
    expect(dialog.locator(".agent-row span").first).to_contain_text("Checking")
    assert len(sent) == 9 and all(
        set(d["draft"]) == set(swarm.AGENTS) for d in sent[-4:]
    )
    for name in swarm.AGENTS:
        finish(name, {"labels": ["A", "B", "C"]} if name == "Iris" else {"draw": []})
    expect(dialog.get_by_text("Apply 6 layers")).to_be_enabled()
    expect(dialog.locator("[data-agent=Iris] text")).to_have_text(["A", "B", "C"])
    dialog.get_by_text("Restore first draft").click()
    expect(dialog.locator("[data-agent=Iris] text")).to_have_text(
        plan("Iris")["labels"]
    )
    assert len(sent) == 9
    dialog.get_by_text("Apply 6 layers").click()
    expect(dialog).to_have_count(0)
    expect(page.locator("#api-key")).to_have_value("")
    graph = Graph.model_validate_json(
        download(page, tmp_path / "graph.json").read_bytes()
    )
    assert len(graph.layers) == 7
    assert [l.label.lower() for l in graph.layers[1:4]] == list(ART.values())
    page.click("#undo")
    expect(page.locator("#art g")).to_have_count(1)
    expect(page.locator("#undo")).to_be_disabled()


@web.pytestmark
def test_cancel_and_ignore_late_replies(page):
    from playwright.sync_api import expect

    pending = []
    page.route(web.ENDPOINT + "/**", lambda route: pending.append(route))
    dialog = open_web(page)
    dialog.get_by_text("Stop", exact=True).click()
    expect(dialog.locator(".agent-row span")).to_have_text(["Stopped"] * 4)
    dialog.get_by_role("textbox").fill("A | B | C")
    expect(dialog.locator(".agent-row span")).to_have_text(["Ready"] * 4)
    expect(dialog.get_by_role("button", name="Retry Mira")).to_be_hidden()
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    for route in pending:
        route.fulfill(
            json={"choices": [{"message": {"content": json.dumps(plan("Iris"))}}]}
        )
    expect(page.locator("#art g")).to_have_count(1)
    expect(page.locator("#undo")).to_be_disabled()
