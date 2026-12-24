"""Serve the editor in memory. Only the optional MCP test contacts loopback."""

import json
import os
import shutil
import subprocess
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from harness.graph import Graph
from PIL import Image
from pptx import Presentation

SITE = Path(__file__).resolve().parents[1] / "docs/play"
HOST = "https://nigmat-future.github.io"
ORIGIN = HOST + "/sci-vector/"
pytestmark = pytest.mark.skipif(
    not os.environ.get("SCI_VECTOR_BROWSER"),
    reason="Run with SCI_VECTOR_BROWSER=chrome",
)


@pytest.fixture
def page():
    from playwright.sync_api import sync_playwright

    errors = []

    def static(route):
        url = urlparse(route.request.url)
        path = (
            SITE / (url.path.removeprefix("/sci-vector/") or "index.html")
        ).resolve()
        if (
            not route.request.url.startswith(ORIGIN)
            or not path.is_relative_to(SITE)
            or not path.is_file()
        ):
            errors.append(route.request.url)
            route.abort()
        else:
            route.fulfill(path=path)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.environ["SCI_VECTOR_BROWSER"])
        tab = browser.new_page(
            viewport={"width": 1440, "height": 900}, reduced_motion="reduce"
        )
        tab.on("pageerror", lambda error: errors.append(str(error)))
        tab.route("**/*", static)
        tab.set_default_timeout(15000)
        yield tab
        browser.close()
        assert errors == []


def download(page, file: Path, *, detail=False):
    page.locator("#export").click()
    page.locator("#only" if detail else '[value="full"]').check()
    with page.expect_download() as result:
        page.locator(f'[data-format="{file.suffix[1:]}"]').click()
    result.value.save_as(file)
    assert file.stat().st_size > 0
    return file


def check_deck(file, layers, shapes):
    with ZipFile(file) as deck:
        assert deck.testzip() is None
        assert not any(n.startswith("ppt/media/") for n in deck.namelist())
        xml = ET.fromstring(deck.read("ppt/slides/slide1.xml"))
        assert len(xml.findall(".//{*}sp")) == shapes
        assert xml.find(".//{*}pic") is None
    assert len(Presentation(file).slides[0].shapes) == layers
    return xml


