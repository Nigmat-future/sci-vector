"""Exercise the single-panel picker in the actual offline Studio."""

import test_desktop_flow
from test_plates_ui import tap, tools

page = test_desktop_flow.page
pytestmark = test_desktop_flow.pytestmark


def test_preview_cancel_refresh_and_save_one_panel(page, tmp_path):
    from harness.graph import Graph
    from harness.scene import Scene
    from playwright.sync_api import expect
    from studio.history import active, update
    from studio.library import install
    from studio.state import Sheet, Step

    def figure(title):
        scene = Scene(900, 600, title)
        label = scene.layer("caption", "note", title)
        label.text(title, 450, 300, 18, "244C68")
        label.frame = label.bounds
        with install(tmp_path, Sheet(graph=Graph.model_validate(scene))) as (_, folder):
            return folder

    def saved():
        return list(tmp_path.glob("*/panels.json"))

    def edit(folder, value):
        update(folder, [Step(op="text", ids=("caption",), text=value)], expected=1)

    a, b, replacement = (figure(name) for name in ("Control", "Baseline", "New data"))
    page.set_default_timeout(30000)
    tools(page, "panels")
    page.locator(".plate-sources select").nth(0).select_option(a.name)
    page.locator(".plate-sources select").nth(1).select_option(b.name)
    tap(page, "Save new plate")
    expect(page.locator("#art #B-caption text")).to_have_text("Baseline")
    (plate,) = saved()
    edit(a, "Updated control")

    panel = page.get_by_role("combobox", name="Panel to replace", exact=True)
    source = page.get_by_role("combobox", name="Replacement source", exact=True)

    def choose():
        tap(page, "Replace one panel")
        panel.select_option("B")
        expect(
            page.locator("#margin details[open] p").filter(has_text="A · Control · v1")
        ).to_contain_text("library at v2")
        source.select_option(replacement.name)
        tap(page, "Preview replacement")
        expect(page.locator("#proof img")).to_have_attribute(
            "alt", "Panel B replacement"
        )

    tools(page, "panels")
    choose()
    save = page.get_by_role("button", name="Save as new plate", exact=True)
    tap(page, "Show current plate")
    expect(page.locator("#proof img")).to_have_count(0)
    expect(save).to_be_disabled()
    tap(page, "Show replacement")
    expect(save).to_be_enabled()
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    tap(page, "Cancel")
    expect(save).to_have_count(0)
    expect(page.locator("#proof img")).to_have_count(0)
    assert saved() == [plate]
    page.set_viewport_size({"width": 1440, "height": 900})
    tap(page, "Preview replacement")
    expect(save).to_be_enabled()
    page.keyboard.press("Escape")
    expect(save).to_have_count(0)
    tap(page, "Preview replacement")
    expect(save).to_be_enabled()
    panel.select_option("A")
    expect(save).to_have_count(0)
    tap(page, "Back to full layout")
    choose()
    edit(replacement, "Newer data")
    save.click()
    expect(page.locator("#margin .plate-stale")).to_contain_text("changed")
    expect(save).to_have_count(0)
    assert saved() == [plate]
    tap(page, "Reload plate and sources")
    choose()
    save.click()
    expect(page.locator("#art #B-caption text")).to_have_text("Newer data")
    expect(page.locator("#art #A-caption text")).to_have_text("Control")
    assert len(saved()) == 2
    assert active(plate.parent).objects["B-caption"].marks[0].text == "Baseline"
