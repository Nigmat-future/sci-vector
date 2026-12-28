"""Studio from personal data, with model requests intercepted in Chrome."""

import json
import subprocess
import sys
from pathlib import Path

import test_play as demo
from test_play_import import open_graph

page = demo.page
editor = demo.ORIGIN + "import.html"
root = Path(__file__).resolve().parents[1]
table = (
    "Station\tRainfall (mm)\nNorth\t22.3\nDelta\t13.50\nHighlands\t67.1\nPlains\t39.45"
)


def test_public_studio_includes_swarm_without_local_clients(tmp_path):
    site = tmp_path / "site"
    subprocess.run(
        [
            sys.executable,
            str(root / "tools/build_cloudflare.py"),
            str(site),
            "--domain",
            "sci-vector.pages.dev",
        ],
        check=True,
    )
    assert (site / "chart-start.js").is_file()
    for name in (
        "swarm.html", "swarm.js", "swarm-agents.js", "swarm.css", "swarm-tools.svz",
        "recording.js", "live-board.js", "live-swarm.css", "swarm-codex.svz", "swarm-claude.svz",
    ):
        assert (site / name).is_file(), name
    assert 'id="swarm"' in (site / "import.html").read_text(encoding="utf8")
    assert "showSwarm" in (site / "import.js").read_text(encoding="utf8")
    assert "showAgents" in (site / "connected.js").read_text(encoding="utf8")
    player = (site / "recording.js").read_text(encoding="utf8")
    assert "showRecording" in player and "showLive" not in player
    assert not (site / "live-swarm.js").exists()
    assert not list(site.rglob("*.jsonl"))


def command(tab, text):
    tab.fill("#request", text)
    tab.press("#request", "Enter")