def test_vesicle(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(ORIGIN)
    expect(page.locator("#desk")).to_have_attribute("aria-busy", "false")
    assert page.locator("#layers path").count() == 2497
    assert page.locator("#closeup path").count() == 475
    page.locator("#prompt").fill("Make the second receptor teal and move it up 20 px.")
    page.locator("#run").click()
    expect(page.locator("#export")).to_be_disabled()
    receptor = page.locator('#layers [data-id="receptor-2"]')
    expect(receptor).to_have_attribute("transform", "matrix(1 0 0 1 0 -20)")
    page.keyboard.press("Escape")
    expect(receptor).to_have_attribute("transform", "matrix(1 0 0 1 0 0)")
    page.locator("#run").click()
    page.locator("#run").click()
    page.locator("#hide").click()
    expect(receptor).to_be_hidden()
    page.locator("#undo").click()
    expect(receptor).to_be_visible()
    page.locator("#scene").press("Shift+ArrowRight")
    page.keyboard.press("Control+z")
    expect(receptor).to_have_attribute("transform", "matrix(1 0 0 1 0 -20)")
    page.locator("#part").select_option("1")
    page.locator('[aria-label="Purple"]').click()
    item = page.locator("#closeup [data-part='1']")
    assert "#8045B5" in [item.get_attribute(k) for k in ("fill", "stroke")]
    check_deck(download(page, tmp_path / "full.pptx"), 10, 2498)
    page.locator("#unfold").click()
    expect(page.locator("#amount")).to_have_value("1000")
    check_deck(download(page, tmp_path / "unfolded.pptx", detail=True), 475, 475)
    graph = Graph.model_validate_json(
        download(page, tmp_path / "detail.json", detail=True).read_bytes()
    )
    assert len(graph.layers) == 475 and graph.layers[1].id == "part-002"
    png = download(page, tmp_path / "detail.png", detail=True)
    with Image.open(png) as image:
        assert image.size == (2 * graph.w, 2 * graph.h)
        assert image.getextrema()[3] == (0, 255)
    page.locator("#reset").click()
    expect(page.locator("#amount")).to_have_value("0")
    page.locator("#prompt").fill("Hide everything.")
    page.locator("#run").click()
    expect(page.locator("#status")).to_contain_text("Keep at least one")
    expect(page.locator("#export")).to_be_enabled()


def test_studies(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(ORIGIN + "studies.html")
    page.locator("#tracing svg").first.wait_for()
    page.locator("#original").click()
    expect(page.locator("#source")).to_be_visible()
    page.locator("#original").click()
    page.locator("#tracing g").filter(has_text="10").first.click()
    expect(page.locator("#words input")).to_have_value("10")
    page.locator("#words input").fill("12")
    page.locator("#paints [aria-label='Teal']").click()
    expect(page.locator("#fragment text")).to_have_text("12")
    page.locator("#isolate").click()
    figure = Graph.model_validate_json(
        download(page, tmp_path / "part.json", detail=True).read_bytes()
    )
    assert len(figure.layers) == 1
    marks = figure.layers[0].marks
    assert any(m.stroke == "1A878B" or m.fill == "1A878B" for m in marks)
    xml = check_deck(download(page, tmp_path / "part.pptx", detail=True), 1, len(marks))
    assert "12" in [t.text for t in xml.findall(".//{*}t")]
    page.locator("#reset").click()
    expect(page.locator("#fragment text")).to_have_text("10")
    for i in range(6):
        case = page.locator("#index button").nth(i)
        case.click()
        expect(case).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#export")).to_be_enabled()
        svg = ET.parse(download(page, tmp_path / f"case-{i}.svg"))
        assert svg.findall(".//{*}text")
        assert (
            len(svg.findall(".//{*}g")) == page.locator("#selected option").count() + 1
        )


@pytest.mark.parametrize(
    "path,ready", [("", "#desk[aria-busy=false]"), ("studies.html", "#tracing svg")]
)
def test_layout(page, path, ready):
    page.goto(ORIGIN + path)
    page.locator(ready).first.wait_for()
    page.evaluate("document.fonts.ready")
    for w, h in [
        (1440, 900),
        (1280, 720),
        (820, 790),
        (768, 1024),
        (390, 844),
        (320, 640),
    ]:
        page.set_viewport_size({"width": w, "height": h})
        assert page.evaluate("document.documentElement.scrollWidth") == w
        assert page.evaluate("""() => {
          const left = document.querySelector('.identity').getBoundingClientRect();
          const right = document.querySelector('nav').getBoundingClientRect();
          return left.right <= right.left && right.right <= innerWidth;
        }""")
        if w > 800:
            assert page.evaluate("document.documentElement.scrollHeight") == h


def test_navigation_and_export_bounds(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(ORIGIN)
    page.locator("#desk[aria-busy=false]").wait_for()
    page.locator("#unfold").click()
    page.locator("#part").select_option("20")
    page.locator("#prompt").fill("Hide the RNA strand.")
    page.locator("#run").click()
    page.locator("#cancel").click()
    expect(page.locator("#amount")).to_have_value("1000")
    expect(page.locator("#part")).to_have_value("20")
    page.locator("#prompt").fill("Move the second receptor up 150 px.")
    page.locator("#run").click()
    expect(page.locator("#status")).to_contain_text("beyond the page")
    page.locator("#prompt").fill("Make the second receptor teal.")
    page.locator("#run").click()
    page.locator("#run").click()
    page.locator(".study-link").click()
    page.locator("#index button").nth(2).click()
    expect(page.locator("#words input")).to_have_value("W")
    page.locator("#words input").fill("Work")
    page.locator("#words input").press("Enter")
    fragment = page.locator("#fragment svg")
    assert fragment.evaluate("""s => {
      const b=s.querySelector('text').getBBox();
      return b.x>0 && b.x+b.width < s.viewBox.baseVal.width;
    }""")
    png = download(page, tmp_path / "work.png", detail=True)
    with Image.open(png) as image:
        bounds = image.getbbox()
        assert bounds and bounds[0] > 0 and bounds[2] < image.width
    page.locator(".study-link").click()
    expect(page.locator("#undo")).to_be_enabled()
    expect(page.locator('[aria-label="Teal"]')).to_have_attribute(
        "aria-pressed", "true"
    )
    page.locator(".study-link").click()
    expect(page.locator("#words input")).to_have_value("Work")


@pytest.fixture
def connector():
    """Drive the downloaded script as an MCP client, without personal logins."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Install Node.js 18+ to test the MCP connector")
    server = subprocess.Popen(
        [node, SITE / "sci-vector.mjs"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )

    def rpc(method, params=None, *, notify=False):
        request = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        if not notify:
            request["id"] = 1
        server.stdin.write(json.dumps(request) + "\n")
        server.stdin.flush()
        if not notify:
            return json.loads(server.stdout.readline())["result"]

    def call(name, *, fail=False, **kwargs):
        result = rpc("tools/call", {"name": name, "arguments": kwargs})
        assert result["isError"] == fail, result
        return result["content"][0]["text"]

    try:
        version = "2025-06-18"
        assert (
            rpc(
                "initialize",
                {
                    "protocolVersion": version,
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                },
            )["protocolVersion"]
            == version
        )
        rpc("notifications/initialized", notify=True)
        assert {o["name"] for o in rpc("tools/list")["tools"]} == {
            "pair_browser",
            "read_figure",
            "propose_edit",
        }
        yield call
    finally:
        server.stdin.close()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
        server.stdout.close()
        assert server.returncode == 0


def test_mcp_pair_review_cancel(page, connector):
    from playwright.sync_api import expect

    def attempt(code, origin):
        port, secret = code.split("-", 1)
        client = HTTPConnection("127.0.0.1", int(port), timeout=4)
        try:
            client.request(
                "POST",
                "/pair",
                "{}",
                {
                    "Origin": origin,
                    "Authorization": "Bearer " + secret,
                    "Content-Type": "application/json",
                },
            )
            return client.getresponse().status
        finally:
            client.close()

    connector("read_figure", fail=True)
    code = connector("pair_browser").splitlines()[-1]
    assert attempt(code, "https://elsewhere.test") == 403
    page.context.grant_permissions(["local-network-access"], origin=HOST)
    page.route(
        "http://127.0.0.1:" + code.split("-", 1)[0] + "/**", lambda r: r.continue_()
    )
    page.goto(ORIGIN)
    page.locator("#ai-edit").click()
    page.locator("[value=codex]").check()
    page.locator("#pair-code").fill(code)
    page.locator("#pair-client").click()
    expect(page.locator("#linked")).to_be_visible()
    assert attempt(code, HOST) == 401
    connector("read_figure", fail=True)

    def share():
        page.locator("#instruction").fill("Move this object up 12 px.")
        page.locator("#propose").click()
        expect(page.locator("#wait-message")).to_contain_text("read_figure")
        return json.loads(connector("read_figure"))

    original = share()
    assert "propose_edit" in original["request"]["rules"]
    assert len(original["request"]["data"]["layers"]) == 1
    with page.expect_response("**/cancel"):
        page.locator("#ai-stop").click()
    connector("read_figure", fail=True)
    current = share()
    assert current["id"] != original["id"]
    edits = [{"id": "receptor-2", "up": 12}]
    connector("propose_edit", id=original["id"], edits=edits, fail=True)
    connector(
        "propose_edit",
        id=current["id"],
        edits=[{"id": "rna", "hidden": True}],
        fail=True,
    )
    connector("propose_edit", id=current["id"], edits=edits)
    page.locator("#ai-review").wait_for()
    receptor = page.locator('#layers [data-id="receptor-2"]')
    expect(receptor).to_have_attribute("transform", "matrix(1 0 0 1 0 0)")
    page.locator("#accept").click()
    expect(receptor).to_have_attribute("transform", "matrix(1 0 0 1 0 -12)")
    page.locator("#undo").click()
    expect(receptor).to_have_attribute("transform", "matrix(1 0 0 1 0 0)")
    page.locator("#ai-edit").click()
    with page.expect_response("**/disconnect"):
        page.locator("#unlink").click()
    assert "Pair" in connector("read_figure", fail=True)


ENDPOINT = "https://model.example.test"
TEST_KEY = "temporary-test-key"


def open_api(page, protocol="chat", path=""):
    page.goto(ORIGIN + path)
    page.locator("#ai-edit").click()
    page.locator("#api-format").select_option(protocol)
    page.locator("#api-base").fill(ENDPOINT + "/project/v2/")
    page.locator("#api-model").fill("science/trial-5")
    page.locator("#api-key").fill(TEST_KEY)
    page.locator("#instruction").fill("Move this up twelve pixels.")


@pytest.mark.parametrize("path", ["", "studies.html"])
@pytest.mark.parametrize("action", ["close", "escape"])
def test_closing_ai_dialog_clears_key(page, path, action):
    from playwright.sync_api import expect

    open_api(page, protocol="responses", path=path)
    key = page.locator("#api-key")
    expect(key).to_have_value(TEST_KEY)
    if action == "close":
        page.locator("#model-close").click()
    else:
        page.keyboard.press("Escape")
    expect(page.locator("#assistant")).to_be_hidden()
    expect(key).to_have_value("")
    page.locator("#ai-edit").click()
    expect(key).to_have_value("")
    expect(page.locator("#forget-key")).to_be_disabled()
    expect(page.locator("#api-format")).to_have_value("responses")
    expect(page.locator("#api-base")).to_have_value(ENDPOINT + "/project/v2/")
    expect(page.locator("#api-model")).to_have_value("science/trial-5")


@pytest.mark.parametrize("protocol", ["chat", "responses", "messages"])
def test_api_preview(page, tmp_path, protocol):
    from playwright.sync_api import expect

    sent = []
    text = json.dumps({"edits": [{"id": "receptor-2", "color": "#008577", "up": 12}]})
    replies = {
        "chat": {"choices": [{"message": {"content": text}}]},
        "responses": {
            "output": [
                {
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": text}],
                }
            ]
        },
        "messages": {"content": [{"type": "text", "text": text}]},
    }

    def provider(route):
        sent.append(route.request)
        route.fulfill(json=replies[protocol])

    page.route(ENDPOINT + "/**", provider)
    open_api(page, protocol)
    if protocol != "chat":
        page.locator("#include-image").check()
        page.locator("#edit-scope").select_option("all")
    page.locator("#brief-detail summary").click()
    assert TEST_KEY not in page.locator("#brief-text").text_content()
    assert sent == []
    page.locator("#propose").click()
    page.locator("#ai-review").wait_for()
    [request] = sent
    payload = request.post_data_json
    suffix = "chat/completions" if protocol == "chat" else protocol
    assert request.url == ENDPOINT + "/project/v2/" + suffix
    assert request.method == "POST" and payload["model"] == "science/trial-5"
    assert TEST_KEY not in request.post_data
    assert "referer" not in request.headers and "cookie" not in request.headers
    if protocol == "messages":
        assert request.headers["x-api-key"] == TEST_KEY
        assert request.headers["anthropic-version"] == "2023-06-01"
        assert request.headers["anthropic-dangerous-direct-browser-access"] == "true"
        content, image = payload["messages"][0]["content"]
        assert image["source"]["data"].startswith("iVBOR")
        data = json.loads(content["text"])
    else:
        assert request.headers["authorization"] == "Bearer " + TEST_KEY
        if protocol == "responses":
            assert payload["store"] is False
            content, image = payload["input"][0]["content"]
            assert image["image_url"].startswith("data:image/png;base64,iVBOR")
            data = json.loads(content["text"])
        else:
            assert "image_url" not in request.post_data
            data = json.loads(payload["messages"][1]["content"])
    assert len(data["layers"]) == (1 if protocol == "chat" else 9)
    assert data["selected"] == "receptor-2"
    receptor = page.locator('#layers [data-id="receptor-2"]')
    proof = page.locator('#ai-figure [data-id="receptor-2"]')
    expect(receptor).to_have_attribute("transform", "matrix(1 0 0 1 0 0)")
    expect(proof).to_have_attribute("transform", "matrix(1 0 0 1 0 -12)")
    page.locator("#compare-proposal").click()
    expect(proof).to_have_attribute("transform", "matrix(1 0 0 1 0 0)")
    page.locator("#compare-proposal").click()
    page.locator("#accept").click()
    expect(page.locator("#api-key")).to_have_value("")
    expect(receptor).to_have_attribute("transform", "matrix(1 0 0 1 0 -12)")
    file = download(page, tmp_path / "figure.json")
    assert TEST_KEY not in file.read_text(encoding="utf-8")
    assert Graph.model_validate_json(file.read_bytes())
    page.locator("#undo").click()
    expect(receptor).to_have_attribute("transform", "matrix(1 0 0 1 0 0)")
    page.reload()
    page.locator("#ai-edit").click()
    expect(page.locator("#api-key")).to_have_value("")
    assert TEST_KEY not in page.evaluate(
        "JSON.stringify([sessionStorage,localStorage])"
    )


def test_api_rejects_unsafe_and_invalid_replies(page):
    from playwright.sync_api import expect

    sent = []

    def provider(route):
        sent.append(route.request.url)
        route.fulfill(**response)

    page.route(ENDPOINT + "/**", provider)
    open_api(page)
    status = page.locator("#ai-status")
    key = page.locator("#api-key")
    for bad in [
        "http://model.example.test",
        ENDPOINT + "/v1?key=x",
        "https://name@model.example.test",
        ENDPOINT + "/v1/messages",
    ]:
        page.locator("#api-base").fill(bad)
        expect(key).to_have_value("")
        key.fill(TEST_KEY)
        page.locator("#propose").click()
        expect(status).to_have_class("error")
    assert not sent
    page.locator("#api-base").fill(ENDPOINT)
    page.locator("#propose").click()
    expect(status).to_contain_text("Enter your API key")
    key.fill(TEST_KEY)
    for response, error in [
        ({"status": 401, "body": TEST_KEY}, "HTTP 401"),
        (
            {"status": 307, "headers": {"Location": ENDPOINT + "/elsewhere"}},
            "Redirects are blocked",
        ),
        ({"body": "x" * 65537}, "64 KiB"),
        ({"json": {"choices": [{"message": {"content": "hello"}}]}}, "valid JSON"),
    ]:
        page.locator("#propose").click()
        expect(status).to_contain_text(error)
        assert TEST_KEY not in status.text_content()
    for edit, error in [
        ({"id": "rna", "hidden": True}, "outside your selection"),
        ({"id": "receptor-2", "html": "<img src=x>"}, "unsupported"),
        ({"id": "receptor-2", "up": 180}, "beyond the page"),
        ({"id": "receptor-2", "up": 3, "down": 3}, "one direction"),
        ({"id": "receptor-2", "color": "red"}, "Invalid proposed colour"),
    ]:
        response = {
            "json": {
                "choices": [{"message": {"content": json.dumps({"edits": [edit]})}}]
            }
        }
        page.locator("#propose").click()
        expect(status).to_contain_text(error)
    assert sent == [ENDPOINT + "/v1/chat/completions"] * 9
    page.locator("#api-format").select_option("responses")
    expect(key).to_have_value("")
    key.fill(TEST_KEY)
    page.locator("[value=claude]").check()
    expect(key).to_have_value("")
    page.keyboard.press("Escape")
    expect(page.locator("#undo")).to_be_disabled()


def test_paste_study_edit(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(ORIGIN + "studies.html")
    page.locator("#ai-edit").click()
    page.locator("[value=claude]").check()
    expect(page.locator("#setup-command")).to_contain_text("claude mcp add")
    page.locator("#transfer").select_option("copy")
    page.locator("#instruction").fill("Change 8 to 9. Make the ring teal.")
    page.locator("#brief-detail summary").click()
    expect(page.locator("#brief-text")).to_contain_text("Change 8 to 9.")
    data = json.loads(page.locator("#brief-text").text_content().split("\n\n")[-1])
    [root] = data["layers"]
    assert root["labels"] == ["8"]
    payload = json.dumps(
        {"edits": [{"id": root["id"], "labels": ["9"], "color": "#008577"}]}
    )
    page.locator("#pasted").fill(payload)
    page.locator("#propose").click()
    expect(page.locator("#words input")).to_have_value("8")
    expect(page.locator("#changes")).to_contain_text("“8” → “9”")
    page.locator("#accept").click()
    expect(page.locator("#words input")).to_have_value("9")
    graph = Graph.model_validate_json(
        download(page, tmp_path / "root.json", detail=True).read_bytes()
    )
    marks = graph.layers[0].marks
    assert any(m.text == "9" for m in marks)
    assert any(m.stroke == "008577" or m.fill == "008577" for m in marks)
    page.locator("#undo-ai").click()
    expect(page.locator("#words input")).to_have_value("8")


def test_cancel_api_and_narrow_dialog(page):
    from playwright.sync_api import expect

    held = []
    page.route(ENDPOINT + "/**", lambda route: held.append(route))
    open_api(page)
    for width in [768, 390, 320]:
        page.set_viewport_size({"width": width, "height": 640})
        assert page.locator("#assistant").evaluate(
            "d => d.scrollWidth <= d.clientWidth"
        )
    with page.expect_request(ENDPOINT + "/**"):
        page.locator("#propose").click()
    page.locator("#ai-stop").click()
    expect(page.locator("#ai-status")).to_contain_text("cancelled")
    held.pop().fulfill(
        json={
            "choices": [
                {
                    "message": {
                        "content": '{"edits":[{"id":"receptor-2","hidden":true}]}'
                    }
                }
            ]
        }
    )
    page.locator("#forget-key").click()
    expect(page.locator("#api-key")).to_have_value("")
    page.keyboard.press("Escape")
    expect(page.locator("#undo")).to_be_disabled()
    expect(page.locator('#layers [data-id="receptor-2"]')).to_be_visible()


@pytest.mark.parametrize(
    "path,mode",
    [("#ai-edit", "api"), ("#codex", "codex"), ("studies.html#claude-code", "claude")],
)
def test_direct_link_opens_only_the_requested_panel(page, path, mode):
    from playwright.sync_api import expect

    page.goto(ORIGIN + path)
    expect(page.locator("#assistant")).to_be_visible()
    expect(page.locator(f"#assistant [value={mode}]")).to_be_checked()
    expect(page.locator("#api-key")).to_have_value("")
    expect(page.locator("#ai-pending")).to_be_hidden()
    if mode != "api":
        # Direct link downloads bypass Playwright's route interceptor in Chrome.
        link = page.locator("#install a[download]")
        expect(link).to_be_visible()
        expect(link).to_have_attribute("download", "sci-vector.mjs")
        assert link.evaluate("a => a.href") == ORIGIN + "sci-vector.mjs"
        contents = link.evaluate("async a => (await fetch(a.href)).text()")
        assert contents == (SITE / "sci-vector.mjs").read_bytes().decode("utf-8")
