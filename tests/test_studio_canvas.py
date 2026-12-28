"""Real pointer gestures on a small drawing in the offline desktop workbench."""

import math

import pytest
import test_desktop_flow

page = test_desktop_flow.page
pytestmark = test_desktop_flow.pytestmark


@pytest.fixture
def drawing(page, tmp_path):
    from harness.graph import Graph
    from harness.scene import Box, Scene
    from playwright.sync_api import expect

    scene = Scene(600, 400, "Canvas gestures")
    for key, x, y in [("west", 120, 120), ("east", 480, 120), ("centre", 280, 240)]:
        item = scene.layer(key, "node", key.title())
        item.rect(Box(x - 40, y - 20, 80, 40), "355993")
        item.frame = item.bounds
    label = scene.layer("caption", "label", "Caption")
    label.text("East", 430, 320, 20, "112233")
    label.text("West", 520, 320, 20, "112233")
    label.frame = label.bounds
    file = tmp_path / "canvas.json"
    file.write_text(Graph.model_validate(scene).model_dump_json(), encoding="utf8")
    page.locator("nav [data-panel=files]").click()
    page.locator('#margin input[type=file][accept*=".json"]').first.set_input_files(
        file
    )
    expect(page.locator("#art #west")).to_be_visible()
    return page


def xy(page, x, y):
    return page.locator("#art>svg").evaluate(
        """(s, [x,y]) => {
            const p = new DOMPoint(x,y).matrixTransform(s.getScreenCTM());
            return [p.x, p.y];
        }""",
        [x, y],
    )


def centre(page, selector):
    r = page.locator(selector).bounding_box()
    return [r["x"] + r["width"] / 2, r["y"] + r["height"] / 2]


def start(page, point, target):
    page.mouse.move(*point)
    page.mouse.down()
    page.mouse.move(*target, steps=4)


def revision(page, n):
    from playwright.sync_api import expect

    expect(page.locator("#revision")).to_have_text(f"Fig. {n}")
    expect(page.locator("html")).not_to_have_attribute("aria-busy", "true")


def test_zoom_pan_and_cancel(drawing):
    from playwright.sync_api import expect

    p = drawing
    pos = xy(p, 170, 150)
    p.mouse.move(*pos)
    p.mouse.wheel(0, -120)
    expect(p.locator("#fit")).not_to_have_text("100%")
    assert xy(p, 170, 150) == pytest.approx(pos, abs=0.6)
    p.keyboard.down("Space")
    start(p, pos, (pos[0] + 75, pos[1] + 35))
    p.mouse.up()
    p.keyboard.up("Space")
    assert xy(p, 170, 150) == pytest.approx([pos[0] + 75, pos[1] + 35], abs=0.6)
    p.locator("#fit").click()
    assert xy(p, 170, 150) == pytest.approx(pos, abs=0.6)
    before = p.locator("#west").bounding_box()
    start(p, xy(p, 120, 120), xy(p, 195, 162))
    expect(p.locator("#west.arranging")).to_be_visible()
    p.keyboard.press("Escape")
    p.mouse.up()
    expect(p.locator("[data-guides]")).to_have_count(0)
    assert p.locator("#west").bounding_box() == before
    revision(p, 1)


def test_drop_never_jumps_back(drawing):
    p = drawing
    here, there = xy(p, 120, 120), xy(p, 120, 200)
    first = p.locator("#west").bounding_box()["y"]
    watch = """() => {
        window.seen = [];
        const look = () => {
            const g = document.querySelector('#west');
            if (g) window.seen.push(g.getBoundingClientRect().y);
            window.watching = requestAnimationFrame(look);
        };
        look();
    }"""
    stop = "() => { cancelAnimationFrame(window.watching); return window.seen; }"
    p.route("**/edit", lambda route: (p.wait_for_timeout(250), route.continue_()))
    start(p, here, there)
    p.evaluate("() => new Promise(requestAnimationFrame)")
    p.evaluate(watch)
    p.mouse.up()
    revision(p, 2)
    seen = p.evaluate(stop)
    assert len(seen) > 5 and min(seen) > first + 40
    assert not p.locator("#west").get_attribute("transform")
    p.unroute("**/edit")

    # An edit that cannot be saved returns to the last saved position.
    kept = p.locator("#west").bounding_box()
    p.route("**/edit", lambda route: route.abort())
    start(p, there, here)
    p.mouse.up()
    p.wait_for_function("() => !document.querySelector('#west').hasAttribute('transform')")
    assert p.locator("#west").bounding_box() == kept
    revision(p, 2)


