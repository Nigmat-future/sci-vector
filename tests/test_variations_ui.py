"""Smoke the actual Studio in Windows Chrome. No external sites or services."""

import json
from zipfile import ZipFile

import test_desktop_flow

page = test_desktop_flow.page
pytestmark = test_desktop_flow.pytestmark


def tool(page, name):
    page.locator("nav [data-panel=tools]").click()
    page.locator(f"#margin [data-tool={name}]").click()


def test_studio_choose_edition_and_protect_a_category(page, tmp_path):
    from playwright.sync_api import expect

    page.get_by_role("button", name="Start with a description", exact=True).click()
    page.get_by_label("Brief", exact=True).fill("比较叶绿体的材质")
    page.get_by_role("button", name="Suggest a first draft").click()
    expect(page.get_by_label("Spatial scene")).to_have_value("chloroplast")
    page.get_by_text("Protect objects", exact=True).click()
    page.get_by_label("envelope", exact=False).first.check()
    page.get_by_role("button", name="Compare editions", exact=True).click()
    expect(page.locator(".va-strip button")).to_have_count(2, timeout=90000)
    page.locator(".va-strip button").first.click()
    page.get_by_label("Pinned reference").select_option("1")
    page.get_by_role("button", name="Split view").click()
    expect(page.locator(".va-pair.va-wipe")).to_be_visible()
    page.get_by_label("Wipe").fill("40")
    page.screenshot(path=tmp_path / "editions.png")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.screenshot(path=tmp_path / "mobile.png")
    page.set_viewport_size({"width": 1440, "height": 900})
    page.get_by_role("button", name="Create editable copy").click()
    guard = page.get_by_label("Protect envelope")
    expect(guard).to_be_checked(timeout=150000)
    before = page.locator('#art [data-key="envelope"]').inner_html()
    page.get_by_role("button", name="Orchard").click()
    expect(page.locator("#proposal")).to_be_visible(timeout=35000)
    expect(page.locator(".map-warning").first).to_be_visible()
    page.locator("#cancel").click()
    expect(page.locator("#revision")).to_contain_text("1")
    page.get_by_role("button", name="Preview colours").click()
    page.locator("#apply").click()
    expect(page.locator("#revision")).to_have_text("Fig. 2", timeout=45000)
    assert page.locator('#art [data-key="envelope"]').inner_html() == before
    page.reload()
    expect(page.get_by_label("Figure tools")).to_be_visible()
    expect(page.locator("#revision")).to_have_text("Fig. 2", timeout=30000)
    tool(page, "editions")
    expect(page.get_by_label("Spatial scene")).to_have_value("current")


def test_studio_orbit_replay_and_offline_explorer(page, tmp_path):
    from playwright.sync_api import expect

    tool(page, "orbit")
    page.get_by_label("Samples", exact=True).fill("3")
    page.get_by_label("Long edge (px)").fill("260")
    page.get_by_label("Quality", exact=True).select_option("draft")
    page.get_by_label("Movement").select_option("light")
    page.get_by_label("Start (°)").fill("-45")
    page.get_by_label("End (°)").fill("45")
    page.get_by_text("Narrated sequence", exact=True).click()
    page.get_by_role("button", name="Add chapter").click()
    page.get_by_label("Caption", exact=True).fill("Outer shell")
    page.get_by_role("button", name="Preview orbit").click()
    expect(page.get_by_label("Orbit frame")).to_have_value("1", timeout=60000)
    page.get_by_role("button", name="Key 3", exact=True).click()
    expect(page.get_by_label("Orbit frame")).to_have_value("3")
    page.screenshot(path=tmp_path / "orbit.png")
    page.get_by_role("button", name="Prepare Orbit files").click()
    ready = page.get_by_role("button", name="Download Orbit ZIP")
    expect(ready).to_be_visible(timeout=180000)
    with page.expect_download() as download:
        ready.click()
    with ZipFile(download.value.path()) as archive:
        assert "story/animation.html" in archive.namelist()
        saved = json.loads(archive.read("playback.json"))
        assert saved["plan"]["light_turn"] == 90
        assert saved["story"][0]["caption"] == "Outer shell"
    tool(page, "explorer")
    page.get_by_label("Opening language").select_option("zh")
    page.get_by_role("button", name="Prepare offline page").click()
    with page.expect_download() as download:
        page.get_by_role("button", name="Download HTML", exact=True).click()
    html = tmp_path / "explorer.html"
    download.value.save_as(html)
    page.context.set_offline(True)
    page.goto(html.as_uri())
    page.keyboard.press("/")
    page.keyboard.type("receptor-1")
    page.keyboard.press("Enter")
    expect(page.locator('[data-c="selected"]')).to_contain_text("Receptor")
    page.keyboard.press("i")
    expect(page.locator('[data-c="isolate"]')).to_have_attribute("aria-pressed", "true")
    page.keyboard.press("Escape")
    expect(page.locator('[data-c="isolate"]')).to_have_attribute(
        "aria-pressed", "false"
    )
