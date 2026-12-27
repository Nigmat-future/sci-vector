"""Opt-in Chromium coverage for the preset inside the ordinary Cutaway studies tool."""

import re
from zipfile import ZipFile

import test_desktop_flow
from test_plates_ui import tap, tools

page = test_desktop_flow.page
pytestmark = test_desktop_flow.pytestmark


def test_three_sections_and_return_to_custom_study(page, tmp_path):
    from playwright.sync_api import expect

    tools(page, "study")
    page.get_by_label("Subject", exact=True).select_option("cell")
    angle = page.get_by_label("Azimuth (°)")
    # Wait for the other subject's controls before changing the draft.
    expect(page.get_by_label("Elevation (°)")).to_have_value("41")
    angle.fill("18")
    # An unavailable worker must restore the form instead of leaving an empty preview.
    endpoint = "**/study/sections/draw"
    page.route(
        endpoint,
        lambda route: route.fulfill(status=400, json={"detail": "Worker unavailable."}),
        times=1,
    )
    tap(page, "Compare three vesicle cuts")
    expect(page.locator("#message")).to_have_text("Worker unavailable.")
    expect(angle).to_have_value("18")
    tap(page, "Compare three vesicle cuts")
    image = page.locator("#proof img")
    deck = page.get_by_role("button", name="Three slides · PPTX")
    expect(image).to_have_attribute("alt", re.compile("Deep.*in view"), timeout=120000)
    expect(deck).to_be_enabled(timeout=180000)
    expect(page.locator("#proof button[aria-pressed=true]")).to_have_text("Deep")
    page.screenshot(path=tmp_path / "sections-desktop.png")
    for name in ["Middle", "Shallow"]:
        tap(page, name)
        expect(image).to_have_attribute("alt", re.compile(name + ".*hidden"))
    with page.expect_download(timeout=30000) as save:
        tap(page, "PDF")
    assert save.value.suggested_filename == "vesicle-shallow.pdf"
    assert save.value.path().read_bytes().startswith(b"%PDF-")

    style = page.get_by_label("Rendering style")
    old = image.get_attribute("src")
    style.select_option("etched")
    expect(style).to_be_enabled(timeout=30000)
    expect(image).to_have_attribute("alt", re.compile("Shallow.*hidden"))
    assert image.get_attribute("src") != old
    tap(page, "Deep")
    page.set_viewport_size({"width": 390, "height": 844})
    expect(image).to_have_attribute("alt", re.compile("Deep.*in view"))
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    assert page.locator("#proof").evaluate("el => el.scrollWidth <= el.clientWidth")
    page.screenshot(path=tmp_path / "sections-mobile.png", full_page=True)
    with page.expect_download(timeout=30000) as save:
        tap(page, "Three slides · PPTX")
    with ZipFile(save.value.path()) as deck_file:
        assert b"Hatching" in deck_file.read("ppt/slides/slide3.xml")
    page.keyboard.press("Escape")
    expect(image).to_have_count(0)
    expect(angle).to_have_value("18")
    expect(page.get_by_label("Subject", exact=True)).to_have_value("cell")

    tap(page, "Compare three vesicle cuts")
    expect(deck).to_be_enabled(timeout=30000)
    tap(page, "Back to custom study")
    expect(image).to_have_count(0)
    expect(page.locator("#art #receptor-1")).to_be_visible()
    expect(page.get_by_role("button", name="Preview redraw")).to_be_enabled()