def test_spacing_duplicate_multi_drag_and_undo(drawing):
    from playwright.sync_api import expect

    p = drawing
    p.keyboard.down("Alt")
    start(p, xy(p, 280, 240), xy(p, 302, 121))
    expect(p.locator("#art [data-gap]")).to_have_count(2)
    expect(p.locator("#art .canvas-align")).to_have_count(1)
    expect(p.locator("#art [data-copy]")).to_be_attached()
    p.mouse.up()
    p.keyboard.up("Alt")
    revision(p, 2)
    assert centre(p, "#centre-copy-1") == pytest.approx(xy(p, 300, 120), abs=0.15)
    assert centre(p, "#centre") == pytest.approx(xy(p, 280, 240), abs=0.15)
    start(p, xy(p, 55, 85), xy(p, 365, 150))
    expect(p.locator(".canvas-marquee")).to_be_attached()
    p.mouse.up()
    expect(p.locator(".canvas-member")).to_have_count(2)
    start(p, xy(p, 120, 120), xy(p, 160, 180))
    p.mouse.up()
    revision(p, 3)
    for key, x in [("west", 160), ("centre-copy-1", 340)]:
        assert centre(p, "#" + key) == pytest.approx(xy(p, x, 180), abs=1)
    p.keyboard.press("Control+z")
    revision(p, 2)
    assert centre(p, "#west") == pytest.approx(xy(p, 120, 120), abs=0.1)
    p.keyboard.press("Control+z")
    revision(p, 1)
    expect(p.locator("#centre-copy-1")).to_have_count(0)


def test_handles_rotate_scale_and_lock(drawing):
    from playwright.sync_api import expect

    p = drawing
    p.locator("#west").click()
    before = p.locator("#west").bounding_box()
    start(p, centre(p, '[data-handle="se"]'), xy(p, 204, 162))
    p.mouse.up()
    revision(p, 2)
    after = p.locator("#west").bounding_box()
    assert after["x"] == pytest.approx(before["x"], abs=0.1)
    assert after["y"] == pytest.approx(before["y"], abs=0.1)
    assert after["width"] > before["width"] * 1.4
    x, y = centre(p, "#west")
    turn = centre(p, '[data-handle="rotate"]')
    p.keyboard.down("Shift")
    start(p, turn, [x + math.dist(turn, [x, y]), y])
    p.mouse.up()
    p.keyboard.up("Shift")
    revision(p, 3)
    rotated = p.locator("#west").bounding_box()
    assert rotated["height"] == pytest.approx(after["width"], abs=0.15)
    assert centre(p, "#west") == pytest.approx([x, y], abs=0.15)
    p.locator("#west").click(button="right")
    p.get_by_role("menuitem", name="Lock", exact=True).click()
    revision(p, 4)
    expect(p.locator("[data-handle]")).to_have_count(0)
    start(p, [x, y], [x + 40, y])
    p.mouse.up()
    revision(p, 4)
    assert centre(p, "#west") == pytest.approx([x, y], abs=0.15)
    p.keyboard.press("Shift+F10")
    expect(p.get_by_role("menuitem", name="Duplicate")).to_be_disabled()
    p.keyboard.press("Escape")
    p.keyboard.press("Control+Shift+l")
    revision(p, 5)
    p.keyboard.press("Control+d")
    revision(p, 6)
    expect(p.locator("#west-copy-1")).to_be_visible()


