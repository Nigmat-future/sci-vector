"""Exercise the actual plate in the offline Workshop and open its download."""

from math import cos, pi, sin

import pytest
import test_desktop_flow
from pptx import Presentation

page = test_desktop_flow.page
pytestmark = test_desktop_flow.pytestmark


def test_moire_in_browser(page, tmp_path):
    from playwright.sync_api import expect

    page.locator("nav [data-panel=tools]").click()
    entry = page.locator("[data-tool=moire]")
    entry.click()
    dialog = page.get_by_role("dialog", name="Moiré patterns")
    slider = dialog.get_by_role("slider", name="Upper twist")
    expect(slider).to_have_value("5")
    plate = dialog.locator(".moire-plate")
    ruler = plate.locator(".moire-ruler")
    reading = dialog.locator(".moire-reading")
    expect(reading).to_contain_text("L / a ≈ 11.46")
    expect(dialog.get_by_text("4× detail")).to_be_visible()
    main = plate.locator(":scope > use")
    detail = plate.locator("use[transform='scale(4)']")
    assert main.get_attribute("href") == detail.get_attribute("href")
    # Check both the length and the ideal coincidence sites. A length alone
    # would also pass for a line rotated away from the bright centres.
    for angle, value in [(2.6, "22.04"), (5, "11.46"), (9, "6.37"), (12, "4.78")]:
        slider.fill(str(angle))
        expect(reading).to_contain_text("L / a ≈ " + value)
        expect(ruler).to_be_visible()
        assert ruler.locator("line").first.evaluate(
            "n=>n.getTotalLength()"
        ) == pytest.approx(float(value), abs=0.005)
        theta = angle * pi / 180
        ends = ruler.locator(":scope > circle").evaluate_all(
            "dots=>dots.map(d=>[d.cx.baseVal.value,d.cy.baseVal.value])"
        )
        assert len(ends) == 2
        for x, y in ends:
            # r - R(-θ) r must be a nearest-neighbour triangular translation.
            dx = x * (1 - cos(theta)) - y * sin(theta)
            dy = y * (1 - cos(theta)) + x * sin(theta)
            assert abs(dx) == pytest.approx(0.5)
            assert dy == pytest.approx(-(3**0.5) / 2)

    for angle, value, hint in [
        ("0.1", "572.96", "field diameter"),
        ("1.5", "38.20", "full marker"),
        ("2.5", "22.92", "full marker"),
    ]:
        slider.fill(angle)
        expect(reading).to_contain_text(value)
        expect(reading).to_contain_text(hint)
        expect(ruler).to_be_hidden()
    slider.press("Home")
    expect(reading).to_contain_text("no finite moiré length")
    expect(reading).not_to_contain_text("L / a", use_inner_text=True)
    expect(ruler).to_be_hidden()

    lower, upper = plate.locator("defs g use").all()
    dialog.get_by_role("button", name="Upper", exact=True).click()
    slider.fill("7.4")
    expect(upper).to_have_attribute("transform", "rotate(7.4)")
    expect(lower).to_have_attribute("display", "none")
    expect(ruler).to_be_hidden()
    expect(reading).not_to_contain_text("L / a", use_inner_text=True)
    dialog.get_by_role("button", name="Lower", exact=True).click()
    expect(slider).to_be_disabled()
    expect(upper).to_have_attribute("display", "none")
    expect(lower).to_have_attribute("display", "inline")
    expect(reading).not_to_contain_text("L / a", use_inner_text=True)
    expect(ruler).to_be_hidden()
    with page.expect_download() as download:
        dialog.get_by_role("button", name="Download PowerPoint").click()
    path = tmp_path / download.value.suggested_filename
    download.value.save_as(path)
    lower_group, upper_group = list(Presentation(path).slides[0].shapes)[:2]
    assert lower_group.name == "Lower lattice" and lower_group.rotation == 0
    assert upper_group.name == "Upper lattice" and upper_group.rotation == 7.4
    dialog.get_by_role("button", name="Both", exact=True).click()
    expect(slider).to_be_enabled()
    expect(ruler).to_be_visible()
    for width in (1024, 890, 768, 390, 320):
        page.set_viewport_size({"width": width, "height": 800})
        assert dialog.evaluate("n=>n.scrollWidth<=n.clientWidth+1")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(entry).to_be_focused()
    expect(page.locator("#revision")).to_have_text("Fig. 1")
