"""End-to-end checks against the static Studio with no external requests."""

import json
from xml.etree import ElementTree as ET

import pytest
import test_play as demo
from pptx import Presentation
from test_play_import import download

page = demo.page
pytestmark = demo.pytestmark
editor = demo.ORIGIN + "import.html"


def drag(page, handle, dx, dy):
    box = handle.bounding_box()
    x = box["x"] + box["width"] / 2
    y = box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx, y + dy, steps=5)
    page.mouse.up()


def test_figure_layers_shortcuts_and_recovery(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(editor + "?new=1")
    page.locator("#art text").dblclick()
    expect(page.locator("#text")).to_be_focused()
    page.fill("#text", "H2O")
    page.locator("#text").evaluate("e=>e.setSelectionRange(1,2)")
    page.click("#sub")
    expect(page.locator("#art text")).to_have_text("H₂O")
    page.locator("#text").evaluate("e=>e.setSelectionRange(3,3)")
    page.locator("#greek button").first.click()
    page.press("#text", "Enter")
    expect(page.locator("#art text")).to_have_text("H₂Oα")
    page.click("#weight")
    page.keyboard.down("Alt")
    drag(page, page.locator("#art text"), 9, 130)
    page.keyboard.up("Alt")
    expect(page.locator("#art text")).to_have_count(2)
    page.locator("#art text").first.click(button="right")
    page.click("#quick [data-action=lock]")
    expect(page.locator("#text")).to_be_disabled()
    page.press("#art", "ArrowRight")
    expect(page.locator("#status")).to_contain_text("Unlock")
    page.click(".chosen [data-glyph=lock]")
    page.click(".chosen [data-glyph=show]")
    assert (
        len(json.loads(download(page, tmp_path / "shown.json").read_bytes())["layers"])
        == 1
    )
    page.click("[data-glyph=hidden]")
    page.locator("#art text").first.click(modifiers=["Shift"])
    expect(page.locator("#picked")).to_have_text("2 selected")
    page.press("#art", "Control+g")
    expect(page.locator("#art g")).to_have_count(1)
    page.click("#projects")
    page.get_by_text("Enable local saving", exact=True).click()
    expect(page.locator("#project-state")).to_have_text("Saved locally")
    page.reload()
    page.click("#projects")
    page.get_by_text("Recover last save", exact=True).click()
    expect(page.locator("#project-library")).to_be_hidden()
    expect(page.locator("#art g")).to_have_count(1)
    page.press("#art", "Control+Shift+g")
    expect(page.locator("#art g")).to_have_count(2)
    expect(page.locator("#art text")).to_have_text(["H₂Oα", "H₂Oα"])
    assert page.locator("#art text[font-weight='700']").count() == 2


def test_arrow_handles_and_print_size(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(editor + "?new=1")
    page.click("#add-arrow")
    page.select_option("#arrow-tip", "bar")
    page.locator("#bend").press("ArrowRight")
    page.fill("#end-x", "1000")
    page.press("#end-x", "Tab")
    expect(page.locator("#bend")).to_have_value("1")
    expect(page.locator("#end-x")).to_have_value("1000")
    mark = page.locator("#art path").first
    start = mark.get_attribute("d")
    drag(page, page.locator("#rotate"), 55, 10)
    turned = mark.get_attribute("d")
    assert turned != start
    drag(page, page.locator("#rescale"), -20, -25)
    assert mark.get_attribute("d") != turned
    page.click("#undo")
    assert mark.get_attribute("d") == turned
    page.click("#undo")
    assert mark.get_attribute("d") == start
    page.click("#isolate")
    expect(page.locator("#art text")).to_be_hidden()
    for width in (89, 183):
        page.click("#export")
        page.select_option("#print-size", str(width))
        expect(page.locator("#proof-size")).to_contain_text(f"{width}.00")
        page.keyboard.press("Escape")
        file = download(page, tmp_path / f"{width}.pptx")
        assert Presentation(file).slide_width == width * 36000
        demo.check_deck(file, 2, 3)
        root = ET.parse(download(page, tmp_path / f"{width}.svg")).getroot()
        assert root.get("width") == f"{width}mm"
        assert root.find(".//{*}text").text == "Figure title"


def test_edit_scientific_object_and_preserve_unrelated_layers(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(editor + "?new=1")
    page.click("#science")
    dialog = page.locator("dialog[open]")
    dialog.locator("[name=kind]").select_option("moire")
    dialog.locator("[name=angle]").fill("5")
    dialog.locator(".solid").click()
    before = json.loads(download(page, tmp_path / "first.json").read_bytes())
    assert len(before["layers"]) == 4
    page.fill("#research [name=angle]", "8")
    page.click("#research .solid")
    expect(page.locator("#research [name=angle]")).to_have_value("8")
    after = json.loads(download(page, tmp_path / "changed.json").read_bytes())
    assert after["layers"][0] == before["layers"][0]
    assert after["layers"][2]["marks"] != before["layers"][2]["marks"]
    page.click("#undo")
    expect(page.locator("#research [name=angle]")).to_have_value("5")
    page.click("#projects")
    page.get_by_text("Enable local saving", exact=True).click()
    expect(page.locator("#project-state")).to_have_text("Saved locally")
    page.reload()
    page.click("#projects")
    page.get_by_text("Recover last save", exact=True).click()
    expect(page.locator("#project-library")).to_be_hidden()
    page.select_option("#subject", "1")
    expect(page.locator("#research [name=angle]")).to_have_value("5")


def test_layout_zoom_and_preference_persistence(page):
    from playwright.sync_api import expect

    page.goto(editor + "?plate=membrane")
    page.wait_for_selector("#art g")
    grip = page.locator("#library-grip")
    width = int(grip.get_attribute("aria-valuenow"))
    grip.press("ArrowRight")
    page.click("#theme")
    page.click("#toggle-inspector")
    page.goto(editor + "?plate=membrane")
    expect(grip).to_have_attribute("aria-valuenow", str(width + 12))
    expect(page.locator("#inspector")).to_be_hidden()
    expect(page.locator("#theme")).to_have_attribute("aria-pressed", "true")
    page.click("#toggle-inspector")
    page.press("#art", "f")
    expect(page.locator("#library")).to_be_hidden()
    page.keyboard.press("Escape")
    expect(page.locator("#library")).to_be_visible()
    art = page.locator("#art svg")
    page.mouse.move(600, 390)
    page.mouse.wheel(0, -135)
    expect(page.locator("#fit")).not_to_have_text("100%")
    old = art.bounding_box()
    page.keyboard.down("Space")
    drag(page, page.locator("#art"), 40, 28)
    page.keyboard.up("Space")
    assert art.bounding_box()["x"] == pytest.approx(old["x"] + 40, abs=1)
    page.press("#art", "0")
    expect(page.locator("#fit")).to_have_text("100%")
    for w in (320, 390, 780, 820, 1100, 1440, 2560):
        page.set_viewport_size({"width": w, "height": 840})
        assert page.evaluate("document.documentElement.scrollWidth") == w
        a, b = [page.locator(s).bounding_box() for s in ["#detail", "#fields"]]
        assert a["x"] + a["width"] <= b["x"] or a["y"] + a["height"] <= b["y"]


def test_two_inserted_drawings_keep_their_parts_when_tiled(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(editor + "?new=1")
    for plate in ("leaf", "membrane"):
        page.click("#add")
        page.select_option("#plate-list", plate)
        page.click("#place")
        expect(page.locator("#insert")).to_be_hidden()
    page.click("#library-projects")
    page.get_by_text("Enable local saving", exact=True).click()
    expect(page.locator("#project-state")).to_have_text("Saved locally")
    page.reload()
    page.click("#projects")
    page.get_by_text("Recover last save", exact=True).click()
    expect(page.locator("#project-library")).to_be_hidden()
    expect(page.locator("#art svg")).to_be_visible()
    page.press("#art", "Control+a")
    page.select_option("#arrange", "layout")
    expect(page.locator("#status")).to_contain_text("Arrangement updated")
    layers = json.loads(download(page, tmp_path / "panels.json").read_bytes())["layers"]
    assert len(layers) > 14
    for item in layers[1:-13]:
        f = item["frame"]
        assert f["x"] >= 800 and f["y"] + f["h"] <= 450.1
    for item in layers[-13:]:
        f = item["frame"]
        assert f["x"] + f["w"] <= 800.1 and f["y"] >= 450
    page.click("#undo")
    assert (
        json.loads(download(page, tmp_path / "before.json").read_bytes())["layers"]
        != layers
    )


def test_touch_pinch_and_drag_cancellation(page):
    from playwright.sync_api import expect

    page.goto(editor + "?new=1")
    title = page.locator("#art text")
    bounds = title.bounding_box()
    x, y = bounds["x"] + bounds["width"] / 2, bounds["y"] + bounds["height"] / 2
    session = page.context.new_cdp_session(page)
    session.send(
        "Emulation.setTouchEmulationEnabled", {"enabled": True, "maxTouchPoints": 2}
    )

    def send(event, *positions):
        session.send(
            "Input.dispatchTouchEvent",
            {
                "type": event,
                "touchPoints": [
                    {"x": x + dx, "y": y, "id": i} for i, dx in enumerate(positions)
                ],
            },
        )

    send("touchStart", 0)
    send("touchMove", 20)
    send("touchStart", 20, 120)
    send("touchMove", -30, 170)
    send("touchEnd")
    expect(page.locator("#fit")).to_have_text("200%")
    expect(page.locator("#undo")).to_be_disabled()
    expect(page.locator("#position")).to_have_text("Δx 0 · Δy 0")


def test_dense_drag_preview_is_discarded_on_cancel_and_drop(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(editor + "?plate=membrane")
    vesicle = page.locator("#art g").nth(1)
    box = vesicle.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    for cancel in (True, False):
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + 42, y + 12, steps=4)
        expect(page.locator("#art .drag-preview")).to_be_visible()
        if cancel:
            page.keyboard.press("Escape")
        page.mouse.up()
        expect(page.locator("#art .drag-preview")).to_have_count(0)
        expect(vesicle).to_be_visible()
        if cancel:
            expect(page.locator("#undo")).to_be_disabled()
            assert vesicle.bounding_box() == box
    assert vesicle.bounding_box()["x"] == pytest.approx(
        x - box["width"] / 2 + 42, abs=1
    )
    root = ET.parse(download(page, tmp_path / "drag.svg"))
    assert root.find(".//{*}image") is None
    page.click("#undo")
    assert vesicle.bounding_box() == box