def test_inline_text_cancel_stale_and_save(drawing):
    from playwright.sync_api import expect

    p = drawing
    text = p.locator("#caption text")
    field = p.get_by_role("textbox", name="Edit text", exact=True)
    text.last.dblclick()
    expect(field).to_have_value("West")
    field.fill("Cancelled")
    field.press("Escape")
    expect(field).to_have_count(0)
    revision(p, 1)
    text.last.dblclick()
    field.fill("西 β <g>")
    p.route(
        "**/edit",
        lambda route: route.fulfill(
            status=400, json={"detail": "Reload before editing."}
        ),
        times=1,
    )
    field.press("Enter")
    expect(p.locator("#message")).to_contain_text("Reload before editing")
    expect(field).to_have_value("西 β <g>")
    revision(p, 1)
    field.press("Enter")
    revision(p, 2)
    expect(text).to_have_text(["East", "西 β <g>"])
    expect(p.locator("#caption g")).to_have_count(0)
    p.keyboard.press("Control+z")
    revision(p, 1)
    expect(text).to_have_text(["East", "West"])


def test_multiselect_rotation_keyboard_and_concurrent_writer(drawing):
    from playwright.sync_api import expect

    p = drawing
    p.locator("#west").click()
    p.locator("#east").click(modifiers=["Shift"])
    handle = p.locator('[data-handle="rotate"]')
    handle.press("Shift+ArrowRight")
    revision(p, 2)
    for key, d in [("west", -180), ("east", 180)]:
        point = xy(
            p, 300 + d * math.cos(math.pi / 12), 120 + d * math.sin(math.pi / 12)
        )
        assert centre(p, "#" + key) == pytest.approx(point, abs=0.1)
    expect(handle).to_be_focused()
    p.keyboard.press("Control+z")
    revision(p, 1)
    other = p.context.browser.new_page(storage_state=p.context.storage_state())
    try:
        other.goto(p.url)
        other.locator("#east").click()
        other.keyboard.press("Shift+ArrowDown")
        revision(other, 3)
        before = p.locator("#west").bounding_box()
        start(p, xy(p, 120, 120), xy(p, 162, 188))
        p.mouse.up()
        expect(p.locator("#message")).to_contain_text("Reload")
        expect(p.locator("[data-guides],.arranging")).to_have_count(0)
        assert p.locator("#west").bounding_box() == before
        p.reload()
        revision(p, 3)
        assert centre(p, "#east") == pytest.approx(xy(p, 480, 130), abs=0.1)
        assert centre(p, "#west") == pytest.approx(xy(p, 120, 120), abs=0.1)
    finally:
        other.close()


def test_touch_pinch_cancels_object_drag(drawing):
    from playwright.sync_api import expect

    p = drawing
    session = p.context.new_cdp_session(p)
    session.send(
        "Emulation.setTouchEmulationEnabled", {"enabled": True, "maxTouchPoints": 2}
    )
    x, y = xy(p, 120, 120)

    def touches(event, *offsets):
        session.send(
            "Input.dispatchTouchEvent",
            {
                "type": event,
                "touchPoints": [
                    {"x": x + dx, "y": y, "id": i} for i, dx in enumerate(offsets)
                ],
            },
        )

    touches("touchStart", 0)
    touches("touchMove", 18)
    expect(p.locator("#west.arranging")).to_be_attached()
    touches("touchStart", 18, 118)
    touches("touchMove", -32, 168)
    touches("touchEnd")
    expect(p.locator("#fit")).to_have_text("200%")
    expect(p.locator("[data-guides],.arranging")).to_have_count(0)
    assert centre(p, "#west") == pytest.approx([x - 68, y], abs=1)
    revision(p, 1)


def test_attached_powerpoint_connector(page, tmp_path):
    from playwright.sync_api import expect
    from test_native_integrity import diagram

    file = tmp_path / "native.pptx"
    diagram().save(file)
    page.locator("nav [data-panel=files]").click()
    page.locator('#margin input[type=file][accept*=".pptx"]').first.set_input_files(
        file
    )
    edge = page.locator("#art #edge-1 path").first
    expect(edge).to_be_attached()
    page.locator("#viewport").focus()
    page.keyboard.press("Control+a")
    expect(page.locator(".canvas-member")).to_have_count(3)
    page.keyboard.press("Escape")
    x, y = centre(page, "#art #edge-1")
    start(page, (x, y), (x, y + 45))
    page.mouse.up()
    expect(page.locator("#message")).to_contain_text("endpoints")
    expect(page.locator("[data-handle]")).to_have_count(0)
    revision(page, 1)