@demo.pytestmark
def test_input_table_preview_edit_and_private_project(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(editor)
    expect(page.locator("#art svg")).to_have_count(0)
    expect(page.locator("#table-data")).to_have_value("")
    expect(page.locator("#model-frame")).to_have_count(0)
    page.locator("#file").set_input_files(
        {"name": "field.tsv", "mimeType": "text/plain", "buffer": table.encode()}
    )
    expect(page.locator("#table-view svg")).to_contain_text("13.50")
    expect(page.locator("#chart-status")).to_contain_text("4 data rows")
    page.uncheck("#heading-row")
    expect(page.locator("#draw-table")).to_be_disabled()
    expect(page.locator("#table-data")).to_have_value(table)
    page.check("#heading-row")
    page.select_option("#chart-type", "bars")
    page.click("#draw-table")
    expect(page.locator(".chart-row.in-key")).to_have_count(4)
    expect(page.locator("#title")).to_have_text("Rainfall (mm)")
    bar = page.locator('#art [data-key="row-2"] path')
    command(page, "Make Highlands hot pink")
    expect(page.locator("#edit-description")).to_have_text("Highlands → #FF69B4")
    expect(bar).to_have_attribute("fill", "#6CB7B0")
    page.click("#apply-edit")
    expect(bar).to_have_attribute("fill", "#FF69B4")
    expect(page.locator('#art [data-key="row-1"] path')).to_have_attribute(
        "fill", "#6CB7B0"
    )
    page.click("#undo")
    expect(bar).to_have_attribute("fill", "#6CB7B0")
    page.click("#project-title")
    expect(page.locator("#notice")).to_contain_text("Unsaved")
    page.click("#continue")
    page.get_by_role("button", name="Hide Delta", exact=True).click()
    page.click("#projects")
    with page.expect_download() as event:
        page.get_by_text("Download private project", exact=True).click()
    saved = tmp_path / "my.project.json"
    event.value.save_as(saved)
    page.reload()
    page.locator("#file").set_input_files(saved)
    expect(page.locator('#art [data-key="row-1"]')).to_be_hidden()
    expect(page.locator("#research textarea")).to_have_value(
        "label,value\nNorth,22.3\nDelta,13.50\nHighlands,67.1\nPlains,39.45"
    )
    page.get_by_role("button", name="Show Delta", exact=True).click()
    expect(page.locator('#art [data-key="row-1"]')).to_be_visible()


@demo.pytestmark
def test_own_layers_and_small_screens(page):
    from playwright.sync_api import expect

    page.goto(editor)
    layers = []
    for n in range(1, 8):
        box = {"x": 20 + n * 80, "y": 20, "w": 64, "h": 22}
        mark = {
            "box": box,
            "text": str(n),
            "size": 13,
            "fill": "112233",
            "name": "Label",
        }
        layers.append(
            {
                "id": f"user-peak-{n}",
                "label": f"Peak {n}",
                "role": "node",
                "frame": box,
                "marks": [mark],
            }
        )
    open_graph(
        page,
        {
            "format": "sci-vector.graph/1",
            "w": 800,
            "h": 300,
            "layers": layers,
            "title": "My results",
        },
    )
    expect(page.locator(".in-key")).to_have_count(7)
    for width in (320, 390):
        page.set_viewport_size({"width": width, "height": 760})
        assert page.locator("#request").bounding_box()["width"] >= 155
        assert page.evaluate("document.documentElement.scrollWidth") == width
    for request in (
        "Make the peak blue",
        "Make it red and pink",
        "Move it up 400 px",
        "Hide all peaks",
        "Make Peak 8 light blue",
    ):
        command(page, request)
        expect(page.locator("#confirm-edit")).to_be_hidden()
        expect(page.locator("#undo")).to_be_disabled()
    for request, colour in (
        ("Make the seventh peak hot pink", "#FF69B4"),
        ("把第七个Peak改成粉红色", "#D05686"),
        ("Make it rgb(150, 82, 4)", "#965204"),
        ("Make it hsl(270, 100%, 50%)", "#8000FF"),
        ("Make all peaks #b44", "#BB4444"),
    ):
        command(page, request)
        expect(page.locator("#edit-description")).to_contain_text(colour)
        page.click("#apply-edit")
        expect(page.locator('#art [data-key="user-peak-7"] text')).to_have_attribute(
            "fill", colour
        )
    expect(page.locator('#art text[fill="#BB4444"]')).to_have_count(7)
    command(page, "把它往下移动 15 像素")
    page.click("#apply-edit")
    expect(page.locator('#art [transform="translate(0 15)"]')).to_have_count(7)


@demo.pytestmark
def test_no_implicit_provider_and_manual_review(page):
    from playwright.sync_api import expect

    page.goto(editor + "?new=1")
    page.fill("#request", "Rename the heading to Wet season")
    page.click("#ai-setup")
    panel = page.frame_locator("#model-frame")
    expect(panel.locator("#connection-state")).to_contain_text("Setup required")
    expect(panel.locator("#test-model")).to_be_disabled()
    panel.locator("#propose").click()
    expect(panel.locator("#api-model")).to_be_focused()
    expect(panel.locator("#instruction")).to_have_value(
        "Rename the heading to Wet season"
    )
    panel.locator('[value="manual"]').check()
    reply = panel.locator("#pasted")
    reply.fill('{"edits":[{"id":"unknown","labels":["Wet season"]}]}')
    panel.locator("#propose").click()
    expect(panel.locator("#ai-status")).to_contain_text("outside your selection")
    reply.fill('{"edits":[{"id":"title","labels":["Wet season"]}]}')
    panel.locator("#propose").click()
    expect(panel.locator("#ai-figure")).to_contain_text("Wet season")
    expect(page.locator("#text")).to_have_value("Figure title")
    panel.locator("#accept").click()
    expect(page.locator("#text")).to_have_value("Wet season")
    page.click("#undo")
    expect(page.locator("#text")).to_have_value("Figure title")
    assert page.evaluate("sessionStorage.length + localStorage.length") == 0


@demo.pytestmark
def test_connection_test_has_no_content_and_preview_is_scoped(page):
    from playwright.sync_api import expect

    sent = []

    def provider(route):
        sent.append(route.request.post_data_json)
        text = (
            "OK" if len(sent) == 1 else '{"edits":[{"id":"row-0","color":"#831290"}]}'
        )
        route.fulfill(json={"choices": [{"message": {"content": text}}]})

    page.route("https://model.invalid/**", provider)
    page.goto(editor)
    page.fill("#table-data", table)
    page.click("#draw-table")
    page.fill("#request", "Highlight my observation")
    page.click("#ai-setup")
    panel = page.frame_locator("#model-frame")
    panel.locator("#api-base").fill("https://model.invalid/v1")
    panel.locator("#api-model").fill("fixture")
    panel.locator("#api-key").fill("test-key")
    assert not sent
    panel.locator("#test-model").click()
    expect(panel.locator("#connection-state")).to_contain_text("Connection tested")
    assert len(sent) == 1
    for private in (
        "Rainfall",
        "North",
        "Highlands",
        "Highlight my observation",
        "test-key",
    ):
        assert private not in json.dumps(sent[0])
    panel.locator("#propose").click()
    expect(panel.locator("#ai-review")).to_be_visible()
    assert len(sent) == 2
    assert "North" in json.dumps(sent[1]) and "Highlands" not in json.dumps(sent[1])
    panel.locator("#accept").click()
    expect(page.locator("#colour-value")).to_have_text("#831290")
    page.click("#ai-setup")
    expect(panel.locator("#api-key")).to_have_value("")
    expect(panel.locator("#test-model")).to_be_disabled()
    panel.locator("#model-close").click()
    page.click("#undo")
    expect(page.locator("#colour-value")).to_have_text("#14716F")
